extends Node
## Forja · playtest automático (autoload). No hace NADA salvo que el juego se lance con
##   godot --path <proyecto> -- --forja-playtest=<ruta/escenario.json>
## El escenario es una lista de pasos que se ejecutan en orden:
##   {"scene": "res://niveles/uno.tscn"}        cambia de escena
##   {"wait": 1.5}                              espera segundos
##   {"action": "jump", "hold": 0.2}            pulsa una acción del Input Map
##   {"key": "W", "hold": 1.0}                  pulsa una tecla
##   {"click": [640, 360], "button": "left"}    clic en coordenadas de la ventana
##   {"move": [400, 300]}                       mueve el ratón
##   {"screenshot": "inicio"}                   captura PNG
##   {"expect": "/root/Main/Player"}            comprueba que existe el nodo (si no, fallo)
##   {"call": "/root/Main", "method": "start", "args": []}   llama a un método
##   {"log": "texto"}                           marca en el informe
##   {"quit": true}                             termina (también al acabar los pasos)
## Resultado: <salida>/report.json + capturas. Los errores del motor los recoge Forja del log.

var _out_dir := ""
var _report := {"steps": [], "failures": [], "fps": [], "screenshots": []}
var _t0 := 0


func _ready() -> void:
	var scenario_path := ""
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--forja-playtest="):
			scenario_path = arg.substr("--forja-playtest=".length())
	if scenario_path.is_empty():
		return
	process_mode = Node.PROCESS_MODE_ALWAYS
	var f := FileAccess.open(scenario_path, FileAccess.READ)
	if f == null:
		push_error("FORJA_PLAYTEST no se puede abrir " + scenario_path)
		get_tree().quit(2)
		return
	var data = JSON.parse_string(f.get_as_text())
	if typeof(data) != TYPE_DICTIONARY:
		push_error("FORJA_PLAYTEST escenario inválido")
		get_tree().quit(2)
		return
	_out_dir = data.get("out_dir", scenario_path.get_base_dir())
	DirAccess.make_dir_recursive_absolute(_out_dir)
	_t0 = Time.get_ticks_msec()
	print("FORJA_PLAYTEST start")
	_run.call_deferred(data.get("steps", []))


func _now() -> float:
	return (Time.get_ticks_msec() - _t0) / 1000.0


func _note(step: Dictionary, ok: bool, msg := "") -> void:
	_report["steps"].append({"t": _now(), "step": step, "ok": ok, "msg": msg})
	if not ok:
		_report["failures"].append({"t": _now(), "step": step, "msg": msg})
		print("FORJA_PLAYTEST fail ", msg)


func _hold(seconds: float) -> void:
	await get_tree().create_timer(max(seconds, 0.05), true, false, true).timeout


func _run(steps: Array) -> void:
	await get_tree().process_frame
	for raw in steps:
		if typeof(raw) != TYPE_DICTIONARY:
			continue
		var step: Dictionary = raw
		if step.has("scene"):
			var err := get_tree().change_scene_to_file(step["scene"])
			_note(step, err == OK, "change_scene %s" % err)
			await get_tree().process_frame
			await get_tree().process_frame
		elif step.has("wait"):
			await _hold(float(step["wait"]))
			_note(step, true)
		elif step.has("action"):
			if not InputMap.has_action(step["action"]):
				_note(step, false, "no existe la acción " + str(step["action"]))
				continue
			Input.action_press(step["action"])
			await _hold(float(step.get("hold", 0.1)))
			Input.action_release(step["action"])
			_note(step, true)
		elif step.has("key"):
			var code := OS.find_keycode_from_string(str(step["key"]))
			if code == KEY_NONE:
				_note(step, false, "tecla desconocida " + str(step["key"]))
				continue
			_key(code, true)
			await _hold(float(step.get("hold", 0.1)))
			_key(code, false)
			_note(step, true)
		elif step.has("move"):
			var m := InputEventMouseMotion.new()
			m.position = Vector2(step["move"][0], step["move"][1])
			Input.parse_input_event(m)
			_note(step, true)
		elif step.has("click"):
			var pos := Vector2(step["click"][0], step["click"][1])
			var btn := MOUSE_BUTTON_RIGHT if step.get("button", "left") == "right" else MOUSE_BUTTON_LEFT
			for pressed in [true, false]:
				var e := InputEventMouseButton.new()
				e.position = pos
				e.button_index = btn
				e.pressed = pressed
				Input.parse_input_event(e)
				await get_tree().process_frame
			_note(step, true)
		elif step.has("screenshot"):
			await RenderingServer.frame_post_draw
			var img := get_viewport().get_texture().get_image()
			var path := _out_dir.path_join("%02d_%s.png" % [_report["screenshots"].size(), step["screenshot"]])
			var err := img.save_png(path)
			_report["screenshots"].append(path)
			_report["fps"].append({"t": _now(), "fps": Engine.get_frames_per_second()})
			_note(step, err == OK, path)
		elif step.has("expect"):
			var ok := get_tree().root.get_node_or_null(NodePath(step["expect"])) != null
			_note(step, ok, "" if ok else "no existe el nodo " + str(step["expect"]))
		elif step.has("call"):
			var n := get_tree().root.get_node_or_null(NodePath(step["call"]))
			if n == null or not n.has_method(step.get("method", "")):
				_note(step, false, "no se puede llamar a %s.%s" % [step["call"], step.get("method", "")])
				continue
			n.callv(step["method"], step.get("args", []))
			_note(step, true)
		elif step.has("log"):
			print("FORJA_PLAYTEST log ", step["log"])
			_note(step, true)
		elif step.has("quit"):
			break
	_finish()


func _key(code: Key, pressed: bool) -> void:
	var e := InputEventKey.new()
	e.keycode = code
	e.physical_keycode = code
	e.pressed = pressed
	Input.parse_input_event(e)


func _finish() -> void:
	_report["seconds"] = _now()
	var f := FileAccess.open(_out_dir.path_join("report.json"), FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(_report, "  "))
		f.close()
	print("FORJA_PLAYTEST done failures=%d" % _report["failures"].size())
	get_tree().quit(1 if _report["failures"].size() > 0 else 0)
