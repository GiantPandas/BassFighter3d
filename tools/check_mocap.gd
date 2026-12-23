extends SceneTree
## Validates a mocap GLB against the game's skeleton contract:
##   1. loads as an AnimationLibrary with at least one clip
##   2. every track path is "Armature/Skeleton3D:<bone>" (the format the
##      fighter's AnimationPlayer needs — same as the UAL packs)
##   3. posing a clip actually moves bones (hand displacement) with no NaN
##
## Run:
##   godot --headless --path . -s res://tools/check_mocap.gd -- <glb res:// path>
## Default GLB: res://assets/animations/mocap_test.glb

const MODEL := "res://assets/characters/base/Superhero_Male_FullBody.gltf"
const WATCH := ["Head", "hand_l", "hand_r", "foot_l", "foot_r"]

var failures := 0

func fail(msg: String) -> void:
	failures += 1
	print("FAIL  ", msg)

func ok(msg: String) -> void:
	print("PASS  ", msg)

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var glb_path := args[0] if args.size() > 0 else "res://assets/animations/mocap_test.glb"
	print("checking ", glb_path)

	var lib = load(glb_path)  # untyped: a wrong importer shows up as a clean FAIL, not a script abort
	if not (lib is AnimationLibrary):
		fail("GLB did not load as AnimationLibrary (got %s) — check its .import uses importer=\"animation_library\": %s" % [lib.get_class() if lib else "null", glb_path])
		quit(1)
		return
	var clip_names: PackedStringArray = lib.get_animation_list()
	if clip_names.is_empty():
		fail("no animations in library")
		quit(1)
		return
	ok("library loads, %d clip(s): %s" % [clip_names.size(), str(clip_names)])

	# model + player
	var model := (load(MODEL) as PackedScene).instantiate()
	root.add_child(model)
	var skeleton := model.find_child("Skeleton3D", true, false) as Skeleton3D
	if skeleton == null:
		fail("no Skeleton3D in base model")
		quit(1)
		return
	for clip in clip_names:
		# fresh player per clip: a stray/duplicate animation can poison mixer
		# state for subsequent plays (verified: playing a rest-pose duplicate
		# first froze every later clip at rest)
		var player := AnimationPlayer.new()
		model.add_child(player)
		player.add_animation_library(&"mocap", lib)
		var anim: Animation = lib.get_animation(clip)
		# 2) track paths
		var bad_paths := []
		for i in range(anim.get_track_count()):
			var p := str(anim.track_get_path(i))
			if not p.begins_with("Armature/Skeleton3D:"):
				bad_paths.append(p)
		if bad_paths.is_empty():
			ok("clip '%s': %d tracks, all Armature/Skeleton3D:*" % [clip, anim.get_track_count()])
		else:
			fail("clip '%s': %d bad track path(s), e.g. '%s'" % [clip, bad_paths.size(), bad_paths[0]])

		# 3) pose at t=0 vs mid-clip, measure bone movement.
		# pause() stops auto-advance; seek+advance sets the position; the
		# awaited tree frame lets the mixer + skeleton actually re-evaluate
		# (without a process step, later seeks silently no-op — verified).
		player.play("mocap/" + clip, 0.0)
		player.speed_scale = 1.0
		player.pause()
		await _pose_at(player, skeleton, 0.0)
		var pose0 := _snapshot(skeleton)
		await _pose_at(player, skeleton, anim.length * 0.5)
		var pose1 := _snapshot(skeleton)
		var nan := false
		var max_move := 0.0
		for bone in pose0:
			var a: Vector3 = pose0[bone]
			var b: Vector3 = pose1[bone]
			if is_nan(a.x) or is_nan(a.y) or is_nan(a.z) or is_nan(b.x) or is_nan(b.y) or is_nan(b.z):
				nan = true
			max_move = max(max_move, a.distance_to(b))
		if nan:
			fail("clip '%s': NaN bone poses" % clip)
		elif max_move < 0.02:
			fail("clip '%s': bones barely moved (%.4f m) — tracks may not be reaching the skeleton" % [clip, max_move])
		else:
			ok("clip '%s': bones move up to %.3f m mid-clip" % [clip, max_move])
		# report a few watch bones at mid-clip (armature space)
		var report := []
		for bone in WATCH:
			if pose1.has(bone):
				var v: Vector3 = pose1[bone]
				report.append("%s=(%.2f, %.2f, %.2f)" % [bone, v.x, v.y, v.z])
		print("      mid-clip: ", "  ".join(report))

	if failures == 0:
		ok("ALL CHECKS PASSED")
		quit(0)
	else:
		print("%d failure(s)" % failures)
		quit(1)

func _pose_at(player: AnimationPlayer, skeleton: Skeleton3D, t: float) -> void:
	player.seek(maxf(t - 0.016, 0.0), false)
	player.advance(0.016)
	skeleton.force_update_all_bone_transforms()
	await process_frame

func _snapshot(skeleton: Skeleton3D) -> Dictionary:
	var out := {}
	for bone in WATCH:
		var idx := skeleton.find_bone(bone)
		if idx >= 0:
			out[bone] = skeleton.get_bone_global_pose(idx).origin
	return out
