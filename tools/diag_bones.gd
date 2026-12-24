extends SceneTree
## Diagnostic: for a clip, find bones with extreme rotation/position deltas from
## rest at a given frame — to locate what's breaking the mesh.
##   godot --headless --path . -s res://tools/diag_bones.gd -- <glb> <clip> <frame>

const MODEL := "res://assets/characters/base/Superhero_Male_FullBody.gltf"


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var glb_path := args[0]
	var clip := args[1]
	var frame_t := float(args[2]) if args.size() > 2 else 0.0
	var model := (load(MODEL) as PackedScene).instantiate()
	root.add_child(model)
	await process_frame
	var skeleton := model.find_child("Skeleton3D", true, false) as Skeleton3D
	var player := AnimationPlayer.new()
	model.add_child(player)
	var lib: AnimationLibrary = load(glb_path)
	player.add_animation_library("diag", lib)
	var bone_count := skeleton.get_bone_count()
	# rest transforms
	var rest_pos := {}
	var rest_rot := {}
	for i in bone_count:
		var name := skeleton.get_bone_name(i)
		var gp := skeleton.get_bone_global_pose(i)
		rest_pos[name] = gp.origin
		rest_rot[name] = gp.basis.get_rotation_quaternion()
	skeleton.force_update_all_bone_transforms()
	# play to frame
	var anim: Animation = lib.get_animation(clip)
	print("clip ", clip, " length=", anim.length, " tracks=", anim.get_track_count())
	player.play("diag/" + clip, 0.0)
	player.speed_scale = 1.0
	player.pause()
	player.seek(maxf(frame_t - 1.0 / 60.0, 0.0), false)
	player.advance(1.0 / 60.0)
	skeleton.force_update_all_bone_transforms()
	await process_frame
	# compare
	var rot_deltas := []
	var pos_deltas := []
	for i in bone_count:
		var name := skeleton.get_bone_name(i)
		var gp := skeleton.get_bone_global_pose(i)
		var rq: Quaternion = gp.basis.get_rotation_quaternion()
		var rq0: Quaternion = rest_rot[name]
		# angle between two rotations = 2*acos(|dot(q1,q2)|)
		var d: float = clampf(absf(rq0.dot(rq)), 0.0, 1.0)
		var ang: float = rad_to_deg(2.0 * acos(d))
		rot_deltas.append([name, ang])
		var rp: Vector3 = rest_pos[name]
		var pd: float = (gp.origin - rp).length()
		pos_deltas.append([name, pd])
	rot_deltas.sort_custom(func(a, b): return a[1] > b[1])
	pos_deltas.sort_custom(func(a, b): return a[1] > b[1])
	print("TOP ROTATION DELTAS (deg):")
	for k in range(12):
		print("  %-22s %8.1f" % [rot_deltas[k][0], rot_deltas[k][1]])
	print("TOP POSITION DELTAS (m):")
	for k in range(12):
		print("  %-22s %8.3f" % [pos_deltas[k][0], pos_deltas[k][1]])
	quit()