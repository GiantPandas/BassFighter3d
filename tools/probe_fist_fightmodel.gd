extends SceneTree
## Isolate the beefytommy finger bug: build via FighterModel (like the game/render do),
## play the idle clip, print finger LOCAL vs GLOBAL curl angles, render, then manually
## curl on top and render again. Tells us whether the clip's poses reach the renderer.
const OUT := "/home/tiger/.hermes/profiles/minty-godotgamedev/cache/scratch/"

func _curl_deg(q_rest: Quaternion, q: Quaternion) -> float:
	var d: float = q_rest.dot(q)
	if d < 0.0:
		d = -d
	d = clamp(d, -1.0, 1.0)
	return rad_to_deg(2.0 * acos(d))

func _initialize() -> void:
	await process_frame
	var settings: Node = root.get_node("Settings")
	settings.graphics = settings.Graphics.HIGH
	settings.apply_graphics(root)
	var vp := SubViewport.new()
	vp.size = Vector2i(1280, 1280)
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

	var data: CharacterData = null
	var roster: Array = root.get_node("GameState").roster
	for c: CharacterData in roster:
		if String(c.id) == "beefytommy":
			data = c
			break
	var model := FighterModel.new()
	vp.add_child(model)
	model.build(data)
	var sk := model.skeleton

	var camera := Camera3D.new()
	camera.fov = 42.0
	vp.add_child(camera)
	camera.current = true

	# Play the idle clip (same call render_clip.gd uses).
	model.show_clip(&"kimodo_idle/kimodo_idle", 1.5, 1.0, 1.0 / 60.0)
	for i in 4:
		await process_frame

	# Aim camera at the right hand (world space).
	var hand_r := sk.find_bone(&"hand_r")
	var hand_world: Vector3 = sk.global_transform * sk.get_bone_global_pose(hand_r).origin
	camera.position = hand_world + Vector3(1.0, 0.3, -1.0)
	camera.look_at(hand_world, Vector3.UP)
	for i in 2:
		await process_frame

	# Report local vs global curl from rest for a few finger bones.
	for bn: StringName in [&"index_02_r", &"middle_02_r", &"hand_r", &"index_02_l"]:
		var b := sk.find_bone(bn)
		if b < 0:
			continue
		var local := _curl_deg(sk.get_bone_rest(b).basis.get_rotation_quaternion(), sk.get_bone_pose(b).basis.get_rotation_quaternion())
		var glob := _curl_deg(sk.get_bone_global_rest(b).basis.get_rotation_quaternion(), sk.get_bone_global_pose(b).basis.get_rotation_quaternion())
		print("%s: local_curl=%.1f deg  global_curl=%.1f deg" % [bn, local, glob])

	vp.get_texture().get_image().save_png(OUT + "fm_clip.png")
	print("saved fm_clip.png")

	# Manually curl every finger bone on top of the clip.
	for b in sk.get_bone_count():
		var nm := String(sk.get_bone_name(b))
		var ln := nm.to_lower()
		var is_finger := (ln.contains("index") or ln.contains("middle") or ln.contains("ring") \
			or ln.contains("pinky") or ln.contains("thumb")) and not ln.begins_with("ik")
		if not is_finger:
			continue
		var rest := sk.get_bone_rest(b)
		rest.basis = Basis(Vector3(1, 0, 0), deg_to_rad(90.0)) * rest.basis
		sk.set_bone_pose(b, rest)
	sk.force_update_all_bone_transforms()
	for i in 3:
		await process_frame
	vp.get_texture().get_image().save_png(OUT + "fm_manual.png")
	print("saved fm_manual.png")
	quit()