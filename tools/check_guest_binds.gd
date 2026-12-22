extends SceneTree
## Headless skin-invariant check for the guest models — no rendering needed.
##
## The renderer indexes its bone-transform buffer by Skin bind slot, and the
## remapped guest meshes' bone values index that buffer directly, so the skin is
## correct exactly when bind slot g holds bone g for every mesh (see the comment in
## build_guests.gd). This probe verifies that invariant plus the bone-value range on
## the committed .scn files; it fails on the pre-fix builds (binds were added in
## source-skin order) and passes once the models are rebuilt with the fixed builder.
##
##   godot_console --headless --path . -s res://tools/check_guest_binds.gd
## Exit code 1 on any failure.

const GUEST_IDS: Array[StringName] = [&"raver", &"spacechad", &"beefytommy", &"coolduck", &"kite", &"austrim0"]

var fails := 0


func _fail(msg: String) -> void:
	fails += 1
	print("  FAIL: ", msg)


func _initialize() -> void:
	var ids: Array[StringName] = []
	for a in OS.get_cmdline_user_args():
		ids.append(StringName(a))
	if ids.is_empty():
		ids = GUEST_IDS
	for id in ids:
		_check(id)
	print("=== %s ===" % ("ALL OK" if fails == 0 else "%d FAILURES" % fails))
	quit(1 if fails > 0 else 0)


func _check(id: StringName) -> void:
	print(id, ":")
	var scn: PackedScene = load("res://assets/characters/guests/%s.scn" % id)
	if scn == null:
		_fail("cannot load assets/characters/guests/%s.scn" % id)
		return
	var root := scn.instantiate()
	var sk := root.find_child("Skeleton3D") as Skeleton3D
	if sk == null:
		_fail("no Skeleton3D in the scene")
		root.free()
		return
	var meshes := sk.find_children("*", "MeshInstance3D", true, false)
	if meshes.is_empty():
		_fail("no meshes under the skeleton")
	for m in meshes:
		var skin: Skin = m.skin
		if skin == null:
			_fail("mesh '%s' has no skin" % m.name)
			continue
		if skin.get_bind_count() != sk.get_bone_count():
			_fail("mesh '%s': bind count %d != bone count %d" % [m.name, skin.get_bind_count(), sk.get_bone_count()])
			continue
		var bad_slots := 0
		for g in skin.get_bind_count():
			var bone_name: StringName = skin.get_bind_name(g)
			var expected := sk.get_bone_name(g)
			if bone_name != expected or skin.get_bind_bone(g) != g:
				if bad_slots < 3:
					_fail("mesh '%s': slot %d holds '%s' (bone idx %d) but bone %d is '%s'" % [
							m.name, g, bone_name, skin.get_bind_bone(g), g, expected])
				bad_slots += 1
		if bad_slots > 3:
			_fail("mesh '%s': ... and %d more misplaced slots" % [m.name, bad_slots - 3])
		# Mesh bone values must stay inside the bind range (the shader indexes the
		# buffer with them; out-of-range reads are undefined).
		var max_bone := -1
		for s in m.mesh.get_surface_count():
			var bones: PackedInt32Array = m.mesh.surface_get_arrays(s)[Mesh.ARRAY_BONES]
			for b in bones:
				max_bone = maxi(max_bone, b)
		if max_bone >= skin.get_bind_count():
			_fail("mesh '%s': bone values reach %d >= bind count %d" % [m.name, max_bone, skin.get_bind_count()])
		else:
			print("  mesh '%s': %d slots OK, max bone value %d < %d binds" % [
					m.name, skin.get_bind_count(), max_bone, skin.get_bind_count()])
	root.free()