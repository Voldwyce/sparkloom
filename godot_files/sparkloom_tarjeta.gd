## Tarjetas de personaje de Sparkloom: un PNG normal (el retrato) con un JSON por bloques dentro (chunk iTXt con
## clave "sparkloom"). Genérico: sirve para el kit modular (SparkloomPersonaje), para un VRM o para lo que sea;
## cada sistema guarda su propio bloque ({"version": n, ...}) y respeta los que no conoce.
## Bloque "vrm": {"version": 1, "modelo": ruta, "sha256", "expresion": preset de VRM 1.0 (happy, aa, blink...)}.
## Solo apunta al modelo: miniatura, autores y licencia se leen del .vrm (VRMC_vrm.meta), no se copian aquí.
## El mismo formato lo leen y escriben `sparkloom personaje tarjeta` y sparkloom/tarjeta.py.
##   SparkloomTarjeta.guardar("user://ana.png", imagen, {"ropa": {"version": 1, "puestas": {...}}})
##   var datos := SparkloomTarjeta.cargar("user://ana.png")   # {} si no lleva tarjeta
##   var img := await SparkloomTarjeta.retrato(nodo_3d)        # foto 3/4 de rodillas arriba, 504x704
class_name SparkloomTarjeta
extends RefCounted

const CLAVE := "sparkloom"
const FORMATO := "sparkloom-personaje"
const VERSION := 1
const FIRMA := [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]

static var _crc_tabla: PackedInt64Array = []


static func nueva(bloques: Dictionary) -> Dictionary:
	return {"formato": FORMATO, "version": VERSION, "bloques": bloques}


## Guarda el retrato con los bloques dentro. `bloques` = {"nombre_bloque": {"version": 1, ...}}.
static func guardar(ruta: String, imagen: Image, bloques: Dictionary) -> Error:
	var png := escribir_bytes(imagen.save_png_to_buffer(), nueva(bloques))
	var f := FileAccess.open(ruta, FileAccess.WRITE)
	if f == null:
		return FileAccess.get_open_error()
	f.store_buffer(png)
	return OK


## La tarjeta entera ({"formato", "version", "bloques"}) o {} si el archivo no lleva una.
static func cargar(ruta: String) -> Dictionary:
	if not FileAccess.file_exists(ruta):
		return {}
	return leer_bytes(FileAccess.get_file_as_bytes(ruta))


static func imagen(ruta: String) -> Image:
	var img := Image.new()
	img.load_png_from_buffer(FileAccess.get_file_as_bytes(ruta))
	return img


static func escribir_bytes(png: PackedByteArray, datos: Dictionary) -> PackedByteArray:
	var texto := JSON.stringify(datos).to_utf8_buffer()
	var itxt := CLAVE.to_ascii_buffer()
	itxt.append_array(PackedByteArray([0, 0, 0, 0, 0]))   # \0, sin comprimir, método 0, idioma \0, traducción \0
	itxt.append_array(texto)
	var out := PackedByteArray(FIRMA)
	for c in _chunks(png):
		if c["tipo"] == "iTXt" and _clave_itxt(c["datos"]) == CLAVE:
			continue
		if c["tipo"] == "IEND":
			out.append_array(_chunk("iTXt", itxt))
		out.append_array(_chunk(c["tipo"], c["datos"]))
	return out


static func leer_bytes(png: PackedByteArray) -> Dictionary:
	for c in _chunks(png):
		if c["tipo"] != "iTXt" or _clave_itxt(c["datos"]) != CLAVE:
			continue
		var d: PackedByteArray = c["datos"]
		var i := CLAVE.length() + 1
		var comprimido := d[i]
		i += 2
		for _n in 2:   # idioma y clave traducida, terminados en \0
			while i < d.size() and d[i] != 0:
				i += 1
			i += 1
		var cuerpo := d.slice(i)
		if comprimido:
			cuerpo = cuerpo.decompress_dynamic(-1, FileAccess.COMPRESSION_DEFLATE)
		var datos = JSON.parse_string(cuerpo.get_string_from_utf8())
		if typeof(datos) == TYPE_DICTIONARY and datos.get("formato", "") == FORMATO:
			return datos
		push_warning("SparkloomTarjeta: la tarjeta no es de personaje o tiene el JSON roto")
		return {}
	return {}


## Foto de tarjeta de un personaje: SubViewport temporal que comparte el mundo, cámara en tres cuartos encuadrando
## de las rodillas a la cabeza. Si hay una SparkloomLuzPersonaje, la luz sigue a esta cámara durante la foto.
static func retrato(objetivo: Node3D, ancho := 504, alto := 704, angulo := 25.0) -> Image:
	var caja := _caja(objetivo)
	if caja.size == Vector3.ZERO:
		return null
	var vp := SubViewport.new()
	vp.size = Vector2i(ancho, alto)
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.msaa_3d = Viewport.MSAA_4X
	var cam := Camera3D.new()
	cam.fov = 30.0
	vp.add_child(cam)
	objetivo.add_child(vp)
	var alto_vis := caja.size.y * 0.68
	var mira := Vector3(caja.get_center().x, caja.end.y + caja.size.y * 0.03 - alto_vis / 2.0, caja.get_center().z)
	var dist := (alto_vis / 2.0) / tan(deg_to_rad(cam.fov) / 2.0)
	var frente := objetivo.global_basis.z.normalized()   # los kits miran a +Z en Godot
	var dir := frente.rotated(Vector3.UP, deg_to_rad(angulo))
	cam.current = true
	cam.global_position = mira + dir * dist + Vector3.UP * caja.size.y * 0.02
	cam.look_at(mira, Vector3.UP)
	var luces := objetivo.get_tree().get_nodes_in_group("sparkloom_luz_personaje")
	for l in luces:
		l.camara_forzada = cam
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	var img := vp.get_texture().get_image()
	for l in luces:
		l.camara_forzada = null
	vp.queue_free()
	return img


static func _caja(n: Node) -> AABB:
	var caja := AABB()
	var primera := true
	for mi in _mallas(n):
		if not mi.visible:
			continue
		var b: AABB = mi.global_transform * mi.get_aabb()
		caja = b if primera else caja.merge(b)
		primera = false
	return caja


static func _mallas(n: Node) -> Array:
	var out: Array = []
	if n is MeshInstance3D:
		out.append(n)
	for c in n.get_children():
		out.append_array(_mallas(c))
	return out


static func _chunks(png: PackedByteArray) -> Array:
	var out: Array = []
	if png.size() < 8 or png.slice(0, 8) != PackedByteArray(FIRMA):
		return out
	var i := 8
	while i + 8 <= png.size():
		var n := (png[i] << 24) | (png[i + 1] << 16) | (png[i + 2] << 8) | png[i + 3]
		var tipo := png.slice(i + 4, i + 8).get_string_from_ascii()
		out.append({"tipo": tipo, "datos": png.slice(i + 8, i + 8 + n)})
		i += 12 + n
		if tipo == "IEND":
			break
	return out


static func _clave_itxt(d: PackedByteArray) -> String:
	var fin := d.find(0)
	return d.slice(0, fin).get_string_from_ascii() if fin > 0 else ""


static func _chunk(tipo: String, datos: PackedByteArray) -> PackedByteArray:
	var t := tipo.to_ascii_buffer()
	var out := PackedByteArray()
	out.append_array(_u32(datos.size()))
	out.append_array(t)
	out.append_array(datos)
	var todo := t.duplicate()
	todo.append_array(datos)
	out.append_array(_u32(_crc32(todo)))
	return out


static func _u32(v: int) -> PackedByteArray:
	return PackedByteArray([(v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF])


static func _crc32(d: PackedByteArray) -> int:
	if _crc_tabla.is_empty():
		_crc_tabla.resize(256)
		for n in 256:
			var c := n
			for _k in 8:
				c = (0xEDB88320 ^ (c >> 1)) if (c & 1) else (c >> 1)
			_crc_tabla[n] = c
	var crc := 0xFFFFFFFF
	for b in d:
		crc = _crc_tabla[(crc ^ b) & 0xFF] ^ (crc >> 8)
	return crc ^ 0xFFFFFFFF
