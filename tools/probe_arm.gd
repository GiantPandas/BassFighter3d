extends SceneTree
## Probe: torso->right-arm bone chain positions (from rest) for kimodo_punch.
## Shows whether the SKELETON is stretched (bones far apart) or a track is bad.
## Run: godot --headless --path . -s res://tools/probe_arm.gd

const MODEL := "res://assets/characters/base/Superhero_Male_FullBody.gltf"
const CHAIN := ["pelvis", "spine_01", "spine_02", "spine_03", "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r"]

var rest := {}


func _initialize() -> void:
	var model := (load(MODEL) as PackedScene).instantiate()
	root.add_child(model)
	await process_frame
	var skel := model.find_child("Skeleton3D", true, false) as Skeleton3D
	if skel == null:
		print("FAIL no Skeleton3D")
		quit(1)
		return
	skel.force_update_all_bone_transforms()
	for bn in CHAIN:
		rest[bn] = _bone_pos(skel, bn)
	print("REST:")
	for bn in CHAIN:
		var r: Vector3 = rest[bn]
		print("  %s: (%.3f, %.3f, %.3f)" % [bn, r.x, r.y, r.z])

	var library: AnimationLibrary = load("res://assets/animations/kimodo_punch.glb")
	var player := AnimationPlayer.new()
	model.add_child(player)
	player.add_animation_library("kimodo", library)
	player.play("kimodo/kimodo_punch", 0.0)
	player.speed_scale = 1.0
	player.pause()
	for _w in 3:
		await process_frame
	for tt in [0.0, 0.5, 1.067]:
		await _pose_at(player, skel, tt)
		print("=== t=%.3f ===" % tt)
		for bn in CHAIN:
			var p := _bone_pos(skel, bn)
			var d: Vector3 = p - rest[bn]
			print("  %s: from-rest=(%.3f, %.3f, %.3f) len=%.3f" % [bn, d.x, d.y, d.z, d.length()])
	quit()


func _pose_at(player: AnimationPlayer, skel: Skeleton3D, t: float) -> void:
	player.seek(maxf(t - 0.016, 0.0), false)
	player.advance(0.016)
	skel.force_update_all_bone_transforms()
	await process_frame


func _bone_pos(skel: Skeleton3D, bone: String) -> Vector3:
	var idx := skel.find_bone(bone)
	if idx < 0:
		return Vector3.ZERO
	return skel.get_bone_global_pose(idx).origin