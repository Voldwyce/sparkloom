extends CanvasLayer
## Sparkloom · ajuste en vivo (autoload "Tune"). Los valores que definen cómo se juega viven en res://tuning.json
## (mismo formato que el panel Tune de OhMyGame) y se cambian con sliders mientras el juego corre.
##
##   velocity.y = -Tune.value("player.jump", 420.0)        # léelo cada vez que se use
##   Tune.changed.connect(func(id, v): if id == "world.gravity": gravedad = v)
##
## Panel: F2 (solo en compilaciones de depuración). "Guardar" reescribe res://tuning.json al jugar desde el editor.

signal changed(id: String, value: Variant)

const PATH := "res://tuning.json"
var values := {}
var defs: Array = []
var _panel: PanelContainer


func _ready() -> void:
	layer = 128
	process_mode = Node.PROCESS_MODE_ALWAYS
	load_file()


func load_file() -> void:
	if not FileAccess.file_exists(PATH):
		return
	var data = JSON.parse_string(FileAccess.get_file_as_string(PATH))
	if typeof(data) != TYPE_DICTIONARY:
		push_warning("[sparkloom] tuning.json no se puede leer")
		return
	defs = data.get("values", [])
	for d in defs:
		values[d["id"]] = d["value"]


func value(id: String, fallback: Variant = null) -> Variant:
	return values.get(id, fallback)


func set_value(id: String, v: Variant) -> void:
	values[id] = v
	changed.emit(id, v)


func save_file() -> bool:
	var out := []
	for d in defs:
		var e: Dictionary = d.duplicate()
		e["value"] = values.get(d["id"], d["value"])
		out.append(e)
	var f := FileAccess.open(PATH, FileAccess.WRITE)
	if f == null:
		return false
	f.store_string(JSON.stringify({"schemaVersion": 1, "values": out}, "  ") + "\n")
	return true


func _unhandled_input(event: InputEvent) -> void:
	if OS.is_debug_build() and event is InputEventKey and event.pressed and event.keycode == KEY_F2:
		toggle_panel()


func toggle_panel() -> void:
	if _panel:
		_panel.queue_free()
		_panel = null
		return
	_panel = PanelContainer.new()
	_panel.anchor_left = 1.0
	_panel.anchor_right = 1.0
	_panel.offset_left = -280
	_panel.offset_right = -8
	_panel.offset_top = 8
	var box := VBoxContainer.new()
	_panel.add_child(box)
	var title := Label.new()
	title.text = "Ajuste en vivo (F2)"
	box.add_child(title)
	for d in defs:
		var id: String = d["id"]
		var lbl := Label.new()
		var label_text: String = d.get("label", id)
		box.add_child(lbl)
		if typeof(d["value"]) == TYPE_BOOL:
			var c := CheckBox.new()
			c.button_pressed = values[id]
			lbl.text = label_text
			c.toggled.connect(func(on): set_value(id, on))
			box.add_child(c)
		else:
			var s := HSlider.new()
			s.min_value = d.get("min", 0)
			s.max_value = d.get("max", 1)
			s.step = d.get("step", (s.max_value - s.min_value) / 100.0)
			s.value = values[id]
			s.custom_minimum_size.x = 250
			lbl.text = "%s: %s" % [label_text, values[id]]
			s.value_changed.connect(func(v):
				set_value(id, v)
				lbl.text = "%s: %s" % [label_text, v])
			box.add_child(s)
	var save := Button.new()
	save.text = "Guardar en tuning.json"
	save.pressed.connect(func(): save.text = "Guardado" if save_file() else "No se pudo guardar")
	box.add_child(save)
	add_child(_panel)
