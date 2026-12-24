extends SceneTree
## Renders a motion clip as a VISIBLE SKELETON (bones drawn as tubes, joints as spheres),
## frame by frame, so the motion can be judged without the character mesh. Meshes are
## hidden; every bone is drawn from its global pose into ONE vertex-coloured surface.
## Assemble a GIF with ffmpeg afterwards.
##   godot --path . -s res://tools/render_skeleton.gd -- <char_id> <library/clip> [out_fps]
## Example:
##   godot --path . -s res://tools/render_skeleton.gd -- kenji kimodo/kimodo_punch 30

const SIZE := Vector2i(1280, 1280)
const OUT_DIR := "/home/tiger/.hermes/profiles/minty-godotgamedev/cache/scratch/kimodo_skeleton/"
const BONE_RADIUS := 0.012
const JOINT_RADIUS := 0.019
const BONE_COL := Color(0.30, 0.78, 1.0)
const JOINT_COL := Color(1.0, 0.72, 0.22)
const SEG := 6 # cylinder radial segments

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
	# Optional 4th arg: output dir (defaults to the author's scratch; other machines
	# pass their own so frames land somewhere writable).
	var out_dir := args[3] if args.size() > 3 else OUT_DIR
	if out_dir != "" and not out_dir.ends_with("/") and not out_dir.ends_with("\\"):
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
	await _render(character, clip, out_fps, out_dir)
	print("skeleton render done")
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

	# Hide every mesh so only the drawn skeleton remains.
	for m: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		m.visible = false

	# Bone drawer: vertices are written in viewport (world) space each frame.
	var im := ImmediateMesh.new()
	var drawer := MeshInstance3D.new()
	drawer.mesh = im
	drawer.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vp.add_child(drawer)

	# warm up the mixer (uncaptured)
	model.show_clip(clip, 0.0, 1.0, 1.0 / 60.0)
	for i in 4:
		await process_frame

	var camera := Camera3D.new()
	camera.fov = 42.0
	vp.add_child(camera)
	camera.current = true
	var pelvis_idx := skeleton.find_bone("pelvis")
	if pelvis_idx < 0:
		pelvis_idx = skeleton.find_bone("spine_01")
	var cam_offset := Vector3(3.1, 0.55, -0.5)
	# Pre-position the camera at the current pose so warm-up frames are framed
	# correctly (otherwise the first captured frame can come out empty).
	if pelvis_idx >= 0:
		skeleton.force_update_all_bone_transforms()
		var f0 := _world(skeleton, skeleton.get_bone_global_pose(pelvis_idx))
		camera.position = f0 + cam_offset
		camera.look_at(f0 + Vector3(0.0, 0.15, 0.0), Vector3.UP)
	for i in 3:
		await process_frame

	var bone_count := skeleton.get_bone_count()
	# Warm up the geometry pipeline so the first captured frame isn't empty.
	for w in 3:
		_draw(im, skeleton, bone_count)
		await process_frame
	var n := int(round(length * out_fps))
	for i in n:
		var t := float(i) / out_fps
		model.show_clip(clip, t, 1.0, 1.0 / 60.0)
		await process_frame
		skeleton.force_update_all_bone_transforms()
		_draw(im, skeleton, bone_count)
		var focus := _world(skeleton, skeleton.get_bone_global_pose(pelvis_idx)) if pelvis_idx >= 0 else Vector3(0, 1, 0)
		camera.position = focus + cam_offset
		camera.look_at(focus + Vector3(0.0, 0.15, 0.0), Vector3.UP)
		await process_frame
		vp.get_texture().get_image().save_png(out_dir + "frame_%03d.png" % i)
		if i % 15 == 0:
			print("  frame ", i, "/", n, " t=", t)
	print("captured ", n, " frames to ", out_dir)


## Bone head in viewport/world space. get_bone_global_pose is skeleton-local, so apply
## the skeleton's global transform (same convention probe_idle_hands_compare uses).
func _world(sk: Skeleton3D, pose: Transform3D) -> Vector3:
	return sk.global_transform * pose.origin


func _draw(im: ImmediateMesh, sk: Skeleton3D, bone_count: int) -> void:
	im.clear_surfaces()
	im.surface_begin(Mesh.PRIMITIVE_TRIANGLES, _mat)
	# Bone segments: parent head -> child head (covers every bone that has a child).
	im.surface_set_color(BONE_COL)
	for b in bone_count:
		var p := sk.get_bone_parent(b)
		if p < 0:
			continue
		_cyl_verts(im, _world(sk, sk.get_bone_global_pose(p)), _world(sk, sk.get_bone_global_pose(b)), BONE_RADIUS)
	# Joints: a sphere at every bone head (marks leaves/fingertips too).
	im.surface_set_color(JOINT_COL)
	for b in bone_count:
		_sph_verts(im, _world(sk, sk.get_bone_global_pose(b)), JOINT_RADIUS)
	im.surface_end()


func _cyl_verts(im: ImmediateMesh, a: Vector3, b: Vector3, radius: float) -> void:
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


func _sph_verts(im: ImmediateMesh, center: Vector3, radius: float) -> void:
	var rings := 4
	var segs := 6
	for r in rings:
		var phi0 := PI * float(r) / float(rings)
		var phi1 := PI * float(r + 1) / float(rings)
		for s in segs:
			var th0 := TAU * float(s) / float(segs)
			var th1 := TAU * float(s + 1) / float(segs)
			var p00 := _sph_pt(center, radius, phi0, th0)
			var p01 := _sph_pt(center, radius, phi0, th1)
			var p10 := _sph_pt(center, radius, phi1, th0)
			var p11 := _sph_pt(center, radius, phi1, th1)
			im.surface_add_vertex(p00)
			im.surface_add_vertex(p10)
			im.surface_add_vertex(p11)
			im.surface_add_vertex(p00)
			im.surface_add_vertex(p11)
			im.surface_add_vertex(p01)


func _sph_pt(center: Vector3, radius: float, phi: float, th: float) -> Vector3:
	return center + Vector3(sin(phi) * cos(th), cos(phi), sin(phi) * sin(th)) * radius