extends SceneTree
## Guard-clearance probe: measures how close the fists are to the head/neck at a
## given frame — the numeric signal for "fist clipping into neck/collar".
## Mode 1 (list):  -- <lib.glb> LIST            -> print all clip names
## Mode 2 (probe): -- <lib.glb> <clip> <frame>  -> hand/head/neck positions + distances
##
## Distances are world-space between bone origins. A guard fist should sit near
## the CHEEK/TEMPLE (roughly head height, offset laterally); a fist that is
## LOW (below cheek) and CLOSE to the neck centreline is clipping the neck/collar.

const MODEL := "res://assets/characters/base/Superhero_Male_FullBody.gltf"


func _find_bone(skel: Skeleton3D, needle: String) -> int:
	for i in skel.get_bone_count():
		if skel.get_bone_name(i).to_lower() == needle.to_lower():
			return i
	return -1


func _gpos(skel: Skeleton3D, i: int) -> Vector3:
	return skel.get_bone_global_pose(i).origin if i >= 0 else Vector3.ZERO


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var glb_path: String = args[0]
	var model := (load(MODEL) as PackedScene).instantiate()
	root.add_child(model)
	await process_frame
	var skeleton := model.find_child("Skeleton3D", true, false) as Skeleton3D
	var lib: AnimationLibrary = load(glb_path)
	# report available bones once
	var names := []
	for i in skeleton.get_bone_count():
		names.append(skeleton.get_bone_name(i))
	var interesting := []
	for n in names:
		var ln: String = n.to_lower()
		if ln.contains("hand") or ln.contains("neck") or ln.contains("head") or ln.contains("clavicle") or ln.contains("shoulder"):
			interesting.append(n)
	print("BONES(hand/neck/head/shoulder): ", interesting)

	if args.size() > 1 and args[1] == "LIST":
		print("CLIPS in ", glb_path, ":")
		for c in lib.get_animation_list():
			print("  ", c)
		quit()
		return

	var clip: String = args[1]
	var frame: float = float(args[2]) if args.size() > 2 else 0.0
	var player := AnimationPlayer.new()
	model.add_child(player)
	player.add_animation_library("g", lib)
	var anim: Animation = lib.get_animation(clip)
	player.play("g/" + clip, 0.0)
	player.speed_scale = 1.0
	player.pause()
	player.seek(maxf(frame - 1.0 / 60.0, 0.0), false)
	player.advance(1.0 / 60.0)
	skeleton.force_update_all_bone_transforms()
	await process_frame

	var hand_r := _find_bone(skeleton, "hand_r")
	var hand_l := _find_bone(skeleton, "hand_l")
	var head := _find_bone(skeleton, "head")
	var neck := _find_bone(skeleton, "neck_01")
	if neck < 0:
		neck = _find_bone(skeleton, "neck")
	var clav_r := _find_bone(skeleton, "clavicle_r")

	var hr: Vector3 = _gpos(skeleton, hand_r)
	var hl: Vector3 = _gpos(skeleton, hand_l)
	var hd: Vector3 = _gpos(skeleton, head)
	var nk: Vector3 = _gpos(skeleton, neck)
	print("clip=", clip, " frame=", frame, " length=", anim.length)
	print("  hand_r=", hr, "  hand_l=", hl)
	print("  head=", hd, "  neck_01=", nk)
	if hand_r >= 0 and head >= 0:
		print("  hand_r -> head   dist=", snappedf(hr.distance_to(hd), 0.001), " m")
		print("  hand_r -> neck   dist=", snappedf(hr.distance_to(nk), 0.001), " m")
		print("  hand_r height vs head: ", snappedf(hr.y - hd.y, 0.001), " m (negative = fist BELOW head)")
		print("  hand_r lateral |x| vs head |x|: ", snappedf(absf(hr.x), 0.001), " / ", snappedf(absf(hd.x), 0.001))
	if hand_l >= 0 and head >= 0:
		print("  hand_l -> head   dist=", snappedf(hl.distance_to(hd), 0.001), " m")
		print("  hand_l height vs head: ", snappedf(hl.y - hd.y, 0.001), " m")
	quit()