extends SceneTree
## Headless check that the guest models import cleanly and the game's animation
## libraries bind on them: builds each guest's FighterModel, plays clips and verifies
## the skeleton actually moves, the feet sit on the floor and every move's clip exists.
##
##   godot_console --headless --path . -s res://tools/check_guests.gd
## Exit code 1 on any failure.

const GUEST_IDS: Array[StringName] = [&"raver", &"spacechad", &"beefytommy", &"coolduck", &"kite", &"austrim0"]
## Characters to check: command-line args (`-- <id> ...`), or the guests by default.
const CLIPS: Array[StringName] = [&"ual1/Idle", &"ual1/Punch_Jab", &"ual1/Walk",
	&"fight/guard", &"fight/intro_salute", &"fight/victory_bow"]

var fails := 0
var ids: Array[StringName] = []


func _fail(msg: String) -> void:
	fails += 1
	print("  FAIL: ", msg)


func _initialize() -> void:
	ids.clear()
	for a in OS.get_cmdline_user_args():
		ids.append(StringName(a))
	if ids.is_empty():
		ids = GUEST_IDS
	for id in ids:
		await _check(id)
	print("=== %s ===" % ("ALL OK" if fails == 0 else "%d FAILURES" % fails))
	quit(1 if fails > 0 else 0)


func _check(id: StringName) -> void:
	print(id, ":")
	var data := load("res://data/characters/%s.tres" % id) as CharacterData
	if data == null:
		_fail("cannot load data/characters/%s.tres" % id)
		return
	if data.model_scene == null:
		_fail("no model_scene")
		return
	var model := FighterModel.new()
	root.add_child(model)
	model.build(data)
	if model.skeleton == null:
		_fail("no Skeleton3D in the model scene")
		return
	var meshes := model.skeleton.find_children("*", "MeshInstance3D", true, false)
	if meshes.is_empty():
		_fail("no meshes under the skeleton")
	var binds := 0
	for m in meshes:
		if m.skin:
			binds += m.skin.get_bind_count()
		else:
			_fail("mesh '%s' has no skin" % m.name)
		if m.mesh.get_surface_count() > 0 and m.mesh.surface_get_material(0) == null:
			_fail("mesh '%s' surface 0 has no material" % m.name)
	print("  skeleton: %d bones, %d mesh(es), %d binds" % [model.skeleton.get_bone_count(), meshes.size(), binds])

	# The animation libraries must all be on the player, and every clip the character
	# uses (moves, intro, victory) must exist.
	if model.player == null:
		_fail("no AnimationPlayer")
		return
	for lib in ["ual1", "ual2", "fight"]:
		if not model.player.has_animation_library(lib):
			_fail("missing library %s" % lib)
	for clip in CLIPS:
		if not model.player.has_animation(clip):
			_fail("missing clip %s" % clip)
	for move: MoveData in data.moves:
		if not model.player.has_animation(move.animation):
			_fail("move '%s' clip missing: %s" % [move.name, move.animation])
	if data.intro_animation != &"" and not model.player.has_animation(data.intro_animation):
		_fail("intro clip missing: %s" % data.intro_animation)
	for v: StringName in data.victory_animations:
		if not model.player.has_animation(v):
			_fail("victory clip missing: %s" % v)

	# Rest pose: head at a fight height. (The floor check happens after the clips start:
	# FighterModel lifts the body so the lowest contact bone's sole proxy sits on the
	# floor, and that lift only applies once show_clip runs.)
	var head := model.skeleton.find_bone("Head")
	await process_frame
	var head_rest := model.skeleton.global_transform * model.skeleton.get_bone_global_pose(head)
	print("  rest: head y=%.2f" % head_rest.origin.y)
	if head_rest.origin.y < 0.9 or head_rest.origin.y > 2.2:
		_fail("head height %.2f out of fight range" % head_rest.origin.y)

	# The clips must actually drive the skeleton: idle free-runs, then a timed jab.
	var idle_before := model.skeleton.get_bone_global_pose(head)
	for i in 30:
		model.show_clip(&"ual1/Idle", -1.0, 1.0, 1.0 / 60.0)
		await process_frame
	var idle_after := model.skeleton.get_bone_global_pose(head)
	if idle_before.origin.is_equal_approx(idle_after.origin) and \
			idle_before.basis.is_equal_approx(idle_after.basis):
		_fail("idle clip does not move the skeleton (tracks not binding?)")
	# Feet on the floor while idling: the lowest contact bone's sole proxy at ~0.
	var lowest_sole := INF
	for bone_name: StringName in [&"foot_l", &"foot_r", &"ball_l", &"ball_r"]:
		var b := model.skeleton.find_bone(bone_name)
		var y := (model.skeleton.global_transform * model.skeleton.get_bone_global_pose(b)).origin.y
		lowest_sole = minf(lowest_sole, y)
	print("  idle: lowest contact bone y=%.3f" % lowest_sole)
	if lowest_sole < -0.04 or lowest_sole > 0.06:
		_fail("feet off the floor while idling (lowest bone y=%.3f)" % lowest_sole)
	model.show_clip(&"ual1/Punch_Jab", 0.3, 1.0, 1.0 / 60.0)
	await process_frame
	var punch := model.skeleton.get_bone_global_pose(model.skeleton.find_bone("upperarm_r"))
	if punch.basis.is_equal_approx(model.skeleton.get_bone_global_rest(model.skeleton.find_bone("upperarm_r")).basis):
		print("  note: jab pose equals rest for upperarm_r (check which arm punches)")
	model.show_clip(&"fight/guard", 0.5, 1.0, 1.0 / 60.0)
	await process_frame
	var guard_head := model.skeleton.get_bone_global_pose(head)
	if guard_head.origin.distance_to(idle_after.origin) > 0.5:
		_fail("guard pose far from idle (head moved %.2f m)" % guard_head.origin.distance_to(idle_after.origin))
	print("  clips bind: idle + jab + guard all played")
	model.queue_free()
	await process_frame