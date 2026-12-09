"""Materiales reales en un modelo generado: cambia la textura inventada por la IA en las zonas que digas (madera,
metal, piedra...) por un material PBR de biblioteca (ambientCG, Poly Haven, Material Maker, `sparkloom material`) y
lo hornea todo en una sola textura con las UV del modelo, lista para el motor.

El material se proyecta en caja (sin depender de las UV, que en mallas generadas suelen ser malas) y a escala real
(metros por repetición), así no se estira y casa entre assets.

Args JSON: {"input": glb, "out": glb, "res": 2048, "uv_nuevo": false,
            "zonas": [{"slot": "Material.001" | "0" | "*", "carpeta": ruta, "escala": 1.0, "tinte": [r,g,b]}]}"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402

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
    coord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    e = 1.0 / max(float(zona.get("escala", 1.0)), 1e-3)
    mapping.inputs["Scale"].default_value = (e, e, e)
    links.new(coord.outputs["Object"], mapping.inputs["Vector"])

    def con_coord(n):
        links.new(mapping.outputs["Vector"], n.inputs["Vector"])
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
    for o in objs:
        if a.get("uv_nuevo") or not o.data.uv_layers:
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.02)
            bpy.ops.object.mode_set(mode="OBJECT")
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
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format="GLB", use_selection=True)
    return {"glb": a["out"], "texturas": rutas, "zonas": cambiados}


def ver(a: dict) -> dict:
    fc.reset_scene()
    fc.import_any(a["input"])
    return {"zonas": [{"objeto": o.name, "slot": i, "material": s.material.name if s.material else None}
                      for o in bpy.context.scene.objects if o.type == "MESH"
                      for i, s in enumerate(o.material_slots)]}


if __name__ == "__main__":
    fc.main_guard(lambda a: ver(a) if a.get("ver") else run(a))
