"""Vistas de revisión de un kit de personaje vestido, como se verá en el juego: el cuerpo base con sus prendas
y sin las zonas del cuerpo que cada prenda tapa (las mismas que oculta godot_files/sparkloom_personaje.gd).
Deja <nombre>_entero_<vista>.png (cuerpo entero), <nombre>_cara.png, <nombre>_retrato.png (para la tarjeta, de
rodillas arriba) y <nombre>_vestido.glb (todo junto, para `sparkloom render` o motores sin el script de piezas).
La luz principal sigue a la cámara (como SparkloomLuzPersonaje en Godot): todas las vistas quedan igual de bien
iluminadas, también la de espaldas.
Args JSON: {"kit": ruta del _kit.json, "out_dir": carpeta, "size": 768,
            "puestas": [ids] (opcional: solo esas prendas; por defecto una por ranura), "tintes": {ranura|"piel": "#rrggbb"},
            "solo_retrato": false}"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import mathutils  # noqa: E402

import sparkloom_common as fc  # noqa: E402

LUZ_ARRIBA = 25.0   # grados: la luz baja desde encima de la cámara...
LUZ_LADO = 35.0     # ...y entra por la derecha del encuadre


def formas_de_hueso():
    """El importador de glTF crea una esfera por esqueleto para dibujar los huesos: no es parte del personaje."""
    return {pb.custom_shape for o in bpy.context.scene.objects if o.type == "ARMATURE"
            for pb in o.pose.bones if pb.custom_shape}


def luz_desde_camara(sol, cam, arriba=LUZ_ARRIBA, lado=LUZ_LADO):
    """Orienta el sol respecto a la cámara (los dos miran por su -Z local)."""
    q = cam.rotation_euler.to_quaternion()
    q = q @ mathutils.Euler((0, math.radians(lado), 0)).to_quaternion()
    q = q @ mathutils.Euler((-math.radians(arriba), 0, 0)).to_quaternion()
    sol.rotation_euler = q.to_euler()


def color_html(c: str):
    c = c.lstrip("#")
    srgb = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in srgb]
    return (*lin, 1.0)


def tenir(objs, color):
    """Multiplica el color base (como `tinte()` en Godot)."""
    for o in objs:
        for slot in getattr(o, "material_slots", []):
            mat = slot.material
            if not mat or not mat.use_nodes:
                continue
            nt = mat.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            entrada = bsdf.inputs[0]
            if not entrada.is_linked:
                entrada.default_value = tuple(a * b for a, b in zip(entrada.default_value, color))
                continue
            origen = entrada.links[0].from_socket
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs[0].default_value = 1.0
            nt.links.new(origen, mix.inputs[6])
            mix.inputs[7].default_value = color
            nt.links.new(mix.outputs[2], entrada)


def conjunto_por_defecto(prendas: list) -> list:
    """Un conjunto que se pueda llevar a la vez, como en el juego: una prenda por ranura, y un cuerpo entero quita
    torso y piernas. (Con todas las prendas puestas a la vez, tres peinados y cuatro trajes se pisan.)"""
    por_ranura = {}
    for p in prendas:
        por_ranura.setdefault(p["ranura"], p["id"])
    if "cuerpo_entero" in por_ranura:
        por_ranura.pop("torso", None)
        por_ranura.pop("piernas", None)
    return list(por_ranura.values())


def importar(ruta):
    antes = set(bpy.data.objects)
    fc.import_any(ruta)
    return [o for o in bpy.data.objects if o not in antes]


def run(a: dict) -> dict:
    with open(a["kit"], encoding="utf-8") as f:
        kit = json.load(f)
    carpeta = os.path.dirname(os.path.abspath(a["kit"]))
    nombre = kit["nombre"]
    puestas = a.get("puestas")
    tintes = a.get("tintes") or {}
    fc.reset_scene()
    base = importar(os.path.join(carpeta, kit["base"]))
    tapadas, mallas_ocultas = set(), set()
    if puestas is None:
        puestas = conjunto_por_defecto(kit.get("prendas", []))
    for p in kit.get("prendas", []):
        if p["id"] not in puestas:
            continue
        objs = importar(os.path.join(carpeta, p["archivo"]))
        tapadas.update(p.get("tapa", []))
        mallas_ocultas.update(p.get("oculta", []))
        if p["ranura"] in tintes:
            tenir([o for o in objs if o.type == "MESH"], color_html(tintes[p["ranura"]]))
    if "piel" in tintes:
        tenir([o for o in base if o.type == "MESH" and o.name.startswith("cuerpo_")], color_html(tintes["piel"]))
    for o in formas_de_hueso():
        bpy.data.objects.remove(o, do_unlink=True)
    for o in list(bpy.data.objects):   # como SparkloomPersonaje._actualizar_zonas en Godot
        if o.type != "MESH" or not o.name.startswith("cuerpo_"):
            continue
        resto = o.name[len("cuerpo_"):]
        if o.name in mallas_ocultas or resto in tapadas or resto.split("_r")[0] in tapadas:
            bpy.data.objects.remove(o, do_unlink=True)
    sc = bpy.context.scene
    objs = [o for o in sc.objects if o.type == "MESH"]
    out_dir = a["out_dir"]
    os.makedirs(out_dir, exist_ok=True)
    res = {"zonas_ocultas": sorted(tapadas)}
    if not a.get("solo_retrato"):
        vestido = os.path.join(carpeta, f"{nombre}_vestido.glb")
        bpy.ops.export_scene.gltf(filepath=vestido, export_format="GLB", export_skins=True, export_animations=False)
        res["vestido"] = vestido

    size = int(a.get("size", 768))
    fc.setup_cycles(sc, samples=int(a.get("samples", 32)))
    sol = fc.add_light_rig(sc)
    sc.render.film_transparent = False
    mn, mx = fc.world_bbox(objs)
    centro = (mn + mx) / 2
    alto = mx.z - mn.z
    cam = bpy.data.objects.new("sparkloom_cam", bpy.data.cameras.new("sparkloom_cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = 50
    cam.data.sensor_fit = "VERTICAL"

    def foto(ruta, objetivo, alto_visible, ang, ancho_px, alto_px, subir=0.0):
        sc.render.resolution_x, sc.render.resolution_y = ancho_px, alto_px
        d = (alto_visible / 2) / math.tan(cam.data.angle_y / 2)
        r = math.radians(ang)
        cam.location = objetivo + mathutils.Vector((math.sin(r) * d, -math.cos(r) * d, subir))
        fc.look_at(cam, objetivo)
        luz_desde_camara(sol, cam)
        sc.render.filepath = ruta
        bpy.ops.render.render(write_still=True)
        return ruta

    rutas = []
    if not a.get("solo_retrato"):
        for etiqueta, ang in (("front", 0), ("34", 45), ("side", 90), ("back", 180)):
            rutas.append(foto(os.path.join(out_dir, f"{nombre}_entero_{etiqueta}.png"), centro, alto * 1.1, ang,
                              size * 2 // 3, size, alto * 0.05))
        # la cara de cerca: el 13 % de arriba del cuerpo, un poco girada
        cabeza = mathutils.Vector((centro.x, centro.y, mx.z - alto * 0.07))
        rutas.append(foto(os.path.join(out_dir, f"{nombre}_cara.png"), cabeza, alto * 0.16, 20, size, size))
    # retrato de tarjeta (proporción 5:7), de las rodillas a la cabeza, en tres cuartos
    alto_ret = alto * 0.68
    objetivo = mathutils.Vector((centro.x, centro.y, mx.z + alto * 0.03 - alto_ret / 2))
    res["retrato"] = foto(os.path.join(out_dir, f"{nombre}_retrato.png"), objetivo, alto_ret, 25,
                          size * 5 // 7, size, alto * 0.02)
    res["vistas"] = rutas
    return res


if __name__ == "__main__":
    fc.main_guard(run)
