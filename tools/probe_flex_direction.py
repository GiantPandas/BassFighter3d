"""DIRECTION-AWARE fist verification: is the curl FLEXION (tip folds down/out of
the palm plane INTO the palm) or ADDUCTION (tip sweeps sideways within the palm
plane, folding fingers into each other)?

tip->palm distance alone cannot tell them apart -- an adducted tip also lands
near the palm centre (that is exactly how the sideways-fold bug slipped past
the earlier metric). The discriminator is the DISPLACEMENT DIRECTION of each
fingertip from its open-hand position, decomposed against the palm normal n:
  FLEXION   -> large component along n (tip leaves the palm plane toward palm)
  ADDUCTION -> large component in the palm plane (tip stays in-plane, sideways)

Uses the PRODUCTION code (moc_import.compute_geo_curl_axes + HAND_POSES) so it
tests exactly what ships, on the rest rig, with the real top-down composition.
Also computes the OLD adduction axis (d x perp(palm-mid)) for contrast.

Run: blender --background --python tools/probe_flex_direction.py -- [target.gltf]
"""
import bpy
import math
import os
import sys
from mathutils import Matrix, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
TARGET = os.path.join(REPO, "assets", "characters", "base",
                      "Superhero_Male_FullBody.gltf")
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if argv:
    TARGET = argv[0]

import moc_import  # production: compute_geo_curl_axes, HAND_POSES

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=TARGET)
arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
pb = arm.pose.bones
bones = arm.data.bones

FINGERS4 = ("index", "middle", "ring", "pinky")
ALLF = ("index", "middle", "ring", "pinky", "thumb")
SEGS = ("01", "02", "03", "04_leaf")
finger_bones = [f"{f}_{s}{side}" for f in ALLF for s in SEGS
                for side in ("_l", "_r") if f"{f}_{s}{side}" in pb]

geo = moc_import.compute_geo_curl_axes(arm, finger_bones)
fist = moc_import.HAND_POSES["fist"]


def seg_of(bn):
    return "04_leaf" if "_leaf" in bn else bn.split("_")[1]


def seg_angle(bn):
    return fist["thumb"][seg_of(bn)] if bn.startswith("thumb") else fist["fingers"][seg_of(bn)]


def hand_ref(side):
    heads = {bn: pb[bn].head.copy() for bn in pb.keys()
             if bn.endswith(side) and any(bn.startswith(f + "_") for f in ALLF)}
    mcps = [heads[f"{f}_01{side}"] for f in FINGERS4 if f"{f}_01{side}" in heads]
    wrist = pb[f"hand{side}"].head.copy()
    palm = sum(mcps, Vector()) / len(mcps)
    palm += 0.3 * (wrist - palm)
    mi, mm, mp = heads[f"index_01{side}"], heads[f"middle_01{side}"], heads[f"pinky_01{side}"]
    n = (mi - mp).cross(wrist - mm).normalized()
    return heads, palm, n


def depth(bn):
    d = 0
    b = bones[bn]
    while b.parent:
        d += 1
        b = b.parent
    return d


ORDER = sorted(finger_bones, key=depth)
REST = {bn: bones[bn].matrix_local.copy() for bn in bones.keys()}
REST_TAIL = {bn: pb[bn].tail.copy() for bn in finger_bones}


def curl_and_measure(axes_by_bn):
    """Apply full fist with given {bn:(axis_local,sign)}; return per-finger tip metrics."""
    M = {bn: REST[bn].copy() for bn in REST}
    for bn in ORDER:
        if bn not in axes_by_bn:
            continue
        a_l, sgn = axes_by_bn[bn]
        R = Matrix.Rotation(math.radians(seg_angle(bn)) * sgn, 4, a_l)
        parent = bones[bn].parent.name
        L = REST[parent].inverted() @ REST[bn]
        M[bn] = M.get(parent, REST[parent]) @ L @ R
    out = {}
    for side in ("_l", "_r"):
        heads, palm, n = hand_ref(side)
        for f in ALLF:
            leaf = f"{f}_04_leaf{side}"
            if leaf not in M:
                continue
            tail_local = REST[leaf].inverted() @ REST_TAIL[leaf]
            tip = M[leaf] @ tail_local
            disp = tip - REST_TAIL[leaf]
            along = disp.dot(n)
            inplane = (disp - along * n).length
            out[f"{f}{side}"] = (along, inplane, (tip - palm).length)
    return out


# --- production (flexion) axes ---
prod = curl_and_measure(geo)

# --- ORIGINAL known-good right-hand curl: bone-local X, sign +1 ---
# (this is what always produced a clean fist before any geometric change)
orig = {}
for bn in finger_bones:
    orig[bn] = (Vector((1, 0, 0)), 1.0)
origm = curl_and_measure(orig)

# --- adduction-bug axes (the committed 1b9bb62 behaviour): d x perp(palm-mid) ---
old = {}
for side in ("_l", "_r"):
    heads, palm, n = hand_ref(side)
    for bn in finger_bones:
        if not bn.endswith(side):
            continue
        b = bones[bn]
        h, t = heads[bn], REST_TAIL[bn]
        d = t - h
        if d.length < 1e-6 and b.parent and b.parent.name in heads:
            d = h - heads[b.parent.name]
        d = d.normalized()
        mid = (h + t) * 0.5
        v = palm - mid
        vp = v - d * v.dot(d)
        a_w = n if vp.length < 1e-4 else d.cross(vp).normalized()
        a_l = (b.matrix_local.to_3x3().transposed() @ a_w).normalized()
        old[bn] = (a_l, 1.0)
oldm = curl_and_measure(old)

print("\n== FIST DIRECTION CHECK ==")
print("out = fingertip displacement along palm normal (FLEXION moves it here)")
print("in  = in-plane displacement | ORIG = known-good right fist (bone-local X) ==")
print(f"{'finger':10s} | {'PROD out    in   tipd':26s} | {'ORIG out    in   tipd':26s} | {'ADDUCT out   in':20s}")
for side in ("_r", "_l"):
    for f in ALLF:
        key = f"{f}{side}"
        if key not in prod:
            continue
        po, pi, pd = prod[key]
        oo, oi, od = origm.get(key, (0, 0, 0))
        ao, ai, _ = oldm.get(key, (0, 0, 0))
        print(f"{key:10s} | {po:+.4f} {pi:.4f} {pd:.4f}   | {oo:+.4f} {oi:.4f} {od:.4f}   | {ao:+.4f} {ai:.4f}")