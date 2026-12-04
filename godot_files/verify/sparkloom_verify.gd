extends SceneTree
## Sparkloom · carga cada recurso de la carpeta de assets con el propio Godot e informa de lo que falle.
##   godot --headless --path <proyecto> -s res://addons/sparkloom_playtest/sparkloom_verify.gd -- --root=res://assets/sparkloom

const EXTS := ["tres", "tscn", "glb", "gltf", "png", "ogg", "wav", "gdshader", "fnt"]
var _ok := 0
var _bad: Array = []


func _init() -> void:
	var root := "res://"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--root="):
			root = a.substr(7)
	_walk(root)
	print("SPARKLOOM_VERIFY " + JSON.stringify({"ok": _ok, "errores": _bad}))
	quit(1 if _bad.size() > 0 else 0)


func _walk(dir: String) -> void:
	var d := DirAccess.open(dir)
	if d == null:
		_bad.append({"archivo": dir, "error": "no se puede abrir la carpeta"})
		return
	for f in d.get_files():
		if f.get_extension().to_lower() in EXTS:
			_check(dir.path_join(f))
	for sub in d.get_directories():
		if not sub.begins_with("."):
			_walk(dir.path_join(sub))


func _check(path: String) -> void:
	var res := ResourceLoader.load(path)
	if res == null:
		_bad.append({"archivo": path, "error": "Godot no lo puede cargar"})
		return
	if res is PackedScene:
		var node: Node = res.instantiate()
		if node == null:
			_bad.append({"archivo": path, "error": "la escena no se puede instanciar"})
			return
		node.free()
	elif res is SpriteFrames:
		for anim in res.get_animation_names():
			if res.get_frame_count(anim) == 0:
				_bad.append({"archivo": path, "error": "animación vacía: " + anim})
				return
	_ok += 1
