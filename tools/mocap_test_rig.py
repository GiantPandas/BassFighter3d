"""Generates a synthetic Mixamo-named FBX for testing the mocap retarget pipeline.

Builds a humanoid armature with mixamorig:* bone names (the naming most AI video
mocap tools target), animates a right cross punch over 30 frames @ 30fps, and
exports tools/test_data/test_punch.fbx.

Run: blender --background --python tools/mocap_test_rig.py
"""
import bpy
import os
import math
from mathutils import Euler, Vector

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_data", "test_punch.fbx")
FPS = 30

# (name, head, tail, parent) — A-pose-ish rest, character faces -Y.
BONES = [
    ("mixamorig:Hips", (0, 0, 1.00), (0, 0, 1.10), None),
    ("mixamorig:Spine", (0, 0, 1.10), (0, 0, 1.25), "mixamorig:Hips"),
    ("mixamorig:Spine1", (0, 0, 1.25), (0, 0, 1.40), "mixamorig:Spine"),
    ("mixamorig:Spine2", (0, 0, 1.40), (0, 0, 1.55), "mixamorig:Spine1"),
    ("mixamorig:Neck", (0, 0, 1.55), (0, 0, 1.65), "mixamorig:Spine2"),
    ("mixamorig:Head", (0, 0, 1.65), (0, 0, 1.85), "mixamorig:Neck"),
    # Left arm
    ("mixamorig:LeftShoulder", (0.03, 0, 1.52), (0.18, 0, 1.50), "mixamorig:Spine2"),
    ("mixamorig:LeftArm", (0.18, 0, 1.50), (0.44, 0, 1.42), "mixamorig:LeftShoulder"),
    ("mixamorig:LeftForeArm", (0.44, 0, 1.42), (0.68, 0, 1.36), "mixamorig:LeftArm"),
    ("mixamorig:LeftHand", (0.68, 0, 1.36), (0.83, 0, 1.33), "mixamorig:LeftForeArm"),
    ("mixamorig:LeftHandThumb1", (0.72, 0.03, 1.36), (0.78, 0.06, 1.33), "mixamorig:LeftHand"),
    ("mixamorig:LeftHandIndex1", (0.75, 0.01, 1.34), (0.85, 0.01, 1.31), "mixamorig:LeftHand"),
    ("mixamorig:LeftHandIndex2", (0.85, 0.01, 1.31), (0.92, 0.01, 1.29), "mixamorig:LeftHandIndex1"),
    ("mixamorig:LeftHandIndex3", (0.92, 0.01, 1.29), (0.97, 0.01, 1.28), "mixamorig:LeftHandIndex2"),
    # Right arm
    ("mixamorig:RightShoulder", (-0.03, 0, 1.52), (-0.18, 0, 1.50), "mixamorig:Spine2"),
    ("mixamorig:RightArm", (-0.18, 0, 1.50), (-0.44, 0, 1.42), "mixamorig:RightShoulder"),
    ("mixamorig:RightForeArm", (-0.44, 0, 1.42), (-0.68, 0, 1.36), "mixamorig:RightArm"),
    ("mixamorig:RightHand", (-0.68, 0, 1.36), (-0.83, 0, 1.33), "mixamorig:RightForeArm"),
    ("mixamorig:RightHandThumb1", (-0.72, 0.03, 1.36), (-0.78, 0.06, 1.33), "mixamorig:RightHand"),
    ("mixamorig:RightHandIndex1", (-0.75, 0.01, 1.34), (-0.85, 0.01, 1.31), "mixamorig:RightHand"),
    ("mixamorig:RightHandIndex2", (-0.85, 0.01, 1.31), (-0.92, 0.01, 1.29), "mixamorig:RightHandIndex1"),
    ("mixamorig:RightHandIndex3", (-0.92, 0.01, 1.29), (-0.97, 0.01, 1.28), "mixamorig:RightHandIndex2"),
    # Left leg
    ("mixamorig:LeftUpLeg", (0.10, 0, 0.98), (0.10, 0, 0.55), "mixamorig:Hips"),
    ("mixamorig:LeftLeg", (0.10, 0, 0.55), (0.10, 0, 0.12), "mixamorig:LeftUpLeg"),
    ("mixamorig:LeftFoot", (0.10, 0, 0.12), (0.28, 0, 0.06), "mixamorig:LeftLeg"),
    ("mixamorig:LeftToeBase", (0.28, 0, 0.06), (0.38, 0, 0.03), "mixamorig:LeftFoot"),
    # Right leg
    ("mixamorig:RightUpLeg", (-0.10, 0, 0.98), (-0.10, 0, 0.55), "mixamorig:Hips"),
    ("mixamorig:RightLeg", (-0.10, 0, 0.55), (-0.10, 0, 0.12), "mixamorig:RightUpLeg"),
    ("mixamorig:RightFoot", (-0.10, 0, 0.12), (-0.28, 0, 0.06), "mixamorig:RightLeg"),
    ("mixamorig:RightToeBase", (-0.28, 0, 0.06), (-0.38, 0, 0.03), "mixamorig:RightFoot"),
]

# Right cross punch: (frame, {bone: (rx, ry, rz)}), plus hips location deltas.
# +Z rotation swings the -X-side right arm forward (-Y). Elbow bends on the Z axis.
PUNCH = [
    (1,  {}, (0, 0, 0)),
    (8,  {"mixamorig:RightArm": (-0.2, 0.0, 0.5), "mixamorig:RightForeArm": (0.0, 0.0, 1.3),
          "mixamorig:Spine2": (0.0, 0.0, -0.25), "mixamorig:Head": (0.0, 0.0, -0.1)}, (0, 0.06, 0)),
    (15, {"mixamorig:RightArm": (0.0, 0.0, 1.5708), "mixamorig:RightForeArm": (0.0, 0.0, 0.08),
          "mixamorig:RightHand": (0.0, 0.0, 0.05), "mixamorig:Spine": (0.0, 0.0, 0.28),
          "mixamorig:Spine1": (0.0, 0.0, 0.16), "mixamorig:Spine2": (0.0, 0.0, 0.06),
          "mixamorig:Head": (0.0, 0.0, 0.12)}, (0, -0.10, 0)),
    (20, {"mixamorig:RightArm": (0.0, 0.0, 1.5708), "mixamorig:RightForeArm": (0.0, 0.0, 0.08),
          "mixamorig:RightHand": (0.0, 0.0, 0.05), "mixamorig:Spine": (0.0, 0.0, 0.28),
          "mixamorig:Spine1": (0.0, 0.0, 0.16), "mixamorig:Spine2": (0.0, 0.0, 0.06),
          "mixamorig:Head": (0.0, 0.0, 0.12)}, (0, -0.10, 0)),
    (30, {}, (0, 0, 0)),
]


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 1, 30

    arm_data = bpy.data.armatures.new("TestRig")
    arm_obj = bpy.data.objects.new("Armature", arm_data)
    scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)

    bpy.ops.object.mode_set(mode="EDIT")
    for name, head, tail, parent in BONES:
        eb = arm_data.edit_bones.new(name)
        eb.head, eb.tail = head, tail
        if parent:
            eb.parent = arm_data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")

    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"

    # Keyframe the punch.
    hips = arm_obj.pose.bones["mixamorig:Hips"]
    hips_rest = hips.bone.matrix_local.to_translation()
    for frame, rots, loc in PUNCH:
        scene.frame_set(frame)
        for bone, (rx, ry, rz) in rots.items():
            pb = arm_obj.pose.bones[bone]
            pb.rotation_quaternion = Euler((rx, ry, rz), "XYZ").to_quaternion()
            pb.keyframe_insert(data_path="rotation_quaternion", frame=frame)
        # Hips is the root bone (parent = armature object): its location is
        # armature-space, rest = matrix_local translation. Offset by the delta.
        hips.location = hips_rest + Vector(loc)
        hips.keyframe_insert(data_path="location", frame=frame)

    bpy.ops.export_scene.fbx(
        filepath=OUT,
        use_selection=False,
        object_types={"ARMATURE"},
        add_leaf_bones=False,
        bake_anim=True,
        bake_anim_use_all_bones=True,
        bake_anim_use_nla_strips=False,
        path_mode="AUTO",
    )
    print("WROTE", OUT)


if __name__ == "__main__":
    main()
