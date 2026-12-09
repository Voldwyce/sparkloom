"""Materiales reales en un modelo generado: cambia la textura inventada por la IA en las zonas que digas (madera,
metal, piedra...) por un material PBR de biblioteca (ambientCG, Poly Haven, Material Maker, `sparkloom material`) y
lo hornea todo en una sola textura con las UV del modelo, lista para el motor.

El material se proyecta en caja (sin depender de las UV, que en mallas generadas suelen ser malas) y a escala real
(metros por repetición), así no se estira y casa entre assets. Si la textura tiene veta (madera), cada pieza suelta
se proyecta con la veta a lo largo de su eje largo: patas en vertical, tablero y cantos a lo largo.

Args JSON: {"input": glb, "out": glb, "res": 2048, "uv_nuevo": false,
            "zonas": [{"slot": "Material.001" | "0" | "*", "carpeta": ruta, "escala": 1.0, "tinte": [r,g,b],
                       "veta": "x" | "y" | null (hacia dónde corre la veta en la imagen; null = caja)}]}"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh  # noqa: E402
import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402

UV_VETA = "sparkloom_veta"

CLAVES = {
    "color": ("_color", "basecolor", "base_color", "albedo", "_diff", "_col.", "_col_", "diffuse"),
    "normal_gl": ("normalgl", "nor_gl", "normal_gl", "_normal_opengl"),
    "normal_dx": ("normaldx", "nor_dx", "normal_dx", "_normal"),
    "rugosidad": ("rough",),
    "metal": ("metal",),
    "ao": ("ambientocclusion", "_ao.", "_ao_", "occlusion"),
}
EXTS = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr")


def mapas(carpeta: str) -> dict:
    """Encuentra cada mapa por su nombre (convenciones de ambientCG, Poly Haven y Sparkloom)."""
    archivos = []
    for raiz_, _, fs in os.walk(carpeta):
        archivos += [os.path.join(raiz_, f) for f in fs if f.lower().endswith(EXTS)]
    out = {}
    for tipo, claves in CLAVES.items():
        hit = [f for f in archivos if any(k in os.path.basename(f).lower() for k in claves)]
        if tipo == "normal_dx":
            hit = [f for f in hit if f not in out.values() and "gl" not in os.path.basename(f).lower()]
        if hit:
            out[tipo] = sorted(hit, key=len)[0]
    if "color" not in out:
        raise RuntimeError(f"No encuentro el mapa de color en {carpeta}")
    return out


def _img(nodes, ruta, color: bool):
    n = nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(ruta, check_existing=True)
    n.image.colorspace_settings.name = "sRGB" if color else "Non-Color"
    n.projection = "BOX"
    n.projection_blend = 0.25
    return n


def material_caja(nombre: str, zona: dict) -> bpy.types.Material:
    m = mapas(zona["carpeta"])
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    mapping = nodes.new("ShaderNodeMapping")
    veta = zona.get("veta")
    if veta:   # UV propias (uv_veta): ya van en metros y con la veta a lo largo de cada pieza
        e = 1.0 / max(float(zona.get("escala", 1.0)), 1e-3)
        uv = nodes.new("ShaderNodeUVMap")
        uv.uv_map = UV_VETA
        mapping.inputs["Scale"].default_value = (e, e, 1.0)
        if veta == "y":   # la veta de la imagen va en vertical: se gira 90° para que siga la u
            mapping.inputs["Rotation"].default_value = (0.0, 0.0, 1.5707963)
        links.new(uv.outputs["UV"], mapping.inputs["Vector"])
    else:
        coord = nodes.new("ShaderNodeTexCoord")
        e = 1.0 / max(float(zona.get("escala", 1.0)), 1e-3)
        mapping.inputs["Scale"].default_value = (e, e, e)
        links.new(coord.outputs["Object"], mapping.inputs["Vector"])

    def con_coord(n):
        links.new(mapping.outputs["Vector"], n.inputs["Vector"])
        if veta:
            n.projection = "FLAT"
        return n
    col = con_coord(_img(nodes, m["color"], True))
    salida_color = col.outputs["Color"]
    if zona.get("tinte"):
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        links.new(salida_color, mix.inputs[6])
        mix.inputs[7].default_value = (*zona["tinte"][:3], 1.0)
        salida_color = mix.outputs[2]
    if "ao" in m:
        ao = con_coord(_img(nodes, m["ao"], False))
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 0.6
        links.new(salida_color, mix.inputs[6])
        links.new(ao.outputs["Color"], mix.inputs[7])
        salida_color = mix.outputs[2]
    links.new(salida_color, bsdf.inputs["Base Color"])
    if "rugosidad" in m:
        links.new(con_coord(_img(nodes, m["rugosidad"], False)).outputs["Color"], bsdf.inputs["Roughness"])
    if "metal" in m:
        links.new(con_coord(_img(nodes, m["metal"], False)).outputs["Color"], bsdf.inputs["Metallic"])
    nor = m.get("normal_gl") or m.get("normal_dx")
    if nor:
        n = con_coord(_img(nodes, nor, False))
        nmap = nodes.new("ShaderNodeNormalMap")
        salida = n.outputs["Color"]
        if "normal_gl" not in m:   # DirectX: el verde va al revés
            sep = nodes.new("ShaderNodeSeparateColor")
            inv = nodes.new("ShaderNodeMath")
            inv.operation = "SUBTRACT"
            inv.inputs[0].default_value = 1.0
            comb = nodes.new("ShaderNodeCombineColor")
            links.new(salida, sep.inputs["Color"])
            links.new(sep.outputs["Red"], comb.inputs["Red"])
            links.new(sep.outputs["Green"], inv.inputs[1])
            links.new(inv.outputs[0], comb.inputs["Green"])
            links.new(sep.outputs["Blue"], comb.inputs["Blue"])
            salida = comb.outputs["Color"]
        links.new(salida, nmap.inputs["Color"])
        links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def uv_veta(o) -> int:
    """Capa UV en metros (espacio del objeto) con la veta a lo largo de cada pieza suelta: cada cara se proyecta
    sobre el plano de su eje dominante y la u sigue el eje más largo de su pieza que quepa en ese plano.
    Devuelve el número de piezas."""
    m = o.data
    if m.uv_layers.get(UV_VETA):
        m.uv_layers.remove(m.uv_layers[UV_VETA])
    capa = m.uv_layers.new(name=UV_VETA, do_init=False)
    bm = bmesh.new()
    bm.from_mesh(m)
    bm.faces.ensure_lookup_table()
    uvl = bm.loops.layers.uv[UV_VETA]
    vistas, piezas = set(), 0
    for f0 in bm.faces:
        if f0.index in vistas:
            continue
        piezas += 1
        pila, pieza = [f0], []
        vistas.add(f0.index)
        while pila:   # caras unidas por aristas = una pieza (pata, tablero...)
            f = pila.pop()
            pieza.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g.index not in vistas:
                        vistas.add(g.index)
                        pila.append(g)
        cos = [v.co for f in pieza for v in f.verts]
        dims = [max(c[i] for c in cos) - min(c[i] for c in cos) for i in range(3)]
        orden = sorted(range(3), key=lambda i: -dims[i])   # ejes de la pieza, de más largo a más corto
        for f in pieza:
            n = f.normal
            eje_n = max(range(3), key=lambda i: abs(n[i]))
            plano = [i for i in orden if i != eje_n]
            u_eje, v_eje = plano[0], plano[1]
            for lp in f.loops:
                lp[uvl].uv = (lp.vert.co[u_eje], lp.vert.co[v_eje])
    bm.to_mesh(m)
    bm.free()
    return piezas


def densidad(objs, res: int) -> int:
    """Píxeles por metro que tendrá la textura horneada con las UV del modelo (media por área)."""
    area3d = area_uv = 0.0
    for o in objs:
        m = o.data
        uv = m.uv_layers.active
        if uv is None:
            continue
        sx = o.matrix_world.to_scale()
        esc = abs(sx.x * sx.y * sx.z) ** (2.0 / 3.0)
        for p in m.polygons:
            area3d += p.area * esc
            pts = [uv.data[i].uv for i in p.loop_indices]
            area_uv += abs(sum(pts[i].x * pts[i - 1].y - pts[i - 1].x * pts[i].y for i in range(len(pts)))) / 2
    if area3d <= 0 or area_uv <= 0:
        return 0
    return int(res * (area_uv / area3d) ** 0.5)


def _slot_coincide(i: int, mat, sel: str) -> bool:
    return sel == "*" or sel == str(i) or (mat is not None and mat.name == sel) or \
        (mat is not None and mat.name.lower().startswith(sel.lower()))


def hornear(objs, res: int, nombre: str):
    """Hornea color, rugosidad y normal de todos los materiales a una textura por tipo con las UV del modelo."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 8
    scene.cycles.device = "CPU"
    imgs = {}
    for tipo, color in (("color", True), ("rugosidad", False), ("normal", False)):
        im = bpy.data.images.new(f"{nombre}_{tipo}", res, res, alpha=False)
        im.colorspace_settings.name = "sRGB" if color else "Non-Color"
        imgs[tipo] = im
    nodos_activos = {}
    for o in objs:
        for slot in o.material_slots:
            if slot.material and slot.material.name not in nodos_activos:
                slot.material.use_nodes = True
                n = slot.material.node_tree.nodes.new("ShaderNodeTexImage")
                nodos_activos[slot.material.name] = n
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bake = scene.render.bake
    bake.margin = 8
    bake.use_selected_to_active = False
    for tipo, tipo_bake in (("color", "DIFFUSE"), ("rugosidad", "ROUGHNESS"), ("normal", "NORMAL")):
        for mat_n, n in nodos_activos.items():
            n.image = imgs[tipo]
            mt = bpy.data.materials[mat_n].node_tree
            mt.nodes.active = n
        if tipo_bake == "DIFFUSE":
            bake.use_pass_direct = False
            bake.use_pass_indirect = False
            bake.use_pass_color = True
        bpy.ops.object.bake(type=tipo_bake)
    for mat_n, n in nodos_activos.items():
        bpy.data.materials[mat_n].node_tree.nodes.remove(n)
    return imgs


def material_final(nombre: str, imgs: dict):
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    t = {}
    for tipo, im in imgs.items():
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = im
        t[tipo] = n
    nt.links.new(t["color"].outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(t["rugosidad"].outputs["Color"], bsdf.inputs["Roughness"])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(t["normal"].outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def run(a: dict) -> dict:
    fc.reset_scene()
    fc.import_any(a["input"])
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and "colonly" not in o.name.lower()]
    if not objs:
        raise RuntimeError("el modelo no tiene mallas")
    cambiados = []
    nuevos = {}
    for o in objs:
        if not o.material_slots:
            o.data.materials.append(bpy.data.materials.new("base"))
        for i, slot in enumerate(o.material_slots):
            for z in a["zonas"]:
                if _slot_coincide(i, slot.material, str(z["slot"])):
                    clave = (z["carpeta"], float(z.get("escala", 1.0)), tuple(z.get("tinte") or ()))
                    if clave not in nuevos:
                        nuevos[clave] = material_caja(f"bib_{os.path.basename(z['carpeta'].rstrip('/'))}", z)
                    cambiados.append({"objeto": o.name, "slot": i, "antes": slot.material.name if slot.material else None,
                                      "ahora": os.path.basename(z["carpeta"].rstrip("/"))})
                    slot.material = nuevos[clave]
                    break
    if not cambiados:
        raise RuntimeError("ninguna zona coincide: mira los nombres con `sparkloom aplicar-material <modelo> --ver`")
    if any(z.get("veta") for z in a["zonas"]):
        for o in objs:
            uv_veta(o)
    for o in objs:
        if a.get("uv_nuevo") or not o.data.uv_layers:
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.02)
            bpy.ops.object.mode_set(mode="OBJECT")
    for o in objs:   # se hornea con las UV del modelo, no con las de la veta
        uvs = o.data.uv_layers
        cuales = [u for u in uvs if u.name != UV_VETA]
        if cuales:
            uvs.active = cuales[0]
    nombre = os.path.splitext(os.path.basename(a["out"]))[0]
    imgs = hornear(objs, int(a.get("res", 2048)), nombre)
    final = material_final(nombre, imgs)
    out_dir = os.path.dirname(a["out"])
    os.makedirs(out_dir, exist_ok=True)
    rutas = {}
    for tipo, im in imgs.items():
        im.filepath_raw = os.path.join(out_dir, f"{nombre}_{tipo}.png")
        im.file_format = "PNG"
        im.save()
        rutas[tipo] = im.filepath_raw
    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(final)
        if o.data.uv_layers.get(UV_VETA):   # solo servía para hornear
            o.data.uv_layers.remove(o.data.uv_layers[UV_VETA])
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format="GLB", use_selection=True)
    return {"glb": a["out"], "texturas": rutas, "zonas": cambiados,
            "veta": sorted({z.get("veta") or "caja" for z in a["zonas"]}),
            "px_por_metro": densidad(objs, int(a.get("res", 2048)))}


def ver(a: dict) -> dict:
    fc.reset_scene()
    fc.import_any(a["input"])
    return {"zonas": [{"objeto": o.name, "slot": i, "material": s.material.name if s.material else None}
                      for o in bpy.context.scene.objects if o.type == "MESH"
                      for i, s in enumerate(o.material_slots)]}


if __name__ == "__main__":
    fc.main_guard(lambda a: ver(a) if a.get("ver") else run(a))
