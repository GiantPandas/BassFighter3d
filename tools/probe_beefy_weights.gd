extends SceneTree
## Diagnostic: does the committed beefytommy.scn mesh actually have vertices
## weighted to the finger bones? (check_guest_binds only verifies bind structure.)
func _initialize() -> void:
	var scn: PackedScene = load("res://assets/characters/guests/beefytommy.scn")
	var root := scn.instantiate()
	var sk := root.find_child("Skeleton3D") as Skeleton3D
	print("bones: ", sk.get_bone_count())
	# Collect finger bone indices (exclude IK helpers).
	var finger_idx := {}
	for b in sk.get_bone_count():
		var nm := sk.get_bone_name(b)
		var ln := nm.to_lower()
		var is_finger := (ln.contains("index") or ln.contains("middle") or ln.contains("ring") \
			or ln.contains("pinky") or ln.contains("thumb")) and not ln.begins_with("ik")
		if is_finger:
			finger_idx[b] = nm
	print("finger bones in .scn: ", finger_idx.size())
	var meshes := sk.find_children("*", "MeshInstance3D", true, false)
	for m in meshes:
		var mesh := m.mesh as ArrayMesh
		if mesh == null:
			print("mesh '", m.name, "': not an ArrayMesh")
			continue
		for s in mesh.get_surface_count():
			var arrays := mesh.surface_get_arrays(s)
			var bones: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
			var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			var per_vertex: int = bones.size() / maxi(verts.size(), 1)
			var finger_verts := 0
			var total_w := 0.0
			var max_bone := -1
			for v in verts.size():
				var has_finger := false
				for j in per_vertex:
					var bi: int = bones[v * per_vertex + j]
					var w: float = weights[v * per_vertex + j]
					max_bone = maxi(max_bone, bi)
					if finger_idx.has(bi) and w > 0.01:
						has_finger = true
						total_w += w
				if has_finger:
					finger_verts += 1
			print("mesh '", m.name, "' surf ", s, ": verts=", verts.size(),
					" per_vertex=", per_vertex,
					" | verts weighted to finger bones=", finger_verts,
					" (total finger weight=", snappedf(total_w, 0.1), ")",
					" max_bone_idx=", max_bone)
	root.free()
	quit()