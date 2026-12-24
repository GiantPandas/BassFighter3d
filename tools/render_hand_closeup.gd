extends SceneTree
## Renders a ZOOMED close-up of each hand at a given clip time, so the finger-curl
## DIRECTION can be judged: flexion (tips fold down/out of the palm plane INTO the
## palm) vs adduction (tips sweep sideways within the palm plane, folding into each
## other). Uses the same SubViewport capture that works headless (render_skeleton.gd),
## NOT the main-viewport screenshot (which fails headless with a dummy renderer).
##
## For each hand the camera is placed ALONG THE PALM SIDE (perpendicular to the palm
## plane, looking straight at the palm) AND from the HAND SIDE (in the palm plane,
## across the knuckles) so both curl planes are visible.
##
##   godot --headless --path . -s res://tools/render_hand_closeup.gd -- <char> <library/clip> <t_sec> <out_dir>

const SIZE := Vector2i(900, 900)

var _mat: StandardMaterial3D
var _root: Node


func _initialize() -> void:
	await process_frame
	_root = root
	var settings: Node = root.get_node("Settings")
	settings.graphics = settings.Graphics.HIGH
	settings.apply_graphics(root)
	var args := OS.get_cmdline_user_args()
	var char_id := args[0] if args.size() > 0 else "kenji"
	var clip := StringName(args[1]) if args.size() > 1 else &"kimodo/kimodo_punch"
	var t := float(args[2]) if args.size() > 2 else 0.73
	var out_dir := args[3] if args.size() > 3 else ""
	if out_dir == "":
		out_dir = OS.get_environment("HERMES_SCRATCH") + "/hand_closeup/"
	if not out_dir.ends_with("/") and not out_dir.ends_with("\\"):
		out_dir += "/"
	DirAccess.make_dir_recursive_absolute(out_dir)
	var roster: Array = root.get_node("GameState").roster
	var character: CharacterData = null
	for c: CharacterData in roster:
		if String(c.id) == char_id:
			character = c
			break
	if character == null:
		print("no roster entry for ", char_id)
		quit(1)
		return
	await _render(character, clip, t, out_dir)
	print("hand closeup done -> ", out_dir)
	quit()


func _render(character: CharacterData, clip: StringName, t: float, out_dir: String) -> void:
	_mat = StandardMaterial3D.new()
	_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_mat.vertex_color_use_as_albedo = true
	_mat.cull_mode = BaseMaterial3D.CULL_DISABLED

	var vp := SubViewport.new()
	vp.size = SIZE
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	root.add_child(vp)

	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.background_color = Color(0.05, 0.06, 0.08)
	var we := WorldEnvironment.new()
	we.environment = env
	vp.add_child(we)

	var model := FighterModel.new()
	vp.add_child(model)
	model.build(character)
	if not model.player.has_animation(clip):
		print("MISSING CLIP ", clip)
		return
	var skeleton := model.skeleton
	# MESH mode: show the real character hand (ground truth). Skeleton overlay off.
	var SHOW_MESH := OS.get_environment("HAND_MESH") == "1"
	if not SHOW_MESH:
		for m: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
			m.visible = false
	var im := ImmediateMesh.new()
	var drawer := MeshInstance3D.new()
	drawer.mesh = im
	drawer.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vp.add_child(drawer)

	var camera := Camera3D.new()
	camera.fov = 30.0
	camera.near = 0.01
	vp.add_child(camera)
	camera.current = true
	# Camera-following light so the close-up is well lit (the scene env is dark).
	var light := OmniLight3D.new()
	light.light_energy = 2.2
	light.omni_range = 3.0
	light.shadow_enabled = false
	camera.add_child(light)
	light.position = Vector3(0.25, 0.30, 0.15)

	# advance to time t
	model.show_clip(clip, t, 1.0, 1.0 / 60.0)
	for i in 6:
		await process_frame
	skeleton.force_update_all_bone_transforms()

	var bone_count := skeleton.get_bone_count()
	if not SHOW_MESH:
		_draw(im, skeleton, bone_count)

	for side in ["_l", "_r"]:
		var frame := _hand_frame(skeleton, side)
		if frame.is_empty():
			print("no hand frame for ", side)
			continue
		var center: Vector3 = frame["center"]
		var n: Vector3 = frame["normal"]     # palm normal
		var d: Vector3 = frame["finger_dir"]  # finger pointing dir (in palm plane)
		var across: Vector3 = n.cross(d).normalized()  # side view axis (across knuckles)
		# Two views: PALM-FRONT (camera along +n looking at palm) and HAND-SIDE (along across).
		var views := {
			"palm": center + n * 0.30 + d * 0.05,
			"side": center + across * 0.30 + n * 0.05,
			"back": center - n * 0.30 + d * 0.05,
		}
		var ups := {"palm": d, "side": n, "back": d}
		for vname in views.keys():
			camera.position = views[vname]
			var up: Vector3 = ups[vname]
			if absf(camera.position.direction_to(center).dot(up)) > 0.95:
				up = d
			camera.look_at(center, up)
			await process_frame
			await process_frame
			vp.get_texture().get_image().save_png("%shot%s_%s.png" % [out_dir, side.trim_prefix("_"), vname])
			print("  saved ", side, " ", vname, " center=", center)


func _hand_frame(sk: Skeleton3D, side: String) -> Dictionary:
	var names := {
		"wrist": "hand" + side,
		"index": "index_01" + side,
		"middle": "middle_01" + side,
		"ring": "ring_01" + side,
		"pinky": "pinky_01" + side,
		"mid_tip": "middle_03" + side,
	}
	var pos: Dictionary = {}
	for k in names.keys():
		var idx := sk.find_bone(String(names[k]))
		if idx < 0:
			return {}
		pos[k] = sk.global_transform * sk.get_bone_global_pose(idx).origin
	var wrist: Vector3 = pos["wrist"]
	var mi: Vector3 = pos["index"]
	var mm: Vector3 = pos["middle"]
	var mr: Vector3 = pos["ring"]
	var mp: Vector3 = pos["pinky"]
	var mt: Vector3 = pos["mid_tip"]
	var palm: Vector3 = (mi + mm + mr + mp) / 4.0
	palm += 0.3 * (wrist - palm)
	var n: Vector3 = (mi - mp).cross(wrist - mm).normalized()
	var d: Vector3 = (mt - wrist).normalized()
	# re-orthogonalise d against n so it lies in the palm plane
	d = (d - n * d.dot(n)).normalized()
	return {"center": palm, "normal": n, "finger_dir": d}


func _draw(im: ImmediateMesh, sk: Skeleton3D, bone_count: int) -> void:
	im.clear_surfaces()
	im.surface_begin(Mesh.PRIMITIVE_TRIANGLES, _mat)
	im.surface_set_color(Color(0.30, 0.78, 1.0))
	for b in bone_count:
		var p := sk.get_bone_parent(b)
		if p < 0:
			continue
		_cyl(im, _w(sk, sk.get_bone_global_pose(p)), _w(sk, sk.get_bone_global_pose(b)), 0.006)
	im.surface_set_color(Color(1.0, 0.72, 0.22))
	for b in bone_count:
		_sph(im, _w(sk, sk.get_bone_global_pose(b)), 0.009)
	im.surface_end()


func _w(sk: Skeleton3D, pose: Transform3D) -> Vector3:
	return sk.global_transform * pose.origin


func _cyl(im: ImmediateMesh, a: Vector3, b: Vector3, radius: float) -> void:
	var axis := b - a
	var length := axis.length()
	if length < 0.00001:
		return
	axis /= length
	var ref := Vector3(0, 1, 0)
	if absf(axis.dot(ref)) > 0.98:
		ref = Vector3(1, 0, 0)
	var u := axis.cross(ref).normalized()
	var v := axis.cross(u).normalized()
	for s in 6:
		var t0 := TAU * float(s) / 6.0
		var t1 := TAU * float(s + 1) / 6.0
		var r0 := (u * cos(t0) + v * sin(t0)) * radius
		var r1 := (u * cos(t1) + v * sin(t1)) * radius
		im.surface_add_vertex(a + r0)
		im.surface_add_vertex(a + r1)
		im.surface_add_vertex(b + r1)
		im.surface_add_vertex(a + r0)
		im.surface_add_vertex(b + r1)
		im.surface_add_vertex(b + r0)


func _sph(im: ImmediateMesh, center: Vector3, radius: float) -> void:
	for r in 4:
		var phi0 := PI * float(r) / 4.0
		var phi1 := PI * float(r + 1) / 4.0
		for s in 6:
			var th0 := TAU * float(s) / 6.0
			var th1 := TAU * float(s + 1) / 6.0
			var p00 := _pt(center, radius, phi0, th0)
			var p01 := _pt(center, radius, phi0, th1)
			var p10 := _pt(center, radius, phi1, th0)
			var p11 := _pt(center, radius, phi1, th1)
			im.surface_add_vertex(p00)
			im.surface_add_vertex(p10)
			im.surface_add_vertex(p11)
			im.surface_add_vertex(p00)
			im.surface_add_vertex(p11)
			im.surface_add_vertex(p01)


func _pt(center: Vector3, radius: float, phi: float, th: float) -> Vector3:
	return center + Vector3(sin(phi) * cos(th), cos(phi), sin(phi) * sin(th)) * radius