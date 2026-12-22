extends SceneTree
## Diagnostic: renders every guest mid-animation (fight/focus_stance and ual1/Idle) so
## the animation-tear fix can be eyeballed. Windowed run (needs the renderer):
##   godot --path . -s res://tools/render_guest_check.gd [-- <id> ...]
## Saves one PNG per guest per clip to the scratch dir.

const GUEST_IDS: Array[StringName] = [&"raver", &"spacechad", &"beefytommy", &"coolduck", &"kite", &"austrim0"]
const CLIPS: Array[StringName] = [&"fight/focus_stance", &"ual1/Idle"]
const OUT_DIR := "/home/tiger/.hermes/profiles/minty-godotgamedev/cache/scratch/guest_check/"
const SIZE := Vector2i(640, 640)
## Seconds of clip advanced before the shot (mid-motion, not rest).
const WARMUP := 1.2


func _initialize() -> void:
	DirAccess.make_dir_recursive_absolute(OUT_DIR)
	await process_frame
	var settings: Node = root.get_node("Settings")
	settings.graphics = settings.Graphics.HIGH
	settings.apply_graphics(root)
	var roster: Array = root.get_node("GameState").roster
	var by_id := {}
	for character: CharacterData in roster:
		by_id[String(character.id)] = character
	var only := OS.get_cmdline_user_args()
	var ids: Array = only if not only.is_empty() else GUEST_IDS
	for id in ids:
		var character: CharacterData = by_id.get(String(id))
		if character == null:
			print("  no roster entry for ", id)
			continue
		for clip in CLIPS:
			await _render(character, clip)
		if only.has("rest"):
			await _render(character, &"rest")
	print("guest check done")
	quit()


func _render(character: CharacterData, clip: StringName) -> void:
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

	# Advance the clip so the shot catches the body mid-motion (the tear showed under
	# any clip, never at rest). "rest" skips the clip: the baseline for comparison.
	if clip != &"rest":
		var frames := int(WARMUP * 60.0)
		for i in frames:
			model.show_clip(clip, -1.0, 1.0, 1.0 / 60.0)
			await process_frame
	else:
		await process_frame

	var eye := model.eye_position()
	var camera := Camera3D.new()
	camera.fov = 40.0
	vp.add_child(camera)
	# Full-body 3/4 front shot aimed at the eyes.
	camera.look_at_from_position(eye + Vector3(1.0, 0.2, -2.8), eye)
	camera.current = true
	for i in 3:
		await process_frame

	var path := OUT_DIR + String(character.id) + "_" + String(clip).replace("/", "_") + ".png"
	vp.get_texture().get_image().save_png(path)
	print("rendered ", path)
	vp.queue_free()
	await process_frame