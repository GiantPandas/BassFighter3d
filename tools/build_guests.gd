## Builds the guest fighter models (assets/characters/guests/<id>.scn) from the
## RaverRounds3D character exports copied into assets/characters/guests/source/.
##
##   godot_console --headless --path . --import          (first time: imports the GLBs)
##   godot_console --headless --path . -s res://tools/build_guests.gd
##
## Same recipe as build_aelia.gd: the game skeleton's rest rotations (the UAL and fight
## clips set every bone's rotation, so they bind on any body built this way), the source
## rig's joint positions (each guest keeps its proportions), and new skin binds so the
## mesh stays where it is at rest. On top of Aelia's steps:
## - the guests' feet are aligned to the origin like the base bodies (soles ~1 cm below
##   it, centred between the feet), so FighterModel._keep_feet_above_floor behaves the
##   same;
## - the source rigs carry extra IK/socket bones the game skeleton doesn't have; their
##   binds are dropped (no vertex weights them — verified at import);
## - meshes are collected from the whole scene: the RaverRounds3D exports hang the mesh
##   off the Armature, not the skeleton;
## - guests whose pelvis rest sits lower than the base's get a "floor-contact bake":
##   the shared clips drive the pelvis with a single position track whose value lands at
##   a fixed height set by the root rest, so short-legged guests would idle with their
##   feet above the contact plane (the floor logic only ever lifts). Lowering the root
##   bone's rest origin by delta and compensating the pelvis's local rest moves the
##   clip-driven pelvis onto the guest's own height while keeping every global rest —
##   and thus the rest pose, contacts and binds — exactly unchanged.
extends SceneTree

const BASE := "res://assets/characters/base/Superhero_Male_FullBody.gltf"
const SOURCE_DIR := "res://assets/characters/guests/source/"
const OUTPUT_DIR := "res://assets/characters/guests/"
const GUESTS := {
	&"raver": "raver.glb",
	&"spacechad": "spacechad.glb",
	&"beefytommy": "beefytommy.glb",
	&"coolduck": "coolduck.glb",
	&"kite": "kite.glb",
	&"austrim0": "austrim0.glb",
}
## The bones FighterModel uses to keep the feet on the floor.
const FOOT_BONES: Array[StringName] = [&"foot_l", &"foot_r", &"ball_l", &"ball_r"]
## The base bodies' lowest contact bone (ball_l/r) rests this far above the origin, with
## the sole ~1 cm below it (FighterModel's SOLE_BELOW_ORIGIN convention). Aligning each
## guest's lowest contact bone to this height makes the floor contact logic behave the
## same on guests as on the base bodies.
const LOWEST_CONTACT_REST := 0.0152
## Guests whose pelvis rest sits this far below the base's get the floor-contact bake.
const FLOOR_BAKE_TOLERANCE := 0.005


func _initialize() -> void:
	for id: StringName in GUESTS:
		_build(id, SOURCE_DIR + GUESTS[id], OUTPUT_DIR + String(id) + ".scn")
	quit()


func _build(id: StringName, source_path: String, output_path: String) -> void:
	var base: Node = load(BASE).instantiate()
	var base_sk: Skeleton3D = base.find_child("Skeleton3D")
	var source: Node = load(source_path).instantiate()
	var src_sk := source.find_child("Skeleton3D") as Skeleton3D
	assert(src_sk != null, "no Skeleton3D in %s" % source_path)

	# The source rig's joint positions, in its own skeleton space.
	var src_globals := {}
	for b in src_sk.get_bone_count():
		src_globals[src_sk.get_bone_name(b)] = src_sk.get_bone_global_rest(b)
	# Align the feet to the origin: the lowest contact bone at the base bodies' height,
	# centred between the feet.
	var foot_mid := Vector3.ZERO
	var lowest := INF
	for bone_name in FOOT_BONES:
		var b := src_sk.find_bone(bone_name)
		if b >= 0:
			foot_mid += src_globals[bone_name].origin
			lowest = minf(lowest, src_globals[bone_name].origin.y)
	foot_mid /= float(FOOT_BONES.size())
	var offset := Vector3(-foot_mid.x, LOWEST_CONTACT_REST - lowest, -foot_mid.z)

	# Same bones, names, parents and rest rotations as the game skeleton; the guest's
	# joint positions (shifted onto the floor line).
	var root := Node3D.new()
	root.name = String(id).capitalize()
	var armature := Node3D.new()
	armature.name = "Armature" # the clips' tracks address Armature/Skeleton3D:<bone>
	root.add_child(armature)
	armature.owner = root
	var sk := Skeleton3D.new()
	sk.name = "Skeleton3D"
	armature.add_child(sk)
	sk.owner = root
	var globals: Array[Transform3D] = []
	for b in base_sk.get_bone_count():
		var bone_name := base_sk.get_bone_name(b)
		var src_bone := src_sk.find_bone(bone_name)
		assert(src_bone >= 0, "missing bone in the export: %s" % bone_name)
		var global := Transform3D(base_sk.get_bone_global_rest(b).basis,
				src_globals[bone_name].origin + offset)
		globals.append(global)
		sk.add_bone(bone_name)
		var parent := base_sk.get_bone_parent(b)
		sk.set_bone_parent(b, parent)
		var local := global if parent < 0 else globals[parent].affine_inverse() * global
		sk.set_bone_rest(b, local)

	# Floor-contact bake (see header): the clips' single pelvis position track lands at
	# a fixed height set by the root rest, so a guest whose pelvis rest sits below the
	# base's would idle with its feet above the contact plane. Lower the root rest by
	# delta = guest pelvis - base pelvis and compensate the pelvis's local rest through
	# its parent's global basis, so the clip-driven pelvis lands on the guest's own
	# height while every GLOBAL rest stays put (rest pose, contacts, binds unchanged).
	# Only needed when delta < 0: taller-pelvis guests already reach the floor.
	var pelvis_idx := sk.find_bone(&"pelvis")
	var root_idx := sk.find_bone(&"root")
	var base_pelvis_y: float = base_sk.get_bone_global_rest(base_sk.find_bone(&"pelvis")).origin.y
	var guest_pelvis_y: float = globals[pelvis_idx].origin.y
	var floor_delta := guest_pelvis_y - base_pelvis_y
	if floor_delta < -FLOOR_BAKE_TOLERANCE and root_idx >= 0:
		var root_rest := sk.get_bone_rest(root_idx)
		root_rest.origin.y += floor_delta
		sk.set_bone_rest(root_idx, root_rest)
		var pelvis_rest := sk.get_bone_rest(pelvis_idx)
		var parent_idx := sk.get_bone_parent(pelvis_idx)
		var parent_basis: Basis = sk.get_bone_global_rest(parent_idx).basis if parent_idx >= 0 else Basis.IDENTITY
		pelvis_rest.origin -= parent_basis.inverse() * Vector3(0.0, floor_delta, 0.0)
		sk.set_bone_rest(pelvis_idx, pelvis_rest)
		globals[root_idx].origin.y += floor_delta # keep root binds consistent with the baked rest
		print("  %s: floor-contact bake delta=%.3f (pelvis rest %.3f vs base %.3f)" % [
			id, floor_delta, guest_pelvis_y, base_pelvis_y])
		# Verify: only the root's global rest moved (by delta); every other bone — the
		# pelvis included — kept its original global rest.
		for b in sk.get_bone_count():
			var moved: float = sk.get_bone_global_rest(b).origin.distance_to(globals[b].origin)
			assert(moved < 0.0001, "floor bake moved bone %s by %.4f" % [sk.get_bone_name(b), moved])

	sk.reset_bone_poses()
	for b in sk.get_bone_count():
		assert(sk.get_bone_rest(b).basis.is_equal_approx(base_sk.get_bone_rest(b).basis),
				"rest rotation changed: %s" % sk.get_bone_name(b))

	# The mesh on the new skeleton: binds recomputed so it stays put at rest (shifted
	# with the skeleton by `offset`); binds on bones the game skeleton doesn't have
	# (the source rig's IK helpers and sockets) are dropped — nothing weights them.
	var shift := Transform3D(Basis.IDENTITY, offset)
	# Source joint index -> new-skeleton bone index (-1 when the bone was dropped). The
	# source rig orders its 71 joints differently from the game skeleton's 65, and
	# calf_r/foot_r/ball_r land past index 64 in the source order; left unremapped they
	# skin to out-of-range bones and the renderer drops the whole mesh (blank model).
	var bone_remap := PackedInt32Array()
	bone_remap.resize(src_sk.get_bone_count())
	for si in src_sk.get_bone_count():
		bone_remap[si] = sk.find_bone(src_sk.get_bone_name(si))
	var triangles := 0
	var dropped := 0
	for src_mesh: MeshInstance3D in source.find_children("*", "MeshInstance3D", true, false):
		# Rebuild the mesh surface-by-surface (ArrayMesh has no in-place array setter):
		# this is where the bone indices get remapped to the new skeleton's order.
		var src_arr := src_mesh.mesh as ArrayMesh
		var mesh := ArrayMesh.new()
		for s in src_arr.get_surface_count():
			var arrays := src_arr.surface_get_arrays(s)
			var bones: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
			var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			if not bones.is_empty() and not weights.is_empty() and not verts.is_empty():
				var per_vertex: int = bones.size() / verts.size()
				var zeroed := 0
				for v in verts.size():
					var b0 := v * per_vertex
					var total := 0.0
					for j in per_vertex:
						var src_i := bones[b0 + j]
						var new_i := bone_remap[src_i] if src_i >= 0 and src_i < bone_remap.size() else -1
						if new_i < 0:
							weights[b0 + j] = 0.0
							zeroed += 1
						else:
							bones[b0 + j] = new_i
							total += weights[b0 + j]
					if total > 0.0 and absf(total - 1.0) > 0.0001:
						for j in per_vertex:
							weights[b0 + j] /= total
				if zeroed > 0:
					print("  %s: surf %d zeroed %d weights on dropped bones" % [id, s, zeroed])
			mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
			var material := src_arr.surface_get_material(s)
			if material:
				mesh.surface_set_material(mesh.get_surface_count() - 1, material.duplicate())
		triangles += int(mesh.surface_get_array_index_len(0) / 3)
		var src_skin := src_mesh.skin
		var skin := Skin.new()
		# Bind slot g MUST hold bone g. The renderer indexes its bone-transform buffer
		# by bind slot (Skeleton3D uploads `global_pose * bind_pose` per slot, and a
		# slot whose name is missing from the skeleton is an error), and the remapped
		# meshes' bone values index that buffer directly — so slot order IS skinning.
		# Adding binds in source-skin order breaks the invariant whenever the export's
		# joint order differs from the game skeleton's: the RaverRounds3D rigs interleave
		# 4 IK hand bones right after `root`, which shifted 27-54% of weight entries onto
		# the wrong bone. That is invisible at rest (bind pose == rest pose collapses
		# every slot's upload to the same transform) but tears the mesh under any clip.
		var src_bind_by_name := {}
		for i in src_skin.get_bind_count():
			var bn := src_skin.get_bind_name(i)
			if bn == &"":
				bn = src_sk.get_bone_name(src_skin.get_bind_bone(i))
			if not src_bind_by_name.has(bn):
				src_bind_by_name[bn] = i
		skin.set_bind_count(sk.get_bone_count())
		for g in sk.get_bone_count():
			var bone_name := sk.get_bone_name(g)
			if not src_bind_by_name.has(bone_name):
				dropped += 1
				continue
			var src_i: int = src_bind_by_name[bone_name]
			var to_skeleton: Transform3D = src_globals[bone_name] * src_skin.get_bind_pose(src_i)
			skin.set_bind_name(g, bone_name)
			skin.set_bind_bone(g, g)
			skin.set_bind_pose(g, globals[g].affine_inverse() * shift * to_skeleton)
		var mi := MeshInstance3D.new()
		mi.name = src_mesh.name
		mi.mesh = mesh
		mi.skin = skin
		sk.add_child(mi)
		mi.owner = root
		mi.skeleton = mi.get_path_to(sk)
		print("  %s: mesh '%s', %d surfaces, %d binds (%d dropped)" % [
			id, mi.name, mesh.get_surface_count(), skin.get_bind_count(), dropped])

	var packed := PackedScene.new()
	packed.pack(root)
	var err := ResourceSaver.save(packed, output_path, ResourceSaver.FLAG_COMPRESS)
	print("saved %s (%d triangles), error %d" % [output_path, triangles, err])
	root.free()
	source.free()
	base.free()