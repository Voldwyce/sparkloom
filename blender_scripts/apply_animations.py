"""Aplica una biblioteca de animaciones (FBX de Mixamo, "Without Skin") a un personaje
riggeado con esqueleto compatible con Mixamo (p. ej. el de Make-It-Animatable).

Empareja huesos por nombre (ignora prefijos como "mixamorig:" o "mixamorig1:"),
escala el desplazamiento de la cadera a la altura del personaje y exporta un GLB
con una acción por animación (Godot las importa como animaciones separadas).

args: input (personaje riggeado .fbx/.glb), anims_dir, output (.glb),
      in_place (bool: quita el avance de la cadera en el plano horizontal), fps
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402

HIPS = ("hips", "pelvis", "root_hips")


def norm(name: str) -> str:
    n = re.sub(r"^.*[:|]", "", name)          # quita prefijos tipo mixamorig:
    n = re.sub(r"^mixamorig\d*_?", "", n, flags=re.I)
    return n.replace("_", "").replace(" ", "").lower()


def armature_of(objs):
    arms = [o for o in objs if o.type == "ARMATURE"]
    if not arms:
        raise RuntimeError("No hay esqueleto en el archivo")
    return max(arms, key=lambda a: len(a.data.bones))


def hip_bone(arm):
    for b in arm.data.bones:
        if norm(b.name) in HIPS:
            return b
    return arm.data.bones[0]


def world_height(arm, bone):
    """Altura de la cadera sobre los pies (el hueso más bajo), no sobre el origen: hay rigs con el origen
    en la cadera, y entonces la escala del movimiento de la cadera saldría 0."""
    mw = arm.matrix_world
    floor = min(min((mw @ b.head_local).z, (mw @ b.tail_local).z) for b in arm.data.bones)
    h = (mw @ bone.head_local).z
    # sin huesos por debajo de la cadera (rig sin piernas): se mide desde el origen, como antes
    return h - floor if h - floor > 1e-6 else h


def retarget_action(act, src_arm, dst_arm, scale_hips: float, in_place: bool, name: str):
    dst_by_norm = {norm(b.name): b.name for b in dst_arm.data.bones}
    src_hips = norm(hip_bone(src_arm).name)
    new = act.copy()
    new.name = name
    missing = set()
    # Blender 4.4+: acciones con "slots"/capas; las fcurves se recorren igual vía helper
    curves = list(_fcurves(new))
    for fc_ in curves:
        m = re.match(r'pose\.bones\["(.+?)"\]\.(\w+)', fc_.data_path)
        if not m:  # curvas del objeto (escala/posición del FBX): fuera
            _remove_fcurve(new, fc_)
            continue
        src_name, prop = m.groups()
        key = norm(src_name)
        dst_name = dst_by_norm.get(key)
        if dst_name is None:
            missing.add(src_name)
            _remove_fcurve(new, fc_)
            continue
        fc_.data_path = f'pose.bones["{dst_name}"].{prop}'
        if key == src_hips and prop == "location":
            if in_place and fc_.array_index in (0, 2):  # X y Z locales de la cadera ~ plano del suelo
                first = fc_.keyframe_points[0].co[1] if fc_.keyframe_points else 0
                for kp in fc_.keyframe_points:
                    kp.co[1] = first
                    kp.handle_left[1] = first
                    kp.handle_right[1] = first
            for kp in fc_.keyframe_points:
                kp.co[1] *= scale_hips
                kp.handle_left[1] *= scale_hips
                kp.handle_right[1] *= scale_hips
    return new, sorted(missing)


def _fcurves(act):
    if hasattr(act, "fcurves") and len(getattr(act, "fcurves", [])):
        yield from act.fcurves
        return
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                yield from bag.fcurves


def _remove_fcurve(act, fc_):
    try:
        act.fcurves.remove(fc_)
        return
    except (AttributeError, RuntimeError, ReferenceError):
        pass
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                try:
                    bag.fcurves.remove(fc_)
                    return
                except (RuntimeError, ReferenceError):
                    pass


def assign(arm, act):
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = act
    if hasattr(ad, "action_slot") and getattr(act, "slots", None):
        try:
            ad.action_slot = act.slots[0]
        except Exception:  # noqa: BLE001
            pass


def run(a):
    fc.reset_scene()
    scene = bpy.context.scene
    scene.render.fps = int(a.get("fps", 30))
    char_objs = fc.import_any(a["input"])
    dst = armature_of(char_objs)
    bpy.context.view_layer.update()
    dst_hip_h = world_height(dst, hip_bone(dst))
    ds = dst.matrix_world.to_scale().x or 1.0
    for act in list(bpy.data.actions):  # acciones que vinieran con el personaje
        bpy.data.actions.remove(act)

    files = sorted(glob.glob(os.path.join(a["anims_dir"], "*.fbx")) +
                   glob.glob(os.path.join(a["anims_dir"], "*.glb")))
    if not files:
        raise RuntimeError(f"No hay animaciones .fbx/.glb en {a['anims_dir']}")
    done, report = [], {}
    for f in files:
        name = re.sub(r"[^A-Za-z0-9_]+", "_", os.path.splitext(os.path.basename(f))[0]).strip("_").lower()
        objs = fc.import_any(f)
        bpy.context.view_layer.update()
        src = armature_of(objs)
        acts = [act for act in bpy.data.actions if act.users and act not in done]
        src_act = (src.animation_data.action if src.animation_data and src.animation_data.action
                   else (acts[0] if acts else None))
        if src_act is None:
            report[name] = "sin acción"
        else:
            src_h = world_height(src, hip_bone(src)) or 1.0
            ss = src.matrix_world.to_scale().x or 1.0
            factor = (dst_hip_h / src_h) * (ss / ds)
            new, missing = retarget_action(src_act, src, dst, factor, a.get("in_place", False), name)
            new.use_fake_user = True
            assign(dst, new)
            track = dst.animation_data.nla_tracks.new()
            track.name = name
            track.strips.new(name, int(new.frame_range[0]), new)
            dst.animation_data.action = None
            done.append(new)
            report[name] = {"frames": [int(x) for x in new.frame_range],
                            "huesos_sin_pareja": missing[:10], "escala_cadera": round(factor, 4)}
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
        for act in list(bpy.data.actions):
            if act not in done and act.users == 0:
                bpy.data.actions.remove(act)

    for o in list(scene.objects):
        o.select_set(o in char_objs or o.parent in char_objs)
    for o in char_objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(a["output"]), export_format="GLB",
                              use_selection=True, export_animations=True,
                              export_animation_mode="NLA_TRACKS", export_yup=True)
    return {"output": os.path.abspath(a["output"]), "armature": dst.name,
            "bones": len(dst.data.bones), "animations": report}


if __name__ == "__main__":
    fc.main_guard(run)
