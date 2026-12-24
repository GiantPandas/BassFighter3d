"""Confirm the adduction diagnosis: is the current curl axis the palm-NORMAL
axis (-> fingers swing sideways WITHIN the palm plane = adduction), or the
in-plane flexion axis (-> fingertips fold DOWN into the palm)?

For each finger bone we compare:
  a_old  = d x perp(palm - mid)     (current moc_import formula)
  a_flex = d x n_palm               (proposed fix: in-plane flexion axis)
and report each axis's alignment to the palm normal n_palm, plus the actual
single-bone curl displacement decomposed into an out-of-plane (flexion) and
in-plane (adduction) component.

Run: blender --background --python tools/probe_adduction.py -- [target.gltf]
"""
import bpy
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

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=TARGET)
arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
pb = arm.pose.bones
bones = arm.data.bones


def hand_data(side):
    heads = {bn: pb[bn].head.copy() for bn in pb.keys()
             if bn.endswith(side) and any(bn.startswith(f + "_") for f in FINGERS + ("thumb",))}
    mcps = [heads[f"{f}_01{side}"] for f in FINGERS if f"{f}_01{side}" in heads]
    wrist = pb[f"hand{side}"].head.copy()
    palm = sum(mcps, Vector()) / len(mcps)
    palm += 0.3 * (wrist - palm)
    mi, mm, mp = heads[f"index_01{side}"], heads[f"middle_01{side}"], heads[f"pinky_01{side}"]
    n_palm = (mi - mp).cross(wrist - mm).normalized()
    return heads, palm, n_palm


def bone_dir(heads, bn):
    b = bones[bn]
    h, t = heads[bn], pb[bn].tail.copy()
    d = t - h
    if d.length < 1e-6 and b.parent and b.parent.name in heads:
        d = h - heads[b.parent.name]
    return d.normalized(), h


TEST_ANG = math.radians(60.0)

print("\n== axis orientation vs palm normal (0deg=parallel/adduction-axis, 90deg=in-plane/flexion-axis) ==")
for side in ("_r", "_l"):
    heads, palm, n_palm = hand_data(side)
    print(f"\n-- hand {side} --  n_palm=({n_palm.x:+.2f},{n_palm.y:+.2f},{n_palm.z:+.2f})")
    for f in FINGERS:
        bn = f"{f}_02{side}"
        if bn not in pb:
            continue
        d, h = bone_dir(heads, bn)
        t = pb[bn].tail.copy()
        mid = (h + t) * 0.5
        v = palm - mid
        v_perp = v - d * v.dot(d)
        a_old = d.cross(v_perp).normalized()
        a_flex = d.cross(n_palm).normalized()
        ang_old = math.degrees(a_old.angle(n_palm))
        ang_flex = math.degrees(a_flex.angle(n_palm))
        # single-bone curl displacement, decomposed
        def disp(axis, sign):
            R = Matrix.Rotation(sign * TEST_ANG, 3, axis)
            new_t = h + R @ (t - h)
            dv = new_t - t
            along = dv.dot(n_palm)
            inplane = (dv - along * n_palm).length
            return along, inplane
        ao, io = disp(a_old, 1.0)
        afp, ifp = disp(a_flex, 1.0)
        afn, ifn = disp(a_flex, -1.0)
        print(f"  {bn:16s} a_old.n={ang_old:5.1f}deg  a_flex.n={ang_flex:5.1f}deg")
        print(f"      a_old(+1): out-of-plane={ao:+.4f} in-plane={io:.4f}  -> {'ADDUCT' if io>abs(ao) else 'FLEX'}")
        print(f"      a_flex(+1): out={afp:+.4f} in={ifp:.4f}   a_flex(-1): out={afn:+.4f} in={ifn:.4f}"
              f"   -> {'FLEX-type' if max(abs(afp),abs(afn))>max(ifp,ifn) else '??'}")