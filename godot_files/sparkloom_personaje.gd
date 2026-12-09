## Personaje modular de Sparkloom: un esqueleto, el cuerpo por zonas y prendas que se cambian en el juego.
## Uso: añade un nodo SparkloomPersonaje, pon `kit_path` (el <nombre>_kit.json que genera `sparkloom personaje`)
## y llama a poner("camiseta"), quitar("torso"), tinte("pelo", Color.RED). `estado()` / `aplicar_estado()` para guardar,
## o `await guardar_tarjeta("user://ana.png")` / `cargar_tarjeta(...)` para un PNG con el retrato (SparkloomTarjeta).
## Las prendas declaran qué zonas del cuerpo tapan: esas zonas se ocultan para que la piel no atraviese la tela.
class_name SparkloomPersonaje
extends Node3D

signal cambiado(ranura: String, id: String)

@export_file("*.json") var kit_path := ""
@export var puestas_al_inicio: PackedStringArray = []

var kit: Dictionary = {}
var base: Node3D
var skeleton: Skeleton3D
var _dir := ""
var _puestas := {}   # ranura -> {"id": String, "nodos": Array[MeshInstance3D]}
var _tintes := {}    # ranura -> Color
var _bloques_ajenos := {}   # bloques de tarjeta de otros sistemas: se conservan al guardar


func _ready() -> void:
	add_to_group("sparkloom_personaje")   # para SparkloomLuzPersonaje
	if kit_path != "":
		cargar_kit(kit_path)
		for id in puestas_al_inicio:
			poner(id)


func cargar_kit(ruta: String) -> bool:
	var txt := FileAccess.get_file_as_string(ruta)
	var datos = JSON.parse_string(txt)
	if typeof(datos) != TYPE_DICTIONARY:
		push_error("SparkloomPersonaje: kit no válido: %s" % ruta)
		return false
	kit = datos
	_dir = ruta.get_base_dir()
	if base:
		base.queue_free()
	_puestas.clear()
	base = (load(_dir.path_join(kit["base"])) as PackedScene).instantiate()
	add_child(base)
	skeleton = _buscar_skeleton(base)
	if skeleton == null:
		push_error("SparkloomPersonaje: la base no tiene Skeleton3D")
		return false
	_suavizar_recorte(_buscar_mallas(base))
	_actualizar_zonas()
	return true


## Prendas del kit (todas o las de una ranura: pelo, torso, piernas, calzado, cuerpo_entero, manos, cabeza, accesorio).
func prendas(ranura := "") -> Array:
	return kit.get("prendas", []).filter(func(p): return ranura == "" or p["ranura"] == ranura)


func ranuras() -> PackedStringArray:
	var out := PackedStringArray()
	for p in kit.get("prendas", []):
		if not out.has(p["ranura"]):
			out.append(p["ranura"])
	return out


func puesta(ranura: String) -> String:
	return _puestas.get(ranura, {}).get("id", "")


func poner(id: String) -> bool:
	var item: Dictionary = {}
	for p in kit.get("prendas", []):
		if p["id"] == id:
			item = p
	if item.is_empty() or skeleton == null:
		push_warning("SparkloomPersonaje: no hay prenda '%s'" % id)
		return false
	var ranura: String = item["ranura"]
	quitar(ranura)
	if ranura == "cuerpo_entero":  # un mono o vestido ocupa torso y piernas
		quitar("torso")
		quitar("piernas")
	elif ranura in ["torso", "piernas"]:
		quitar("cuerpo_entero")
	var escena: Node = (load(_dir.path_join(item["archivo"])) as PackedScene).instantiate()
	var nodos: Array = []
	for mi in _buscar_mallas(escena):
		mi.get_parent().remove_child(mi)
		mi.owner = null
		skeleton.add_child(mi)
		mi.skeleton = mi.get_path_to(skeleton)
		mi.set_meta("sparkloom_ranura", ranura)
		nodos.append(mi)
	escena.free()
	_suavizar_recorte(nodos)
	_puestas[ranura] = {"id": id, "nodos": nodos, "tapa": item.get("tapa", []), "oculta": item.get("oculta", [])}
	if _tintes.has(ranura):
		_aplicar_tinte(nodos, _tintes[ranura])
	_actualizar_zonas()
	cambiado.emit(ranura, id)
	return true


func quitar(ranura: String) -> void:
	if not _puestas.has(ranura):
		return
	for mi in _puestas[ranura]["nodos"]:
		if is_instance_valid(mi):
			mi.queue_free()
	_puestas.erase(ranura)
	_actualizar_zonas()
	cambiado.emit(ranura, "")


## Siguiente prenda de una ranura (para botones de "<" ">" en un creador de personajes). Con vacio=true, incluye "nada".
func siguiente(ranura: String, paso := 1, vacio := true) -> String:
	var ids: Array = prendas(ranura).map(func(p): return p["id"])
	if vacio:
		ids.push_front("")
	if ids.is_empty():
		return ""
	var i := ids.find(puesta(ranura))
	var nuevo: String = ids[posmod(i + paso, ids.size())]
	if nuevo == "":
		quitar(ranura)
	else:
		poner(nuevo)
	return nuevo


## Color de una ranura (pelo, torso...) o de la piel ("piel"). Multiplica el color de la textura.
func tinte(ranura: String, color: Color) -> void:
	_tintes[ranura] = color
	if ranura == "piel":
		_aplicar_tinte(_mallas_cuerpo(), color)
	elif _puestas.has(ranura):
		_aplicar_tinte(_puestas[ranura]["nodos"], color)


func estado() -> Dictionary:
	var puestas := {}
	for r in _puestas:
		puestas[r] = _puestas[r]["id"]
	var tintes := {}
	for r in _tintes:
		tintes[r] = (_tintes[r] as Color).to_html()
	return {"puestas": puestas, "tintes": tintes}


func aplicar_estado(d: Dictionary) -> void:
	for r in _puestas.keys():
		quitar(r)
	for r in d.get("tintes", {}):
		_tintes[r] = Color.html(d["tintes"][r])
	for r in d.get("puestas", {}):
		poner(d["puestas"][r])
	if _tintes.has("piel"):
		tinte("piel", _tintes["piel"])


## Tarjeta PNG (SparkloomTarjeta): el retrato con el estado dentro. Sin imagen, hace la foto sola.
## Los bloques que no son nuestros (de otros sistemas) se conservan al volver a guardar.
func guardar_tarjeta(ruta: String, imagen: Image = null) -> Error:
	if imagen == null:
		imagen = await SparkloomTarjeta.retrato(self)
	var bloques := _bloques_ajenos.duplicate(true)
	var est := estado()
	bloques["kit"] = {"version": 1, "nombre": kit.get("nombre", "")}
	bloques["ropa"] = {"version": 1, "puestas": est["puestas"]}
	var tintes := {}
	for r in _tintes:
		tintes[r] = "#" + (_tintes[r] as Color).to_html(false)
	bloques["colores"] = {"version": 1, "tintes": tintes}
	return SparkloomTarjeta.guardar(ruta, imagen, bloques)


## Carga una tarjeta. Prendas que no están en este kit o en otra ranura y colores mal escritos se saltan con aviso.
## `solo`: ["ropa"] o ["colores"] para cargar una parte. Devuelve los avisos ([] si todo fue bien).
func cargar_tarjeta(ruta: String, solo: PackedStringArray = []) -> PackedStringArray:
	var avisos := PackedStringArray()
	var datos := SparkloomTarjeta.cargar(ruta)
	if datos.is_empty():
		avisos.append("%s no lleva tarjeta de personaje" % ruta)
		return avisos
	var b: Dictionary = datos.get("bloques", {})
	_bloques_ajenos = {}
	for k in b:
		if not k in ["kit", "ropa", "colores"]:
			_bloques_ajenos[k] = b[k]
	var de_kit: String = b.get("kit", {}).get("nombre", "")
	if de_kit != "" and de_kit != kit.get("nombre", ""):
		avisos.append("la tarjeta es del kit '%s'" % de_kit)
	var d := {"puestas": {}, "tintes": {}}
	if solo.is_empty() or solo.has("ropa"):
		for ranura in b.get("ropa", {}).get("puestas", {}):
			var id: String = b["ropa"]["puestas"][ranura]
			var item := prendas().filter(func(p): return p["id"] == id)
			if item.is_empty():
				avisos.append("prenda '%s' no está en el kit" % id)
			else:
				d["puestas"][item[0]["ranura"]] = id
	else:
		d["puestas"] = estado()["puestas"]
	var tintes: Dictionary = b.get("colores", {}).get("tintes", {}) if solo.is_empty() or solo.has("colores") \
		else estado()["tintes"]
	for r in tintes:
		if typeof(tintes[r]) == TYPE_STRING and Color.html_is_valid(tintes[r]):
			d["tintes"][r] = tintes[r]
		else:
			avisos.append("color de '%s' no válido" % r)
	aplicar_estado(d)
	for a in avisos:
		push_warning("SparkloomPersonaje: " + a)
	return avisos


func zonas_ocultas() -> PackedStringArray:
	var out := PackedStringArray()
	for r in _puestas:
		for z in _puestas[r]["tapa"]:
			if not out.has(z):
				out.append(z)
	return out


## El cuerpo va partido en mallas: cuerpo_<zona> y, con ropa de MakeHuman, cuerpo_<zona>_rNN (la piel exacta que
## tapa cada prenda). Una prenda oculta zonas enteras ("tapa") o mallas sueltas ("oculta").
func _actualizar_zonas() -> void:
	var zonas := zonas_ocultas()
	var mallas := {}
	for r in _puestas:
		for n in _puestas[r].get("oculta", []):
			mallas[n] = true
	for mi in _mallas_cuerpo():
		var nombre := String(mi.name)
		var resto := nombre.trim_prefix("cuerpo_")
		mi.visible = not (mallas.has(nombre) or zonas.has(resto) or zonas.has(resto.get_slice("_r", 0)))


func _mallas_cuerpo() -> Array:
	if base == null:
		return []
	return _buscar_mallas(base).filter(func(m): return String(m.name).begins_with("cuerpo_"))


func _aplicar_tinte(nodos: Array, color: Color) -> void:
	for mi in nodos:
		if not is_instance_valid(mi) or mi.mesh == null:
			continue
		for s in mi.mesh.get_surface_count():
			var mat = mi.get_active_material(s)
			if mat is BaseMaterial3D:
				var copia: BaseMaterial3D = mat.duplicate()
				copia.albedo_color = color
				mi.set_surface_override_material(s, copia)
			elif mat is ShaderMaterial:
				var c2: ShaderMaterial = mat.duplicate()
				c2.set_shader_parameter("albedo", color)
				mi.set_surface_override_material(s, c2)


## Pelo, pestañas y cejas llegan con recorte de alfa (MASK): con MSAA, alpha to coverage suaviza los bordes.
func _suavizar_recorte(nodos: Array) -> void:
	for mi in nodos:
		if not is_instance_valid(mi) or mi.mesh == null:
			continue
		for s in mi.mesh.get_surface_count():
			var mat = mi.mesh.surface_get_material(s)
			if mat is BaseMaterial3D and mat.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR:
				mat.alpha_antialiasing_mode = BaseMaterial3D.ALPHA_ANTIALIASING_ALPHA_TO_COVERAGE


func _buscar_skeleton(n: Node) -> Skeleton3D:
	if n is Skeleton3D:
		return n
	for c in n.get_children():
		var s := _buscar_skeleton(c)
		if s:
			return s
	return null


func _buscar_mallas(n: Node) -> Array:
	var out: Array = []
	if n is MeshInstance3D:
		out.append(n)
	for c in n.get_children():
		out.append_array(_buscar_mallas(c))
	return out
