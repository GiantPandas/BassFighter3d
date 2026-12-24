extends SceneTree
## Diagnostic: compare kenji (base rig) vs beefytommy (guest) skeletons —
## bone count, finger-bone presence, model scale. Throwaway.
func _initialize() -> void:
	await process_frame
	var settings: Node = root.get_node("Settings")
	settings.graphics = settings.Graphics.HIGH
	settings.apply_graphics(root)
	var roster: Array = root.get_node("GameState").roster
	var probe := [&"hand_r", &"upperarm_r", &"forearm_r", &"index_01_r", &"index_02_r", &"index_03_r", &"middle_02_r", &"ring_02_r", &"pinky_02_r", &"thumb_02_r", &"pelvis", &"spine_01", &"head"]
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
		print("== ", cid, " == bones=", sk.get_bone_count(), " node_scale=", model.scale)
		print("   model=", character.model_scene.resource_path)
		var found := 0
		for fname in probe:
			var idx := sk.find_bone(fname)
			if idx >= 0:
				found += 1
			print("   ", fname, " -> ", idx)
		print("   probe found: ", found, "/", probe.size())
		model.queue_free()
		await process_frame
		await process_frame
	quit()