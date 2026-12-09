"""Retoque de texturas por zona.

mode "mask":  dada una caja (0-1) sobre una vista de la revisión (front/34/side/back), lanza
              rayos desde la misma cámara de las previews, encuentra los triángulos tocados y
              pinta su zona en el mapa UV -> una máscara por textura + la textura extraída.
mode "apply": sustituye las texturas por las versiones arregladas, reexporta el GLB y
              vuelve a renderizar las vistas.

args mask:  input, out_dir, view, box [x0, y0, x1, y1], grow (px)
args apply: input, output, images {nombre: png}, preview_dir, name
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import mathutils  # noqa: E402
import numpy as np  # noqa: E402

import sparkloom_common as fc  # noqa: E402

VIEWS = {"front": 0, "34": 45, "side": 90, "back": 180}


def meshes(objs):
    return [o for o in objs if o.type == "MESH" and "colonly" not in o.name]


def base_image(obj):
    for slot in obj.material_slots:
        m = slot.material
        if not m or not m.node_tree:
            continue
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and bsdf.inputs["Base Color"].is_linked:
            node = bsdf.inputs["Base Color"].links[0].from_node
            if node.type == "TEX_IMAGE" and node.image:
                return node.image
    return None


def preview_camera(scene, objs, view: str, size: int = 384):
    """Misma cámara que process_mesh.previews (para que la caja coincida con la imagen)."""
    mn, mx = fc.world_bbox(objs)
    center = (mn + mx) / 2
    radius = max((mx - mn).length / 2, 1e-3)
    cam = bpy.data.objects.new("sparkloom_cam", bpy.data.cameras.new("sparkloom_cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.lens = 50
    scene.render.resolution_x = scene.render.resolution_y = size
    dist = radius / math.tan(cam.data.angle / 2) * 0.95
    a = math.radians(VIEWS[view])
    cam.location = center + mathutils.Vector((math.sin(a) * dist, -math.cos(a) * dist, dist * 0.35))
    fc.look_at(cam, center)
    bpy.context.view_layer.update()
    return cam


def raster_triangle(mask, uvs, grow):
    h, w = mask.shape
    pts = np.array([[u * w, (1 - v) * h] for u, v in uvs])
    x0, y0 = np.floor(pts.min(0) - grow).astype(int)
    x1, y1 = np.ceil(pts.max(0) + grow).astype(int)
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, w - 1), min(y1, h - 1)
    if x1 < x0 or y1 < y0:
        return
    yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1]
    p = np.stack([xx + 0.5, yy + 0.5], -1)
    a, b, c = pts
    v0, v1 = b - a, c - a
    d = v0[0] * v1[1] - v1[0] * v0[1]
    if abs(d) < 1e-9:
        return
    rel = p - a
    l1 = (rel[..., 0] * v1[1] - v1[0] * rel[..., 1]) / d
    l2 = (v0[0] * rel[..., 1] - rel[..., 0] * v0[1]) / d
    eps = grow / max(1.0, np.abs(d) ** 0.5)
    inside = (l1 >= -eps) & (l2 >= -eps) & (l1 + l2 <= 1 + eps)
    mask[y0:y1 + 1, x0:x1 + 1] |= inside


def save_array(arr, path, name):
    """arr: (h, w, 4) float 0-1 en orientación de PNG (arriba-izquierda)."""
    h, w = arr.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(np.flipud(arr).astype(np.float32).ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def image_array(img):
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    return np.flipud(px.reshape(h, w, 4))


def run_mask(a):
    fc.reset_scene()
    scene = bpy.context.scene
    imported = fc.import_any(a["input"])
    objs = meshes(imported)
    for o in imported:  # las colisiones (invisibles) envuelven el modelo y se quedarían todos los rayos
        if o.type == "MESH" and o not in objs:
            bpy.data.objects.remove(o, do_unlink=True)
    cam = preview_camera(scene, objs, a.get("view", "34"))
    dg = bpy.context.evaluated_depsgraph_get()
    x0, y0, x1, y1 = a["box"]
    frame = [cam.matrix_world @ v for v in cam.data.view_frame(scene=scene)]  # tr, br, bl, tl
    tr, br, bl, tl = frame
    origin = cam.matrix_world.translation
    hits = {}
    n = int(a.get("rays", 64))
    for j in range(n):
        for i in range(n):
            u = x0 + (x1 - x0) * (i + 0.5) / n
            v = y0 + (y1 - y0) * (j + 0.5) / n
            p = tl + (tr - tl) * u + (bl - tl) * v
            ok, _loc, _nrm, face, obj, _m = scene.ray_cast(dg, origin, (p - origin).normalized())
            if ok and obj in objs:
                hits.setdefault(obj.name, set()).add(face)
    out = {}
    grow = float(a.get("grow", 2))
    for oname, faces in hits.items():
        obj = bpy.data.objects[oname]
        img = base_image(obj)
        me = obj.evaluated_get(dg).data
        if img is None or not me.uv_layers:
            continue
        w, h = img.size
        mask = np.zeros((h, w), bool)
        uv = me.uv_layers.active.data
        me.calc_loop_triangles()
        for tri in me.loop_triangles:
            if tri.polygon_index in faces:
                raster_triangle(mask, [uv[li].uv for li in tri.loops], grow)
        if not mask.any():
            continue
        base = os.path.join(a["out_dir"], img.name)
        albedo = image_array(img)
        save_array(albedo, base + "_orig.png", img.name + "_o")
        m4 = np.zeros((h, w, 4), np.float32)
        m4[..., :3] = mask[..., None]
        m4[..., 3] = 1
        save_array(m4, base + "_mask.png", img.name + "_m")
        out[img.name] = {"albedo": base + "_orig.png", "mask": base + "_mask.png",
                         "coverage": round(float(mask.mean()), 4), "faces": len(faces), "object": oname}
    if not out:
        raise RuntimeError("La caja no toca el modelo (revisa la vista y las coordenadas)")
    return {"images": out}


def run_apply(a):
    import process_mesh as pm  # noqa: E402  (mismas previews que el procesado)
    fc.reset_scene()
    scene = bpy.context.scene
    objs = fc.import_any(a["input"])
    replaced = []
    for name, png in a["images"].items():
        old = bpy.data.images.get(name)
        if old is None:
            continue
        new = bpy.data.images.load(png)
        for mat in bpy.data.materials:
            if mat.node_tree:
                for node in mat.node_tree.nodes:
                    if node.type == "TEX_IMAGE" and node.image == old:
                        node.image = new
        bpy.data.images.remove(old)
        new.name = name
        new.pack()
        replaced.append(name)
    pm.select_only(*[o for o in objs if o.type == "MESH"])
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(a["output"]), export_format="GLB",
                              use_selection=True, export_apply=True, export_yup=True)
    for o in objs:   # la malla de colisión envuelve el modelo: en las vistas lo taparía con una caja blanca
        if o.type == "MESH" and "colonly" in o.name:
            o.hide_render = True
    prev = pm.previews(scene, meshes(objs), a["preview_dir"], a["name"]) if a.get("preview_dir") else []
    return {"output": os.path.abspath(a["output"]), "replaced": replaced, "previews": prev}


if __name__ == "__main__":
    fc.main_guard(lambda a: run_apply(a) if a.get("mode") == "apply" else run_mask(a))
