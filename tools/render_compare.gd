extends SceneTree
## Side-by-side comparison renderer: the retargeted SKELETON (Kimodo output) next
## to the skinned CHARACTER MESH (the result on our model), same clip, same camera,
## same timing — so the bone motion can be compared against the deformed mesh.
##
## Two passes over one FighterModel:
##   pass 1 — meshes hidden, bones drawn as tubes        -> <out>/skel/frame_NNN.png
##   pass 2 — meshes visible, bone overlay cleared       -> <out>/mesh/frame_NNN.png
## Frame NNN of each pass is the same clip time, so they pair 1:1 for stitching.
##
##   godot --path . -s res://tools/render_compare.gd -- <char> <library/clip> [fps] [out_dir]
## Example:
##   godot --path . -s res://tools/render_compare.gd -- kenji kimodo_punchB/kimodo_punchB 30 <dir>

const SIZE := Vector2i(720, 720)
const BONE_RADIUS := 0.011
const JOINT_RADIUS := 0.017
const BONE_COL := Color(0.30, 0.78, 1.0)
const JOINT_COL := Color(1.0, 0.72, 0.22)
const SEG := 6

var _mat: StandardMaterial3D


func _initialize() -> void:
	await process_frame
	var settings: Node = root.get_node("Settings")
	settings.graphics = settings.Graphics.HIGH
	settings.apply_graphics(root)
	var args := OS.get_cmdline_user_args()
	var char_id := args[0] if args.size() > 0 else "kenji"
	var clip := StringName(args[1]) if args.size() > 1 else &"kimodo/kimodo_punch"
	var out_fps := int(args[2]) if args.size() > 2 else 30
	var out_dir := args[3] if args.size() > 3 else OS.get_environment("HERMES_SCRATCH") + "/compare/"
	if out_dir != "" and not out_dir.ends_with("/") and not out_dir.ends_with("\\"):
		out_dir += "/"
	DirAccess.make_dir_recursive_absolute(out_dir + "skel/")
	DirAccess.make_dir_recursive_absolute(out_dir + "mesh/")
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
	await _render(character, clip, out_fps, out_dir)
	print("compare render done -> ", out_dir)
	quit()


func _render(character: CharacterData, clip: StringName, out_fps: int, out_dir: String) -> void:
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
	var length: float = model.player.get_animation(clip).length
	var skeleton := model.skeleton
	var meshes: Array = model.find_children("*", "MeshInstance3D", true, false)

	# Bone drawer (used in pass 1 only).
	var im := ImmediateMesh.new()
	var drawer := MeshInstance3D.new()
	drawer.mesh = im
	drawer.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vp.add_child(drawer)

	# Camera + a camera-following light (bones are unshaded; the MESH pass needs light).
	var camera := Camera3D.new()
	camera.fov = 42.0
	vp.add_child(camera)
	camera.current = true
	var light := OmniLight3D.new()
	light.light_energy = 2.6
	light.omni_range = 14.0
	light.shadow_enabled = false
	camera.add_child(light)
	light.position = Vector3(0.6, 0.9, 0.6)

	var pelvis_idx := skeleton.find_bone("pelvis")
	if pelvis_idx < 0:
		pelvis_idx = skeleton.find_bone("spine_01")
	var cam_offset := Vector3(3.1, 0.55, -0.5)

	# warm up the mixer
	model.show_clip(clip, 0.0, 1.0, 1.0 / 60.0)
	for i in 4:
		await process_frame
	if pelvis_idx >= 0:
		skeleton.force_update_all_bone_transforms()
		var f0 := _world(skeleton, skeleton.get_bone_global_pose(pelvis_idx))
		camera.position = f0 + cam_offset
		camera.look_at(f0 + Vector3(0.0, 0.15, 0.0), Vector3.UP)
	for i in 3:
		await process_frame

	var bone_count := skeleton.get_bone_count()
	var n := int(round(length * out_fps))

	# ---- PASS 1: skeleton (meshes hidden, bones drawn) ----
	for m: MeshInstance3D in meshes:
		m.visible = false
	for w in 3:
		_draw(im, skeleton, bone_count)
		await process_frame
	for i in n:
		var t := float(i) / out_fps
		model.show_clip(clip, t, 1.0, 1.0 / 60.0)
		await process_frame
		skeleton.force_update_all_bone_transforms()
		_draw(im, skeleton, bone_count)
		_follow(camera, skeleton, pelvis_idx, cam_offset)
		await process_frame
		vp.get_texture().get_image().save_png(out_dir + "skel/frame_%03d.png" % i)
		if i % 20 == 0:
			print("  skel frame ", i, "/", n)

	# ---- PASS 2: mesh (meshes visible, bone overlay cleared) ----
	im.clear_surfaces()
	for m: MeshInstance3D in meshes:
		m.visible = true
	# let the mesh + skin settle / re-import materials
	for w in 3:
		await process_frame
	for i in n:
		var t := float(i) / out_fps
		model.show_clip(clip, t, 1.0, 1.0 / 60.0)
		await process_frame
		skeleton.force_update_all_bone_transforms()
		_follow(camera, skeleton, pelvis_idx, cam_offset)
		await process_frame
		vp.get_texture().get_image().save_png(out_dir + "mesh/frame_%03d.png" % i)
		if i % 20 == 0:
			print("  mesh frame ", i, "/", n)


func _follow(camera: Camera3D, sk: Skeleton3D, pelvis_idx: int, cam_offset: Vector3) -> void:
	var focus := _world(sk, sk.get_bone_global_pose(pelvis_idx)) if pelvis_idx >= 0 else Vector3(0, 1, 0)
	camera.position = focus + cam_offset
	camera.look_at(focus + Vector3(0.0, 0.15, 0.0), Vector3.UP)


func _world(sk: Skeleton3D, pose: Transform3D) -> Vector3:
	return sk.global_transform * pose.origin


func _draw(im: ImmediateMesh, sk: Skeleton3D, bone_count: int) -> void:
	im.clear_surfaces()
	im.surface_begin(Mesh.PRIMITIVE_TRIANGLES, _mat)
	im.surface_set_color(BONE_COL)
	for b in bone_count:
		var p := sk.get_bone_parent(b)
		if p < 0:
			continue
		_cyl(im, _world(sk, sk.get_bone_global_pose(p)), _world(sk, sk.get_bone_global_pose(b)), BONE_RADIUS)
	im.surface_set_color(JOINT_COL)
	for b in bone_count:
		_sph(im, _world(sk, sk.get_bone_global_pose(b)), JOINT_RADIUS)
	im.surface_end()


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
	for s in SEG:
		var t0 := TAU * float(s) / float(SEG)
		var t1 := TAU * float(s + 1) / float(SEG)
		var r0 := (u * cos(t0) + v * sin(t0)) * radius
		var r1 := (u * cos(t1) + v * sin(t1)) * radius
		im.surface_add_vertex(a + r0)
		im.surface_add_vertex(a + r1)
		im.surface_add_vertex(b + r1)
		im.surface_add_vertex(a + r0)
		im.surface_add_vertex(b + r1)
		im.surface_add_vertex(b + r0)


func _sph(im: ImmediateMesh, center: Vector3, radius: float) -> void:
	var rings := 4
	var segs := 6
	for r in rings:
		var phi0 := PI * float(r) / float(rings)
		var phi1 := PI * float(r + 1) / float(rings)
		for s in segs:
			var th0 := TAU * float(s) / float(segs)
			var th1 := TAU * float(s + 1) / float(segs)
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