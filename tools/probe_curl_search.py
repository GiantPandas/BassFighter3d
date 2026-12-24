import bpy, math, sys
from mathutils import Matrix

GLB = "/home/tiger/.hermes/profiles/minty-godotgamedev/cache/scratch/kimodo_idle_open.glb"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if argv:
    GLB = argv[0]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
arm = next(ob for ob in bpy.data.objects if ob.type == 'ARMATURE')
bpy.context.scene.frame_set(1)
bpy.context.view_layer.update()

orig = {pb.name: pb.matrix.copy() for pb in arm.pose.bones}

depth = {}
def calc_depth(b, d=0):
    depth[b.name] = d
    for c in b.children:
        calc_depth(c, d + 1)
for b in arm.data.bones:
    if b.parent is None:
        calc_depth(b)
order = sorted(arm.data.bones, key=lambda b: depth.get(b.name, 0))

SEGS = ["01", "02", "03", "04_leaf"]
FING = {"01": 12, "02": 86, "03": 90, "04_leaf": 54}
THUMB = {"01": 20, "02": 34, "03": 28, "04_leaf": 10}

def chains(side):
    chs = []
    for f in ["index", "middle", "ring", "pinky"]:
        chs.append([(f"{f}_{s}_{side}", FING[s]) for s in SEGS])
    chs.append([(f"thumb_{s}_{side}", THUMB[s]) for s in SEGS])
    return chs

def reset():
    for b in order:
        pb = arm.pose.bones.get(b.name)
        if pb is not None and b.name in orig:
            pb.matrix = orig[b.name]
    bpy.context.view_layer.update()

def measure(side, axis, sign):
    reset()
    if axis is not None:
        for ch in chains(side):
            for bn, ang in ch:
                pb = arm.pose.bones.get(bn)
                if pb is None:
                    continue
                pb.matrix = orig[bn] @ Matrix.Rotation(math.radians(ang * sign), 4, axis)
                bpy.context.view_layer.update()
    tot = 0.0
    n = 0
    for ch in chains(side):
        h, t = ch[0][0], ch[-1][0]
        if h in arm.pose.bones and t in arm.pose.bones:
            tot += (arm.pose.bones[t].tail - arm.pose.bones[h].head).length
            n += 1
    return tot / n if n else -1.0

print("OPEN baseline  L:%.4f  R:%.4f" % (measure("l", None, 1), measure("r", None, 1)))
print("CONTROL right x/+1 (known fist): %.4f" % measure("r", "X", 1.0))
print("CONTROL right x/-1: %.4f" % measure("r", "X", -1.0))
print("--- left-hand candidates (lower = more folded) ---")
for axis in ["X", "Y", "Z"]:
    for sign in [1.0, -1.0]:
        print("LEFT %s/%+d: %.4f" % (axis, int(sign), measure("l", axis, sign)))