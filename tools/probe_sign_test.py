"""Validate the flexion-axis fix + per-hand sign determination.

For each hand, curl the middle-finger chain three ways (replicating moc_import's
top-down world @ Rotation composition, on the rest pose) and measure where the
fingertip ends up relative to the palm centre C:
  A) a_flex = d x n_palm, sign +1
  B) a_flex = d x n_palm, sign -1
  C) (right hand only) original known-good curl: bone-local X, sign +1

A real fist folds the tip INTO the palm => tip lands CLOSE to C. A backward
hyper-extension throws it far from C. So the sign whose tip is closer to C is
the flexion sign, and (for the right) it should roughly match C's known-good
fingertip. This tells us the axis is right AND which sign to use per hand.

Run: blender --background --python tools/probe_sign_test.py -- [target.gltf]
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
# moderate test angles: enough to clearly separate fist vs hyper-extension
TEST_ANG = {"01": 30.0, "02": 60.0, "03": 70.0, "04_leaf": 40.0}


def chain_for(side):
    return [f"middle_{s}{side}" for s in ("01", "02", "03", "04_leaf")]


def seg_of(bn):
    return "04_leaf" if "_leaf" in bn else bn.split("_")[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=TARGET)
arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
pb = arm.pose.bones
bones = arm.data.bones
REST = {bn: bones[bn].matrix_local.copy() for bn in bones.keys()}


def hand_ref(side):
    heads = {bn: pb[bn].head.copy() for bn in pb.keys()
             if bn.endswith(side) and any(bn.startswith(f + "_") for f in FINGERS + ("thumb",))}
    mcps = [heads[f"{f}_01{side}"] for f in FINGERS if f"{f}_01{side}" in heads]
    wrist = pb[f"hand{side}"].head.copy()
    palm = sum(mcps, Vector()) / len(mcps) + 0.3 * (wrist - sum(mcps, Vector()) / len(mcps))
    mi, mm, mp = heads[f"index_01{side}"], heads[f"middle_01{side}"], heads[f"pinky_01{side}"]
    n_palm = (mi - mp).cross(wrist - mm).normalized()
    return palm, n_palm


def a_flex_local(side, bn):
    """bone-local flexion axis d x n_palm for bone bn."""
    palm, n_palm = hand_ref(side)
    b = bones[bn]
    h, t = pb[bn].head.copy(), pb[bn].tail.copy()
    d = (t - h)
    if d.length < 1e-6 and b.parent and b.parent.name in pb:
        d = h - pb[b.parent.name].head
    d = d.normalized()
    a_w = d.cross(n_palm).normalized()
    R0 = b.matrix_local.to_3x3()
    return (R0.transposed() @ a_w).normalized()


def apply_chain(chain, axes_local, sign):
    """Top-down curl of `chain`; returns fingertip (last bone tail) in armature space."""
    rest = {bn: pb[bn].matrix.copy() for bn in chain}
    M, parent = {}, None
    for bn in chain:
        a_l = axes_local[bn]
        R = Matrix.Rotation(math.radians(TEST_ANG[seg_of(bn)]) * sign, 4, a_l)
        if parent is None:
            M[bn] = rest[bn] @ R
        else:
            L = rest[parent].inverted() @ rest[bn]
            M[bn] = M[parent] @ L @ R
        pb[bn].matrix = M[bn]
        bpy.context.view_layer.update()
        parent = bn
    tip = pb[chain[-1]].tail.copy()
    for bn in chain:  # restore
        pb[bn].matrix = rest[bn]
    bpy.context.view_layer.update()
    return tip


def seg_ang(bn):
    parts = bn.split("_")
    return TEST_ANG["04_leaf"] if parts[-1] == "leaf" else TEST_ANG[parts[1]]


for side in ("_r", "_l"):
    chain = chain_for(side)
    palm, n_palm = hand_ref(side)
    axes = {bn: a_flex_local(side, bn) for bn in chain}
    print(f"\n== hand {side} ==  n_palm=({n_palm.x:+.2f},{n_palm.y:+.2f},{n_palm.z:+.2f})")
    for label, sign in (("a_flex sign+1", 1.0), ("a_flex sign-1", -1.0)):
        tip = apply_chain(chain, axes, sign)
        print(f"  {label}: tip=({tip.x:.3f},{tip.y:.3f},{tip.z:.3f}) "
              f"dist_to_palm={(tip - palm).length:.4f}")
    if side == "_r":
        xaxes = {bn: Vector((1, 0, 0)) for bn in chain}  # bone-local X (original)
        tip = apply_chain(chain, xaxes, 1.0)
        print(f"  original X+1 (known-good): tip=({tip.x:.3f},{tip.y:.3f},{tip.z:.3f}) "
              f"dist_to_palm={(tip - palm).length:.4f}")