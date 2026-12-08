## Luz de personaje que sigue a la cámara: los personajes siempre quedan bien iluminados (de frente, un poco desde
## arriba y de lado), mire donde mire la cámara y esté como esté el escenario. Idea vista en los estudios de
## personajes anime (luz de personaje aparte de la del mapa); implementación propia.
## Uso: añade un nodo SparkloomLuzPersonaje en la escena. Ilumina a los SparkloomPersonaje (grupo
## "sparkloom_personaje", también los que entren después) y a los nodos de `extra` (un VRM, por ejemplo).
## - solo_personajes: la luz no toca el escenario (usa una capa de render propia).
## - exclusiva: además, las demás luces dejan de iluminar a los personajes (aspecto de estudio; el escenario se
##   ilumina con su propia luz y los personajes solo con esta).
class_name SparkloomLuzPersonaje
extends DirectionalLight3D

@export_range(1, 20) var capa := 11            ## capa de render reservada para los personajes
@export_range(-89.0, 89.0) var desde_arriba := 25.0
@export_range(-180.0, 180.0) var desde_el_lado := 35.0   ## positivo: entra por la derecha del encuadre
@export var solo_personajes := true
@export var exclusiva := false
@export var extra: Array[NodePath] = []

var camara_forzada: Camera3D = null   ## para fotos con otra cámara (SparkloomTarjeta.retrato)
var _vistos := {}


func _ready() -> void:
	add_to_group("sparkloom_luz_personaje")
	if solo_personajes or exclusiva:
		light_cull_mask = _bit()
	get_tree().node_added.connect(_al_entrar)
	_aplicar_a_todos.call_deferred()


func _process(_delta: float) -> void:
	var cam := camara_forzada if camara_forzada else get_viewport().get_camera_3d()
	if cam == null:
		return
	var giro := Basis(Vector3.UP, deg_to_rad(desde_el_lado)) * Basis(Vector3.RIGHT, -deg_to_rad(desde_arriba))
	global_basis = cam.global_basis * giro


func _bit() -> int:
	return 1 << (capa - 1)


func _aplicar_a_todos() -> void:
	for p in get_tree().get_nodes_in_group("sparkloom_personaje"):
		_vigilar(p)
	for ruta in extra:
		var n := get_node_or_null(ruta)
		if n:
			_vigilar(n)
	if exclusiva:
		for l in _luces(get_tree().root):
			if l != self:
				l.light_cull_mask &= ~_bit()


func _al_entrar(n: Node) -> void:
	if n.is_in_group("sparkloom_personaje") or n.has_method("cargar_kit"):   # aún sin _ready: grupo vacío
		_vigilar.call_deferred(n)
	elif n is MeshInstance3D:
		for p in _vistos:   # prendas que se ponen después
			if is_instance_valid(p) and p.is_ancestor_of(n):
				_marcar(n)


func _vigilar(n: Node) -> void:
	_vistos[n] = true
	for mi in _mallas(n):
		_marcar(mi)


func _marcar(mi: MeshInstance3D) -> void:
	mi.layers = _bit() if exclusiva else (mi.layers | _bit())


func _mallas(n: Node) -> Array:
	var out: Array = []
	if n is MeshInstance3D:
		out.append(n)
	for c in n.get_children():
		out.append_array(_mallas(c))
	return out


func _luces(n: Node) -> Array:
	var out: Array = []
	if n is Light3D:
		out.append(n)
	for c in n.get_children():
		out.append_array(_luces(c))
	return out
