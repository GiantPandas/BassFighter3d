extends SceneTree
## Diagnostic: does the baked fist curl reach the finger bones at runtime?
## Compares kenji (base rig, fist verified working) vs beefytommy (guest).
func _initialize() -> void:
	await process_frame
	var settings: Node = root.get_node("Settings")
	settings.graphics = settings.Graphics.HIGH
	settings.apply_graphics(root)
	var roster: Array = root.get_node("GameState").roster
	for cid in ["kenji", "beefytommy"]:
		var character: CharacterData = null
		for c: CharacterData in roster:
			if String(c.id) == cid:
				character = c
				break
		if character == null:
			print(cid, ": NOT IN ROSTER")
			continue
		var model := FighterModel.new()
		root.add_child(model)
		model.build(character)
		var sk: Skeleton3D = model.skeleton
		var clip := &"kimodo_idle/kimodo_idle"
		# warm up + seek like render_clip.gd
		model.show_clip(clip, 0.0, 1.0, 1.0 / 60.0)
		for i in 6:
			await process_frame
		model.show_clip(clip, 1.5, 1.0, 1.0 / 60.0)
		await process_frame
		sk.force_update_all_bone_transforms()
		print("== ", cid, " (bones=", sk.get_bone_count(), ") ==")
		for fname in [&"index_02_r", &"middle_02_r", &"thumb_02_r", &"index_02_l", &"middle_02_l", &"thumb_02_l", &"hand_l", &"upperarm_r", &"upperarm_l"]:
			var fi := sk.find_bone(fname)
			if fi < 0:
				print("   ", fname, ": MISSING")
				continue
			var q_rest: Quaternion = sk.get_bone_rest(fi).basis.get_rotation_quaternion()
			var q_posed: Quaternion = sk.get_bone_pose(fi).basis.get_rotation_quaternion()
			var d: float = q_rest.dot(q_posed)
			if d < 0.0:
				d = -d
			var dot: float = clamp(d, -1.0, 1.0)
			var ang: float = rad_to_deg(2.0 * acos(dot))
			print("   ", fname, ": rotation from rest = ", snapped(ang, 0.1), " deg")
		model.queue_free()
		await process_frame
		await process_frame
	quit()