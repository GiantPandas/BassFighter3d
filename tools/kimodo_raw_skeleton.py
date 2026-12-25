#!/usr/bin/env python3
"""Render the RAW Kimodo BVH output as a visible skeleton (bones=lines, joints=dots).

Pairs with tools/render_skeleton.gd (which renders the PROCESSED game GLB) so the two
can be placed side by side: raw Kimodo motion vs the same motion after retarget+fist-bake.
This answers "did OUR processing change the pose, or does the clipping come from Kimodo?".

Pure-python BVH parse + FK + PIL draw (no matplotlib). Units are arbitrary (auto-fit).

Usage:
  python3 tools/kimodo_raw_skeleton.py <in.bvh> <out_dir> [--azim DEG] [--elev DEG]
                                       [--size PX] [--rot-order zyx|xyz] [--every N]

  --azim/--elev : camera angles (degrees). Default azim=0 elev=8 -> near-side profile,
                  matching render_skeleton.gd's side-3/4 QC view. Tune to match.
  --rot-order   : BVH rotation composition. 'zyx' = multiply in listed channel order
                  (Z then Y then X). 'xyz' = reverse. Try both if the pose looks twisted.
  --every N     : render every Nth frame (default 1 = all).
"""
import sys, os, math, argparse
import numpy as np
from PIL import Image, ImageDraw

# ---------------------------------------------------------------- BVH parse
def _read_tokens(path):
    with open(path) as f:
        return f.read().replace("{", " { ").replace("}", " { } ").split()

class Joint:
    __slots__ = ("name", "offset", "channels", "parent", "children", "is_end")
    def __init__(self, name, is_end=False):
        self.name = name; self.offset = np.zeros(3); self.channels = []
        self.parent = None; self.children = []; self.is_end = is_end

def parse_hierarchy(tokens):
    # tokens after 'HIERARCHY'
    root = None; stack = []; cur = None; i = 0
    # find start (skip leading tokens until ROOT)
    while i < len(tokens) and tokens[i] != "ROOT":
        i += 1
    # simple recursive-ish stack parse
    depth = 0
    while i < len(tokens):
        t = tokens[i]
        if t in ("ROOT", "JOINT"):
            # next token is the name
            name = tokens[i+1]; i += 2
            j = Joint(name, is_end=False)
            if stack:
                j.parent = stack[-1]; stack[-1].children.append(j)
            elif root is None:
                root = j
            stack.append(j); cur = j
        elif t == "End":
            # "End Site"
            if tokens[i+1] == "Site":
                i += 2
                # name may follow or not; End Site usually has no name in some writers
                name = "EndSite"
                if i < len(tokens) and tokens[i] not in ("{", "}", "OFFSET", "CHANNELS", "End", "ROOT", "JOINT"):
                    name = tokens[i]; i += 1
                j = Joint(name, is_end=True)
                if stack:
                    j.parent = stack[-1]; stack[-1].children.append(j)
                stack.append(j); cur = j
        elif t == "{":
            i += 1
        elif t == "}":
            if stack: stack.pop()
            i += 1
        elif t == "OFFSET":
            cur.offset = np.array([float(tokens[i+1]), float(tokens[i+2]), float(tokens[i+3])]); i += 4
        elif t == "CHANNELS":
            n = int(tokens[i+1]); i += 2
            cur.channels = tokens[i:i+n]; i += n
        else:
            i += 1
    return root

def parse_motion(tokens, joint_order):
    try:
        mi = tokens.index("MOTION")
    except ValueError:
        return [], 0
    # After MOTION the only non-numeric tokens are the header words 'Frames:' /
    # 'Frame' / 'Time:'. Collect every float; the first two are the frame count and
    # frame time, the rest is the flat per-frame channel data in hierarchy order.
    floats = []
    for t in tokens[mi+1:]:
        try:
            floats.append(float(t))
        except ValueError:
            continue
    if len(floats) < 2:
        return [], 0
    nframes = int(floats[0]); ft = floats[1]; data = floats[2:]
    nchan = sum(len(j.channels) for j in joint_order)
    if nchan == 0:
        return [], 0
    nframes = min(nframes, len(data)//nchan)
    frames = np.array(data[:nframes*nchan], dtype=float).reshape(nframes, nchan)
    return frames, ft

def flatten(root):
    # BFS order = parents before children (valid for FK)
    order = []; q = [root]
    while q:
        j = q.pop(0); order.append(j); q.extend(j.children)
    return order

# ---------------------------------------------------------------- FK
def rot_matrix(axis, deg):
    r = math.radians(deg); c, s = math.cos(r), math.sin(r)
    if axis == "X": return np.array([[1,0,0],[0,c,-s],[0,s,c]])
    if axis == "Y": return np.array([[c,0,s],[0,1,0],[-s,0,c]])
    return np.array([[c,-s,0],[s,c,0],[0,0,1]])  # Z

def fk_frame(joints_vals, frame_vals, order, rot_order):
    """Return dict joint->world 3D position for one frame."""
    world = {}  # name -> (R 3x3, t 3)
    vi = 0
    for j in order:
        nch = len(j.channels)
        vals = frame_vals[vi:vi+nch]; vi += nch
        # split position vs rotation channels
        pos = np.zeros(3); R = np.eye(3)
        rots = []
        for k, ch in enumerate(j.channels):
            if ch.endswith("position"):
                ax = ch[0].upper()  # Xposition/Yposition/Zposition
                pos["XYZ".index(ax)] = vals[k]
            elif ch.endswith("rotation"):
                ax = ch[0].upper()
                rots.append((ax, vals[k]))
        # compose rotations
        if rot_order == "zyx":
            # multiply in listed order (assume listed z,y,x)
            for ax, a in rots: R = R @ rot_matrix(ax, a)
        else:
            for ax, a in reversed(rots): R = R @ rot_matrix(ax, a)
        # local transform: T(offset) * T(pos) * R
        t_local = j.offset + pos
        if j.parent is None:
            Rw, tw = R, t_local
        else:
            Rp, tp = world[j.parent.name]
            Rw = Rp @ R
            tw = tp + Rp @ t_local
        world[j.name] = (Rw, tw)
    return {name: tw for name, (R, tw) in world.items()}

# ---------------------------------------------------------------- render
def make_basis(azim_deg, elev_deg):
    a = math.radians(azim_deg); e = math.radians(elev_deg)
    # camera looks along -view_dir; view_dir from spherical
    view = np.array([math.cos(e)*math.cos(a), math.sin(e), math.cos(e)*math.sin(a)])
    up0 = np.array([0,1,0])
    right = np.cross(view, up0)
    if np.linalg.norm(right) < 1e-6: right = np.array([1,0,0])
    right /= np.linalg.norm(right)
    up = np.cross(right, view)
    return right, up

def _pelvis(fp):
    """Pelvis position from a frame's joint dict, tolerating both rig naming schemes
    (SOMA/Blender 'Hips' vs UAL/Godot 'pelvis')."""
    for k in ("Hips", "pelvis", "Pelvis", "hip", "spine_01"):
        if k in fp:
            return fp[k]
    return None

def render(joint_positions_by_frame, parent_of, end_names, out_dir, azim, elev, size,
           scale=None, bone_col=(90,170,255), joint_col=(255,190,90)):
    """Draw skeletons. joint_positions_by_frame: {frame_idx: {joint_name: np.array(3)}}.
    parent_of: {joint_name: parent_name_or_None}. end_names: set of leaf/end joints
    (drawn as smaller dots). Framing is pelvis-centred + radius-fit so nothing crops."""
    os.makedirs(out_dir, exist_ok=True)
    right, up = make_basis(azim, elev)
    # Radius-based framing: farthest any joint gets from its own frame's pelvis.
    maxr = 0.0
    for fp in joint_positions_by_frame.values():
        hc = _pelvis(fp)
        if hc is None:
            continue
        for p in fp.values():
            maxr = max(maxr, float(np.linalg.norm(p - hc)))
    if scale is None:
        scale = (0.42 * size) / maxr if maxr > 1e-6 else 1.0
    frames = sorted(joint_positions_by_frame.keys())
    paths = []
    for f in frames:
        fp = joint_positions_by_frame[f]
        fc = _pelvis(fp)
        if fc is None:
            fc = np.array(list(fp.values())).mean(axis=0)
        img = Image.new("RGB", (size, size), (13, 15, 20))
        d = ImageDraw.Draw(img)
        cx, cy = size/2, size/2
        proj = {}
        for name, p in fp.items():
            v = p - fc
            x = cx + (v @ right)*scale
            y = cy - (v @ up)*scale
            proj[name] = (x, y)
        # bones
        for name, pn in parent_of.items():
            if pn is None: continue
            if pn in proj and name in proj:
                d.line([proj[pn], proj[name]], fill=bone_col, width=3)
        # joints
        for name, (x, y) in proj.items():
            r = 2 if name in end_names else 4
            d.ellipse([x-r, y-r, x+r, y+r], fill=joint_col)
        out = os.path.join(out_dir, f"frame_{f:03d}.png")
        img.save(out); paths.append(out)
    return paths

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help=".bvh (own FK) or Blender-exported .json (ground-truth FK)")
    ap.add_argument("out_dir")
    ap.add_argument("--azim", type=float, default=0.0)
    ap.add_argument("--elev", type=float, default=8.0)
    ap.add_argument("--size", type=int, default=640)
    ap.add_argument("--rot-order", default="zyx", choices=["zyx","xyz"])
    ap.add_argument("--every", type=int, default=1)
    args = ap.parse_args()

    if args.input.lower().endswith(".json"):
        import json
        with open(args.input) as f:
            data = json.load(f)
        hier = data["hierarchy"]                      # [{"name":..,"parent":..|None}]
        parent_of = {h["name"]: h["parent"] for h in hier}
        has_child = {h["parent"] for h in hier if h["parent"]}
        end_names = {h["name"] for h in hier
                     if h["name"] not in has_child or h["name"].lower().endswith("end")}
        jp = {i: {n: np.array(v, dtype=float) for n, v in fj.items()}
              for i, fj in enumerate(data["frames"])}
        print(f"loaded {len(jp)} frames, {len(parent_of)} joints from {args.input}")
    else:
        tokens = _read_tokens(args.input)
        root = parse_hierarchy(tokens)
        order = flatten(root)
        parent_of = {j.name: (j.parent.name if j.parent else None) for j in order}
        end_names = {j.name for j in order if j.is_end}
        frames, ft = parse_motion(tokens, order)
        print(f"parsed {len(order)} joints, {len(frames)} frames @ {1/ft:.1f}fps")
        jp = {}
        for f in range(0, len(frames), args.every):
            jp[f] = fk_frame(order, frames[f], order, args.rot_order)

    paths = render(jp, parent_of, end_names, args.out_dir, args.azim, args.elev, args.size)
    print(f"wrote {len(paths)} frames to {args.out_dir}")

if __name__ == "__main__":
    main()