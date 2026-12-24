extends SceneTree
## One-off probe: facing + impact frame for a clip, using check_mocap's exact
## pose pattern (play ONCE per clip, then seek+advance per sample — repeated
## play() calls corrupt early samples).
##
## Run: godot --headless --path . -s res://tools/probe_facing.gd

const MODEL := "res://assets/characters/base/Superhero_Male_FullBody.gltf"

var rest_hand := Vector3.ZERO


func _initialize() -> void:
	var model := (load(MODEL) as PackedScene).instantiate()
	root.add_child(model)
	await process_frame
	var skeleton := model.find_child("Skeleton3D", true, false) as Skeleton3D
	if skeleton == null:
		print("FAIL no Skeleton3D")
		quit(1)
		return
	skeleton.force_update_all_bone_transforms()
	rest_hand = _bone_pos(skeleton, "hand_r")
	print("rest hand_r=(%.2f, %.2f, %.2f)" % [rest_hand.x, rest_hand.y, rest_hand.z])
	await _probe(model, skeleton, "res://assets/animations/UAL1_Standard.glb", "ual1", "Punch_Cross", 0.28)
	await _probe(model, skeleton, "res://assets/animations/kimodo_punch.glb", "kimodo", "kimodo_punch", -1.0)
	quit()


func _probe(model: Node, skeleton: Skeleton3D, glb: String, lib: String, clip: String, impact_t: float) -> void:
	var library: AnimationLibrary = load(glb)
	var player := AnimationPlayer.new()
	model.add_child(player)
	player.add_animation_library(lib, library)
	var anim: Animation = library.get_animation(clip)
	player.play(lib + "/" + clip, 0.0)
	player.speed_scale = 1.0
	player.pause()
	# mixer warm-up: the first seeks after play() land before the mixer has
	# initialized (early samples show garbage poses without this)
	for _w in 3:
		await process_frame
	if impact_t < 0.0:
		# scan every frame for peak hand extension; print the trajectory
		impact_t = 0.0
		var best := -999.0
		for i in range(int(anim.length * 30.0) + 1):
			var tt := float(i) / 30.0
			await _pose_at(player, skeleton, lib, clip, tt)
			var hand := _bone_pos(skeleton, "hand_r")
			var dr := hand - rest_hand
			var ext := dr.length()
			if i % 3 == 0:
				print("   t=%.2f hand-rest=(%.2f, %.2f, %.2f) ext=%.2f" % [tt, dr.x, dr.y, dr.z, ext])
			if ext > best:
				best = ext
				impact_t = tt
		print("peak extension %.2f m at t=%.2fs" % [best, impact_t])
	await _pose_at(player, skeleton, lib, clip, impact_t)
	var dr := _bone_pos(skeleton, "hand_r") - rest_hand
	print("%s/%s @ impact t=%.2fs: hand-rest=(%.2f, %.2f, %.2f)" % [lib, clip, impact_t, dr.x, dr.y, dr.z])
	player.queue_free()
	await process_frame


func _pose_at(player: AnimationPlayer, skeleton: Skeleton3D, lib: String, clip: String, t: float) -> void:
	player.seek(maxf(t - 0.016, 0.0), false)
	player.advance(0.016)
	skeleton.force_update_all_bone_transforms()
	await process_frame


func _bone_pos(skeleton: Skeleton3D, bone: String) -> Vector3:
	var idx := skeleton.find_bone(bone)
	if idx < 0:
		return Vector3.ZERO
	return skeleton.get_bone_global_pose(idx).origin