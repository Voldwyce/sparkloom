"""Vistas de cerca de un modelo ya hecho (GLB/GLTF/FBX/OBJ), sin volver a procesarlo: `sparkloom vistas-cerca`.
Args JSON: {"input": ruta, "out_dir": carpeta, "name": nombre, "size": 1024}"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402


def run(a: dict) -> dict:
    fc.reset_scene()
    todos = fc.import_any(a["input"])
    for o in todos:   # las mallas de colisión (-colonly / -convcolonly) envuelven el modelo y lo taparían
        if o.type == "MESH" and "colonly" in o.name.lower():
            bpy.data.objects.remove(o, do_unlink=True)
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not objs:
        raise RuntimeError("el archivo no tiene mallas")
    paths = fc.vistas_cerca(bpy.context.scene, objs, a["out_dir"], a["name"], size=int(a.get("size", 1024)))
    return {"vistas_cerca": paths}


if __name__ == "__main__":
    fc.main_guard(run)
