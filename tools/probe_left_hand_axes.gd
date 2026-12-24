extends SceneTree
## Which rotation axis folds beefytommy's LEFT hand into a fist? Keep the idle clip
## for the body, override only the left finger bones per candidate axis, render each.
const OUT := "/home/tiger/.hermes/profiles/minty-godotgamedev/cache/scratch/"

var _angles := {}

func _build_angles() -> void:
	_angles.clear()
	for finger in ["index", "middle", "ring", "pinky"]:
		_angles[finger + "_01_l"] = 12.0
		_angles[finger + "_02_l"] = 86.0
		_angles[finger + "_03_l"] = 90.0
		_angles[finger + "_04_leaf_l"] = 54.0
	_angles["thumb_01_l"] = 20.0
	_angles["thumb_02_l"] = 34.0
	_angles["thumb_03_l"] = 28.0
	_angles["thumb_04_leaf_l"] = 10.0

func _curl_left(sk: Skeleton3D, axis: Vector3) -> void:
	for bn: String in _angles:
		var b := sk.find_bone(StringName(bn))
		if b < 0:
			continue
		var rest := sk.get_bone_rest(b)
		rest.basis = Basis(axis, deg_to_rad(_angles[bn])) * rest.basis
		sk.set_bone_pose(b, rest)

func _initialize() -> void:
	await process_frame
	_build_angles()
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
	model.show_clip(&"kimodo_idle/kimodo_idle", 1.5, 1.0, 1.0 / 60.0)
	for i in 4:
		await process_frame

	var camera := Camera3D.new()
	camera.fov = 42.0
	vp.add_child(camera)
	camera.current = true
	var hl := sk.find_bone(&"hand_l")
	var hand_world: Vector3 = sk.global_transform * sk.get_bone_global_pose(hl).origin
	camera.position = hand_world + Vector3(0.9, 0.3, -0.9)
	camera.look_at(hand_world, Vector3.UP)
	for i in 2:
		await process_frame

	var axes := {&"X": Vector3(1, 0, 0), &"Y": Vector3(0, 1, 0), &"Z": Vector3(0, 0, 1)}
	for aname: StringName in axes:
		_curl_left(sk, axes[aname])
		sk.force_update_all_bone_transforms()
		for i in 3:
			await process_frame
		vp.get_texture().get_image().save_png(OUT + "left_axis_" + String(aname) + ".png")
		print("saved left_axis_", aname, ".png")
	quit()