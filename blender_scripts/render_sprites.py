"""Renderiza un modelo 3D (animado o no) en N direcciones para hacer sprites.

args: input, out_dir, dirs (1|4|8), size (px de render), elev (grados; 0 = lateral,
      30 = 3/4 desde arriba, 90 = cenital), actions (lista o vacío = todas),
      step (cada cuántos frames), max_frames, flat (bool: iluminación plana tipo pixel art),
      outline_px (no se usa aquí: el contorno se añade al pixelar)
Salida: out_dir/<accion>_<dir>/<frame>.png con fondo transparente.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import mathutils  # noqa: E402

import sparkloom_common as fc  # noqa: E402

DIRS8 = ["s", "se", "e", "ne", "n", "nw", "w", "sw"]  # giro +45º en Z, cámara mirando +Y


def set_action(arm, act):
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = act
    if hasattr(ad, "action_slot") and getattr(act, "slots", None):
        try:
            ad.action_slot = act.slots[0]
        except Exception:  # noqa: BLE001
            pass


def normal_material():
    """Normal en espacio de cámara -> color (convención OpenGL: X derecha, Y arriba, Z hacia ti)."""
    mat = bpy.data.materials.new("sparkloom_normals")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    vt = nt.nodes.new("ShaderNodeVectorTransform")
    vt.vector_type, vt.convert_from, vt.convert_to = "NORMAL", "WORLD", "CAMERA"
    ma = nt.nodes.new("ShaderNodeVectorMath")
    ma.operation = "MULTIPLY_ADD"
    ma.inputs[1].default_value = (0.5, 0.5, -0.5)   # la cámara mira a -Z: hacia el espectador es -Z
    ma.inputs[2].default_value = (0.5, 0.5, 0.5)
    em = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(geo.outputs["Normal"], vt.inputs["Vector"])
    nt.links.new(vt.outputs["Vector"], ma.inputs[0])
    nt.links.new(ma.outputs["Vector"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def run(a):
    fc.reset_scene()
    scene = bpy.context.scene
    objs = fc.import_any(a["input"])
    meshes = [o for o in objs if o.type == "MESH"]
    arms = [o for o in objs if o.type == "ARMATURE"]
    if not meshes:
        raise RuntimeError("El modelo no tiene mallas")

    # Pivote: giramos el modelo entero, no la cámara (encuadre idéntico en todas las direcciones)
    pivot = bpy.data.objects.new("sparkloom_pivot", None)
    scene.collection.objects.link(pivot)
    for o in objs:
        if o.parent is None:
            o.parent = pivot

    actions = []
    if arms:
        wanted = a.get("actions") or []
        actions = [act for act in bpy.data.actions if not wanted or act.name in wanted]
    if not actions:
        actions = [None]

    # Encuadre: bbox máximo de todas las acciones (muestreado) para que no "baile"
    mn = mathutils.Vector((1e9, 1e9, 1e9))
    mx = -mn
    for act in actions:
        if act is not None:
            for arm in arms:
                set_action(arm, act)
            f0, f1 = map(int, act.frame_range)
        else:
            f0 = f1 = scene.frame_current
        for f in range(f0, f1 + 1, max(1, (f1 - f0) // 6 or 1)):
            scene.frame_set(f)
            bmin, bmax = fc.world_bbox(meshes)
            mn = mathutils.Vector(map(min, mn, bmin))
            mx = mathutils.Vector(map(max, mx, bmax))
    center = (mn + mx) / 2
    size = max(mx.x - mn.x, mx.y - mn.y, mx.z - mn.z)

    elev = math.radians(min(89.9, float(a.get("elev", 30))))  # 90 exacto deja la cámara sin "arriba"
    cam = bpy.data.objects.new("sparkloom_cam", bpy.data.cameras.new("sparkloom_cam"))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = size * 1.15
    scene.collection.objects.link(cam)
    scene.camera = cam
    dist = size * 4
    cam.location = center + mathutils.Vector((0, -math.cos(elev) * dist, math.sin(elev) * dist))
    fc.look_at(cam, center)

    fc.setup_cycles(scene, samples=16)
    flat = a.get("flat", True)
    sun = fc.add_light_rig(scene, strength=2.0 if flat else 3.5, world_gray=0.9 if flat else 0.35)
    sun.rotation_euler = (math.radians(40), 0, math.radians(-30))
    scene.render.film_transparent = True
    try:
        scene.cycles.filter_width = 0.01  # sin antialiasing: bordes nítidos para pixelar
    except AttributeError:
        pass
    px = int(a.get("size", 256))
    scene.render.resolution_x = scene.render.resolution_y = px
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"  # colores fieles a la textura
    want_normals = bool(a.get("normals"))
    nmat = normal_material() if want_normals else None
    yaw = float(a.get("yaw", 0))

    n = int(a.get("dirs", 8))
    names = DIRS8 if n == 8 else (["s", "e", "n", "w"] if n == 4 else (["e", "w"] if n == 2 else ["s"]))
    angles = {d: i * 45 for i, d in enumerate(DIRS8)}
    if a.get("views"):  # vistas a medida, p. ej. giro completo: {"g000": 0, "g010": 10, ...}
        angles = {k: float(v) for k, v in a["views"].items()}
        names = list(angles)
    step = max(1, int(a.get("step", 2)))
    max_frames = int(a.get("max_frames", 16))
    out = a["out_dir"]
    written = {}
    for act in actions:
        aname = act.name if act is not None else "idle"
        if act is not None:
            for arm in arms:
                set_action(arm, act)
            f0, f1 = map(int, act.frame_range)
        else:
            f0 = f1 = scene.frame_current
        frames = list(range(f0, f1 + 1, step))[:max_frames] or [f0]
        for d in names:
            pivot.rotation_euler = (0, 0, math.radians(angles[d] + yaw))
            folder = os.path.join(out, f"{aname}_{d}")
            os.makedirs(folder, exist_ok=True)
            if want_normals:
                os.makedirs(folder + "__n", exist_ok=True)
            for k, f in enumerate(frames):
                scene.frame_set(f)
                scene.render.filepath = os.path.join(folder, f"{k:03d}.png")
                bpy.ops.render.render(write_still=True)
                if want_normals:
                    vl = bpy.context.view_layer
                    vl.material_override = nmat
                    scene.view_settings.view_transform = "Raw"
                    scene.render.filepath = os.path.join(folder + "__n", f"{k:03d}.png")
                    bpy.ops.render.render(write_still=True)
                    vl.material_override = None
                    scene.view_settings.view_transform = "Standard"
            written[f"{aname}_{d}"] = len(frames)
    return {"out_dir": os.path.abspath(out), "animations": written, "render_px": px,
            "normals": want_normals, "yaw": yaw,
            "ortho_scale": cam.data.ortho_scale}


if __name__ == "__main__":
    fc.main_guard(run)
