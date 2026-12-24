extends SceneTree
## Definitive deformation test: load beefytommy.scn directly, render the right hand
## at rest, then manually curl the finger bones and render again. Identical images
## => finger bones do not drive the mesh at all.
const OUT := "/home/tiger/.hermes/profiles/minty-godotgamedev/cache/scratch/"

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

	var scn: PackedScene = load("res://assets/characters/guests/beefytommy.scn")
	var node := scn.instantiate()
	vp.add_child(node)
	var sk := node.find_child("Skeleton3D") as Skeleton3D

	var camera := Camera3D.new()
	camera.fov = 42.0
	vp.add_child(camera)
	camera.current = true
	var hand_r := sk.find_bone(&"hand_r")
	var hand_pos: Vector3 = sk.get_bone_global_pose(hand_r).origin
	camera.position = hand_pos + Vector3(1.0, 0.3, -1.0)
	camera.look_at(hand_pos, Vector3.UP)

	for i in 4:
		await process_frame
	vp.get_texture().get_image().save_png(OUT + "hand_rest.png")
	print("saved hand_rest.png, hand at ", hand_pos)

	# Manually curl every finger bone 90 deg about its local X.
	var curled := 0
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
		curled += 1
	sk.force_update_all_bone_transforms()
	var chk: Transform3D = sk.get_bone_pose(sk.find_bone(&"index_02_r"))
	print("curled ", curled, " finger bones; index_02_r pose basis changed=", not chk.basis.is_equal_approx(Basis.IDENTITY))
	for i in 4:
		await process_frame
	vp.get_texture().get_image().save_png(OUT + "hand_curled.png")
	print("saved hand_curled.png")
	quit()