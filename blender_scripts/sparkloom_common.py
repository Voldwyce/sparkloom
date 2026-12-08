"""Utilidades compartidas por los scripts de Blender de Sparkloom."""
import json
import math
import sys
import traceback

import bpy
import mathutils

MARK = "SPARKLOOM_RESULT "


def args() -> dict:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not argv:
        return {}
    with open(argv[0], encoding="utf-8") as fh:
        return json.load(fh)


def emit(result: dict):
    print(MARK + json.dumps(result), flush=True)


def main_guard(fn):
    try:
        emit(fn(args()))
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        emit({"error": f"{type(e).__name__}: {e}"})
        sys.exit(1)


def reset_scene():
    # read_homefile mantiene las preferencias (addons como Quad Remesher)
    bpy.ops.wm.read_homefile(use_empty=True)


def import_any(path: str) -> list:
    before = set(bpy.data.objects)
    low = path.lower()
    if low.endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=path)
    elif low.endswith(".obj"):
        bpy.ops.wm.obj_import(filepath=path)
    elif low.endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=path)
    elif low.endswith(".ply"):
        bpy.ops.wm.ply_import(filepath=path)
    elif low.endswith(".stl"):
        bpy.ops.wm.stl_import(filepath=path)
    else:
        raise ValueError(f"Formato no soportado: {path}")
    return [o for o in bpy.data.objects if o not in before]


def enable_gpu() -> str | None:
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return None
    for t in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = t
        except TypeError:
            continue
        prefs.get_devices()
        devs = [d for d in prefs.devices if d.type == t]
        if devs:
            for d in prefs.devices:
                d.use = d.type == t
            return t
    return None


def setup_cycles(scene, samples: int = 16):
    scene.render.engine = "CYCLES"
    dev = enable_gpu()
    scene.cycles.device = "GPU" if dev else "CPU"
    scene.cycles.samples = samples
    try:
        scene.cycles.use_denoising = False
    except AttributeError:
        pass
    return dev


def world_bbox(objs):
    pts = [o.matrix_world @ mathutils.Vector(c) for o in objs for c in o.bound_box]
    mn = mathutils.Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = mathutils.Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def look_at(obj, target):
    direction = mathutils.Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def add_light_rig(scene, strength: float = 3.0, world_gray: float = 0.45):
    world = bpy.data.worlds.new("sparkloom_world")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (world_gray, world_gray, world_gray, 1)
    bg.inputs[1].default_value = 1.0
    scene.world = world
    sun = bpy.data.objects.new("sparkloom_sun", bpy.data.lights.new("sparkloom_sun", "SUN"))
    sun.data.energy = strength
    sun.rotation_euler = (math.radians(50), 0, math.radians(35))
    scene.collection.objects.link(sun)
    return sun


def pack_uvs(margin=0.01):
    """Empaqueta islas UV (en modo edición) con el empaquetador moderno de Blender:
    forma cóncava exacta y cualquier rotación. Cae al empaquetado clásico en Blender viejo."""
    for kw in ({"shape_method": "CONCAVE", "rotate": True, "rotate_method": "ANY",
                "margin_method": "FRACTION", "margin": margin},
               {"rotate": True, "margin": margin}):
        try:
            bpy.ops.uv.pack_islands(**kw)
            return kw.get("shape_method", "clasico")
        except (TypeError, RuntimeError):
            continue
    return None


def vistas_cerca(scene, objs, out_dir, name, size=1024, samples=32) -> list:
    """Vistas grandes y de cerca para revisar la textura a la distancia del jugador (manchas, costuras, zonas negras).
    La cámara se acerca a la mitad de la distancia de las vistas normales y mira cuatro lados y desde arriba.
    Deja <nombre>_cerca_<vista>.png. Usa la cámara y las luces que haya; si no hay, las pone."""
    import math
    import os
    import bpy
    import mathutils
    os.makedirs(out_dir, exist_ok=True)
    setup_cycles(scene, samples=samples)
    if not any(o.type == "LIGHT" for o in scene.objects):
        add_light_rig(scene)
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.film_transparent = False
    mn, mx = world_bbox(objs)
    center = (mn + mx) / 2
    radius = max((mx - mn).length / 2, 1e-3)
    cam = scene.camera
    if cam is None:
        cam = bpy.data.objects.new("sparkloom_cam", bpy.data.cameras.new("sparkloom_cam"))
        scene.collection.objects.link(cam)
        scene.camera = cam
    cam.data.lens = 50
    dist = radius / math.tan(cam.data.angle / 2) * 0.5   # la mitad: la superficie llena la imagen
    paths = []
    for label, ang, alto in (("front", 0, 0.3), ("34", 45, 0.45), ("side", 90, 0.3), ("back", 180, 0.3),
                             ("arriba", 30, 1.6)):
        a = math.radians(ang)
        cam.location = center + mathutils.Vector((math.sin(a) * dist, -math.cos(a) * dist, dist * alto))
        look_at(cam, center)
        p = os.path.join(out_dir, f"{name}_cerca_{label}.png")
        scene.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)
    return paths
