"""Previsualiza una textura con sus mapas sobre una superficie ondulada, al estilo pixel art.

args: albedo, normal (opcional), rugosidad (opcional), output (.png), pixel (int, ancho del render
      antes de ampliar; 0 = render normal), ampliar (int), ondas (bool), contorno (bool),
      fuerza_normal, luz (float), repetir (int: veces que se repite el tile en la superficie)
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402


def main(a):
    fc.reset_scene()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = int(a.get("samples", 32))
    sc.cycles.device = "GPU" if fc.enable_gpu() else "CPU"
    pix = int(a.get("pixel", 160))
    w = pix or 800
    sc.render.resolution_x, sc.render.resolution_y = w, int(w * 0.82)
    if pix:
        sc.cycles.filter_width = 0.01
        sc.cycles.pixel_filter_type = "BOX"
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Standard"

    bpy.ops.mesh.primitive_grid_add(x_subdivisions=140, y_subdivisions=140, size=2)
    pl = bpy.context.object
    if a.get("ondas", True):
        for v in pl.data.vertices:
            v.co.z = 0.045 * math.sin(v.co.x * 7.5 + 1.0) + 0.02 * math.sin(v.co.y * 3.0)
    pl.rotation_euler = (0, 0, math.radians(20))
    bpy.ops.object.shade_smooth()

    mat = bpy.data.materials.new("vista")
    mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    uv = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    rep = float(a.get("repetir", 1))
    mp.inputs["Scale"].default_value = (rep, rep, 1)
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])

    def img(ruta, no_color):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(ruta)
        t.interpolation = "Closest"
        if no_color:
            t.image.colorspace_settings.name = "Non-Color"
        nt.links.new(mp.outputs[0], t.inputs[0])
        return t

    al = img(a["albedo"], False)
    nt.links.new(al.outputs[0], b.inputs["Base Color"])
    if a.get("normal"):
        n = img(a["normal"], True)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = float(a.get("fuerza_normal", 0.8))
        nt.links.new(n.outputs[0], nm.inputs["Color"])
        nt.links.new(nm.outputs[0], b.inputs["Normal"])
    if a.get("rugosidad"):
        r = img(a["rugosidad"], True)
        nt.links.new(r.outputs[0], b.inputs["Roughness"])
    pl.data.materials.append(mat)

    bpy.ops.object.camera_add(location=(0, -2.3, 3.8), rotation=(math.radians(32), 0, 0))
    sc.camera = bpy.context.object
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(55), 0, math.radians(-50)))
    luz = bpy.context.object.data
    luz.energy = float(a.get("luz", 4.0))
    luz.angle = math.radians(25)
    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[1].default_value = 1.6

    if a.get("contorno", True):
        sc.render.use_freestyle = True
        sc.render.line_thickness_mode = "ABSOLUTE"
        sc.render.line_thickness = 1.2 if pix else 3.0
        ls = sc.view_layers[0].freestyle_settings.linesets[0]
        ls.select_by_visibility = True
        ls.select_silhouette = False
        ls.select_border = True
        ls.select_crease = False
        ls.linestyle = ls.linestyle or bpy.data.linestyles.new("contorno")
        ls.linestyle.color = (0, 0, 0)

    sc.render.filepath = a["output"]
    bpy.ops.render.render(write_still=True)
    return {"output": a["output"], "pixel": pix}


fc.main_guard(main)
