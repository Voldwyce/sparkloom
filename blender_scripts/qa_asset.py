"""Control de calidad de un modelo ya hecho con qa_check de blender-skills (MIT): `sparkloom qa`.
Busca caras que se pisan (z-fighting), piezas sueltas, normales invertidas, geometría abierta o degenerada, escala sin
aplicar, UV, pesos del rig y materiales. Args JSON: {"input": ruta, "perfil": "game|render|print", "max_tris": 300000}"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
QA = os.path.join(os.path.dirname(AQUI), ".claude", "skills", "blender-asset-qa", "scripts")
sys.path.insert(0, QA)

import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402


def run(a: dict) -> dict:
    import qa_check  # noqa: PLC0415  (vive en la skill blender-asset-qa)
    fc.reset_scene()
    fc.import_any(a["input"])
    for o in list(bpy.context.scene.objects):  # las colisiones (-colonly) solapan el modelo a propósito
        if o.type == "MESH" and "colonly" in o.name.lower():
            bpy.data.objects.remove(o, do_unlink=True)
    mallas = [o.name for o in bpy.context.scene.objects if o.type == "MESH"]
    if not mallas:
        raise RuntimeError("el archivo no tiene mallas")
    res = qa_check.run(objects=mallas, profile=a.get("perfil", "game"), max_tris=int(a.get("max_tris", 300000)))
    return {"qa": res, "ok": bool(res.get("pass"))}


if __name__ == "__main__":
    fc.main_guard(run)
