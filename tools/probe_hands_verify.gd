extends SceneTree
## Hand verifier: plays a clip on a character, prints per-finger curl metrics
## (fingertip->palm distance + rotation-from-rest) AND renders close-ups of
## both hands. The numbers run on the ACTUALLY IMPORTED animation (Godot side),
## so they settle what Blender-side probes can't: whether the baked clip's
## curl reaches the renderer, and whether the LEFT hand closes.
##
##   godot --path . -s res://tools/probe_hands_verify.gd -- <char> <library/clip> <t_sec> <out_dir>
##
## Metric: distance from each 04_leaf bone head (fingertip proxy) to the palm
## centroid (mean of the four 01/MCP heads). OPEN hand => large (~0.13+),
## FIST => small (~0.05-). Negative control: an open-hand clip must read large
## on both hands before trusting a fist reading.
const SIZE := Vector2i(1000, 1000)
const FINGERS := ["index", "middle", "ring", "pinky"]


func _initialize() -> void:
	await process_frame
	var settings: Node = root.get_node("Settings")
	settings.graphics = settings.Graphics.HIGH
	settings.apply_graphics(root)
	var args := OS.get_cmdline_user_args()
	var char_id := args[0] if args.size() > 0 else "kenji"
	var clip := StringName(args[1]) if args.size() > 1 else &"kimodo/kimodo_punch"
	var t := float(args[2]) if args.size() > 2 else 0.7
	var out_dir := args[3] if args.size() > 3 else "/tmp/"
	if out_dir != "" and not out_dir.ends_with("/"):
		out_dir += "/"
	DirAccess.make_dir_recursive_absolute(out_dir)

	var data: CharacterData = null
	var roster: Array = root.get_node("GameState").roster
	for c: CharacterData in roster:
		if String(c.id) == char_id:
			data = c
			break
	if data == null:
		print("no roster entry for ", char_id)
		quit(1)
		return

	var vp := SubViewport.new()
	vp.size = SIZE
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	root.add_child(vp)
	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.background_color = Color(0.12, 0.13, 0.16)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.6, 0.62, 0.72)
	env.ambient_light_energy = 0.6
	var we := WorldEnvironment.new()
	we.environment = env
	vp.add_child(we)
	var key := DirectionalLight3D.new()
	key.light_energy = 1.6
	vp.add_child(key)
	key.look_at_from_position(Vector3(1.5, 2.5, -2.0), Vector3(0, 1.0, 0))

	var model := FighterModel.new()
	vp.add_child(model)
	model.build(data)
	if not model.player.has_animation(clip):
		print("MISSING CLIP ", clip)
		quit(1)
		return
	var sk: Skeleton3D = model.skeleton
	model.show_clip(clip, t, 1.0, 1.0 / 60.0)
	for i in 6:
		await process_frame
	sk.force_update_all_bone_transforms()

	# ---- numbers on the played animation ----
	print("== hand verify: ", char_id, " ", clip, " t=", t, " ==")
	for side in ["l", "r"]:
		var mcps: Array = []
		for f in FINGERS:
			var b := sk.find_bone(StringName(f + "_01_" + side))
			if b >= 0:
				mcps.append(_w(sk, sk.get_bone_global_pose(b).origin))
		if mcps.is_empty():
			print(side, ": no MCP bones?!")
			continue
		var palm: Vector3 = Vector3.ZERO
		for m in mcps:
			palm += m
		palm /= float(mcps.size())
		print(side, " palm=", palm)
		for f in FINGERS + ["thumb"]:
			var leaf := sk.find_bone(StringName(f + "_04_leaf_" + side))
			var seg2 := sk.find_bone(StringName(f + "_02_" + side))
			if leaf < 0:
				print("   ", f, ": MISSING")
				continue
			var tip := _w(sk, sk.get_bone_global_pose(leaf).origin)
			var dist := (tip - palm).length()
			var curl := -1.0
			if seg2 >= 0:
				curl = rad_to_deg(2.0 * acos(clamp(absf(
					sk.get_bone_rest(seg2).basis.get_rotation_quaternion()
					.dot(sk.get_bone_pose(seg2).basis.get_rotation_quaternion())), -1.0, 1.0)))
			print("   ", f, ": tip2palm=", snapped(dist, 0.001), "  seg2_curl_from_rest=", snapped(curl, 0.1), "deg")

	# ---- close-up renders, one per hand ----
	# Marker test: emissive spheres at the MEASURED fingertip positions. If they
	# sit on the rendered hand, measurement == render (vision misread); if they
	# float in space, the render and the bone pose disagree.
	var marker_mat := StandardMaterial3D.new()
	marker_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	marker_mat.albedo_color = Color(1, 0.1, 0.1)
	marker_mat.emission_enabled = true
	marker_mat.emission = Color(1, 0.1, 0.1)
	marker_mat.emission_energy_multiplier = 2.0
	var markers: Array[MeshInstance3D] = []
	for side in ["l", "r"]:
		for f in FINGERS + ["thumb"]:
			var leaf := sk.find_bone(StringName(f + "_04_leaf_" + side))
			if leaf < 0:
				continue
			var mi := MeshInstance3D.new()
			var sm := SphereMesh.new()
			sm.radius = 0.012
			sm.height = 0.024
			mi.mesh = sm
			mi.material_override = marker_mat
			mi.global_position = _w(sk, sk.get_bone_global_pose(leaf).origin)
			vp.add_child(mi)
			markers.append(mi)

	var camera := Camera3D.new()
	camera.fov = 42.0
	vp.add_child(camera)
	camera.current = true
	for side in ["l", "r"]:
		var hb := sk.find_bone(StringName("hand_" + side))
		if hb < 0:
			continue
		var hw := _w(sk, sk.get_bone_global_pose(hb).origin)
		camera.position = hw + Vector3(0.42, 0.22, -0.42)
		camera.look_at(hw, Vector3.UP)
		for i in 3:
			await process_frame
		vp.get_texture().get_image().save_png(out_dir + "hands_" + char_id + "_" + side + ".png")
		print("saved hands_", char_id, "_", side, ".png  hand@", hw)
	# re-measure AFTER the renders: pose must not have drifted
	print("== re-measure after render (drift check) ==")
	for side in ["l", "r"]:
		var mcps2: Array = []
		for f in FINGERS:
			var b := sk.find_bone(StringName(f + "_01_" + side))
			if b >= 0:
				mcps2.append(_w(sk, sk.get_bone_global_pose(b).origin))
		var palm2: Vector3 = Vector3.ZERO
		for m in mcps2:
			palm2 += m
		palm2 /= float(mcps2.size())
		var ds: Array = []
		for f in FINGERS + ["thumb"]:
			var leaf := sk.find_bone(StringName(f + "_04_leaf_" + side))
			if leaf >= 0:
				ds.append(snapped((_w(sk, sk.get_bone_global_pose(leaf).origin) - palm2).length(), 0.001))
		print(side, " re-measured tip2palm: ", ds)
	print("hand verify done")
	quit()


func _w(sk: Skeleton3D, pose_origin: Vector3) -> Vector3:
	return sk.global_transform * pose_origin