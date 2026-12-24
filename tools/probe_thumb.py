"""Thumb-curl search: find the axis+sign that wraps the thumb OVER the curled
fingers (a real fist) instead of sticking it out/down (thumbs-down).

The production finger curl folds each finger DOWN into the palm about the flexion
axis d x n_palm. The thumb is anatomically different: its fist motion sweeps it
ACROSS the palm so the tip lies over the front of the curled index/middle
phalanges. This probe curls the fingers first (production axes), builds a
"finger-mass" target from the curled index/middle phalanx heads, then tries
candidate thumb axes x signs and reports which lands the thumb tip closest to
that target (i.e. actually wraps the hand).

Run:  blender --background --python tools/probe_thumb.py
"""
import bpy, math, os, sys
from mathutils import Vector, Matrix

REPO = r"C:\Users\Raver\Documents\OpenCodeProjects\BassFighter3d"
GLTF = os.path.join(REPO, "assets", "characters", "base", "Superhero_Male_FullBody.gltf")

# import the production pose table + axis solver (main() is __main__-guarded)
import importlib.util
spec = importlib.util.spec_from_file_location("moc_import", os.path.join(REPO, "tools", "moc_import.py"))
moc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(moc)
HAND_POSES = moc.HAND_POSES
compute_geo_curl_axes = moc.compute_geo_curl_axes

# ---- load rig at rest ----
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLTF)
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
pb = arm.pose.bones
bones = arm.data.bones
rest_world = {bn: bones[bn].matrix_local.copy() for bn in pb.keys()}
heads = {bn: pb[bn].head.copy() for bn in pb.keys()}
tails = {bn: pb[bn].tail.copy() for bn in pb.keys()}

FINGERS = ("index", "middle", "ring", "pinky")
SEGS = ("01", "02", "03", "04_leaf")


def seg_of(bn):
    return "04_leaf" if "_leaf" in bn else bn.split("_")[1]


def curl_chain(chain, angles, axis_of, sign):
    """Top-down FK curl; returns {bn: (head_world, tail_world)} after curl."""
    M, parent = {}, None
    for bn in chain:
        ang = angles.get(seg_of(bn), 0.0)
        a = axis_of(bn)
        if a is None:
            # no axis: keep rest (identity delta)
            M[bn] = (M[parent] @ (rest_world[parent].inverted() @ rest_world[bn])) if parent else rest_world[bn]
            parent = bn
            continue
        R = Matrix.Rotation(math.radians(ang) * sign, 4, a)
        M[bn] = (M[parent] @ (rest_world[parent].inverted() @ rest_world[bn]) @ R) if parent else (rest_world[bn] @ R)
        parent = bn
    out = {}
    for bn in chain:
        out[bn] = (M[bn].translation, M[bn] @ (rest_world[bn].inverted() @ tails[bn]))
    return out


# ---- production finger axes/signs ----
finger_bones = [f"{f}_{s}{side}" for f in FINGERS + ("thumb",) for s in SEGS for side in ("_l", "_r")]
finger_bones = [b for b in finger_bones if b in pb]
geo = compute_geo_curl_axes(arm, finger_bones)

fist = HAND_POSES["fist"]
finger_ang = fist["fingers"]
thumb_ang = fist["thumb"]

for side in ("_r", "_l"):
    # palm normal (same formula as compute_geo_curl_axes)
    mi, mm, mp = heads.get(f"index_01{side}"), heads.get(f"middle_01{side}"), heads.get(f"pinky_01{side}")
    hand_bn = f"hand{side}"
    if not all([mi, mm, mp]) or hand_bn not in pb:
        print(f"[{side}] missing refs, skip")
        continue
    wrist = pb[hand_bn].head.copy()
    n_palm = (mi - mp).cross(wrist - mm).normalized()

    # 1) curl the four fingers (production) -> finger-mass target
    finger_pos = {}
    for f in FINGERS:
        chain = [f"{f}_{s}{side}" for s in SEGS if f"{f}_{s}{side}" in pb]
        if not chain:
            continue
        def axis_of(bn, side=side):
            g = geo.get(bn)
            return g[0] if g else None
        sgn = geo[chain[0]][1] if chain[0] in geo else 1.0
        finger_pos.update(curl_chain(chain, finger_ang, axis_of, sgn))

    # target = centroid of curled index/middle middle+distal phalanx heads
    tgt_bones = [f"{f}_{s}{side}" for f in ("index", "middle") for s in ("02", "03")]
    tgt_pts = [finger_pos[b][0] for b in tgt_bones if b in finger_pos]
    if not tgt_pts:
        print(f"[{side}] no finger target")
        continue
    target = sum(tgt_pts, Vector()) / len(tgt_pts)

    # 2) candidate thumb axes (bone-local) x signs
    thumb_chain = [f"thumb_{s}{side}" for s in SEGS if f"thumb_{s}{side}" in pb]
    if not thumb_chain:
        print(f"[{side}] no thumb bones")
        continue

    def local(axis_w):
        # world axis -> bone-local for the FIRST thumb bone frame is fine to vary per bone;
        # here we map using each bone's own rest frame
        pass

    def toward_at(target_pt):
        def f(bn):
            h = heads[bn]
            d = (tails[bn] - h)
            if d.length < 1e-6:
                return None
            d.normalize()
            to_t = (target_pt - h)
            if to_t.length < 1e-6:
                return None
            a_w = d.cross(to_t)
            if a_w.length < 1e-6:
                return None
            a_w.normalize()
            R0 = bones[bn].matrix_local.to_3x3()
            return (R0.transposed() @ a_w).normalized()
        return f

    # rest-space targets (available inside compute_geo_curl_axes, no curl needed)
    mcp_pts = [heads[f"{f}_01{side}"] for f in FINGERS if f"{f}_01{side}" in heads]
    knuckle = sum(mcp_pts, Vector()) / len(mcp_pts)          # MCP line midpoint
    palm_c = knuckle + 0.3 * (wrist - knuckle)               # palm centre (wrist-shifted)

    candidates = {}
    # (a) production geo axis
    candidates["geo(dxn)"] = lambda bn: geo[bn][0] if bn in geo else None
    # (b) reversed geo
    candidates["rev(-dxn)"] = lambda bn: (-geo[bn][0]) if bn in geo else None
    # (c) palm normal, bone-local
    def nlocal(bn):
        R0 = bones[bn].matrix_local.to_3x3()
        v = R0.transposed() @ n_palm
        return v.normalized() if v.length > 1e-8 else None
    candidates["n_palm"] = nlocal
    # (d) bone-local X / Z (legacy-style)
    candidates["localX"] = lambda bn: Vector((1, 0, 0))
    candidates["localZ"] = lambda bn: Vector((0, 0, 1))
    # (e) target-driven: d x (target - head), bone-local
    candidates["toward(dxt)"] = toward_at(target)          # curled-finger-mass target
    candidates["towardPalm"] = toward_at(palm_c)
    candidates["towardKnuckle"] = toward_at(knuckle)

    print(f"\n=== {side} ===  thumb chain: {thumb_chain}")
    print(f"  finger-mass target = {tuple(round(c,3) for c in target)}")
    print(f"  n_palm = {tuple(round(c,3) for c in n_palm)}")
    rows = []
    for name, axfn in candidates.items():
        for sign in (1.0, -1.0):
            res = curl_chain(thumb_chain, thumb_ang, axfn, sign)
            tip_bn = thumb_chain[-1]
            tip = res[tip_bn][1]  # tail of last thumb bone = fingertip
            dist = (tip - target).length
            rows.append((dist, name, sign, tip))
    rows.sort()
    for dist, name, sign, tip in rows:
        print(f"  dist_to_fingers={dist:.4f}  axis={name:12s} sign={sign:+.0f}  tip={tuple(round(c,3) for c in tip)}")
    print(f"  BEST: {rows[0][1]} sign={rows[0][2]:+.0f} dist={rows[0][0]:.4f}")