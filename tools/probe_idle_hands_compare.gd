extends SceneTree
## Control comparison: render kenji + beefytommy idle hands (clip only, hand camera).
const OUT := "/home/tiger/.hermes/profiles/minty-godotgamedev/cache/scratch/"

func _render_char(vp: SubViewport, char_id: String) -> void:
	var data: CharacterData = null
	var roster: Array = root.get_node("GameState").roster
	for c: CharacterData in roster:
		if String(c.id) == char_id:
			data = c
			break
	var model := FighterModel.new()
	vp.add_child(model)
	model.build(data)
	var sk := model.skeleton
	model.show_clip(&"kimodo_idle/kimodo_idle", 1.5, 1.0, 1.0 / 60.0)
	for i in 4:
		await process_frame
	var camera := Camera3D.new()
	camera.fov = 42.0
	vp.add_child(camera)
	camera.current = true
	var hl := sk.find_bone(&"hand_l")
	var hr := sk.find_bone(&"hand_r")
	var mid := Vector3.ZERO
	if hl >= 0 and hr >= 0:
		mid = (sk.global_transform * sk.get_bone_global_pose(hl).origin \
			+ sk.global_transform * sk.get_bone_global_pose(hr).origin) * 0.5
	else:
		mid = sk.global_transform.origin + Vector3(0, 1.4, 0)
	camera.position = mid + Vector3(1.1, 0.35, -1.1)
	camera.look_at(mid, Vector3.UP)
	for i in 3:
		await process_frame
	vp.get_texture().get_image().save_png(OUT + "idle_hands_" + char_id + ".png")
	print("saved idle_hands_", char_id, ".png  hand_mid=", mid)
	camera.queue_free()
	model.queue_free()
	await process_frame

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
	await _render_char(vp, "kenji")
	await _render_char(vp, "beefytommy")
	quit()