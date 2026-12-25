#!/usr/bin/env python3
"""Export a BVH's per-frame world joint positions (+ hierarchy) to JSON using Blender's
BVH importer — the SAME correct FK that tools/moc_import.py relies on. Use this when the
hand-rolled FK in kimodo_raw_skeleton.py doesn't match the game (rotation-order /
position-channel quirks). Then render with:
    python3 tools/kimodo_raw_skeleton.py <export.json> <out_dir> --azim .. --elev ..

Run headless:  blender --background --python tools/bvh_export_json.py -- <in.bvh> <out.json>

Coordinates are converted Blender Z-up -> renderer Y-up as (x, z, y).
"""
import sys, json
import bpy
import addon_utils

def main():
    # argv after '--'
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    if len(argv) < 2:
        print("usage: blender --background --python tools/bvh_export_json.py -- <in.bvh> <out.json>")
        sys.exit(1)
    bvh_path, out_json = argv[0], argv[1]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("io_anim_bvh", default_set=False)
    bpy.ops.import_anim.bvh(filepath=bvh_path)

    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if arm is None:
        print("ERROR: no armature imported"); sys.exit(2)

    action = arm.animation_data.action if arm.animation_data else None
    if action is None:
        print("ERROR: armature has no action"); sys.exit(2)
    f0, f1 = action.frame_range

    hierarchy = [{"name": b.name, "parent": (b.parent.name if b.parent else None)}
                 for b in arm.pose.bones]

    scene = bpy.context.scene
    from mathutils import Matrix
    # Blender Z-up (right-handed) -> renderer Y-up (right-handed), YAWED 180° to match the
    # game's facing (the game applies body.rotation.y = PI, fighter_model.gd). Position map
    # (x,y,z)_b -> (-x, z, y) is the orthogonal matrix M below (det +1, proper rotation).
    # Rotations transform as R' = M · R · M⁻¹ = M · R · Mᵀ, so the dumped rotations are
    # directly comparable to the game's (Godot, Y-up) bone orientations.
    M = Matrix(((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0)))
    MT = M.transposed()
    frames = []
    frames_rot = []
    for f in range(int(round(f0)), int(round(f1)) + 1):
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ae = arm.evaluated_get(dg)
        mw = ae.matrix_world
        joints = {}
        rots = {}
        for bone in ae.pose.bones:
            wm = mw @ bone.matrix
            t = wm.translation
            joints[bone.name] = [round(-t.x, 4), round(t.z, 4), round(t.y, 4)]
            Rp = M @ wm.to_3x3() @ MT
            rots[bone.name] = [round(Rp[r][c], 5) for r in range(3) for c in range(3)]
        frames.append(joints)
        frames_rot.append(rots)

    # rest (bind) world rotations, frame-aligned identically — for motion-delta analysis.
    # Matches moc_import's src_rest_q = arm.data.bones[n].matrix_local (armature-space bind),
    # lifted to world with the armature matrix so it lines up with the posed world rots.
    rest_rots = {}
    rest_pos = {}
    for bone in arm.data.bones:
        if bone.name not in joints:
            continue
        wmr = mw @ bone.matrix_local
        Rp = M @ wmr.to_3x3() @ MT
        rest_rots[bone.name] = [round(Rp[r][c], 5) for r in range(3) for c in range(3)]
        t = bone.matrix_local.to_translation()
        rest_pos[bone.name] = [round(-t.x, 4), round(t.z, 4), round(t.y, 4)]
    mw_rot = mw.to_3x3()
    print("armature world 3x3 (expect ~identity => world delta == armature delta):")
    for r in range(3):
        print("   ", [round(mw_rot[r][c], 3) for c in range(3)])

    with open(out_json, "w") as fp:
        json.dump({"hierarchy": hierarchy, "frames": frames, "rots": frames_rot,
                   "rest_rots": rest_rots, "rest_pos": rest_pos,
                   "source_bvh": bvh_path, "n_frames": len(frames)}, fp)
    print(f"exported {len(frames)} frames, {len(hierarchy)} bones -> {out_json}")

if __name__ == "__main__":
    main()