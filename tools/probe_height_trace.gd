extends SceneTree
## Height/slip trace: prints pelvis Y (dip), head X (lateral slip) and head Y
## every N frames so prompt-only motion verdicts are numeric, not just visual.
##   godot --headless --path . -s res://tools/probe_height_trace.gd -- <glb> <clip> [step]

const MODEL := "res://assets/characters/base/Superhero_Male_FullBody.gltf"


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var glb_path: String = args[0]
	var clip: String = args[1]
	var step: int = int(args[2]) if args.size() > 2 else 3
	var model := (load(MODEL) as PackedScene).instantiate()
	root.add_child(model)
	await process_frame
	var skeleton := model.find_child("Skeleton3D", true, false) as Skeleton3D
	var player := AnimationPlayer.new()
	model.add_child(player)
	var lib: AnimationLibrary = load(glb_path)
	player.add_animation_library("trace", lib)
	var anim: Animation = lib.get_animation(clip)
	player.play("trace/" + clip, 0.0)
	player.speed_scale = 1.0
	player.pause()
	# find bones by fuzzy name (pelvis / head / hands)
	var pelvis_i := -1
	var head_i := -1
	var hand_l_i := -1
	var hand_r_i := -1
	for i in skeleton.get_bone_count():
		var n: String = skeleton.get_bone_name(i).to_lower()
		if n.begins_with("pelvis") and pelvis_i < 0:
			pelvis_i = i
		if n == "head" or n.begins_with("head") and head_i < 0:
			head_i = i
		if n == "hand_l":
			hand_l_i = i
		if n == "hand_r":
			hand_r_i = i
	print("pelvis=", skeleton.get_bone_name(pelvis_i) if pelvis_i >= 0 else "?",
		" head=", skeleton.get_bone_name(head_i) if head_i >= 0 else "?")
	var miny := 99.0
	var maxy := -99.0
	var minx := 99.0
	var maxx := -99.0
	var frames := int(anim.length * 30.0)
	for f in range(0, frames, step):
		var t: float = float(f) / 30.0
		player.seek(maxf(t - 1.0 / 60.0, 0.0), false)
		player.advance(1.0 / 60.0)
		skeleton.force_update_all_bone_transforms()
		await process_frame
		var pp: Vector3 = skeleton.get_bone_global_pose(pelvis_i).origin if pelvis_i >= 0 else Vector3.ZERO
		var hp: Vector3 = skeleton.get_bone_global_pose(head_i).origin if head_i >= 0 else Vector3.ZERO
		miny = minf(miny, pp.y)
		maxy = maxf(maxy, pp.y)
		minx = minf(minx, hp.x)
		maxx = maxf(maxx, hp.x)
		if f % (step * 5) == 0:
			print("f", f, "  pelvis_y=", snappedf(pp.y, 0.001),
				"  head_x=", snappedf(hp.x, 0.001), "  head_y=", snappedf(hp.y, 0.001))
	print("pelvis_y range: ", snappedf(miny, 0.001), " .. ", snappedf(maxy, 0.001),
		"  (dip depth = ", snappedf(maxy - miny, 0.001), " m)")
	print("head_x range: ", snappedf(minx, 0.001), " .. ", snappedf(maxx, 0.001),
		"  (lateral slip span = ", snappedf(maxx - minx, 0.001), " m)")
	quit()