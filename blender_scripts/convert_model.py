"""Adapta un GLB de Sparkloom a otro motor.

args: input, output (.glb o .fbx), colliders: "ucx" | "separate" | "keep" | "drop",
      target: unity | unreal | web | generic (ajustes de ejes/escala del FBX),
      collision_output (para "separate")
Las colisiones de Sparkloom vienen con sufijo de Godot (-convcolonly / -colonly):
- ucx: Unreal las reconoce si se llaman UCX_<malla>_NN (solo convexas; las exactas se quitan
       y se usa la malla como colisión compleja).
- separate: se quitan del modelo y van a un archivo aparte (<nombre>_collision.glb) para tu motor
  de física (Rapier, cannon-es, Ammo, Jolt, bevy_rapier...).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402

COL_RE = re.compile(r"^(?P<base>.+?)(?:_col)?-(?P<kind>convcolonly|colonly)(?:\.\d+)?$")


def _select(objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[0]


def _export(path, objs, target):
    _select(objs)
    if path.lower().endswith(".fbx"):
        opts = dict(filepath=path, use_selection=True, add_leaf_bones=False, bake_anim=True,
                    bake_anim_use_nla_strips=True, bake_anim_use_all_actions=True, mesh_smooth_type="FACE",
                    path_mode="COPY", embed_textures=True)
        if target == "unity":
            # receta habitual Blender -> Unity: escala 1, Y arriba, -Z adelante, transformaciones aplicadas
            opts.update(apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y",
                        bake_space_transform=True)
        bpy.ops.export_scene.fbx(**opts)
    else:
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_extras=True,
                                  export_yup=True)


def run(a):
    fc.reset_scene()
    objs = fc.import_any(a["input"])
    mode = a.get("colliders", "separate")
    cols, visual = [], []
    for o in objs:
        m = COL_RE.match(o.name) if o.type == "MESH" else None
        (cols if m else visual).append((o, m))
    renamed, dropped = [], []
    keep_cols = []
    if mode == "ucx":
        count = {}
        for o, m in cols:
            if m.group("kind") == "convcolonly":
                base = m.group("base")
                count[base] = count.get(base, 0) + 1
                o.name = f"UCX_{base}_{count[base]:02d}"
                o.data.name = o.name
                keep_cols.append(o)
                renamed.append(o.name)
            else:
                dropped.append(o.name)
                bpy.data.objects.remove(o, do_unlink=True)
    elif mode in ("separate", "drop"):
        for o, m in cols:
            o.name = f"{m.group('base')}_{'convex' if m.group('kind') == 'convcolonly' else 'trimesh'}"
            o["collider"] = "convex" if m.group("kind") == "convcolonly" else "trimesh"
            o.data.name = o.name
    else:  # keep
        keep_cols = [o for o, _ in cols]
    main = [o for o, _ in visual] + keep_cols
    out = os.path.abspath(a["output"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    _export(out, main, a.get("target", "generic"))
    res = {"output": out, "colliders": mode, "ucx": renamed, "dropped": dropped}
    if mode == "separate" and cols:
        cpath = os.path.abspath(a.get("collision_output") or os.path.splitext(out)[0] + "_collision" +
                                os.path.splitext(out)[1])
        _export(cpath, [o for o, _ in cols], a.get("target", "generic"))
        res["collision"] = cpath
        res["collision_shapes"] = {o.name: o["collider"] for o, _ in cols}
    res["animations"] = sorted(act.name for act in bpy.data.actions)
    return res


if __name__ == "__main__":
    fc.main_guard(run)
