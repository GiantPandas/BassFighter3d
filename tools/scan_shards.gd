extends SceneTree
## Numeric shard hunt: builds a guest's FighterModel headless, plays a clip, and
## reproduces the engine's skinning (buffer[slot] = global_pose[bind_bone] *
## bind_pose, summed by weights — see skeleton_3d.cpp skin upload + skeleton.glsl).
## Flags vertices displaced far from their mesh neighbours (shards) and reports
## the bones weighting them, so the culprit bones are identifiable.
##
##   godot_console --headless --path . -s res://tools/scan_shards.gd [-- <id> <clip> <frames>]

const CLIP := &"fight/focus_stance"
const FRAMES := 72


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var ids: Array = [&"raver"] if args.is_empty() else [args[0]]
	var clip: StringName = CLIP if args.size() < 2 else StringName(args[1])
	var frames: int = FRAMES if args.size() < 3 else int(args[2])
	for id in ids:
		await _scan(StringName(id), clip, frames)
	quit()


func _scan(id: StringName, clip: StringName, frames: int) -> void:
	print("=== %s / %s ===" % [id, clip])
	var data := load("res://data/characters/%s.tres" % id) as CharacterData
	if data == null or data.model_scene == null:
		print("  cannot load character data")
		return
	var model := FighterModel.new()
	root.add_child(model)
	model.build(data)
	var sk := model.skeleton
	# Warm up the clip.
	for i in frames:
		model.show_clip(clip, -1.0, 1.0, 1.0 / 60.0)
		await process_frame
	# Current (animated) global poses.
	var gp: Array[Transform3D] = []
	for b in sk.get_bone_count():
		gp.append(sk.get_bone_global_pose(b))
	var meshes := sk.find_children("*", "MeshInstance3D", true, false)
	for m in meshes:
		var skin: Skin = m.skin
		if skin == null:
			continue
		var mesh: Mesh = m.mesh
		for s in mesh.get_surface_count():
			var arrays := mesh.surface_get_arrays(s)
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			var bones: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
			var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
			var idx: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
			var per_vertex: int = bones.size() / maxi(verts.size(), 1)
			if verts.is_empty():
				continue
			# Rest-skinned and animated-skinned positions (skeleton space), engine formula.
			var rest_pos: PackedVector3Array = PackedVector3Array()
			var anim_pos: PackedVector3Array = PackedVector3Array()
			rest_pos.resize(verts.size())
			anim_pos.resize(verts.size())
			for v in verts.size():
				var rp := Vector3.ZERO
				var ap := Vector3.ZERO
				for j in per_vertex:
					var b: int = bones[v * per_vertex + j]
					var w: float = weights[v * per_vertex + j]
					if b < 0 or b >= skin.get_bind_count() or w == 0.0:
						continue
					var bone: int = skin.get_bind_bone(b)
					var bp: Transform3D = skin.get_bind_pose(b)
					rp += w * (sk.get_bone_global_rest(bone) * bp * verts[v])
					ap += w * (gp[bone] * bp * verts[v])
				rest_pos[v] = rp
				anim_pos[v] = ap
			# Neighbour adjacency from the index buffer.
			var nbrs := {}
			for t in idx.size() / 3:
				var a: int = idx[t * 3]
				var b2: int = idx[t * 3 + 1]
				var c: int = idx[t * 3 + 2]
				for pair in [[a, b2], [b2, c], [c, a]]:
					if not nbrs.has(pair[0]):
						nbrs[pair[0]] = []
					if not nbrs.has(pair[1]):
						nbrs[pair[1]] = []
					nbrs[pair[0]].append(pair[1])
					nbrs[pair[1]].append(pair[0])
			# Displacement vs neighbour mean: shards fly while neighbours stay.
			var disp := PackedFloat32Array()
			disp.resize(verts.size())
			var flagged := []
			for v in verts.size():
				disp[v] = anim_pos[v].distance_to(rest_pos[v])
			for v in verts.size():
				if not nbrs.has(v):
					continue
				var nsum := 0.0
				for n in nbrs[v]:
					nsum += disp[n]
				var navg: float = nsum / nbrs[v].size()
				if disp[v] > 0.015 and disp[v] > navg * 2.5 + 0.015:
					flagged.append(v)
			print("  surface %d: %d verts, %d shard-flagged" % [s, verts.size(), flagged.size()])
			# Aggregate the bones on flagged verts.
			var bone_hits := {}
			for v in flagged:
				for j in per_vertex:
					var b: int = bones[v * per_vertex + j]
					var w: float = weights[v * per_vertex + j]
					if w < 0.15 or b < 0 or b >= skin.get_bind_count():
						continue
					var name: StringName = skin.get_bind_name(b)
					bone_hits[name] = bone_hits.get(name, 0.0) + w
			var top := []
			for k in bone_hits:
				top.append([bone_hits[k], k])
			top.sort_custom(func(a, b): return a[0] > b[0])
			for i in mini(10, top.size()):
				print("     %-16s total weight %.1f" % [top[i][1], top[i][0]])
			# Worst offenders: biggest neighbour-relative jump.
			var worst := []
			for v in flagged:
				var nsum := 0.0
				for n in nbrs[v]:
					nsum += disp[n]
				worst.append([disp[v] - nsum / nbrs[v].size(), v, disp[v]])
			worst.sort_custom(func(a, b): return a[0] > b[0])
			for i in mini(5, worst.size()):
				var w0: Array = worst[i]
				var v: int = w0[1]
				var bl := []
				for j in per_vertex:
					var b: int = bones[v * per_vertex + j]
					var wt: float = weights[v * per_vertex + j]
					if wt > 0.05 and b >= 0:
						bl.append("%s:%.2f" % [skin.get_bind_name(b), wt])
				print("     vert %d jumps %.3f m over neighbours, disp %.3f  [%s]" % [v, w0[0], w0[2], ", ".join(bl)])
	model.queue_free()
	await process_frame