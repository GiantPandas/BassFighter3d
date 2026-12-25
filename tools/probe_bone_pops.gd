extends SceneTree
## Bone-continuity probe: steps a clip frame-by-frame over a range and flags
## bones whose frame-to-frame world-position jump exceeds a threshold (pops).
## Uses the proven pause -> seek(t-1f) -> advance(1f) -> await process_frame
## recipe (consecutive seeks no-op without a tree frame between them).
##   godot --headless --path . -s res://tools/probe_bone_pops.gd -- <glb> <clip> <f0> <f1> [threshold_m]

const MODEL := "res://assets/characters/base/Superhero_Male_FullBody.gltf"


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var glb_path: String = args[0]
	var clip: String = args[1]
	var f0: int = int(args[2])
	var f1: int = int(args[3])
	var thresh: float = 0.05 if args.size() < 5 else float(args[4])
	var model := (load(MODEL) as PackedScene).instantiate()
	root.add_child(model)
	await process_frame
	var skeleton := model.find_child("Skeleton3D", true, false) as Skeleton3D
	var player := AnimationPlayer.new()
	model.add_child(player)
	var lib: AnimationLibrary = load(glb_path)
	player.add_animation_library("probe", lib)
	var anim: Animation = lib.get_animation(clip)
	player.play("probe/" + clip, 0.0)
	player.speed_scale = 1.0
	player.pause()
	var prev := {}
	var pops := []
	var maxj := {}
	for f in range(f0, f1 + 1):
		var t: float = float(f) / 30.0
		player.seek(maxf(t - 1.0 / 60.0, 0.0), false)
		player.advance(1.0 / 60.0)
		skeleton.force_update_all_bone_transforms()
		await process_frame
		var bc: int = skeleton.get_bone_count()
		for i in bc:
			var bname: String = skeleton.get_bone_name(i)
			var p: Vector3 = skeleton.get_bone_global_pose(i).origin
			if prev.has(bname):
				var d: float = (p - prev[bname]).length()
				if not maxj.has(bname) or d > maxj[bname]:
					maxj[bname] = d
				if d > thresh:
					pops.append([f, bname, d])
			prev[bname] = p
	print("frames ", f0, "..", f1, "  thresh=", thresh, "  pops=", pops.size())
	for e in pops:
		print("  POP frame ", e[0], "  ", e[1], "  jump=", snappedf(e[2], 0.001), " m")
	# top-10 max jumps overall (context even when nothing crosses thresh)
	var top := []
	for k in maxj:
		top.append([k, maxj[k]])
	top.sort_custom(func(a, b): return a[1] > b[1])
	print("TOP frame-to-frame jumps:")
	for k in range(mini(10, top.size())):
		print("  ", top[k][0], "  ", snappedf(top[k][1], 0.001), " m/frame")
	quit()