extends SceneTree
## Dumps the PROCESSED (game) skeleton's per-frame bone world positions to JSON, so it can
## be rendered side-by-side with the raw BVH (Blender FK) under the SAME camera — a fair
## raw-vs-processed pose comparison. Mirrors render_skeleton.gd's skeleton setup but writes
## JSON instead of pixels.
##   godot --path . -s res://tools/dump_skeleton_godot.gd -- <char_id> <library/clip> <out.json> [fps]
## Example:
##   godot --path . -s res://tools/dump_skeleton_godot.gd -- kenji kimodo_slip3/kimodo_slip3 /tmp/proc.json 30

func _initialize() -> void:
	await process_frame
	var args := OS.get_cmdline_user_args()
	var char_id := args[0] if args.size() > 0 else "kenji"
	var clip := StringName(args[1]) if args.size() > 1 else &"kimodo/kimodo_punch"
	var out_json := args[2] if args.size() > 2 else "/tmp/skeleton_dump.json"
	var fps := int(args[3]) if args.size() > 3 else 30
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
	await _dump(character, clip, out_json, fps)
	print("dump done")
	quit()


func _dump(character: CharacterData, clip: StringName, out_json: String, fps: int) -> void:
	var vp := SubViewport.new()
	vp.own_world_3d = true
	vp.size = Vector2i(64, 64)
	root.add_child(vp)
	var model := FighterModel.new()
	vp.add_child(model)
	model.build(character)
	if not model.player.has_animation(clip):
		print("MISSING CLIP ", clip)
		return
	var length: float = model.player.get_animation(clip).length
	var skeleton := model.skeleton

	# warm up the mixer
	model.show_clip(clip, 0.0, 1.0, 1.0 / 60.0)
	for i in 4:
		await process_frame

	var bone_count := skeleton.get_bone_count()
	var hierarchy := []
	for b in bone_count:
		var p := skeleton.get_bone_parent(b)
		hierarchy.append({
			"name": skeleton.get_bone_name(b),
			"parent": (skeleton.get_bone_name(p) if p >= 0 else null),
		})

	var n := int(round(length * fps))
	var frames: Array = []
	var frames_rot: Array = []
	for i in n:
		var t := float(i) / fps
		model.show_clip(clip, t, 1.0, 1.0 / 60.0)
		await process_frame
		skeleton.force_update_all_bone_transforms()
		var joints := {}
		var rots := {}
		for b in bone_count:
			var nm := skeleton.get_bone_name(b)
			var pose := skeleton.get_bone_global_pose(b)
			var w := _world(skeleton, pose)
			joints[nm] = [w.x, w.y, w.z]
			# world rotation as the 3 basis columns (row-major 9 floats), comparable to the
			# frame-aligned raw BVH rotations from bvh_export_json.py
			var bmat := (skeleton.global_transform * pose).basis
			var c0 := bmat * Vector3(1, 0, 0)
			var c1 := bmat * Vector3(0, 1, 0)
			var c2 := bmat * Vector3(0, 0, 1)
			rots[nm] = [c0.x, c0.y, c0.z, c1.x, c1.y, c1.z, c2.x, c2.y, c2.z]
		frames.append(joints)
		frames_rot.append(rots)
		if i % 30 == 0:
			print("  frame ", i, "/", n)

	var f := FileAccess.open(out_json, FileAccess.WRITE)
	if f == null:
		print("CANNOT WRITE ", out_json)
		return
	var data := {
		"hierarchy": hierarchy,
		"frames": frames,
		"rots": frames_rot,
		"source": "godot_processed",
		"char": String(character.id),
		"clip": String(clip),
		"fps": fps,
	}
	f.store_string(JSON.stringify(data))
	f.close()
	print("dumped ", n, " frames, ", bone_count, " bones -> ", out_json)


## Bone head in world space (same convention as render_skeleton.gd / probe_idle_hands_compare).
func _world(sk: Skeleton3D, pose: Transform3D) -> Vector3:
	return sk.global_transform * pose.origin