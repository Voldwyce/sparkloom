"""Retopología con Quad Remesher en un Blender ABIERTO (vía blender-mcp).

Quad Remesher trabaja en segundo plano y entrega el resultado con un temporizador
de la interfaz, así que no funciona con `blender -b`. Uso desde blender-mcp
(execute_code), en pasos separados:

    exec(open(r"C:/ruta/sparkloom/blender_scripts/qr_live.py", encoding="utf-8").read())
    sparkloom_qr_set_dir(r"C:/ruta/sparkloom/blender_scripts")
    sparkloom_qr_prepare(r"C:/.../raw.glb", "farola", height=2.4)
    sparkloom_qr_remesh("farola", tris=3000)          # lanza QR y vuelve enseguida
    sparkloom_qr_status("farola")                     # repetir hasta "listo"
    sparkloom_qr_finish("farola", r"C:/.../farola.glb", tex=1024, normal_bake=True)
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else None
if _HERE is None:
    # exec(open(...).read()) no define __file__: se busca junto a este archivo por la ruta del exec
    for p in sys.path:
        if os.path.isfile(os.path.join(p, "sparkloom_common.py")):
            _HERE = p
            break


def _pm():
    import importlib
    if _HERE and _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    import process_mesh
    importlib.reload(process_mesh)
    return process_mesh


def sparkloom_qr_set_dir(path):
    """Si exec() no encuentra los scripts, indica la carpeta blender_scripts a mano."""
    global _HERE
    _HERE = path
    if path not in sys.path:
        sys.path.insert(0, path)


def sparkloom_qr_prepare(input_path, name, height=None, min_island=0.002):
    import bpy
    pm = _pm()
    pm.fc.reset_scene()
    high = pm.join_meshes(pm.fc.import_any(input_path))
    high.name = f"{name}_high"
    pm.normalize(high, height)
    mn, mx = pm.fc.world_bbox([high])
    info = pm.clean(high, merge_dist=(mx - mn).length * 1e-5, min_island=min_island)
    bpy.context.scene["sparkloom_name"] = name
    return {"high": high.name, "tris": pm.tri_count(high), **info}


def sparkloom_qr_remesh(name, tris=3000, adaptive=0.5, hard_edges=True, symmetry_x=False):
    import bpy
    try:
        bpy.ops.qremesher.remesh.get_rna_type()
        ok = True
    except (AttributeError, KeyError, RuntimeError):
        ok = False
    if not ok:
        raise RuntimeError("Quad Remesher no está instalado/activado en este Blender")
    pm = _pm()
    high = bpy.data.objects[f"{name}_high"]
    work = high.copy()
    work.data = high.data.copy()
    work.name = f"{name}_qrsrc"
    bpy.context.scene.collection.objects.link(work)
    pm.select_only(work)
    qr = bpy.context.scene.qremesher
    for attr, val in (("target_count", int(tris // 2)), ("adaptive_size", adaptive * 100),
                      ("autodetect_hard_edges", hard_edges), ("symmetry_x", symmetry_x),
                      ("use_materials", False), ("use_normals", False)):
        if hasattr(qr, attr):
            setattr(qr, attr, val)
    bpy.ops.qremesher.remesh()
    return "lanzado: llama a sparkloom_qr_status hasta que diga 'listo'"


def _result(name):
    import bpy
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("Retopo_") and name in o.name:
            return o
    return None


def sparkloom_qr_status(name):
    o = _result(name)
    return f"listo: {o.name} ({len(o.data.polygons)} caras)" if o else "trabajando"


def sparkloom_qr_finish(name, output, tex=1024, normal_bake=True, psx_tex=0, preview=True):
    import bpy
    pm = _pm()
    scene = bpy.context.scene
    high = bpy.data.objects[f"{name}_high"]
    low = _result(name)
    if low is None:
        raise RuntimeError("Quad Remesher aún no ha terminado")
    src = bpy.data.objects.get(f"{name}_qrsrc")
    if src:
        bpy.data.objects.remove(src, do_unlink=True)
    low.name = name
    low.hide_set(False)
    pm.smooth_shading(low)
    pm.uv_unwrap(low, margin=0.01)
    pm.fc.setup_cycles(scene, samples=4)
    out_dir = os.path.dirname(os.path.abspath(output))
    os.makedirs(out_dir, exist_ok=True)
    color = bpy.data.images.new(f"{name}_albedo", tex, tex, alpha=False)
    normal = None
    if normal_bake and not psx_tex:
        normal = bpy.data.images.new(f"{name}_normal", tex, tex, alpha=False)
        normal.colorspace_settings.name = "Non-Color"
    mat, cnode = pm.new_material(low, f"M_{name}", color, normal, nearest=bool(psx_tex))
    mn, mx = pm.fc.world_bbox([high])
    ext = (mx - mn).length * 0.015
    margin = max(4, tex // 128)
    pm.bake(scene, high, low, cnode, color, "DIFFUSE", ext, margin)
    pm.save_image(color, os.path.join(out_dir, f"{name}_albedo.png"), psx_tex or None)
    if normal is not None:
        nnode = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image == normal)
        pm.bake(scene, high, low, nnode, normal, "NORMAL", ext, margin)
        pm.save_image(normal, os.path.join(out_dir, f"{name}_normal.png"))
    high.hide_set(True)
    high.hide_render = True
    pm.select_only(low)
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(output), export_format="GLB",
                              use_selection=True, export_apply=True, export_yup=True)
    res = {"output": os.path.abspath(output), "result": pm.stats(low)}
    if preview:
        res["previews"] = pm.previews(scene, [low], out_dir, name)
    return res
