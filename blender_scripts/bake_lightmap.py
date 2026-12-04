"""Hornea la iluminación de una escena (GLB/GLTF/FBX/.blend) en un lightmap compartido.

args: input, output (GLB con un segundo juego de UV, TEXCOORD_1), lightmap (ruta .png; también se guarda .hdr),
      size (512/1024/2048), samples, margin (px), hdri (opcional, .hdr para el cielo), sun (bool: añade un sol
      si la escena no tiene luces), strength
Resultado: lightmap de irradiancia (luz directa + rebotes, sin el color del material): el motor lo multiplica
por el albedo. En three.js: material.lightMap = tex; tex.channel = 1. Godot tiene su propio LightmapGI.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import sparkloom_common as fc  # noqa: E402

LM_UV = "lightmap"


def _is_collider(o):
    n = o.name.lower()
    return n.endswith(("-colonly", "-convcolonly")) or "colonly" in n or n.startswith("ucx_")


def _prepare_uvs(meshes):
    for o in meshes:
        me = o.data
        if not me.uv_layers:
            me.uv_layers.new(name="UVMap")
        if LM_UV not in me.uv_layers:
            me.uv_layers.new(name=LM_UV)
        render = me.uv_layers[0]
        render.active_render = True
        me.uv_layers.active = me.uv_layers[LM_UV]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.02, area_weight=1.0, correct_aspect=True,
                             scale_to_bounds=False)
    # todas las mallas comparten el mismo atlas 0-1
    fc.pack_uvs(0.01)
    bpy.ops.object.mode_set(mode="OBJECT")


def _bake_nodes(meshes, image):
    added = []
    seen = set()
    for o in meshes:
        if not o.material_slots:
            mat = bpy.data.materials.new(o.name + "_mat")
            mat.use_nodes = True
            o.data.materials.append(mat)
        for slot in o.material_slots:
            mat = slot.material
            if mat is None:
                mat = slot.material = bpy.data.materials.new(o.name + "_mat")
            if mat.name in seen:
                continue
            seen.add(mat.name)
            mat.use_nodes = True
            nt = mat.node_tree
            uv = nt.nodes.new("ShaderNodeUVMap")
            uv.uv_map = LM_UV
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = image
            nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
            nt.nodes.active = tex
            added.append((nt, uv, tex))
    return added


def _world_hdri(scene, path, strength):
    world = bpy.data.worlds.new("sparkloom_hdri")
    world.use_nodes = True
    nt = world.node_tree
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(path)
    bg = nt.nodes.get("Background")
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    scene.world = world


def denoise(src_path, out_path, size):
    """Quita el grano del horneado con el eliminador de ruido de Blender (OIDN) en el compositor, en una escena
    aparte para no volver a renderizar la escena. Devuelve la imagen limpia o None si esta versión no deja."""
    try:
        src = bpy.data.images.load(src_path, check_existing=False)
        sc = bpy.data.scenes.new("sparkloom_denoise")
        tree = bpy.data.node_groups.new("sparkloom_denoise", "CompositorNodeTree")
        sc.compositing_node_group = tree
        n_img = tree.nodes.new("CompositorNodeImage")
        n_img.image = src
        n_den = tree.nodes.new("CompositorNodeDenoise")
        tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        n_out = tree.nodes.new("NodeGroupOutput")
        tree.links.new(n_img.outputs["Image"], n_den.inputs["Image"])
        tree.links.new(n_den.outputs["Image"], n_out.inputs[0])
        cam = bpy.data.objects.new("sparkloom_denoise_cam", bpy.data.cameras.new("sparkloom_denoise_cam"))
        sc.collection.objects.link(cam)
        sc.camera = cam
        sc.render.resolution_x = sc.render.resolution_y = size
        sc.render.resolution_percentage = 100
        sc.render.image_settings.file_format = "HDR"
        sc.render.filepath = out_path
        sc.view_settings.view_transform = "Standard"
        bpy.ops.render.render(write_still=True, scene=sc.name)
        return bpy.data.images.load(out_path, check_existing=False)
    except Exception as e:  # noqa: BLE001  (API del compositor distinta en otras versiones)
        print("SPARKLOOM_AVISO sin eliminar ruido:", e)
        return None


def run(a):
    src = a["input"]
    if src.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=src)
    else:
        fc.reset_scene()
        fc.import_any(src)
    scene = bpy.context.scene
    meshes = [o for o in scene.objects if o.type == "MESH" and not _is_collider(o)]
    if not meshes:
        raise ValueError("la escena no tiene mallas que hornear")
    for o in meshes:  # cada malla necesita su propio juego de UV
        if o.data.users > 1:
            o.data = o.data.copy()
    has_lights = any(o.type == "LIGHT" for o in scene.objects)
    if a.get("hdri"):
        _world_hdri(scene, a["hdri"], float(a.get("strength", 1.0)))
    elif not has_lights or a.get("sun"):
        fc.add_light_rig(scene, strength=float(a.get("strength", 3.0)), world_gray=0.25)

    size = int(a.get("size", 1024))
    _prepare_uvs(meshes)
    image = bpy.data.images.new("sparkloom_lightmap", size, size, alpha=False, float_buffer=True)
    added = _bake_nodes(meshes, image)

    dev = fc.setup_cycles(scene, int(a.get("samples", 128)))
    scene.cycles.use_denoising = False
    bake = scene.render.bake
    bake.use_pass_direct = True
    bake.use_pass_indirect = True
    bake.use_pass_color = False
    bake.margin = int(a.get("margin", 4))
    bake.target = "IMAGE_TEXTURES"
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, use_clear=True, margin=bake.margin)

    out_png = a["lightmap"]
    out_hdr = os.path.splitext(out_png)[0] + ".hdr"
    image.filepath_raw = out_hdr
    image.file_format = "HDR"
    image.save()
    # PNG para motores sin HDR: se guarda con exposición para no quemar (se apunta el factor)
    clean = denoise(out_hdr, os.path.splitext(out_hdr)[0] + "_limpio.hdr", size) if a.get("denoise", True) else None
    if clean is not None:
        os.replace(clean.filepath_raw, out_hdr)
        clean.filepath_raw = out_hdr
        image = clean
    px = np.empty(size * size * 4, np.float32)
    image.pixels.foreach_get(px)
    rgb = px.reshape(-1, 4)[:, :3]
    peak = float(np.percentile(rgb.max(axis=1), 99.5)) if rgb.size else 1.0
    scale = 1.0 / peak if peak > 1.0 else 1.0
    out = px.reshape(-1, 4).copy()
    out[:, :3] = np.clip(out[:, :3] * scale, 0, 1)
    out[:, 3] = 1.0
    ldr = bpy.data.images.new("sparkloom_lightmap_ldr", size, size, alpha=False)
    ldr.pixels.foreach_set(out.ravel())
    ldr.filepath_raw = out_png
    ldr.file_format = "PNG"
    ldr.save()

    for nt, uv, tex in added:  # el GLB no debe llevar los nodos de horneado
        nt.nodes.remove(tex)
        nt.nodes.remove(uv)
    lights = [o for o in scene.objects if o.type == "LIGHT" and o.name.startswith("sparkloom_")]
    for o in lights:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.object.select_all(action="DESELECT")
    keep = [o for o in scene.objects if o.type in ("MESH", "EMPTY", "ARMATURE")]
    for o in keep:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=a["output"], export_format="GLB", use_selection=True,
                              export_texcoords=True, export_apply=True)
    return {"output": a["output"], "lightmap_png": out_png, "lightmap_hdr": out_hdr, "mallas": len(meshes),
            "tam": size, "uv": 1, "escala_png": scale, "sin_ruido": clean is not None, "pico": peak, "dispositivo": dev or "CPU"}


fc.main_guard(run)
