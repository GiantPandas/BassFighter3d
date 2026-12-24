## Probe: curl variants ON TOP OF THE RETARGETED (posed) pose.
## The rest-pose probe (probe_fist_geometry.py) showed x/+1 closes BOTH hands
## equally — but the pipeline's rendered verdict is that the LEFT stays open.
## Difference: the retargeted pose. This probe (a) reports what rotations the
## finger bones actually carry after retargeting (left vs right), and (b)
## applies curl variants on top of the posed pose and measures fingertip->palm.
##
## Run:
##   blender --background --python tools/probe_posed_curl.py -- POSED.glb [frame]
import bpy
import math
import sys
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
GLB = argv[0] if argv else ""
FRAME = int(argv[1]) if len(argv) > 1 else 22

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


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
pb = arm.pose.bones
bones = arm.data.bones
act = arm.animation_data.action if arm.animation_data else None
if act:
    bpy.context.scene.frame_set(FRAME)
    bpy.context.view_layer.update()

print(f"posed probe: {GLB}  frame={FRAME}  frames={act.frame_range if act else '?'}")

# ---- (a) what rotations do the finger bones carry after retargeting? ----
# rotation_quaternion is the LOCAL deviation from the bone's rest orientation
# (identity = rest). Non-zero => retargeting moved the finger off rest.
print("\n== posed finger local rotation deviation from rest (deg) ==")
for side in ("l", "r"):
    row = []
    for f in FINGERS + ("thumb",):
        angs = []
        for s in SEGS:
            bn = f"{f}_{s}_{side}"
            if bn in pb and pb[bn].rotation_mode == "QUATERNION":
                angs.append(math.degrees(pb[bn].rotation_quaternion.angle))
        row.append(f"{f}:{'/'.join(f'{a:.0f}' for a in angs)}")
    print(f"  {side}: " + "  ".join(row))

# ---- posed palm refs + posed matrices ----
bpy.context.scene.frame_set(FRAME)
bpy.context.view_layer.update()
posed = {n: pb[n].matrix.copy() for n in pb.keys()}
head_p = {n: pb[n].head.copy() for n in pb.keys()}


def palm_center(side):
    wrist = head_p[f"hand_{side}"]
    mcps = [head_p[f"{f}_01_{side}"] for f in FINGERS]
    c = sum(mcps, Vector()) / len(mcps)
    return c + 0.3 * (wrist - c)


PALM = {s: palm_center(s) for s in ("l", "r")}
print("posed palm_l:", tuple(round(v, 3) for v in PALM["l"]),
      " palm_r:", tuple(round(v, 3) for v in PALM["r"]))


def measure(side):
    tips = []
    for ch in chains(side):
        leaf, mcp = ch[-1][0], ch[0][0]
        if leaf in pb:
            tips.append((pb[leaf].tail - PALM[side]).length)
    return sum(tips) / len(tips), tips


def reset_posed():
    for n in posed:
        pb[n].matrix = posed[n]
    bpy.context.view_layer.update()


def apply_curl(side, axis_mode, sign, geo=None):
    """Curl on top of the posed pose: pb.matrix = posed_world @ R, top-down."""
    depth = {}

    def cd(b, d=0):
        depth[b.name] = d
        for c in b.children:
            cd(c, d + 1)
    for b in bones:
        if b.parent is None:
            cd(b)
    order = sorted(bones.keys(), key=lambda n: depth[n])
    angmap = {}
    for ch in chains(side):
        angmap.update(dict(ch))
    for n in order:
        if not n.endswith("_" + side) or n not in angmap:
            continue
        ang = angmap[n]
        if axis_mode == "geo" and geo and n in geo:
            a_l, sgn = geo[n]
            R = Matrix.Rotation(math.radians(ang) * sgn, 4, a_l)
        else:
            ax = {"x": Vector((1, 0, 0)), "z": Vector((0, 0, 1)),
                  "y": Vector((0, 1, 0))}[axis_mode]
            R = Matrix.Rotation(math.radians(ang) * sign, 4, ax)
        pb[n].matrix = pb[n].matrix @ R
        bpy.context.view_layer.update()


# geometric axes (same math as probe_fist_geometry.py, on the REST rig)
def geo_axes(side):
    M0 = {n: b.matrix_local.copy() for n, b in bones.items()}
    head0 = {n: b.matrix_local.to_translation() for n, b in bones.items()}
    # tails from rest: use pose at frame... rest tails via edit-less approach:
    # child head, else parent-dir fallback
    tail0 = {}
    for n, b in bones.items():
        if not n.endswith("_" + side):
            continue
        ch = [c for c in b.children if c.name.endswith("_" + side)]
        if ch:
            tail0[n] = head0[ch[0].name]
        else:
            tail0[n] = head0[n]  # refined below
    # leaf fallback: inherit parent direction * length unknown -> use parent tail-head
    for n in list(tail0):
        if (tail0[n] - head0[n]).length < 1e-6:
            b = bones[n]
            pdir = (head0[b.parent.name] - head0[n]) if b.parent else Vector((0, 1, 0))
            # crude: step one parent-segment length along parent dir
            tail0[n] = head0[n] + pdir.normalized() * 0.02
    mcps = [head0[f"{f}_01_{side}"] for f in FINGERS]
    wrist = head0[f"hand_{side}"]
    c = sum(mcps, Vector()) / len(mcps)
    palm = c + 0.3 * (wrist - c)
    mi, mm, mp = mcps[0], mcps[1], mcps[3]
    n_palm = (mi - mp).cross(wrist - mm).normalized()
    out = {}
    for ch in chains(side):
        prev_dir = None
        for bn, _a in ch:
            if bn not in bones:
                continue
            h, t = head0[bn], tail0[bn]
            d = t - h
            d = d.normalized() if d.length > 1e-6 else (prev_dir or Vector((0, 1, 0)))
            prev_dir = d
            mid = (h + t) * 0.5
            v = palm - mid
            v_perp = v - d * v.dot(d)
            if v_perp.length < 1e-4:
                a_w = n_palm
                sgn = 1.0 if a_w.cross(d).dot(v) > 0 else -1.0
            else:
                a_w = d.cross(v_perp).normalized()
                sgn = 1.0
            a_l = (M0[bn].to_3x3().transposed() @ a_w).normalized()
            out[bn] = (a_l, sgn)
    return out


GEO = {s: geo_axes(s) for s in ("l", "r")}

VARIANTS = [
    ("R x/+1 (control)", "r", "x", +1.0),
    ("L x/+1 (table)", "l", "x", +1.0),
    ("L x/-1", "l", "x", -1.0),
    ("L z/+1 (best-so-far)", "l", "z", +1.0),
    ("L geo", "l", "geo", 0.0),
    ("R geo", "r", "geo", 0.0),
]

print("\n== posed-context variants (fingertip->palm; fist => SMALL) ==")
reset_posed()
br, _ = measure("r")
bl, _ = measure("l")
print(f"{'POSED open baseline':40s} R={br:.4f}  L={bl:.4f}")
for label, side, mode, sgn in VARIANTS:
    reset_posed()
    apply_curl(side, mode, sgn, GEO[side])
    mr, tr = measure("r")
    ml, tl = measure("l")
    per = " ".join(f"{t:.3f}" for t in (tl if side == "l" else tr))
    print(f"{label:40s} R={mr:.4f}  L={ml:.4f}   tips[{side}]: {per}")
reset_posed()