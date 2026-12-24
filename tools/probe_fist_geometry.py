"""Diagnose the left-hand fist bug: measure bone-local curl frames + test variants.

Why: the procedural fist (moc_import.py HAND_POSES) curls fingers about a
bone-local axis, but the LEFT hand never forms a fist with any single
axis/sign. This probe answers, from the rig's own rest geometry:
  1. What IS each finger bone's local frame (and is the rig a true mirror)?
  2. What axis/sign folds each bone's tail toward the palm? (per bone)
  3. Do candidate variants actually clench? Measured as fingertip -> palm
     distance (a fist folds tips INTO the palm => small; an open hand => large).
     NOTE: chain head->tail span (probe_curl_search.py's metric) is rejected:
     it can grow when segments rotate in place. Fingertip-to-palm is the
     physically meaningful distance, and the RIGHT hand (known-good fist)
     is the control that must pass.

Curl application replicates moc_import.py exactly: top-down, armature-space
composition, world[parent] @ rest_local @ Rotation(angle*sign, axis_local),
depsgraph update after every bone.

Run:
  blender --background --python tools/probe_fist_geometry.py -- [target.gltf]
"""
import bpy
import json
import math
import os
import sys
from mathutils import Matrix, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TARGET = os.path.join(REPO, "assets", "characters", "base",
                              "Superhero_Male_FullBody.gltf")

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TARGET = argv[0] if argv else DEFAULT_TARGET

FINGERS = ("index", "middle", "ring", "pinky")
SEGS = ("01", "02", "03", "04_leaf")
FIST_ANGLES = {"01": 12.0, "02": 86.0, "03": 90.0, "04_leaf": 54.0}
THUMB_ANGLES = {"01": 20.0, "02": 34.0, "03": 28.0, "04_leaf": 10.0}


def chains(side):
    out = []
    for f in FINGERS:
        out.append([(f"{f}_{s}_{side}", FIST_ANGLES[s]) for s in SEGS])
    out.append([(f"thumb_{s}_{side}", THUMB_ANGLES[s]) for s in SEGS])
    return out


# ---------------------------------------------------------------- import
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=TARGET)
arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
if not arms:
    print("ERROR: no armature in", TARGET)
    sys.exit(1)
arm = arms[0]
pb = arm.pose.bones
bones = arm.data.bones

# rest world matrices + heads/tails (pose is at rest right after import)
bpy.context.view_layer.update()
M0 = {n: b.matrix_local.copy() for n, b in bones.items()}
head0 = {n: pb[n].head.copy() for n in bones.keys()}
tail0 = {n: pb[n].tail.copy() for n in bones.keys()}

print(f"target: {TARGET}")
print(f"bones: {len(bones)}  units: glTF (assume meters)")

# ---------------------------------------------------------------- mirror check
S = Matrix.Scale(-1.0, 4, Vector((1, 0, 0)))  # mirror x -> -x


def mirror_report(bone_l, bone_r):
    hl, hr = head0[bone_l], head0[bone_r]
    ml = S @ M0[bone_r] @ S  # mirrored right rest matrix
    pos_err = (hl - ml.to_translation()).length
    rot_err = M0[bone_l].to_quaternion().rotation_difference(
        ml.to_quaternion()).angle
    # world-space local axes of each bone
    ax_l = [M0[bone_l].to_3x3() @ Vector(a) for a in
            ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    ax_r = [M0[bone_r].to_3x3() @ Vector(a) for a in
            ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    dots = [abs(al.dot(ar)) for al, ar in zip(ax_l, ax_r)]
    return pos_err, rot_err, dots


print("\n== mirror check (is M0_l == S @ M0_r @ S ?) ==")
for pair in (("hand_l", "hand_r"), ("index_01_l", "index_01_r"),
             ("index_02_l", "index_02_r"), ("thumb_01_l", "thumb_01_r"),
             ("upperarm_l", "upperarm_r"), ("lowerarm_l", "lowerarm_r")):
    if pair[0] in bones and pair[1] in bones:
        pe, re_, dots = mirror_report(*pair)
        print(f"  {pair[0]:14s} pos_err={pe*100:6.2f}cm rot_err={math.degrees(re_):6.1f}deg "
              f"axis|dot|(l vs r)=[{dots[0]:.2f} {dots[1]:.2f} {dots[2]:.2f}]")

# ---------------------------------------------------------------- palm refs
def palm_center(side):
    wrist = head0[f"hand_{side}"]
    mcps = [head0[f"{f}_01_{side}"] for f in FINGERS]
    c = sum(mcps, Vector()) / len(mcps)
    return c + 0.3 * (wrist - c), mcps, wrist


PALM, MCPS, WRIST = {}, {}, {}
for side in ("l", "r"):
    PALM[side], MCPS[side], WRIST[side] = palm_center(side)
    print(f"palm_{side}: center={tuple(round(v,3) for v in PALM[side])} "
          f"wrist={tuple(round(v,3) for v in WRIST[side])}")

# ---------------------------------------------------------------- geometric axes
def geo_axes(side):
    """Per-bone (axis_local, sign) that folds the bone's tail toward the palm.

    Rest geometry: bone dir d (head->tail), target T = palm center.
    world axis a = d x perp(T - mid)  =>  +rotation about a moves tail toward T.
    local axis = R0^T @ a. Degenerate (finger aimed at palm center): fall back
    to the palm-plane normal with the sign chosen by the same test.
    """
    out = {}
    mi, mm, mp = MCPS[side][0], MCPS[side][1], MCPS[side][3]  # index/middle/pinky MCP
    n_palm = (mi - mp).cross(WRIST[side] - mm).normalized()
    for ch in chains(side):
        prev_dir = None
        for bn, _ang in ch:
            if bn not in bones:
                continue
            h, t = head0[bn], tail0[bn]
            d = (t - h)
            if d.length < 1e-6 and prev_dir is not None:
                d = prev_dir.copy()          # zero-length leaf: inherit parent dir
            else:
                d = d.normalized()
            prev_dir = d
            mid = (h + t) * 0.5
            v = PALM[side] - mid
            v_perp = v - d * v.dot(d)
            if v_perp.length < 1e-4:
                a_w = n_palm
                sgn = 1.0 if (a_w.cross(d)).dot(v) > 0 else -1.0
            else:
                a_w = d.cross(v_perp).normalized()
                sgn = 1.0
            R0 = M0[bn].to_3x3()
            a_l = (R0.transposed() @ a_w).normalized()
            out[bn] = (a_l, sgn)
    return out


GEO = {"l": geo_axes("l"), "r": geo_axes("r")}

print("\n== geometric curl axes (bone-local; angle to local +X) ==")
for side in ("r", "l"):
    for bn, (a_l, sgn) in GEO[side].items():
        ang_x = math.degrees(a_l.angle(Vector((1, 0, 0))))
        ang_y = math.degrees(a_l.angle(Vector((0, 1, 0))))
        ang_z = math.degrees(a_l.angle(Vector((0, 0, 1))))
        print(f"  {side} {bn:16s} axis=({a_l.x:+.2f},{a_l.y:+.2f},{a_l.z:+.2f}) "
              f"sign={sgn:+.0f}  ang_to_X={ang_x:5.1f} Y={ang_y:5.1f} Z={ang_z:5.1f}")

# ---------------------------------------------------------------- variant tester
depth = {}


def calc_depth(b, d=0):
    depth[b.name] = d
    for c in b.children:
        calc_depth(c, d + 1)


for b in bones:
    if b.parent is None:
        calc_depth(b)
ORDER = sorted(bones.keys(), key=lambda n: depth[n])

# rest local offsets (parent space) for chained composition
REST_LOCAL = {}
for n in ORDER:
    b = bones[n]
    REST_LOCAL[n] = M0[n] if b.parent is None else M0[b.parent.name].inverted() @ M0[n]


def reset():
    for n in ORDER:
        pb[n].matrix = M0[n]
    bpy.context.view_layer.update()


def apply_variant(side, axis_mode, sign):
    """Chained fist on one hand, exactly like moc_import.py's composition."""
    world = {}
    for n in ORDER:
        b = bones[n]
        if b.parent is None:
            world[n] = M0[n]
        else:
            p = b.parent.name
            world[n] = world.get(p, M0[p]) @ REST_LOCAL[n]
        if n not in bones:
            continue
        curl = None
        if n.endswith("_" + side):
            for ch in chains(side):
                if n in dict(ch):
                    ang = dict(ch)[n]
                    if axis_mode == "geo":
                        a_l, sgn = GEO[side][n]
                        curl = Matrix.Rotation(math.radians(ang) * sgn, 4, a_l)
                    else:
                        ax = {"x": Vector((1, 0, 0)), "z": Vector((0, 0, 1)),
                              "y": Vector((0, 1, 0))}[axis_mode]
                        curl = Matrix.Rotation(math.radians(ang) * sign, 4, ax)
                    break
        if curl is not None:
            world[n] = world[n] @ curl
        pb[n].matrix = world[n]
        bpy.context.view_layer.update()


def measure(side):
    """fingertip -> palm distance per chain (fist => small). Also chain span."""
    tips, spans = [], []
    for ch in chains(side):
        leaf = ch[-1][0]
        mcp = ch[0][0]
        if leaf in pb and mcp in pb:
            tips.append((pb[leaf].tail - PALM[side]).length)
            spans.append((pb[leaf].tail - pb[mcp].head).length)
    return sum(tips) / len(tips), sum(spans) / len(spans), tips


VARIANTS = [
    ("R x/+1 (table control, known fist)", "r", "x", +1.0),
    ("R x/-1 (hyperextend sanity)",        "r", "x", -1.0),
    ("R geo    (geometric axes)",          "r", "geo", 0.0),
    ("L x/+1 (current table)",             "l", "x", +1.0),
    ("L x/-1 (old guess)",                 "l", "x", -1.0),
    ("L z/+1 (current best 'loose hook')","l", "z", +1.0),
    ("L geo    (geometric axes)",          "l", "geo", 0.0),
]

print("\n== variant results (fingertip->palm dist; fist should be SMALL) ==")
print(f"{'variant':42s} {'R tip2palm':>11s} {'L tip2palm':>11s}  per-finger L tips")
reset()
base_palm_l, _, _ = measure("l")
base_palm_r, _, _ = measure("r")
print(f"{'OPEN rest baseline':42s} {base_palm_r:11.4f} {base_palm_l:11.4f}")
for label, side, mode, sgn in VARIANTS:
    reset()
    apply_variant(side, mode, sgn)
    # measure BOTH hands (the other hand stays at rest = control)
    mr, sr, _ = measure("r")
    ml, sl, tips_l = measure("l")
    focus = ml if side == "l" else mr
    per = " ".join(f"{t:.3f}" for t in tips_l) if side == "l" else ""
    print(f"{label:42s} {mr:11.4f} {ml:11.4f}  {per}")
reset()
print("\n(units: glTF meters unless the rig is otherwise; palm distances "
      "~0.02 = tips at palm, ~0.10+ = open)")