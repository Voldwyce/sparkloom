"""Vistas de revisión de un kit de personaje vestido, como se verá en el juego: el cuerpo base con todas sus prendas
y sin las zonas del cuerpo que cada prenda tapa (las mismas que oculta godot_files/sparkloom_personaje.gd).
Deja <nombre>_entero_<vista>.png (cuerpo entero), <nombre>_cara.png y <nombre>_vestido.glb (todo junto, para
`sparkloom render` o motores sin el script de piezas).
Args JSON: {"kit": ruta del _kit.json, "out_dir": carpeta de las vistas, "size": 768}"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import mathutils  # noqa: E402

import sparkloom_common as fc  # noqa: E402


def formas_de_hueso():
    """El importador de glTF crea una esfera por esqueleto para dibujar los huesos: no es parte del personaje."""
    return {pb.custom_shape for o in bpy.context.scene.objects if o.type == "ARMATURE"
            for pb in o.pose.bones if pb.custom_shape}


def run(a: dict) -> dict:
    with open(a["kit"], encoding="utf-8") as f:
        kit = json.load(f)
    carpeta = os.path.dirname(os.path.abspath(a["kit"]))
    nombre = kit["nombre"]
    fc.reset_scene()
    fc.import_any(os.path.join(carpeta, kit["base"]))
    tapadas = set()
    for p in kit.get("prendas", []):
        fc.import_any(os.path.join(carpeta, p["archivo"]))
        tapadas.update(p.get("tapa", []))
    for o in formas_de_hueso():
        bpy.data.objects.remove(o, do_unlink=True)
    for z in tapadas:
        o = bpy.data.objects.get(f"cuerpo_{z}")
        if o:
            bpy.data.objects.remove(o, do_unlink=True)
    sc = bpy.context.scene
    objs = [o for o in sc.objects if o.type == "MESH"]
    vestido = os.path.join(carpeta, f"{nombre}_vestido.glb")
    bpy.ops.export_scene.gltf(filepath=vestido, export_format="GLB", export_skins=True, export_animations=False)

    out_dir = a["out_dir"]
    os.makedirs(out_dir, exist_ok=True)
    size = int(a.get("size", 768))
    fc.setup_cycles(sc, samples=int(a.get("samples", 32)))
    fc.add_light_rig(sc)
    sc.render.film_transparent = False
    sc.render.resolution_x, sc.render.resolution_y = size * 2 // 3, size   # vertical: una persona de pie
    mn, mx = fc.world_bbox(objs)
    centro = (mn + mx) / 2
    alto = mx.z - mn.z
    cam = bpy.data.objects.new("sparkloom_cam", bpy.data.cameras.new("sparkloom_cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = 50
    cam.data.sensor_fit = "VERTICAL"
    dist = (alto * 1.1 / 2) / math.tan(cam.data.angle_y / 2)
    rutas = []
    for etiqueta, ang in (("front", 0), ("34", 45), ("side", 90), ("back", 180)):
        r = math.radians(ang)
        cam.location = centro + mathutils.Vector((math.sin(r) * dist, -math.cos(r) * dist, alto * 0.05))
        fc.look_at(cam, centro)
        p = os.path.join(out_dir, f"{nombre}_entero_{etiqueta}.png")
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        rutas.append(p)
    # la cara de cerca: el 13 % de arriba del cuerpo, un poco girada
    cabeza = mathutils.Vector((centro.x, centro.y, mx.z - alto * 0.07))
    sc.render.resolution_x = sc.render.resolution_y = size
    d = (alto * 0.16 / 2) / math.tan(cam.data.angle_y / 2)
    r = math.radians(20)
    cam.location = cabeza + mathutils.Vector((math.sin(r) * d, -math.cos(r) * d, 0))
    fc.look_at(cam, cabeza)
    p = os.path.join(out_dir, f"{nombre}_cara.png")
    sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
    rutas.append(p)
    return {"vistas": rutas, "vestido": vestido, "zonas_ocultas": sorted(tapadas)}


if __name__ == "__main__":
    fc.main_guard(run)
