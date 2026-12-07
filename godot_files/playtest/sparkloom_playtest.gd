extends Node
## Sparkloom · playtest automático y control remoto (autoload). No hace NADA salvo que el juego se lance con
##   godot --path <proyecto> -- --sparkloom-playtest=<escenario.json>     (escenario de pasos)
##   godot --path <proyecto> -- --sparkloom-control=<puerto>              (Sparkloom manda pasos uno a uno por TCP)
## Pasos:
##   {"scene": "res://niveles/uno.tscn"}        cambia de escena
##   {"wait": 1.5}                              espera segundos
##   {"action": "jump", "hold": 0.2}            pulsa una acción del Input Map
##   {"key": "W", "hold": 1.0}                  pulsa una tecla
##   {"click": [640, 360], "button": "left"}    clic en coordenadas de la ventana
##   {"move": [400, 300]}                       mueve el ratón
##   {"screenshot": "inicio"}                   captura PNG
##   {"expect": "/root/Main/Player"}            comprueba que existe el nodo (si no, fallo)
##   {"call": "/root/Main", "method": "start", "args": []}   llama a un método (lo que devuelve va al informe, "value")
##   {"call": "/root/Main/Player", "method": "held", "equals": "llave"}   y falla si no devuelve eso
##   {"tune": {"player.jump": 600}}                         cambia valores del ajuste en vivo (autoload Tune)
##   {"get": "/root/Main/Player", "props": ["position", "health"]}   lee propiedades
##   {"actions": true}                          lista las acciones del Input Map
##   {"log": "texto"}                           marca en el informe
##   {"quit": true}                             termina

var _out_dir := ""
var _report := {"steps": [], "failures": [], "fps": [], "screenshots": []}
var _t0 := 0
var _server: TCPServer = null
var _peer: StreamPeerTCP = null
var _buffer := ""
var _busy := false


func _ready() -> void:
	var scenario_path := ""
	var control_port := 0
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--sparkloom-playtest="):
			scenario_path = arg.substr("--sparkloom-playtest=".length())
		elif arg.begins_with("--sparkloom-control="):
			control_port = int(arg.substr("--sparkloom-control=".length()))
		elif arg.begins_with("--sparkloom-out="):
			_out_dir = arg.substr("--sparkloom-out=".length())
	if scenario_path.is_empty() and control_port == 0:
		set_process(false)
		return
	process_mode = Node.PROCESS_MODE_ALWAYS
	_t0 = Time.get_ticks_msec()
	if control_port > 0:
		if _out_dir.is_empty():
			_out_dir = OS.get_user_data_dir().path_join("sparkloom_play")
		DirAccess.make_dir_recursive_absolute(_out_dir)
		_server = TCPServer.new()
		var err := _server.listen(control_port, "127.0.0.1")
		print("SPARKLOOM_CONTROL listening=%d err=%d" % [control_port, err])
		return
	set_process(false)
	var f := FileAccess.open(scenario_path, FileAccess.READ)
	if f == null:
		push_error("SPARKLOOM_PLAYTEST no se puede abrir " + scenario_path)
		get_tree().quit(2)
		return
	var data = JSON.parse_string(f.get_as_text())
	if typeof(data) != TYPE_DICTIONARY:
		push_error("SPARKLOOM_PLAYTEST escenario inválido")
		get_tree().quit(2)
		return
	_out_dir = data.get("out_dir", scenario_path.get_base_dir())
	DirAccess.make_dir_recursive_absolute(_out_dir)
	print("SPARKLOOM_PLAYTEST start")
	_run.call_deferred(data.get("steps", []))


# ------------------------------------------------------------------ modo control (TCP, una línea JSON por paso)
func _process(_delta: float) -> void:
	if _server == null:
		return
	if _peer == null and _server.is_connection_available():
		_peer = _server.take_connection()
	if _peer == null or _busy:
		return
	_peer.poll()
	if _peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
		_peer = null
		return
	var n := _peer.get_available_bytes()
	if n > 0:
		_buffer += _peer.get_utf8_string(n)
	var nl := _buffer.find("\n")
	if nl >= 0:
		var line := _buffer.substr(0, nl)
		_buffer = _buffer.substr(nl + 1)
		_handle(line)


func _handle(line: String) -> void:
	_busy = true
	var step = JSON.parse_string(line)
	var res: Dictionary = {"ok": false, "msg": "JSON inválido"}
	if typeof(step) == TYPE_DICTIONARY:
		res = await _exec(step)
	res["t"] = _now()
	res["fps"] = Engine.get_frames_per_second()
	if _peer:
		_peer.put_data((JSON.stringify(res) + "\n").to_utf8_buffer())
	_busy = false
	if typeof(step) == TYPE_DICTIONARY and step.has("quit"):
		get_tree().quit(0)


# ------------------------------------------------------------------ modo escenario
func _now() -> float:
	return (Time.get_ticks_msec() - _t0) / 1000.0


func _hold(seconds: float) -> void:
	await get_tree().create_timer(max(seconds, 0.05), true, false, true).timeout


func _run(steps: Array) -> void:
	await get_tree().process_frame
	for raw in steps:
		if typeof(raw) != TYPE_DICTIONARY:
			continue
		var step: Dictionary = raw
		if step.has("quit"):
			break
		var r: Dictionary = await _exec(step)
		var entrada := {"t": _now(), "step": step, "ok": r.get("ok", false), "msg": r.get("msg", "")}
		if r.has("value"):
			entrada["value"] = r["value"]
		_report["steps"].append(entrada)
		if not r.get("ok", false):
			_report["failures"].append({"t": _now(), "step": step, "msg": r.get("msg", "")})
			print("SPARKLOOM_PLAYTEST fail ", r.get("msg", ""))
	_finish()


func _exec(step: Dictionary) -> Dictionary:
	if step.has("scene"):
		var err := get_tree().change_scene_to_file(step["scene"])
		await get_tree().process_frame
		await get_tree().process_frame
		return {"ok": err == OK, "msg": "change_scene %s" % err}
	if step.has("wait"):
		await _hold(float(step["wait"]))
		return {"ok": true}
	if step.has("action"):
		if not InputMap.has_action(step["action"]):
			return {"ok": false, "msg": "no existe la acción " + str(step["action"])}
		Input.action_press(step["action"])
		await _hold(float(step.get("hold", 0.1)))
		Input.action_release(step["action"])
		return {"ok": true}
	if step.has("key"):
		var code := OS.find_keycode_from_string(str(step["key"]))
		if code == KEY_NONE:
			return {"ok": false, "msg": "tecla desconocida " + str(step["key"])}
		_key(code, true)
		await _hold(float(step.get("hold", 0.1)))
		_key(code, false)
		return {"ok": true}
	if step.has("move"):
		var m := InputEventMouseMotion.new()
		m.position = Vector2(step["move"][0], step["move"][1])
		Input.parse_input_event(m)
		return {"ok": true}
	if step.has("click"):
		var pos := Vector2(step["click"][0], step["click"][1])
		var btn := MOUSE_BUTTON_RIGHT if step.get("button", "left") == "right" else MOUSE_BUTTON_LEFT
		for pressed in [true, false]:
			var e := InputEventMouseButton.new()
			e.position = pos
			e.button_index = btn
			e.pressed = pressed
			Input.parse_input_event(e)
			await get_tree().process_frame
		return {"ok": true}
	if step.has("screenshot"):
		await RenderingServer.frame_post_draw
		var img := get_viewport().get_texture().get_image()
		var path := _out_dir.path_join("%02d_%s.png" % [_report["screenshots"].size(), step["screenshot"]])
		var err := img.save_png(path)
		_report["screenshots"].append(path)
		_report["fps"].append({"t": _now(), "fps": Engine.get_frames_per_second()})
		return {"ok": err == OK, "msg": path, "path": path}
	if step.has("expect"):
		var found := get_tree().root.get_node_or_null(NodePath(step["expect"])) != null
		return {"ok": found, "msg": "" if found else "no existe el nodo " + str(step["expect"])}
	if step.has("tune"):
		var t := get_tree().root.get_node_or_null("Tune")
		if t == null:
			return {"ok": false, "msg": "no hay autoload Tune (sparkloom tune init)"}
		for k in step["tune"]:
			t.set_value(k, step["tune"][k])
		return {"ok": true, "msg": ""}
	if step.has("call"):
		var n := get_tree().root.get_node_or_null(NodePath(step["call"]))
		if n == null or not n.has_method(step.get("method", "")):
			return {"ok": false, "msg": "no se puede llamar a %s.%s" % [step["call"], step.get("method", "")]}
		var ret = n.callv(step["method"], step.get("args", []))
		if step.has("equals") and var_to_str(ret) != var_to_str(step["equals"]):
			return {"ok": false, "value": var_to_str(ret),
				"msg": "%s.%s devolvió %s y se esperaba %s" % [step["call"], step["method"], var_to_str(ret), var_to_str(step["equals"])]}
		return {"ok": true, "value": var_to_str(ret)}
	if step.has("get"):
		var node := get_tree().root.get_node_or_null(NodePath(step["get"]))
		if node == null:
			return {"ok": false, "msg": "no existe el nodo " + str(step["get"])}
		var vals := {}
		for p in step.get("props", []):
			vals[p] = var_to_str(node.get(p))
		return {"ok": true, "value": vals}
	if step.has("actions"):
		var names := []
		for a in InputMap.get_actions():
			if not str(a).begins_with("ui_"):
				names.append(str(a))
		return {"ok": true, "value": names}
	if step.has("log"):
		print("SPARKLOOM_PLAYTEST log ", step["log"])
		return {"ok": true}
	if step.has("quit"):
		return {"ok": true}
	return {"ok": false, "msg": "paso desconocido"}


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
	print("SPARKLOOM_PLAYTEST done failures=%d" % _report["failures"].size())
	get_tree().quit(1 if _report["failures"].size() > 0 else 0)
