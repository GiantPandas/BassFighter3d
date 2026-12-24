extends SceneTree
## Diagnostic: beefytommy.scn bind poses + whether finger bones move in world space.
func _initialize() -> void:
	await process_frame
	var scn: PackedScene = load("res://assets/characters/guests/beefytommy.scn")
	var root_node := scn.instantiate()
	root.add_child(root_node)
	var sk := root_node.find_child("Skeleton3D") as Skeleton3D
	var mes := sk.find_children("*", "MeshInstance3D", true, false)
	var skin: Skin = mes[0].skin
	var targets := ["index_02_r", "index_02_l", "upperarm_r", "hand_r"]
	print("=== .scn bind poses (", sk.get_bone_count(), " bones) ===")
	for bn in targets:
		var g := sk.find_bone(StringName(bn))
		if g < 0:
			print(bn, ": MISSING")
			continue
		var bp: Transform3D = skin.get_bind_pose(g)
		var gr: Transform3D = sk.get_bone_global_rest(g)
		print(bn, " idx=", g, " slot_name=", skin.get_bind_name(g), " slot_bone=", skin.get_bind_bone(g),
				" | bp.origin=", bp.origin, " bp.det=", snappedf(bp.basis.determinant(), 0.001),
				" | rest.origin=", gr.origin)
	# Deformation sanity: curl index_02_r 91 deg about its local X, see if global pose moves.
	var fi := sk.find_bone(&"index_02_r")
	var before: Transform3D = sk.get_bone_global_pose(fi)
	var rest := sk.get_bone_rest(fi)
	rest.basis = Basis(Vector3(1, 0, 0), deg_to_rad(91.0)) * rest.basis
	sk.set_bone_pose(fi, rest)
	sk.force_update_all_bone_transforms()
	var after: Transform3D = sk.get_bone_global_pose(fi)
	print("index_02_r after 91deg curl: origin_diff=", snappedf(before.origin.distance_to(after.origin), 0.0001),
			" basis_changed=", not before.basis.is_equal_approx(after.basis))
	root_node.free()
	quit()