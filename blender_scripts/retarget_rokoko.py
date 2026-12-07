"""Pasa animaciones de un esqueleto a otro aunque los huesos no se llamen igual, con el plugin de
Rokoko (LGPL): construye la lista de huesos (con sus reglas para Mixamo, UE4/UE5, Rigify, Unity...),
la retoca con los pares que le pases y hornea cada animación en el personaje.

args: personaje (.glb/.fbx con esqueleto), animaciones [rutas .fbx/.glb/.bvh], output (.glb),
      mapa {hueso_origen: hueso_destino} opcional, usar_pose: "REST" | "CURRENT", en_sitio (bool)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import addon_utils  # noqa: E402

import sparkloom_common as fc  # noqa: E402


def _armadura(objs):
    arms = [o for o in objs if o.type == "ARMATURE"]
    if not arms:
        raise ValueError("no hay esqueleto")
    return max(arms, key=lambda o: len(o.data.bones))


def _importar(ruta):
    if ruta.lower().endswith(".bvh"):
        antes = set(bpy.data.objects)
        bpy.ops.import_anim.bvh(filepath=ruta)
        return [o for o in bpy.data.objects if o not in antes]
    return fc.import_any(ruta)


def run(a):
    mod = next((m.__name__ for m in addon_utils.modules() if "rokoko" in m.__name__.lower()), None)
    if not mod:
        raise RuntimeError("Falta el plugin de Rokoko: sparkloom herramienta rokoko")
    addon_utils.enable(mod, default_set=True)
    fc.reset_scene()
    destino = _armadura(_importar(a["personaje"]))
    sc = bpy.context.scene
    hechas, avisos = [], []
    for ruta in a["animaciones"]:
        objs = _importar(ruta)
        origen = _armadura(objs)
        if not (origen.animation_data and origen.animation_data.action):
            avisos.append(f"{os.path.basename(ruta)}: sin animación")
            continue
        nombre = os.path.splitext(os.path.basename(ruta))[0]
        origen.animation_data.action.name = nombre
        sc.rsl_retargeting_armature_source = origen
        sc.rsl_retargeting_armature_target = destino
        sc.rsl_retargeting_use_pose = a.get("usar_pose", "REST")
        bpy.ops.rsl.build_bone_list()
        for it in sc.rsl_retargeting_bone_list:
            if it.bone_name_source in (a.get("mapa") or {}):
                it.bone_name_target = a["mapa"][it.bone_name_source]
        sin = [it.bone_name_source for it in sc.rsl_retargeting_bone_list if not it.bone_name_target]
        r = bpy.ops.rsl.retarget_animation()
        act = destino.animation_data.action if destino.animation_data else None
        if r != {"FINISHED"} or act is None:
            avisos.append(f"{nombre}: el retarget no terminó ({r})")
        else:
            act.name = nombre
            act.use_fake_user = True
            if destino.animation_data:
                tr = destino.animation_data.nla_tracks.new()
                tr.name = nombre
                tr.strips.new(nombre, int(act.frame_range[0]), act)
                destino.animation_data.action = None
            hechas.append({"animacion": nombre, "huesos_sin_pareja": sin[:30]})
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.export_scene.gltf(filepath=a["output"], export_format="GLB", export_animations=True,
                              export_animation_mode="NLA_TRACKS")
    return {"output": a["output"], "animaciones": hechas, "avisos": avisos, "rokoko": mod}


fc.main_guard(run)
