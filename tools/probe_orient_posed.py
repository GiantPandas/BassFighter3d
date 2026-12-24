import bpy, sys
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
glb = argv[0] if argv else "/home/tiger/.hermes/profiles/minty-godotgamedev/cache/scratch/kimodo_idle_open.glb"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
arm = next(ob for ob in bpy.data.objects if ob.type == 'ARMATURE')
bpy.context.scene.frame_set(1)
bpy.context.view_layer.update()

def ax(m):
    return ((round(m[0][0], 2), round(m[1][0], 2), round(m[2][0], 2)),
            (round(m[0][1], 2), round(m[1][1], 2), round(m[2][1], 2)),
            (round(m[0][2], 2), round(m[1][2], 2), round(m[2][2], 2)))

for side in ["l", "r"]:
    print(f"=== {side} ===")
    for bn in [f"hand_{side}", f"index_01_{side}", f"index_02_{side}", f"index_03_{side}",
               f"index_04_leaf_{side}", f"thumb_01_{side}", f"thumb_02_{side}"]:
        pb = arm.pose.bones.get(bn)
        if not pb:
            print(bn, "NOT FOUND")
            continue
        m = pb.matrix
        X, Y, Z = ax(m)
        print(f"{bn}: head={tuple(round(v, 3) for v in m.translation)} X={X} Y={Y} Z={Z}")