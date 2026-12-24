extends SceneTree

func _initialize() -> void:
	var im := ImmediateMesh.new()
	print("== ImmediateMesh methods (surf/vert/mesh) ==")
	var names := []
	for m in im.get_method_list():
		var n: String = m["name"]
		names.append(n)
	names.sort()
	for n in names:
		if "surf" in n or "vert" in n or "clear" in n or "primitive" in n:
			print("  ", n)
	print("== class has get_surface_count: ", im.has_method("get_surface_count"))
	quit()