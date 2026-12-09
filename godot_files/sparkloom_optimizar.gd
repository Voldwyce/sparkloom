## Análisis y arreglos seguros de rendimiento de una escena 3D (lo lanza `sparkloom rendimiento`, sin ventana).
## godot --headless --path <proyecto> -s sparkloom_optimizar.gd -- <escena.tscn> <salida.json> [aplicar] [minimo_multimesh]
## Solo toca nodos de la propia escena (no los de escenas instanciadas dentro) y guarda una copia .bak antes.
extends SceneTree

const PEQUENO := 1.0     # m: lado mayor por debajo del cual un objeto se deja de dibujar a DIST_PEQUENO
const MEDIANO := 4.0
const DIST_PEQUENO := 40.0
const DIST_MEDIANO := 90.0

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


func _grupos(minimo: int) -> Dictionary:
	## mallas iguales (mismo recurso y materiales) colgando del mismo padre, sin hijos, script ni esqueleto
	var g := {}
	for mi in _mallas(raiz, []):
		if mi.mesh == null or not _propio(mi) or mi.get_child_count() > 0 or mi.get_script() != null:
			continue
		if mi.skin != null or str(mi.skeleton) not in ["", ".."]:
			continue
		var mats := []
		for s in mi.get_surface_override_material_count():
			mats.append(mi.get_surface_override_material(s))
		var clave := "%s|%s|%s|%s" % [mi.get_parent().get_path(), mi.mesh.get_rid().get_id(), mi.material_override, mats]
		if not g.has(clave):
			g[clave] = []
		g[clave].append(mi)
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
	for k in grupos:
		multimesh.append({"padre": str(raiz.get_path_to(grupos[k][0].get_parent())), "malla": grupos[k][0].mesh.resource_path,
			"copias": grupos[k].size(), "ejemplo": str(grupos[k][0].name)})
	var ocluders := _nodos(raiz, "OccluderInstance3D", []).size()
	var avisos := []
	if multimesh.size() > 0:
		avisos.append("%d grupos de objetos repetidos se pueden dibujar de una vez con MultiMesh" % multimesh.size())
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
			"grupos_multimesh": multimesh.size(), "sin_visibility_range": sin_rango.size()},
		"multimesh": multimesh, "sin_visibility_range": sin_rango.slice(0, 50),
		"luces_con_sombra": sombras.map(func(l): return str(raiz.get_path_to(l))), "texturas_grandes": texturas,
		"avisos": avisos}


func arreglar(minimo: int) -> Dictionary:
	var hecho := {"multimesh": 0, "objetos_juntados": 0, "visibility_range": 0}
	var grupos := _grupos(minimo)
	for k in grupos:
		var grupo: Array = grupos[k]
		var padre: Node3D = grupo[0].get_parent()
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = grupo[0].mesh
		mm.instance_count = grupo.size()
		for i in grupo.size():
			mm.set_instance_transform(i, grupo[i].transform)
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "%s_multimesh" % String(grupo[0].name).rstrip("0123456789_")
		mmi.multimesh = mm
		mmi.material_override = grupo[0].material_override
		mmi.cast_shadow = grupo[0].cast_shadow
		mmi.visibility_range_end = grupo[0].visibility_range_end
		padre.add_child(mmi)
		mmi.owner = raiz
		for mi in grupo:
			padre.remove_child(mi)
			mi.free()
		hecho["multimesh"] += 1
		hecho["objetos_juntados"] += grupo.size()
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
