"""Corta un modelo 3D en capas horizontales para sprite stacking (pixel art que gira en falso 3D).

A diferencia de deducir el volumen de 4 vistas dibujadas, aquí el corte es exacto: huecos, bajos de un
coche o el interior de un arco salen bien. Cada vóxel dentro de la malla toma el color de la superficie
más cercana (textura base por UV, color del material o color de vértice).

args: input, out (png de la tira), width (px del lado mayor en planta), slices (0 = proporcional),
      max_dist_px (grosor de piel coloreada; el interior lleva el color más cercano igualmente)
Salida: tira horizontal de capas, la del suelo a la izquierda, frente del modelo hacia abajo (+y),
        como espera la skill sprite-stacking (danielwh2, MIT).
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402
from mathutils.interpolate import poly_3d_calc  # noqa: E402

import sparkloom_common as fc  # noqa: E402


def _image_of(mat):
    """(pixels HxWx4 float, base_color) del material: imagen conectada a Base Color si la hay."""
    if mat is None:
        return None, (0.7, 0.7, 0.7, 1.0)
    base = tuple(mat.diffuse_color)
    if mat.use_nodes and mat.node_tree:
        for n in mat.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                inp = n.inputs.get("Base Color")
                base = tuple(inp.default_value)
                stack = [link.from_node for link in inp.links]
                seen = set()
                while stack:
                    node = stack.pop()
                    if node in seen:
                        continue
                    seen.add(node)
                    if node.type == "TEX_IMAGE" and node.image and node.image.size[0] > 0:
                        im = node.image
                        w, h = im.size
                        px = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, im.channels)
                        if im.channels == 3:
                            px = np.concatenate([px, np.ones((h, w, 1), np.float32)], 2)
                        return px, base
                    stack += [link.from_node for i in node.inputs for link in i.links]
    return None, base


def to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def run(a):
    fc.reset_scene()
    objs = [o for o in fc.import_any(a["input"]) if o.type == "MESH"]
    if not objs:
        raise RuntimeError("El archivo no tiene mallas")
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    me = obj.data
    me.calc_loop_triangles()
    bvh = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())

    lo = Vector([min(v.co[i] for v in me.vertices) for i in range(3)])
    hi = Vector([max(v.co[i] for v in me.vertices) for i in range(3)])
    ext = hi - lo
    width = int(a.get("width", 48))
    px = max(ext.x, ext.y) / width  # metros por píxel
    w, h = max(1, math.ceil(ext.x / px)), max(1, math.ceil(ext.y / px))
    n = int(a.get("slices") or 0) or max(2, round(ext.z / px))
    dz = ext.z / n

    mats = [_image_of(s.material) for s in obj.material_slots] or [(None, (0.7, 0.7, 0.7, 1.0))]
    uv = me.uv_layers.active
    col = me.color_attributes.active_color if me.color_attributes else None

    def colour(face_i, p):
        poly = me.polygons[face_i]
        img, base = mats[min(poly.material_index, len(mats) - 1)]
        verts = [me.vertices[v].co for v in poly.vertices]
        wts = poly_3d_calc(verts, p)
        if img is not None and uv is not None:
            u = sum(uv.data[li].uv.x * wt for li, wt in zip(poly.loop_indices, wts))
            v = sum(uv.data[li].uv.y * wt for li, wt in zip(poly.loop_indices, wts))
            ih, iw = img.shape[:2]
            c = img[min(ih - 1, max(0, int((v % 1.0) * ih))), min(iw - 1, max(0, int((u % 1.0) * iw)))]
            return np.array(c[:3])
        if col is not None:
            idx = poly.loop_indices if col.domain == "CORNER" else poly.vertices
            return np.array(sum((Vector(col.data[i].color[:3]) * wt for i, wt in zip(idx, wts)), Vector((0, 0, 0))))
        return np.array(base[:3])

    strip = np.zeros((h, w * n, 4), np.float32)
    filled = 0
    for k in range(n):
        z = lo.z + (k + 0.5) * dz
        for r in range(h):
            y = hi.y - (r + 0.5) * px  # fila 0 = detrás (+Y); el frente (-Y) queda abajo
            for c in range(w):
                p = Vector((lo.x + (c + 0.5) * px, y, z))
                hit = bvh.find_nearest(p)
                if hit[0] is None:
                    continue
                loc, nor, fi, _d = hit
                if (p - loc).dot(nor) > 0:  # fuera de la malla
                    continue
                strip[r, k * w + c, :3] = colour(fi, loc)
                strip[r, k * w + c, 3] = 1.0
                filled += 1
    strip[..., :3] = to_srgb(strip[..., :3])
    out = a["out"]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    img = bpy.data.images.new("sparkloom_stack", w * n, h, alpha=True)
    img.pixels[:] = np.flipud(strip).ravel()
    img.filepath_raw = out
    img.file_format = "PNG"
    img.save()
    return {"output": out, "capas": n, "ancho": w, "alto": h, "metros_por_px": round(px, 5),
            "voxeles": filled, "frente": "abajo (+y)", "suelo": "capa de la izquierda"}


if __name__ == "__main__":
    fc.main_guard(run)
