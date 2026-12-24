extends SceneTree
## Compare skin bind-pose structure: beefytommy (.scn, fingers broken) vs kenji (base rig, fingers work).
## Prints the "rest deformation matrix" = bone_global_rest * bind_pose for finger vs body bones.
func _check(sk: Skeleton3D, skin: Skin, label: String) -> void:
	print("=== ", label, " (", sk.get_bone_count(), " bones) ===")
	for bn in ["index_02_r", "index_02_l", "upperarm_r", "hand_r", "pelvis"]:
		var g := sk.find_bone(StringName(bn))
		if g < 0:
			print("  ", bn, ": MISSING")
			continue
		var slot := -1
		for i in skin.get_bind_count():
			var bname := skin.get_bind_name(i)
			if bname == &"":
				bname = sk.get_bone_name(skin.get_bind_bone(i))
			if bname == StringName(bn):
				slot = i
				break
		if slot < 0:
			print("  ", bn, ": no bind slot")
			continue
		var bp: Transform3D = skin.get_bind_pose(slot)
		var gr: Transform3D = sk.get_bone_global_rest(g)
		var rest_def := gr * bp
		print("  ", bn, " idx=", g, " slot=", slot,
				" | bp.o=", bp.origin, " bp.det=", snappedf(bp.basis.determinant(), 0.001),
				" | restdef.o=", rest_def.origin,
				" restdef.basis~I=", rest_def.basis.is_equal_approx(Basis.IDENTITY),
				" restdef.det=", snappedf(rest_def.basis.determinant(), 0.001))

func _initialize() -> void:
	await process_frame
	var scn: PackedScene = load("res://assets/characters/guests/beefytommy.scn")
	var br := scn.instantiate()
	root.add_child(br)
	var bsk := br.find_child("Skeleton3D") as Skeleton3D
	var bmes := bsk.find_children("*", "MeshInstance3D", true, false)
	_check(bsk, bmes[0].skin, "beefytommy")
	br.free()
	var data: CharacterData = load("res://data/characters/kenji.tres")
	var model := FighterModel.new()
	root.add_child(model)
	model.build(data)
	var ksk := model.skeleton
	var kmes := ksk.find_children("*", "MeshInstance3D", true, false)
	for m in kmes:
		if m.skin != null:
			_check(ksk, m.skin, "kenji/" + String(m.name))
			break
	model.queue_free()
	quit()