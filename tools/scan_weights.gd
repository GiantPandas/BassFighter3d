extends SceneTree
## Scans guest meshes for vertices weighted across distant bones (auto-weight
## artifacts from the source exports). A vertex with big weights on two far-apart
## bones gets stretched into a strand between them the moment the clip moves.
##
##   godot_console --headless --path . -s res://tools/scan_weights.gd [-- <id> ...]

const GUEST_IDS: Array[StringName] = [&"raver", &"spacechad", &"beefytommy", &"coolduck", &"kite", &"austrim0"]
## Two weighted bones further apart than this (m, rest global) count as "cross-weighted".
const FAR := 0.35
## A weight below this is ignored (numerical dust).
const MIN_W := 0.1


func _initialize() -> void:
	var only := OS.get_cmdline_user_args()
	var ids: Array = only if not only.is_empty() else GUEST_IDS
	for id in ids:
		_scan(StringName(id))
	quit()


func _scan(id: StringName) -> void:
	var scn: PackedScene = load("res://assets/characters/guests/%s.scn" % id)
	if scn == null:
		print(id, ": cannot load scene")
		return
	var root := scn.instantiate()
	var sk := root.find_child("Skeleton3D") as Skeleton3D
	if sk == null:
		print(id, ": no skeleton")
		return
	# Rest global origins per bone.
	var origins: Array[Vector3] = []
	for b in sk.get_bone_count():
		origins.append(sk.get_bone_global_rest(b).origin)
	var meshes := sk.find_children("*", "MeshInstance3D", true, false)
	var total_cross := 0
	var worst := []
	for m in meshes:
		var mesh: Mesh = m.mesh
		for s in mesh.get_surface_count():
			var arrays := mesh.surface_get_arrays(s)
			var bones: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
			var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			var per_vertex: int = bones.size() / maxi(verts.size(), 1)
			for v in verts.size():
				var big := [] # [weight, bone idx] pairs above MIN_W
				for j in per_vertex:
					var w: float = weights[v * per_vertex + j]
					if w >= MIN_W:
						big.append([w, bones[v * per_vertex + j]])
				if big.size() < 2:
					continue
				# Max rest-distance between any two big-weighted bones.
				var far := 0.0
				var pair := []
				for a in big.size():
					for b in big.size():
						if a == b:
							continue
						var ia: int = big[a][1]
						var ib: int = big[b][1]
						if ia < 0 or ia >= origins.size() or ib < 0 or ib >= origins.size():
							continue
						var d: float = origins[ia].distance_to(origins[ib])
						if d > far:
							far = d
							pair = [big[a][1], big[b][1], big[a][0], big[b][0]]
				if far >= FAR:
					total_cross += 1
					if pair.size() == 4:
						worst.append([far, sk.get_bone_name(pair[0]), sk.get_bone_name(pair[1]), pair[2], pair[3], verts[v]])
	worst.sort_custom(func(a, b): return a[0] > b[0])
	print("%s: %d cross-weighted vertices (>= %.2f m apart, both weights >= %.2f)" % [id, total_cross, FAR, MIN_W])
	for i in mini(8, worst.size()):
		var w: Array = worst[i]
		print("   %.2f m  %s(%.2f) <-> %s(%.2f)  at %s" % [w[0], w[1], w[2], w[3], w[4], w[5]])
	root.free()