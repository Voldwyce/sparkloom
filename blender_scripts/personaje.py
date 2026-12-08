"""Personaje modular: un esqueleto común, el cuerpo partido por zonas y cada prenda o peinado en su propio GLB.
En el juego se cambian piezas sin tocar las animaciones (godot_files/sparkloom_personaje.gd).

Modos (args JSON, "modo"):
- "base":  cuerpo humano nuevo con MPFB2 (MakeHuman para Blender; sus assets son CC0) y rig de juego (53 huesos,
           nombres tipo Unreal). Parámetros 0..1: genero, edad, peso, musculo, altura, proporciones. Prendas y pelo de
           sus paquetes de assets, si están instalados: {"assets": [["hair", "long01.mhclo"], ["clothes", "..."]]}.
- "kit":   lo mismo desde un personaje ya riggeado (GLB/FBX): cuerpo = la malla más grande, el resto son prendas.
- "vestir": ajusta una prenda sin rig (GLB/OBJ generado o modelado) al cuerpo de un kit: la empuja fuera del cuerpo,
           le copia los pesos del cuerpo más cercano y la exporta con el mismo esqueleto.
Salida: <out_dir>/<nombre>_base.glb (esqueleto + cuerpo por zonas), <nombre>_<prenda>.glb y <nombre>_kit.json."""
import importlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402  (antes que bmesh: el bpy de pip lo necesita así)
import bmesh  # noqa: E402,I001
from mathutils.bvhtree import BVHTree  # noqa: E402

import sparkloom_common as fc  # noqa: E402

ZONAS = ("cabeza", "torso", "brazos", "manos", "piernas", "pies")
# nombres de hueso (en minúsculas, sin prefijos) -> zona; el primero que coincide gana
CLAVES = (("manos", ("hand", "finger", "thumb", "index", "middle", "ring", "pinky", "mano")),
          ("pies", ("foot", "toe", "ball", "pie")),
          ("cabeza", ("head", "neck", "jaw", "eye", "cabeza", "cuello")),
          ("brazos", ("upperarm", "lowerarm", "forearm", "arm", "elbow", "brazo")),
          ("piernas", ("thigh", "calf", "shin", "upleg", "leg", "knee", "pierna")),
          ("torso", ("spine", "chest", "pelvis", "hip", "root", "clavicle", "shoulder", "breast", "torso")))
CARA = ("eyes", "eyebrows", "eyelashes", "teeth", "tongue")  # piezas de MPFB que van con el cuerpo, no se cambian


def zona_hueso(nombre: str) -> str:
    n = nombre.lower().split(":")[-1].replace("mixamorig", "")
    for zona, claves in CLAVES:
        if any(k in n for k in claves):
            return zona
    return "torso"


def armadura(objs):
    arms = [o for o in objs if o.type == "ARMATURE"]
    if not arms:
        raise RuntimeError("No hay esqueleto: el personaje tiene que venir riggeado")
    return max(arms, key=lambda a: len(a.data.bones))


def zona_por_vertice(obj) -> list:
    """Zona de cada vértice según el hueso que más lo mueve."""
    nombres = {g.index: g.name for g in obj.vertex_groups}
    arm = obj.find_armature() or (obj.parent if obj.parent and obj.parent.type == "ARMATURE" else None)
    huesos = {b.name for b in arm.data.bones} if arm else None
    out = []
    for v in obj.data.vertices:
        mejores = sorted(((g.weight, nombres.get(g.group, "")) for g in v.groups
                          if huesos is None or nombres.get(g.group, "") in huesos), reverse=True)
        out.append(zona_hueso(mejores[0][1]) if mejores and mejores[0][0] > 0 else "torso")
    return out


def partir_cuerpo(cuerpo) -> dict:
    """Separa el cuerpo en una malla por zona (cuerpo_torso, cuerpo_piernas...), con sus pesos y su esqueleto."""
    zonas_v = zona_por_vertice(cuerpo)
    piezas = {}
    for zona in ZONAS:
        bm = bmesh.new()
        bm.from_mesh(cuerpo.data)
        bm.faces.ensure_lookup_table()
        fuera = []
        for f in bm.faces:
            votos = [zonas_v[v.index] for v in f.verts]
            if max(set(votos), key=votos.count) != zona:
                fuera.append(f)
        if len(fuera) == len(bm.faces):
            bm.free()
            continue
        bmesh.ops.delete(bm, geom=fuera, context="FACES")
        sueltos = [v for v in bm.verts if not v.link_faces]
        bmesh.ops.delete(bm, geom=sueltos, context="VERTS")
        malla = cuerpo.data.copy()
        bm.to_mesh(malla)
        bm.free()
        o = cuerpo.copy()
        o.data = malla
        o.name = f"cuerpo_{zona}"
        bpy.context.scene.collection.objects.link(o)
        piezas[zona] = o
    bpy.data.objects.remove(cuerpo, do_unlink=True)
    return piezas


def tapa(prenda, piezas: dict, alto: float) -> list:
    """Zonas del cuerpo que la prenda cubre (casi todos sus vértices quedan pegados a la tela).
    La cabeza nunca se oculta (la cara tiene que verse); las manos solo con guantes que las cubren del todo."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = prenda.evaluated_get(dg)
    m = ev.to_mesh()
    mw = prenda.matrix_world
    bvh = BVHTree.FromPolygons([mw @ v.co for v in m.vertices], [p.vertices[:] for p in m.polygons])
    ev.to_mesh_clear()
    tol = 0.04 * alto
    out = []
    for zona, o in piezas.items():
        if zona == "cabeza":
            continue
        vs = [o.matrix_world @ v.co for v in o.data.vertices]
        if not vs:
            continue
        cerca = sum(1 for p in vs if (h := bvh.find_nearest(p)) and h[0] is not None and (h[0] - p).length < tol)
        if cerca / len(vs) > (0.9 if zona == "manos" else 0.75):
            out.append(zona)
    return out


def ranura(tipo: str, zonas: list, nombre: str) -> str:
    n = nombre.lower()
    if tipo == "hair" or any(k in n for k in ("hair", "pelo", "peinado")):
        return "pelo"
    if any(k in n for k in ("hat", "helmet", "cap", "casco", "gorro", "sombrero")):
        return "cabeza"
    z = set(zonas)
    if "torso" in z and "piernas" in z:
        return "cuerpo_entero"
    if "torso" in z or "brazos" in z:
        return "torso"
    if "piernas" in z:
        return "piernas"
    if "pies" in z:
        return "calzado"
    if "manos" in z:
        return "manos"
    return "accesorio"


def altura(objs) -> float:
    lo, hi = fc.world_bbox(objs)
    return max(hi.z - lo.z, 1e-3)


def exportar(objs, arm, ruta):
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(filepath=ruta, use_selection=True, export_skins=True, export_animations=False,
                              export_yup=True)
    return ruta


def exportar_kit(arm, cuerpo, prendas: list, fijas: list, out_dir: str, nombre: str, licencia: str) -> dict:
    """prendas: [(obj, tipo)] cambiables · fijas: ojos, cejas... que van con el cuerpo."""
    os.makedirs(out_dir, exist_ok=True)
    alto = altura([cuerpo])
    piezas = partir_cuerpo(cuerpo)
    base = exportar(list(piezas.values()) + fijas, arm, os.path.join(out_dir, f"{nombre}_base.glb"))
    lista = []
    usados = set()
    for o, tipo in prendas:
        zonas = tapa(o, piezas, alto)
        pid = fc_slug(o.name, usados)
        lista.append({"id": pid, "ranura": ranura(tipo, zonas, o.name), "tapa": zonas,
                      "archivo": os.path.basename(exportar([o], arm, os.path.join(out_dir, f"{nombre}_{pid}.glb")))})
    kit = {"nombre": nombre, "base": os.path.basename(base), "esqueleto": arm.name, "huesos": len(arm.data.bones),
           "zonas": sorted(piezas), "prendas": lista, "altura_m": round(alto, 3), "licencia": licencia}
    ruta = os.path.join(out_dir, f"{nombre}_kit.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(kit, f, ensure_ascii=False, indent=2)
    kit["kit"] = ruta
    return kit


def fc_slug(texto: str, usados: set) -> str:
    import re  # noqa: PLC0415
    s = re.sub(r"[^a-z0-9]+", "_", texto.lower().split(".")[0]).strip("_") or "prenda"
    base, i = s, 2
    while s in usados:
        s, i = f"{base}_{i}", i + 1
    usados.add(s)
    return s


# ------------------------------------------------------------------ MPFB2
def mpfb(clave: str, nombre: str):
    for m in list(sys.modules):
        if m.endswith(clave):
            return getattr(importlib.import_module(m), nombre)
    raise RuntimeError("MPFB2 no está instalado en Blender: sparkloom herramienta mpfb")


def activar_mpfb():
    import addon_utils  # noqa: PLC0415
    for mod in addon_utils.modules():
        if mod.__name__.endswith(".mpfb") or mod.__name__ == "mpfb":
            addon_utils.enable(mod.__name__, default_set=True)
            return mod.__name__
    raise RuntimeError("MPFB2 no está instalado en Blender: sparkloom herramienta mpfb")


def modo_base(a: dict) -> dict:
    fc.reset_scene()
    activar_mpfb()
    HS = mpfb("mpfb.services.humanservice", "HumanService")
    TS = mpfb("mpfb.services.targetservice", "TargetService")
    HOP = mpfb("mpfb.entities.objectproperties", "HumanObjectProperties")
    AS = mpfb("mpfb.services.assetservice", "AssetService")
    ES = mpfb("mpfb.services.exportservice", "ExportService")
    OS = mpfb("mpfb.services.objectservice", "ObjectService")
    bm = HS.create_human()
    for k_es, k in (("genero", "gender"), ("edad", "age"), ("peso", "weight"), ("musculo", "muscle"),
                    ("altura", "height"), ("proporciones", "proportions")):
        if k_es in a:
            HOP.set_value(k, float(a[k_es]), entity_reference=bm)
    TS.reapply_macro_details(bm)
    if a.get("piel"):
        ruta = AS.find_asset_absolute_path(a["piel"], asset_subdir="skins")
        if ruta:
            HS.set_character_skin(ruta, bm, skin_type="GAMEENGINE")
    HS.add_builtin_rig(bm, "game_engine")
    faltan = []
    for tipo, archivo in a.get("assets", []):
        ruta = AS.find_asset_absolute_path(archivo, asset_subdir=tipo)
        if not ruta:
            faltan.append(f"{tipo}/{archivo}")
            continue
        HS.add_mhclo_asset(ruta, bm, asset_type={"hair": "Hair", "clothes": "Clothes", "eyes": "Eyes",
                                                 "eyebrows": "Eyebrows", "eyelashes": "Eyelashes",
                                                 "teeth": "Teeth", "tongue": "Tongue"}.get(tipo, "Clothes"),
                           material_type="GAMEENGINE")
    raiz = ES.create_character_copy(bm, name_suffix="_kit")
    cuerpo = OS.find_object_of_type_amongst_nearest_relatives(raiz, "Basemesh")
    # quita la geometría auxiliar; las máscaras de borrado no se hornean: aquí se ocultan zonas enteras en el juego
    ES.bake_modifiers_remove_helpers(cuerpo, bake_masks=False, bake_subdiv=False, remove_helpers=True, also_proxy=True)
    arm = raiz if raiz.type == "ARMATURE" else armadura(bpy.data.objects)
    hijos = [o for o in OS.get_list_of_children(arm) if o.type == "MESH" and o is not cuerpo]
    tipo_de = {}
    for o in hijos:
        t = (OS.get_object_type(o) or "").lower()
        tipo_de[o.name] = t
    fijas = [o for o in hijos if tipo_de[o.name] in CARA]
    prendas = [(o, tipo_de[o.name]) for o in hijos if o not in fijas]
    for o in list(bpy.data.objects):  # el original de MPFB ya no hace falta
        if o not in (arm, cuerpo, *hijos) and o.type in ("MESH", "ARMATURE"):
            bpy.data.objects.remove(o, do_unlink=True)
    kit = exportar_kit(arm, cuerpo, prendas, fijas, a["out_dir"], a.get("nombre", "personaje"),
                       "cuerpo y assets de MakeHuman/MPFB2: CC0 (uso comercial libre)")
    kit["no_encontrados"] = faltan
    return kit


def modo_kit(a: dict) -> dict:
    fc.reset_scene()
    objs = fc.import_any(a["input"])
    arm = armadura(objs)
    mallas = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.find_armature() == arm]
    if not mallas:
        raise RuntimeError("Ninguna malla está unida al esqueleto")
    cuerpo = bpy.data.objects.get(a["cuerpo"]) if a.get("cuerpo") else max(mallas, key=lambda o: len(o.data.vertices))
    prendas = [(o, "") for o in mallas if o is not cuerpo]
    return exportar_kit(arm, cuerpo, prendas, [], a["out_dir"], a.get("nombre", "personaje"),
                        a.get("licencia", "la del personaje de origen"))


def modo_vestir(a: dict) -> dict:
    """Prenda sin rig -> prenda del kit: misma escala y posición que el cuerpo base (T-pose o A-pose del kit)."""
    fc.reset_scene()
    base = fc.import_any(a["base"])
    arm = armadura(base)
    cuerpo_partes = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.name.startswith("cuerpo_")]
    if not cuerpo_partes:
        raise RuntimeError("El GLB base no es de un kit de Sparkloom (faltan las mallas cuerpo_*)")
    antes = set(bpy.context.scene.objects)
    fc.import_any(a["prenda"])
    nuevas = [o for o in bpy.context.scene.objects if o not in antes and o.type == "MESH"]
    if not nuevas:
        raise RuntimeError("La prenda no tiene mallas")
    for o in list(bpy.context.scene.objects):  # esqueletos o vacíos que vinieran con la prenda
        if o not in antes and o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in nuevas:
        o.parent = None
        o.select_set(True)
    bpy.context.view_layer.objects.active = nuevas[0]
    if len(nuevas) > 1:
        bpy.ops.object.join()
    prenda = bpy.context.view_layer.objects.active
    prenda.name = a.get("id") or os.path.splitext(os.path.basename(a["prenda"]))[0]
    if prenda.data.shape_keys:  # se queda con la forma actual: las shape keys impiden aplicar cambios
        prenda.shape_key_add(name="mezcla", from_mix=True)
        for k in list(prenda.data.shape_keys.key_blocks)[:-1]:
            prenda.shape_key_remove(k)
        prenda.shape_key_clear()
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # un solo cuerpo para medir y copiar pesos
    copias = []
    for p in cuerpo_partes:
        c = p.copy()
        c.data = p.data.copy()
        bpy.context.scene.collection.objects.link(c)
        copias.append(c)
    bpy.ops.object.select_all(action="DESELECT")
    for c in copias:
        c.select_set(True)
    bpy.context.view_layer.objects.active = copias[0]
    if len(copias) > 1:
        bpy.ops.object.join()
    cuerpo = bpy.context.view_layer.objects.active
    for m in list(cuerpo.modifiers):
        cuerpo.modifiers.remove(m)
    alto = altura([cuerpo])
    holgura = float(a.get("holgura", 0.006)) * alto  # ~1 cm en un humano
    empujados = empujar_fuera(prenda, cuerpo, holgura)
    # pesos: los del cuerpo más cercano, interpolados sobre la cara
    for g in cuerpo.vertex_groups:
        if prenda.vertex_groups.get(g.name) is None:
            prenda.vertex_groups.new(name=g.name)
    dt = prenda.modifiers.new("pesos", "DATA_TRANSFER")
    dt.object = cuerpo
    dt.use_vert_data = True
    dt.data_types_verts = {"VGROUP_WEIGHTS"}
    dt.vert_mapping = "POLYINTERP_NEAREST"
    dt.layers_vgroup_select_src = "ALL"
    dt.layers_vgroup_select_dst = "NAME"
    bpy.context.view_layer.objects.active = prenda
    bpy.ops.object.modifier_apply(modifier=dt.name)
    huesos = {b.name for b in arm.data.bones}
    for g in list(prenda.vertex_groups):
        if g.name not in huesos:
            prenda.vertex_groups.remove(g)
    prenda.parent = arm
    mod = prenda.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    piezas = {p.name.replace("cuerpo_", ""): p for p in cuerpo_partes}
    zonas = tapa(prenda, piezas, alto)
    bpy.data.objects.remove(cuerpo, do_unlink=True)
    out_dir = a["out_dir"]
    os.makedirs(out_dir, exist_ok=True)
    nombre = a.get("nombre", "personaje")
    pid = fc_slug(prenda.name, set())
    ruta = exportar([prenda], arm, os.path.join(out_dir, f"{nombre}_{pid}.glb"))
    item = {"id": pid, "ranura": a.get("ranura") or ranura("", zonas, prenda.name), "tapa": zonas,
            "archivo": os.path.basename(ruta)}
    kit_f = os.path.join(out_dir, f"{nombre}_kit.json")
    if os.path.isfile(kit_f):  # se añade al kit (o sustituye la del mismo id)
        with open(kit_f, encoding="utf-8") as f:
            kit = json.load(f)
        kit["prendas"] = [p for p in kit.get("prendas", []) if p["id"] != pid] + [item]
        with open(kit_f, "w", encoding="utf-8") as f:
            json.dump(kit, f, ensure_ascii=False, indent=2)
    return {"prenda": item, "glb": ruta, "kit": kit_f if os.path.isfile(kit_f) else None,
            "vertices_empujados": empujados, "holgura_m": round(holgura, 4)}


def empujar_fuera(prenda, cuerpo, holgura: float) -> int:
    """Saca fuera del cuerpo los vértices de la prenda que quedan dentro o demasiado pegados (evita que la piel
    atraviese la tela al moverse)."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = cuerpo.evaluated_get(dg)
    m = ev.to_mesh()
    mw = cuerpo.matrix_world
    bvh = BVHTree.FromPolygons([mw @ v.co for v in m.vertices], [p.vertices[:] for p in m.polygons])
    ev.to_mesh_clear()
    n = 0
    for v in prenda.data.vertices:
        co, normal, _, dist = bvh.find_nearest(v.co)
        if co is None:
            continue
        dentro = (v.co - co).dot(normal) < 0
        if dentro or dist < holgura:
            v.co = co + normal * holgura
            n += 1
    prenda.data.update()
    return n


def run(a: dict) -> dict:
    modo = a.get("modo", "kit")
    return {"base": modo_base, "kit": modo_kit, "vestir": modo_vestir}[modo](a)


if __name__ == "__main__":
    fc.main_guard(run)
