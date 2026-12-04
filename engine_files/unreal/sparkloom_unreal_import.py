"""Sparkloom · importa en Unreal Engine 5 lo que Sparkloom ha dejado en la carpeta del proyecto.

En el editor: Tools > Execute Python Script... y elige este archivo
(requiere el plugin "Python Editor Script Plugin"; para sprites, "Paper2D").
Importa FBX (con colisiones UCX_), WAV, PNG (filtro de píxel, sin compresión) y las hojas
.paper2dsprites (sprites de Paper2D). Lo ya importado se reemplaza.
"""
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # .../Content/Sparkloom
PROJECT_CONTENT = unreal.Paths.project_content_dir()


def game_path(folder):
    rel = os.path.relpath(folder, PROJECT_CONTENT).replace("\\", "/")
    return "/Game/" + rel.strip("./")


def task(filename, dest, options=None):
    t = unreal.AssetImportTask()
    t.filename = filename
    t.destination_path = dest
    t.automated = True
    t.replace_existing = True
    t.save = True
    if options:
        t.options = options
    return t


def fbx_options():
    o = unreal.FbxImportUI()
    o.import_mesh = True
    o.import_textures = True
    o.import_materials = True
    o.import_animations = True
    o.create_physics_asset = True
    o.static_mesh_import_data.auto_generate_collision = False   # usa las UCX_ del archivo
    o.static_mesh_import_data.combine_meshes = True
    return o


tasks, pixel_textures = [], []
for root, _dirs, files in os.walk(HERE):
    if "_sparkloom" in root:
        continue
    dest = game_path(root)
    for f in files:
        full = os.path.join(root, f)
        low = f.lower()
        if low.endswith(".fbx") and not low.endswith("_collision.fbx"):
            tasks.append(task(full, dest, fbx_options()))
        elif low.endswith((".wav", ".paper2dsprites")):
            tasks.append(task(full, dest))
        elif low.endswith(".png") and not os.path.exists(os.path.splitext(full)[0] + ".paper2dsprites"):
            tasks.append(task(full, dest))
            pixel_textures.append(dest + "/" + os.path.splitext(f)[0])

unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
for path in pixel_textures:
    tex = unreal.load_asset(path)
    if isinstance(tex, unreal.Texture2D):
        tex.set_editor_property("filter", unreal.TextureFilter.TF_NEAREST)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_EDITOR_ICON)
        tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        unreal.EditorAssetLibrary.save_loaded_asset(tex)
unreal.log(f"Sparkloom: {len(tasks)} archivos importados")
