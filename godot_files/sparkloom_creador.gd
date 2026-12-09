## Creador de personajes mínimo para un SparkloomPersonaje: una fila por ranura con "<" ">" y un color, más la piel.
## Sparkloom lo monta en <nombre>_creador.tscn; úsalo tal cual para probar o como punto de partida de tu menú.
extends Control

@export var personaje_path: NodePath
@export var archivo_guardado := "user://personaje.png"   ## .png = tarjeta con retrato (SparkloomTarjeta); .json = solo datos

var personaje: SparkloomPersonaje


func _ready() -> void:
	personaje = get_node(personaje_path) as SparkloomPersonaje
	if personaje == null:
		push_error("SparkloomCreador: falta el SparkloomPersonaje")
		return
	if FileAccess.file_exists(archivo_guardado):
		if archivo_guardado.ends_with(".png"):
			personaje.cargar_tarjeta(archivo_guardado)
		else:
			var d = JSON.parse_string(FileAccess.get_file_as_string(archivo_guardado))
			if typeof(d) == TYPE_DICTIONARY:
				personaje.aplicar_estado(d)
	var caja := VBoxContainer.new()
	caja.position = Vector2(16, 16)
	add_child(caja)
	for ranura in personaje.ranuras():
		caja.add_child(_fila(ranura))
	caja.add_child(_fila_color("piel"))
	var guardar := Button.new()
	guardar.text = "Guardar"
	guardar.pressed.connect(_guardar)
	caja.add_child(guardar)


func _guardar() -> void:
	if archivo_guardado.ends_with(".png"):
		visible = false   # la UI no sale en el retrato (va en su propio SubViewport, pero por si acaso)
		await personaje.guardar_tarjeta(archivo_guardado)
		visible = true
	else:
		var f := FileAccess.open(archivo_guardado, FileAccess.WRITE)
		f.store_string(JSON.stringify(personaje.estado()))


func _fila(ranura: String) -> Control:
	var fila := HBoxContainer.new()
	var nombre := Label.new()
	nombre.custom_minimum_size.x = 110
	var actual := Label.new()
	actual.custom_minimum_size.x = 140
	actual.text = personaje.puesta(ranura) if personaje.puesta(ranura) != "" else "—"
	nombre.text = ranura.capitalize()
	var antes := Button.new()
	antes.text = "<"
	antes.pressed.connect(func(): actual.text = _o_guion(personaje.siguiente(ranura, -1)))
	var despues := Button.new()
	despues.text = ">"
	despues.pressed.connect(func(): actual.text = _o_guion(personaje.siguiente(ranura, 1)))
	var color := ColorPickerButton.new()
	color.custom_minimum_size = Vector2(32, 24)
	color.color = Color.WHITE
	color.color_changed.connect(func(c): personaje.tinte(ranura, c))
	# también cuando cambia desde fuera (código del juego, o un cuerpo entero que quita torso y piernas)
	personaje.cambiado.connect(func(r, id): if r == ranura: actual.text = _o_guion(id))
	for n in [nombre, antes, actual, despues, color]:
		fila.add_child(n)
	return fila


func _fila_color(ranura: String) -> Control:
	var fila := HBoxContainer.new()
	var nombre := Label.new()
	nombre.text = ranura.capitalize()
	nombre.custom_minimum_size.x = 110
	var color := ColorPickerButton.new()
	color.custom_minimum_size = Vector2(32, 24)
	color.color = Color.WHITE
	color.color_changed.connect(func(c): personaje.tinte(ranura, c))
	fila.add_child(nombre)
	fila.add_child(color)
	return fila


func _o_guion(id: String) -> String:
	return id if id != "" else "—"
