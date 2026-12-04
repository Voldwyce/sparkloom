"""Añade animaciones procedurales a un GLB (criaturas simples, objetos, enemigos flotantes).

args: input, output, anims ["respirar", "flotar", "girar", "balanceo", "latir"], fps, seconds, amount
Cada animación es una acción con su pista NLA, en bucle exacto (primer y último fotograma iguales).
Se anima un objeto raíz vacío que agrupa todo, así sirve también para modelos con armadura.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402


def run(a):
    fc.reset_scene()
    objs = fc.import_any(a["input"])
    roots = [o for o in objs if o.parent is None]
    root = bpy.data.objects.new("sparkloom_raiz", None)
    bpy.context.scene.collection.objects.link(root)
    for o in roots:
        mw = o.matrix_world.copy()
        o.parent = root
        o.matrix_world = mw
    fps = int(a.get("fps", 30))
    secs = float(a.get("seconds", 2.0))
    amt = float(a.get("amount", 1.0))
    n = max(2, int(fps * secs))
    scene = bpy.context.scene
    scene.render.fps = fps
    root.animation_data_create()
    made = []
    for name in a.get("anims", ["respirar"]):
        act = bpy.data.actions.new(name)
        root.animation_data.action = act
        for f in range(n + 1):
            t = f / n
            s = math.sin(2 * math.pi * t)
            root.location = (0, 0, 0)
            root.rotation_euler = (0, 0, 0)
            root.scale = (1, 1, 1)
            if name == "respirar":
                root.scale = (1 - 0.02 * s * amt, 1 - 0.02 * s * amt, 1 + 0.035 * s * amt)
            elif name == "flotar":
                root.location = (0, 0, 0.08 * amt * (0.5 + 0.5 * s))
                root.rotation_euler = (0, 0.04 * amt * s, 0)
            elif name == "girar":
                root.rotation_euler = (0, 0, 2 * math.pi * t)
            elif name == "balanceo":
                root.rotation_euler = (0.06 * amt * s, 0.06 * amt * math.cos(2 * math.pi * t), 0)
            elif name == "latir":
                k = 1 + 0.06 * amt * max(0.0, math.sin(4 * math.pi * t)) ** 3
                root.scale = (k, k, k)
            else:
                raise ValueError(f"animación desconocida: {name}")
            for path in ("location", "rotation_euler", "scale"):
                root.keyframe_insert(data_path=path, frame=f + 1)
        track = root.animation_data.nla_tracks.new()
        track.name = name
        track.strips.new(name, 1, act)
        root.animation_data.action = None
        made.append(name)
    scene.frame_start, scene.frame_end = 1, n + 1
    bpy.ops.object.select_all(action="SELECT")
    out = os.path.abspath(a["output"])
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_animations=True,
                              export_nla_strips=True, export_yup=True)
    return {"output": out, "animations": made, "frames": n + 1, "fps": fps}


if __name__ == "__main__":
    fc.main_guard(run)
