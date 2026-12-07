"""Coloca un personaje recién rigueado: pies en el suelo (z = 0) y la altura de la malla original.

Make-It-Animatable devuelve el personaje centrado en la cadera (medio cuerpo bajo el suelo) y reescalado (~8 % más alto).
args: input (GLB con rig), output, ref (malla de entrada, opcional: su altura manda)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402


def skinned(o) -> bool:
    return o.type == "MESH" and (any(m.type == "ARMATURE" for m in o.modifiers)
                                 or (o.parent is not None and o.parent.type == "ARMATURE"))


def mesh_z_range(objs, only_skinned=False):
    """Altura mínima y máxima de las mallas. only_skinned: solo las que siguen al esqueleto (el importador de
    glTF añade una "Icosphere" de 2 m como forma de los huesos y no debe contar)."""
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = float("inf"), float("-inf")
    for o in objs:
        if o.type != "MESH" or (only_skinned and not skinned(o)):
            continue
        e = o.evaluated_get(dg)
        me = e.to_mesh()
        for v in me.vertices:
            z = (e.matrix_world @ v.co).z
            lo, hi = min(lo, z), max(hi, z)
        e.to_mesh_clear()
    return lo, hi


def run(a):
    fc.reset_scene()
    ref_h = None
    if a.get("ref"):
        ref_objs = fc.import_any(a["ref"])
        bpy.context.view_layer.update()
        lo, hi = mesh_z_range(ref_objs)
        ref_h = hi - lo if hi > lo else None
        for o in ref_objs:
            bpy.data.objects.remove(o, do_unlink=True)
    objs = fc.import_any(a["input"])
    bpy.context.view_layer.update()
    arm = next((o for o in objs if o.type == "ARMATURE"), None)
    if arm is None:
        return {"output": a["input"], "cambiado": False, "motivo": "sin esqueleto"}
    lo, hi = mesh_z_range(objs, True)
    s = (ref_h / (hi - lo)) if ref_h and hi > lo else 1.0
    if abs(s - 1) < 0.01:
        s = 1.0
    arm.scale = [x * s for x in arm.scale]
    bpy.context.view_layer.update()
    lo2, _ = mesh_z_range(objs, True)
    arm.location.z -= lo2
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=True)
    bpy.context.view_layer.update()
    lo3, hi3 = mesh_z_range(objs, True)
    out = os.path.abspath(a["output"])
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        if o.type == "ARMATURE" or skinned(o):
            o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_yup=True)
    return {"output": out, "cambiado": True, "escala": round(s, 4), "subido_m": round(-lo2, 3),
            "altura_m": round(hi3 - lo3, 3), "pies_z": round(lo3, 3)}


if __name__ == "__main__":
    fc.main_guard(run)
