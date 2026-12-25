extends SceneTree
## Renders a full animation clip on a roster character, frame by frame, as PNGs
## (assemble a GIF/video with ffmpeg afterwards). Windowed run (needs the renderer):
##   godot --path . -s res://tools/render_clip.gd -- <char_id> <library/clip> [out_fps]
## Example:
##   godot --path . -s res://tools/render_clip.gd -- kenji kimodo/kimodo_punch 30
##
## Capture is deterministic: each output frame seeks the mixer to i/out_fps via
## FighterModel.show_clip's seek path (seek to target-delta, advance delta), with a
## short warm-up first — the first seeks after play() land before the mixer has
## initialized (probe_facing lesson), so warm-up frames are not captured.

const SIZE := Vector2i(1280, 1280)
const OUT_DIR := "/home/tiger/.hermes/profiles/minty-godotgamedev/cache/scratch/kimodo_render/"


func _initialize() -> void:
	DirAccess.make_dir_recursive_absolute(OUT_DIR)
	await process_frame
	var settings: Node = root.get_node("Settings")
	settings.graphics = settings.Graphics.HIGH
	settings.apply_graphics(root)
	var args := OS.get_cmdline_user_args()
	var char_id := args[0] if args.size() > 0 else "kenji"
	var clip := StringName(args[1]) if args.size() > 1 else &"kimodo/kimodo_punch"
	var out_fps := int(args[2]) if args.size() > 2 else 30
	# optional 4th arg: camera offset "x,y,z" (default side-3/4) — lets QC renders
	# come from the angle a defect was actually spotted at (e.g. rear-3/4 for neck clipping)
	var cam_offset := Vector3(3.1, 0.55, -0.5)
	if args.size() > 3:
		var parts := args[3].split(",")
		if parts.size() == 3:
			cam_offset = Vector3(float(parts[0]), float(parts[1]), float(parts[2]))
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
	await _render(character, clip, out_fps, cam_offset)
	print("clip render done")
	quit()


func _render(character: CharacterData, clip: StringName, out_fps: int, cam_offset: Vector3) -> void:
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
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	var world_env := WorldEnvironment.new()
	world_env.environment = env
	vp.add_child(world_env)

	var key := DirectionalLight3D.new()
	key.light_energy = 1.6
	key.light_color = Color(1.0, 0.95, 0.88)
	vp.add_child(key)
	key.look_at_from_position(Vector3(1.5, 2.5, -2.0), Vector3(0, 1.0, 0))
	var rim := DirectionalLight3D.new()
	rim.light_energy = 2.0
	rim.light_color = Color(0.55, 0.7, 1.0)
	vp.add_child(rim)
	rim.look_at_from_position(Vector3(-1.5, 2.0, 2.0), Vector3(0, 1.0, 0))

	var model := FighterModel.new()
	vp.add_child(model)
	model.build(character)

	if not model.player.has_animation(clip):
		print("MISSING CLIP ", clip)
		return
	var length: float = model.player.get_animation(clip).length
	# per-clip subdirectory so consecutive renders don't overwrite each other
	var clip_tag := String(clip).split("/")[-1]
	var out_dir := OUT_DIR + String(character.id) + "_" + clip_tag + "/"
	DirAccess.make_dir_recursive_absolute(out_dir)

	# warm up: establish the clip + let the mixer initialize (uncaptured)
	model.show_clip(clip, 0.0, 1.0, 1.0 / 60.0)
	for i in 4:
		await process_frame

	# camera: full-body 3/4 front shot that TRACKS the pelvis every frame. The old
	# fixed eye-aimed camera lost the character during crouches/travel (frames cropped
	# at the edges and read as "missing body"), so re-aim at the live pelvis each frame.
	var camera := Camera3D.new()
	camera.fov = 42.0
	vp.add_child(camera)
	camera.current = true
	var skeleton := model.skeleton
	var pelvis_idx := skeleton.find_bone("pelvis")
	if pelvis_idx < 0:
		pelvis_idx = skeleton.find_bone("spine_01")
	# cam_offset parsed from CLI args at the top (default side-3/4: punch extends
	# across frame, not at camera)
	for i in 3:
		await process_frame

	var n := int(round(length * out_fps))
	for i in n:
		var t := float(i) / out_fps
		model.show_clip(clip, t, 1.0, 1.0 / 60.0)
		await process_frame
		skeleton.force_update_all_bone_transforms()
		var focus := skeleton.get_bone_global_pose(pelvis_idx).origin if pelvis_idx >= 0 else model.eye_position()
		camera.position = focus + cam_offset
		camera.look_at(focus + Vector3(0.0, 0.15, 0.0), Vector3.UP)
		await process_frame
		var path := out_dir + "frame_%03d.png" % i
		vp.get_texture().get_image().save_png(path)
		if i % 15 == 0:
			print("  frame ", i, "/", n, " t=", t)
	print("captured ", n, " frames to ", out_dir)
	vp.queue_free()
	await process_frame