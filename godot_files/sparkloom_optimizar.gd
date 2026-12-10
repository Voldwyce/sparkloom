## Análisis y arreglos seguros de rendimiento de una escena 3D (lo lanza `sparkloom rendimiento`, sin ventana).
## godot --headless --path <proyecto> -s sparkloom_optimizar.gd -- <escena.tscn> <salida.json> [aplicar] [minimo_multimesh]
## Toca nodos de la propia escena y, de las escenas instanciadas dentro, solo las que son mallas quietas (un GLB de
## atrezo: sin scripts, cuerpos, luces ni animación), que se sustituyen enteras por MultiMesh. Guarda una copia .bak.
extends SceneTree

const PEQUENO := 1.0     # m: lado mayor por debajo del cual un objeto se deja de dibujar a DIST_PEQUENO
const MEDIANO := 4.0
const DIST_PEQUENO := 40.0
const DIST_MEDIANO := 90.0
const CELDA := 24.0      # m: los MultiMesh se parten en celdas para que sigan el recorte por cámara y el LOD

var raiz: Node


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() < 2:
		printerr("uso: -- <escena.tscn> <salida.json> [aplicar] [minimo_multimesh]")
		quit(2)
		return
	var ruta: String = args[0]
	var salida: String = args[1]
	var aplicar := args.size() > 2 and args[2] == "aplicar"
	var minimo := int(args[3]) if args.size() > 3 else 8
	var ps := load(ruta) as PackedScene
	if ps == null:
		printerr("no se pudo cargar ", ruta)
		quit(3)
		return
	raiz = ps.instantiate()
	root.add_child(raiz)
	var informe := analizar(minimo)
	if aplicar:
		informe["aplicado"] = arreglar(minimo)
		informe["despues"] = analizar(minimo).get("resumen", {})
		DirAccess.copy_absolute(ProjectSettings.globalize_path(ruta), ProjectSettings.globalize_path(ruta) + ".bak")
		var nueva := PackedScene.new()
		var err := nueva.pack(raiz)
		if err == OK:
			err = ResourceSaver.save(nueva, ruta)
		informe["guardado"] = err == OK
	var f := FileAccess.open(salida, FileAccess.WRITE)
	f.store_string(JSON.stringify(informe, "  "))
	f.close()
	quit(0)


func _propio(n: Node) -> bool:
	return n == raiz or n.owner == raiz


func _mallas(n: Node, out: Array) -> Array:
	if n is MeshInstance3D:
		out.append(n)
	for c in n.get_children():
		_mallas(c, out)
	return out


func _nodos(n: Node, clase: String, out: Array) -> Array:
	if n.is_class(clase):
		out.append(n)
	for c in n.get_children():
		_nodos(c, clase, out)
	return out


func _tris(m: Mesh) -> int:
	var t := 0
	for s in m.get_surface_count():
		var a := m.surface_get_arrays(s)
		var idx = a[Mesh.ARRAY_INDEX]
		t += (idx.size() if idx != null and idx.size() > 0 else a[Mesh.ARRAY_VERTEX].size()) / 3
	return t


func _lado(mi: MeshInstance3D) -> float:
	var aabb := mi.get_aabb()
	var s := mi.global_transform.basis.get_scale()
	return max(aabb.size.x * abs(s.x), max(aabb.size.y * abs(s.y), aabb.size.z * abs(s.z)))


func _mallas_quietas(n: Node) -> bool:
	## una escena instanciada que solo lleva mallas (Node3D y MeshInstance3D sin script ni esqueleto): atrezo
	if n.get_script() != null or not (n.get_class() in ["Node3D", "MeshInstance3D"]):
		return false
	if n is Node3D and not n.visible:
		return false
	if n is MeshInstance3D and (n.skin != null or str(n.skeleton) not in ["", ".."]):
		return false
	for c in n.get_children():
		if not _mallas_quietas(c):
			return false
	return true


func _instancias_de_atrezo() -> Array:
	var out := []
	for n in _nodos(raiz, "Node3D", []):
		if n != raiz and n.owner == raiz and n.scene_file_path != "" and _mallas_quietas(n):
			out.append(n)
	return out


func _candidatas() -> Array:
	## [malla, padre donde irá el MultiMesh, transformación respecto a ese padre, instancia a borrar o null]
	var out := []
	for mi in _mallas(raiz, []):
		if mi.mesh == null or not _propio(mi) or mi.get_child_count() > 0 or mi.get_script() != null:
			continue
		if mi.skin != null or str(mi.skeleton) not in ["", ".."] or mi.scene_file_path != "":
			continue
		out.append([mi, mi.get_parent(), mi.transform, null])
	for inst in _instancias_de_atrezo():
		var padre: Node3D = inst.get_parent()
		for mi in _mallas(inst, []):
			if mi.mesh != null and mi.visible:
				out.append([mi, padre, _relativa(mi, padre), inst])
	return out


func _relativa(n: Node3D, padre: Node) -> Transform3D:
	## transformación de n respecto a padre, subiendo a mano: el script corre antes de que la escena esté dentro
	## del árbol y global_transform devolvería solo la local (todo acababa en el origen)
	var t := n.transform
	var p := n.get_parent()
	while p != padre and p != null:
		if p is Node3D:
			t = p.transform * t
		p = p.get_parent()
	return t


func _clave(c: Array) -> String:
	var mi: MeshInstance3D = c[0]
	var t: Transform3D = c[2]
	var mats := []
	for s in mi.get_surface_override_material_count():
		mats.append(mi.get_surface_override_material(s))
	return "%s|%s|%s|%s|%s|%d,%d,%d" % [c[1].get_path(), mi.mesh.get_rid().get_id(), mi.material_override, mats,
		mi.cast_shadow, floori(t.origin.x / CELDA), floori(t.origin.y / CELDA), floori(t.origin.z / CELDA)]


func _grupos(minimo: int) -> Dictionary:
	## mallas iguales (mismo recurso, materiales y sombra) bajo el mismo padre y en la misma celda. Una instancia de
	## atrezo entra solo si todas sus mallas caben en algún grupo: así se puede borrar entera sin perder nada.
	var cands := _candidatas()
	var fuera := {}
	while true:
		var cuenta := {}
		for c in cands:
			if c[3] == null or not fuera.has(c[3]):
				var k := _clave(c)
				cuenta[k] = cuenta.get(k, 0) + 1
		var cambio := false
		for c in cands:
			if c[3] != null and not fuera.has(c[3]) and cuenta.get(_clave(c), 0) < minimo:
				fuera[c[3]] = true
				cambio = true
		if not cambio:
			break
	var g := {}
	for c in cands:
		if c[3] != null and fuera.has(c[3]):
			continue
		var k := _clave(c)
		if not g.has(k):
			g[k] = []
		g[k].append(c)
	var out := {}
	for k in g:
		if g[k].size() >= minimo:
			out[k] = g[k]
	return out


func analizar(minimo: int) -> Dictionary:
	var mallas := _mallas(raiz, [])
	var superficies := 0
	var tris := 0
	var materiales := {}
	var sin_rango := []
	var texturas := []
	var vistas := {}
	for mi in mallas:
		if mi.mesh == null or not mi.visible:
			continue
		superficies += mi.mesh.get_surface_count()
		if not vistas.has(mi.mesh):
			vistas[mi.mesh] = _tris(mi.mesh)
		tris += vistas[mi.mesh]
		for s in mi.mesh.get_surface_count():
			var mat = mi.get_active_material(s)
			if mat:
				materiales[mat] = true
				if mat is BaseMaterial3D and mat.albedo_texture:
					var sz: Vector2 = mat.albedo_texture.get_size()
					if max(sz.x, sz.y) > 2048 and not texturas.has(mat.albedo_texture.resource_path):
						texturas.append(mat.albedo_texture.resource_path)
		if _propio(mi) and mi.visibility_range_end == 0.0 and _lado(mi) < MEDIANO:
			sin_rango.append(str(raiz.get_path_to(mi)))
	var luces := _nodos(raiz, "Light3D", [])
	var sombras := luces.filter(func(l): return l.shadow_enabled and not (l is DirectionalLight3D))
	var grupos := _grupos(minimo)
	var multimesh := []
	var instancias := {}
	for k in grupos:
		var c0: Array = grupos[k][0]
		multimesh.append({"padre": str(raiz.get_path_to(c0[1])), "malla": c0[0].mesh.resource_path,
			"copias": grupos[k].size(), "ejemplo": str(raiz.get_path_to(c0[0]))})
		for c in grupos[k]:
			if c[3] != null:
				instancias[c[3]] = true
	var ocluders := _nodos(raiz, "OccluderInstance3D", []).size()
	var avisos := []
	if multimesh.size() > 0:
		avisos.append("%d grupos de objetos repetidos se pueden dibujar de una vez con MultiMesh (%d escenas de atrezo instanciadas)" % [multimesh.size(), instancias.size()])
	if sin_rango.size() > 0:
		avisos.append("%d objetos pequeños se dibujan a cualquier distancia (sin visibility_range)" % sin_rango.size())
	if ocluders == 0 and mallas.size() > 50:
		avisos.append("sin OccluderInstance3D: en interiores o ciudades, añade uno y pulsa 'Bake Occluders' en el editor")
	if sombras.size() > 4:
		avisos.append("%d luces puntuales/foco con sombra: cuestan mucho; deja sombra solo en las importantes" % sombras.size())
	if superficies > 2000:
		avisos.append("%d superficies (≈ llamadas de dibujo): junta mallas estáticas o usa MultiMesh" % superficies)
	if texturas.size() > 0:
		avisos.append("%d texturas de más de 2048 px" % texturas.size())
	return {"escena": raiz.scene_file_path,
		"resumen": {"mallas": mallas.size(), "superficies": superficies, "triangulos": tris, "materiales": materiales.size(),
			"luces": luces.size(), "luces_con_sombra": sombras.size(), "oclusores": ocluders,
			"grupos_multimesh": multimesh.size(), "instancias_de_atrezo": instancias.size(),
			"sin_visibility_range": sin_rango.size()},
		"multimesh": multimesh, "sin_visibility_range": sin_rango.slice(0, 50),
		"luces_con_sombra": sombras.map(func(l): return str(raiz.get_path_to(l))), "texturas_grandes": texturas,
		"avisos": avisos}


func _malla_con_materiales(mi: MeshInstance3D) -> Mesh:
	## MultiMeshInstance3D no tiene materiales por superficie: se ponen en una copia de la malla
	var hay := false
	for s in mi.get_surface_override_material_count():
		hay = hay or mi.get_surface_override_material(s) != null
	if not hay:
		return mi.mesh
	var m: Mesh = mi.mesh.duplicate()
	for s in mi.get_surface_override_material_count():
		if mi.get_surface_override_material(s) != null:
			m.surface_set_material(s, mi.get_surface_override_material(s))
	return m


func _buffer(ts: Array) -> PackedFloat32Array:
	## formato de MultiMesh TRANSFORM_3D: 12 floats por instancia, la matriz 3x4 fila a fila
	var b := PackedFloat32Array()
	b.resize(ts.size() * 12)
	for i in ts.size():
		var t: Transform3D = ts[i]
		var f := [t.basis.x.x, t.basis.y.x, t.basis.z.x, t.origin.x,
			t.basis.x.y, t.basis.y.y, t.basis.z.y, t.origin.y,
			t.basis.x.z, t.basis.y.z, t.basis.z.z, t.origin.z]
		for j in 12:
			b[i * 12 + j] = f[j]
	return b


func arreglar(minimo: int) -> Dictionary:
	var hecho := {"multimesh": 0, "objetos_juntados": 0, "instancias_sustituidas": 0, "visibility_range": 0}
	var grupos := _grupos(minimo)
	var borrar := {}
	for k in grupos:
		var grupo: Array = grupos[k]
		var mi0: MeshInstance3D = grupo[0][0]
		var padre: Node3D = grupo[0][1]
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = _malla_con_materiales(mi0)
		mm.instance_count = grupo.size()
		# Sin ventana (--headless) el servidor de dibujo es de mentira y set_instance_transform no guarda nada: la
		# escena se guardaba sin transformaciones y los objetos desaparecían. El buffer asignado sí se guarda.
		mm.buffer = _buffer(grupo.map(func(c): return c[2]))
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "%s_multimesh" % String(mi0.name).rstrip("0123456789_")
		mmi.multimesh = mm
		mmi.material_override = mi0.material_override
		mmi.cast_shadow = mi0.cast_shadow
		mmi.visibility_range_end = mi0.visibility_range_end
		padre.add_child(mmi, true)
		mmi.owner = raiz
		for c in grupo:
			if c[3] == null:
				c[0].get_parent().remove_child(c[0])
				c[0].free()
			else:
				borrar[c[3]] = true
		hecho["multimesh"] += 1
		hecho["objetos_juntados"] += grupo.size()
	for inst in borrar:
		inst.get_parent().remove_child(inst)
		inst.free()
	hecho["instancias_sustituidas"] = borrar.size()
	for mi in _mallas(raiz, []):
		if mi.mesh == null or not _propio(mi) or mi.visibility_range_end != 0.0:
			continue
		var lado := _lado(mi)
		if lado < PEQUENO:
			mi.visibility_range_end = DIST_PEQUENO
		elif lado < MEDIANO:
			mi.visibility_range_end = DIST_MEDIANO
		else:
			continue
		mi.visibility_range_end_margin = mi.visibility_range_end * 0.1
		mi.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_SELF
		hecho["visibility_range"] += 1
	return hecho
