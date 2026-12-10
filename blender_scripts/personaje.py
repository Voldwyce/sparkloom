"""Personaje modular: un esqueleto común, el cuerpo partido por zonas y cada prenda o peinado en su propio GLB.
En el juego se cambian piezas sin tocar las animaciones (godot_files/sparkloom_personaje.gd).

Modos (args JSON, "modo"):
- "base":  cuerpo humano nuevo con MPFB2 (MakeHuman para Blender; sus assets son CC0) y rig de juego (53 huesos,
           nombres tipo Unreal). Parámetros 0..1: genero, edad, peso, musculo, altura, proporciones. Prendas y pelo de
           sus paquetes de assets, si están instalados: {"assets": [["hair", "long01.mhclo"], ["clothes", "..."]]}.
- "kit":   lo mismo desde un personaje ya riggeado (GLB/FBX): cuerpo = la malla más grande, el resto son prendas.
- "vestir": ajusta una prenda sin rig (GLB/OBJ generado o modelado) al cuerpo de un kit: la empuja fuera del cuerpo,
           le copia los pesos del cuerpo más cercano y la exporta con el mismo esqueleto. Con "encajar" la coloca
           antes en la zona de su ranura (escala y posición; encaje.py), para prendas que salen en el origen.
Salida: <out_dir>/<nombre>_base.glb (esqueleto + cuerpo por zonas), <nombre>_<prenda>.glb y <nombre>_kit.json."""
import importlib
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402  (antes que bmesh: el bpy de pip lo necesita así)
import bmesh  # noqa: E402,I001
from mathutils import Vector, geometry  # noqa: E402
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
        aplicar_normales(o)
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


class Tela:
    """La prenda para lanzarle rayos, teniendo en cuenta la transparencia de su textura: la ropa de MakeHuman
    recorta cuellos, escotes y bordes con el canal alfa, y ahí la geometría está pero no se ve."""

    def __init__(self, prenda):
        dg = bpy.context.evaluated_depsgraph_get()
        ev = prenda.evaluated_get(dg)
        m = ev.to_mesh()
        m.calc_loop_triangles()
        mw = prenda.matrix_world
        self.co = [mw @ v.co for v in m.vertices]
        uv = m.uv_layers.active.data if m.uv_layers.active else None
        self.tris = []
        for lt in m.loop_triangles:
            uvs = [uv[i].uv.copy() for i in lt.loops] if uv else None
            self.tris.append((lt.vertices[:], uvs, lt.material_index))
        self.bvh = BVHTree.FromPolygons(self.co, [t[0] for t in self.tris])
        ev.to_mesh_clear()
        self.alfas = [self._alfa(s.material) for s in prenda.material_slots]

    @staticmethod
    def _alfa(mat):
        """(ancho, alto, píxeles) de la imagen conectada al alfa del material, o None si es opaco."""
        if not mat or not mat.use_nodes:
            return None
        for n in mat.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED" and n.inputs["Alpha"].is_linked:
                src = n.inputs["Alpha"].links[0].from_node
                if src.type == "TEX_IMAGE" and src.image and src.image.size[0]:
                    img = src.image
                    return img.size[0], img.size[1], img.pixels[:]
        return None

    def _opaco(self, idx, punto) -> bool:
        verts, uvs, mi = self.tris[idx]
        a = self.alfas[mi] if mi < len(self.alfas) else None
        if a is None or uvs is None:
            return True
        w, h, px = a
        tri = [self.co[i] for i in verts]
        uv3 = [Vector((u.x, u.y, 0)) for u in uvs]
        uvp = geometry.barycentric_transform(punto, *tri, *uv3)
        x = min(max(int((uvp.x % 1.0) * w), 0), w - 1)
        y = min(max(int((uvp.y % 1.0) * h), 0), h - 1)
        return px[(y * w + x) * 4 + 3] > 0.5

    def choca(self, origen, direccion, distancia) -> bool:
        """¿El rayo encuentra tela visible antes de recorrer la distancia?"""
        o, resto = origen.copy(), distancia
        for _ in range(6):   # atraviesa hasta 6 trozos transparentes
            hit, _, idx, d = self.bvh.ray_cast(o, direccion, resto)
            if hit is None:
                return False
            if self._opaco(idx, hit):
                return True
            o, resto = hit + direccion * 1e-4, resto - d - 1e-4
            if resto <= 0:
                return False
        return True


def remiendos(prenda, piezas: dict, zonas: list, alto: float, arm, grupo: str | None = None) -> list:
    """La piel de las zonas que la prenda oculta pero no tapa de verdad (cuello y escote de una camiseta, tobillos
    de un pantalón corto). Va dentro del GLB de la prenda: al ponérsela, la zona se oculta entera y el remiendo
    rellena lo que la tela no cubre, sin huecos. Un vértice se queda si se ve desde fuera (algún rayo hacia donde
    mira, alrededor y de lado a algo de arriba, sale sin cruzar la tela) y no asoma por encima de la tela;
    una cara, si se queda la mayoría de sus vértices.
    Con `grupo` (la ropa de MakeHuman trae la lista exacta de piel que tapa: el grupo "Delete.<prenda>" del cuerpo)
    se usa esa lista y no los rayos: se queda cada cara sin ningún vértice de la lista, como hace MPFB."""
    if not zonas:
        return []
    tela = None if grupo else Tela(prenda)
    # direcciones desde las que mira una cámara de juego: alrededor, de lado a algo de arriba
    dirs = [Vector((math.cos(math.radians(az)) * math.cos(math.radians(el)),
                    math.sin(math.radians(az)) * math.cos(math.radians(el)), math.sin(math.radians(el))))
            for az in range(0, 360, 30) for el in (-15, 10, 35)]
    out = []
    for zona in zonas:
        src = piezas.get(zona)
        if src is None:
            continue
        w = src.matrix_world
        n3 = w.to_3x3()
        libre = []
        g = src.vertex_groups.get(grupo) if grupo else None
        if grupo:
            gi = g.index if g else -1
            libre = [not any(x.group == gi and x.weight > 0.5 for x in v.groups) for v in src.data.vertices]
        for v in ([] if grupo else src.data.vertices):
            p = w @ v.co
            n = (n3 @ v.normal).normalized()
            if tela.choca(p, -n, 0.02 * alto):   # la piel asoma por fuera de la tela
                libre.append(False)
                continue
            o = p + n * 0.002 * alto
            libre.append(any(not tela.choca(o, d, 2.0 * alto) for d in dirs if d.dot(n) > 0.25))
        if not any(libre):
            continue
        bm = bmesh.new()
        bm.from_mesh(src.data)
        bm.verts.ensure_lookup_table()
        if grupo:
            fuera = [f for f in bm.faces if not all(libre[v.index] for v in f.verts)]
        else:
            fuera = [f for f in bm.faces if sum(libre[v.index] for v in f.verts) * 2 <= len(f.verts)]
        bmesh.ops.delete(bm, geom=fuera, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        if not bm.faces:
            bm.free()
            continue
        malla = src.data.copy()
        bm.to_mesh(malla)
        bm.free()
        o = src.copy()
        o.data = malla
        o.name = f"remiendo_{zona}"
        aplicar_normales(o)
        o.parent = arm
        bpy.context.scene.collection.objects.link(o)
        out.append(o)
    return out


# Pistas del nombre para lo que las zonas no dejan claro: una minifalda no cubre el 75 % de las piernas, y un traje
# de chaqueta y falda cubre el torso pero es de cuerpo entero. De más concreto a menos.
PISTAS = (("cuerpo_entero", ("dress", "suit", "robe", "kimono", "uniform", "overall", "vestido", "mono", "traje")),
          ("accesorio", ("sock", "stocking", "pantyhose", "legwarmer", "leg_warmer", "glasses", "earring", "necklace",
                         "ring", "collar", "choker", "piercing", "nail", "beard", "moustache", "horns", "mask")),
          ("calzado", ("shoe", "boot", "flats", "sandal", "sneaker", "zapato", "bota")),
          ("manos", ("glove", "guante")),
          ("piernas", ("skirt", "pants", "shorts", "jeans", "trouser", "legging", "thong", "panties", "falda",
                       "pantalon")),
          ("torso", ("shirt", "top", "sweater", "tunic", "camisole", "blouse", "jacket", "bodice", "camiseta",
                     "camisa", "chaqueta")))


def ranura(tipo: str, zonas: list, nombre: str) -> str:
    n = nombre.lower()
    if tipo == "hair" or any(k in n for k in ("hair", "pelo", "peinado")):
        return "pelo"
    if any(k in n for k in ("hat", "helmet", "cap", "casco", "gorro", "sombrero")):
        return "cabeza"
    for r, claves in PISTAS:
        if any(k in n for k in claves):
            return r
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
    """Alto real de las mallas, por sus vértices: la caja de Blender (bound_box) no cuenta las shape keys de MPFB y
    daba un cuerpo de 0,74 m para uno de 1,59 m, con lo que todas las tolerancias salían a la mitad."""
    zs = [(o.matrix_world @ v.co).z for o in objs if o.type == "MESH" for v in o.data.vertices]
    if not zs:
        lo, hi = fc.world_bbox(objs)
        return max(hi.z - lo.z, 1e-3)
    return max(max(zs) - min(zs), 1e-3)


CORTE_ALFA = 0.35   # pelo, pestañas y encajes: lo que tenga menos alfa no se pinta


def alfa_recortado(objs, corte: float = CORTE_ALFA) -> int:
    """Pasa la transparencia de las texturas (pelo de MPFB, pestañas, cejas) de mezcla a recorte.
    Con mezcla (alphaMode BLEND) los motores no ordenan bien las tarjetas de pelo que se solapan consigo mismas: en
    Godot el pelo sale a trozos y la cabeza calva. Con recorte (MASK) se escribe en profundidad y se ve entero.
    El exportador de glTF reconoce el recorte por los nodos: Alfa -> [x < corte] -> [1 - x] -> Alpha."""
    n = 0
    for mat in {s.material for o in objs for s in getattr(o, "material_slots", []) if s.material}:
        if not mat.use_nodes:
            continue
        nt = mat.node_tree
        bsdf = next((x for x in nt.nodes if x.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None or not bsdf.inputs["Alpha"].is_linked:
            continue
        origen = bsdf.inputs["Alpha"].links[0].from_node
        if origen.type == "MATH" and origen.operation in ("SUBTRACT", "ROUND"):
            continue   # ya está recortado
        socket = bsdf.inputs["Alpha"].links[0].from_socket
        menor = nt.nodes.new("ShaderNodeMath")
        menor.operation = "LESS_THAN"
        menor.inputs[1].default_value = corte
        uno_menos = nt.nodes.new("ShaderNodeMath")
        uno_menos.operation = "SUBTRACT"
        uno_menos.inputs[0].default_value = 1.0
        nt.links.new(socket, menor.inputs[0])
        nt.links.new(menor.outputs[0], uno_menos.inputs[1])
        nt.links.new(uno_menos.outputs[0], bsdf.inputs["Alpha"])
        n += 1
    return n


def hornear_formas(objs) -> int:
    """MPFB deja la forma del cuerpo (género, edad, peso...) como shape keys con peso, y el pelo y la ropa están
    ajustados a esa mezcla. El glTF lleva esos pesos por defecto, pero Godot los ignora (los deja a 0): el cuerpo sale
    con la forma base y la cabeza y los hombros atraviesan el pelo y la ropa. Se hornea la mezcla en la malla."""
    n = 0
    for o in objs:
        if o.type != "MESH" or not o.data.shape_keys:
            continue
        mezcla = o.shape_key_add(name="__mezcla", from_mix=True)
        cos = [0.0] * (len(o.data.vertices) * 3)
        mezcla.data.foreach_get("co", cos)
        o.shape_key_clear()
        o.data.vertices.foreach_set("co", cos)
        o.data.update()
        n += 1
    return n


def exportar(objs, arm, ruta):
    hornear_formas(objs)
    alfa_recortado(objs)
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
    hornear_formas([cuerpo])       # antes de medir y de partir: la forma real del cuerpo, no la base de MakeHuman
    guardar_normales(cuerpo)
    alto = altura([cuerpo])
    piezas = partir_cuerpo(cuerpo)
    lista = []
    usados = set()
    grupos = {}
    for o, tipo in prendas:
        zonas = tapa(o, piezas, alto)
        pid = fc_slug(o.name, usados)
        grupo = grupo_borrado(piezas, pid)
        if grupo:   # ropa de MakeHuman: trae la lista exacta de piel que tapa; se oculta por regiones, sin remiendos
            grupos[pid] = grupo
            parches = []
        else:
            parches = remiendos(o, piezas, zonas, alto, arm)
        lista.append({"id": pid, "ranura": ranura(tipo, zonas, o.name), "tapa": [] if grupo else zonas,
                      "remiendos": [r.name for r in parches], "ajuste": "mpfb" if grupo else "rayos",
                      "archivo": os.path.basename(exportar([o, *parches], arm,
                                                           os.path.join(out_dir, f"{nombre}_{pid}.glb")))})
        for r in parches:
            bpy.data.objects.remove(r, do_unlink=True)
    zonas_kit = sorted(piezas)
    regiones, oculta = partir_regiones(piezas, grupos)
    for it in lista:
        if it["id"] in oculta:
            it["oculta"] = oculta[it["id"]]
    base = exportar(list(regiones.values()) + fijas, arm, os.path.join(out_dir, f"{nombre}_base.glb"))
    kit = {"nombre": nombre, "base": os.path.basename(base), "esqueleto": arm.name, "huesos": len(arm.data.bones),
           "zonas": zonas_kit, "mallas_cuerpo": sorted(o.name for o in regiones.values()), "prendas": lista,
           "altura_m": round(alto, 3), "licencia": licencia}
    ruta = os.path.join(out_dir, f"{nombre}_kit.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(kit, f, ensure_ascii=False, indent=2)
    kit["kit"] = ruta
    return kit


NORMAL = "sparkloom_normal"   # normal del cuerpo entero, guardada por vértice: al partirlo no se notan las costuras


def guardar_normales(cuerpo) -> None:
    m = cuerpo.data
    if m.attributes.get(NORMAL):
        m.attributes.remove(m.attributes[NORMAL])
    att = m.attributes.new(NORMAL, "FLOAT_VECTOR", "POINT")
    for v in m.vertices:
        att.data[v.index].vector = v.normal


def aplicar_normales(obj) -> None:
    m = obj.data
    att = m.attributes.get(NORMAL)
    if att is None or not len(m.vertices):
        return
    ns = [tuple(d.vector) for d in att.data]
    if any(n == (0.0, 0.0, 0.0) for n in ns):
        return
    m.normals_split_custom_set_from_vertices(ns)


def partir_regiones(piezas: dict, grupos: dict) -> tuple:
    """Parte cada zona del cuerpo en regiones según qué prendas de MakeHuman tapan cada cara (sus grupos
    "Delete.<prenda>"). Una cara desaparece si alguna prenda puesta tapa alguno de sus vértices, igual que en MPFB:
    así dos prendas que comparten zona (zapatos con calcetín y falda) ocultan cada una lo suyo y nunca asoma piel.
    Devuelve ({nombre de malla: objeto}, {id de prenda: [mallas que oculta]}). La región que no tapa nadie se
    llama cuerpo_<zona>; las demás, cuerpo_<zona>_rNN."""
    regiones, oculta = {}, {pid: [] for pid in grupos}
    for zona, src in piezas.items():
        idx = {g.index: pid for pid, nombre in grupos.items() if (g := src.vertex_groups.get(nombre))}
        por_v = [frozenset(idx[x.group] for x in v.groups if x.group in idx and x.weight > 0.5)
                 for v in src.data.vertices]
        claves = {}
        for f in src.data.polygons:
            claves.setdefault(frozenset().union(*(por_v[i] for i in f.vertices)), []).append(f.index)
        n = 0
        if len(claves) > 1:
            src.name = f"_zona_{zona}"   # deja libre el nombre cuerpo_<zona> para la región que no tapa nadie
        for clave in sorted(claves, key=lambda c: (len(c), sorted(c))):
            dentro = set(claves[clave])
            if len(claves) == 1:
                o = src
            else:
                bm = bmesh.new()
                bm.from_mesh(src.data)
                bm.faces.ensure_lookup_table()
                bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in dentro], context="FACES")
                bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
                malla = src.data.copy()
                bm.to_mesh(malla)
                bm.free()
                o = src.copy()
                o.data = malla
                bpy.context.scene.collection.objects.link(o)
            if clave:
                n += 1
                o.name = f"cuerpo_{zona}_r{n:02d}"
            else:
                o.name = f"cuerpo_{zona}"
            aplicar_normales(o)
            regiones[o.name] = o
            for pid in clave:
                oculta[pid].append(o.name)
        if len(claves) > 1:
            bpy.data.objects.remove(src, do_unlink=True)
    return regiones, oculta


def grupo_borrado(piezas: dict, pid: str) -> str | None:
    """El grupo de MPFB con la piel que tapa esta prenda ("Delete.female_casualsuit01"), si lo hay."""
    for o in piezas.values():
        for g in o.vertex_groups:
            if g.name.startswith("Delete.") and fc_slug(g.name[len("Delete."):], set()) == pid:
                return g.name
    return None


def fc_slug(texto: str, usados: set) -> str:
    import re  # noqa: PLC0415
    t = re.sub(r"\.\d{3}$", "", texto.lower())          # ".001" de Blender
    if t.startswith("human."):                              # MPFB: "Human.female_casualsuit01_kit"
        t = t[len("human."):]
    t = re.sub(r"_kit$", "", t)
    s = re.sub(r"[^a-z0-9]+", "_", t).strip("_") or "prenda"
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


def hueso_cabeza(arm):
    """El hueso de la cabeza (Head, mixamorig:Head, head...): el más bajo de la zona cabeza que se llama head."""
    hs = [b for b in arm.data.bones if "head" in b.name.lower() and zona_hueso(b.name) == "cabeza"
          and not any(k in b.name.lower() for k in ("end", "front", "top", "eye", "jaw"))]
    return min(hs, key=lambda b: b.head_local.z) if hs else None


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
    encajada = None
    ranura_pedida = a.get("ranura") or ranura("", [], prenda.name)
    if a.get("encajar"):   # prenda suelta (en el origen y a cualquier tamaño): a su zona del cuerpo
        import encaje
        zonas_r = encaje.ZONAS_RANURA.get(ranura_pedida, ("torso",))
        zona_vs = [tuple(p.matrix_world @ v.co) for p in cuerpo_partes
                   if p.name[len("cuerpo_"):].split("_r")[0].split(".")[0] in zonas_r for v in p.data.vertices]
        prenda_vs = [tuple(v.co) for v in prenda.data.vertices]
        if a.get("encajar") == "siempre" or encaje.hace_falta(zona_vs, prenda_vs, ranura_pedida):
            h = hueso_cabeza(arm)   # su arranque: centro del cráneo aunque haya coleta o moño
            eje = tuple(arm.matrix_world @ h.head_local) if h else None
            esc, (dx, dy, dz) = encaje.encaje(zona_vs, prenda_vs, ranura_pedida, a.get("ancho"), eje,
                                              altura(cuerpo_partes))
            for v in prenda.data.vertices:
                v.co = Vector((v.co.x * esc + dx, v.co.y * esc + dy, v.co.z * esc + dz))
            prenda.data.update()
            encajada = {"ranura": ranura_pedida, "zonas": list(zonas_r), "escala": round(esc, 4),
                        "desplazamiento": [round(dx, 4), round(dy, 4), round(dz, 4)]}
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
    if ranura_pedida == "cabeza" and (h := hueso_cabeza(arm)):   # sombrero o casco: rígido, solo con la cabeza
        for g in list(prenda.vertex_groups):
            prenda.vertex_groups.remove(g)
        prenda.vertex_groups.new(name=h.name).add(range(len(prenda.data.vertices)), 1.0, "REPLACE")
    prenda.parent = arm
    mod = prenda.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    piezas, temporales = piezas_por_zona(cuerpo_partes)
    zonas = tapa(prenda, piezas, alto)
    bpy.data.objects.remove(cuerpo, do_unlink=True)
    out_dir = a["out_dir"]
    os.makedirs(out_dir, exist_ok=True)
    nombre = a.get("nombre", "personaje")
    pid = fc_slug(prenda.name, set())
    parches = remiendos(prenda, piezas, zonas, alto, arm)
    for o in temporales:
        bpy.data.objects.remove(o, do_unlink=True)
    ruta = exportar([prenda, *parches], arm, os.path.join(out_dir, f"{nombre}_{pid}.glb"))
    item = {"id": pid, "ranura": a.get("ranura") or ranura("", zonas, prenda.name), "tapa": zonas,
            "remiendos": [r.name for r in parches], "archivo": os.path.basename(ruta)}
    kit_f = os.path.join(out_dir, f"{nombre}_kit.json")
    if os.path.isfile(kit_f):  # se añade al kit (o sustituye la del mismo id)
        with open(kit_f, encoding="utf-8") as f:
            kit = json.load(f)
        kit["prendas"] = [p for p in kit.get("prendas", []) if p["id"] != pid] + [item]
        with open(kit_f, "w", encoding="utf-8") as f:
            json.dump(kit, f, ensure_ascii=False, indent=2)
    return {"prenda": item, "glb": ruta, "kit": kit_f if os.path.isfile(kit_f) else None,
            "vertices_empujados": empujados, "holgura_m": round(holgura, 4), "encajada": encajada}


def piezas_por_zona(partes: list) -> tuple:
    """{zona: malla} de un cuerpo base ya exportado. Si la zona viene partida en regiones (cuerpo_torso,
    cuerpo_torso_r01...: ropa de MakeHuman), las junta en una copia temporal. Devuelve (piezas, temporales)."""
    por_zona = {}
    for p in partes:
        por_zona.setdefault(p.name[len("cuerpo_"):].split("_r")[0].split(".")[0], []).append(p)
    piezas, temporales = {}, []
    for zona, ps in por_zona.items():
        if len(ps) == 1:
            piezas[zona] = ps[0]
            continue
        copias = []
        for p in ps:
            c = p.copy()
            c.data = p.data.copy()
            bpy.context.scene.collection.objects.link(c)
            copias.append(c)
        bpy.ops.object.select_all(action="DESELECT")
        for c in copias:
            c.select_set(True)
        bpy.context.view_layer.objects.active = copias[0]
        bpy.ops.object.join()
        piezas[zona] = bpy.context.view_layer.objects.active
        temporales.append(piezas[zona])
    return piezas, temporales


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
