"""Convierte una malla generada por IA en un asset listo para Godot.

Uso (lo lanza sparkloom):  blender -b --python process_mesh.py -- args.json

args: input, output, name, height, tris, tex,
      retopo (auto|qremeshify|quadriflow|decimate|voxel|none), qremeshify_path,
      voxel_res, normal_bake, psx_tex, min_island, preview, preview_dir,
      collision (none|convex|trimesh), origin (base|center|grip),
      keep_parts (bool), part_names (lista), min_part (fracción de caras para ser pieza)
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402  (bpy antes que bmesh)
import bmesh  # noqa: E402
import mathutils  # noqa: E402

import sparkloom_common as fc  # noqa: E402


# ------------------------------------------------------------------ helpers
def select_only(*objs, active=None):
    for o in list(bpy.context.scene.objects):
        if o is not None:
            o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or objs[-1]


def join_meshes(objs):
    meshes = [o for o in objs if o.type == "MESH"]
    if not meshes:
        raise RuntimeError("El archivo no contiene mallas")
    for o in meshes:
        o.data = o.data.copy()  # evita transformar datos compartidos dos veces
        o.data.transform(o.matrix_world)
        o.parent = None
        o.matrix_world = mathutils.Matrix.Identity(4)
    for o in list(objs):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    if len(meshes) > 1:
        select_only(*meshes, active=meshes[0])
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active if len(meshes) > 1 else meshes[0]
    return obj


def clean(obj, merge_dist: float, min_island: float) -> dict:
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    v0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge_dist)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=merge_dist * 0.1)
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    # Elimina "islas" diminutas (basura flotante típica de la IA)
    removed = 0
    if min_island > 0 and bm.faces:
        bm.faces.ensure_lookup_table()
        seen, islands = set(), []
        for f in bm.faces:
            if f.index in seen:
                continue
            stack, isl = [f], []
            seen.add(f.index)
            while stack:
                cur = stack.pop()
                isl.append(cur)
                for e in cur.edges:
                    for nf in e.link_faces:
                        if nf.index not in seen:
                            seen.add(nf.index)
                            stack.append(nf)
            islands.append(isl)
        total = len(bm.faces)
        junk = [f for isl in islands if len(isl) < max(8, total * min_island) for f in isl]
        if junk and len(junk) < total * 0.5:
            removed = len(junk)
            bmesh.ops.delete(bm, geom=junk, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return {"merged_verts": v0 - len(me.vertices), "junk_faces_removed": removed}


def normalize(obj, height):
    mn, mx = fc.world_bbox([obj])
    dims = mx - mn
    s = (height / dims.z) if (height and dims.z > 0) else 1.0
    center = mathutils.Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
    obj.data.transform(mathutils.Matrix.Diagonal((s, s, s, 1)) @ mathutils.Matrix.Translation(-center))
    obj.data.update()
    return s


def face_count(obj):
    return len(obj.data.polygons)


def apply_modifier_eval(obj, mod):
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    old = obj.data
    obj.modifiers.remove(mod)
    obj.data = new
    bpy.data.meshes.remove(old)


def tri_count(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def decimate(obj, target_tris):
    n = tri_count(obj)
    if n <= target_tris:
        return
    mod = obj.modifiers.new("sparkloom_dec", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = max(0.0005, target_tris / n)
    mod.use_collapse_triangulate = False
    apply_modifier_eval(obj, mod)


def unsubdivide(obj, target_tris, max_iter=3) -> int:
    """Reduce una malla de quads sin triangularla (deshace subdivisiones): cada pasada
    quita ~3/4 de las caras en las zonas de rejilla regular. Devuelve las pasadas útiles."""
    done = 0
    respaldo = obj.data.copy()
    for _ in range(max_iter):
        n = tri_count(obj)
        if n <= 1.3 * target_tris:
            break
        mod = obj.modifiers.new("sparkloom_unsub", "DECIMATE")
        mod.decimate_type = "UNSUBDIV"
        mod.iterations = 1
        apply_modifier_eval(obj, mod)
        quads = sum(1 for p in obj.data.polygons if len(p.vertices) == 4) / max(1, len(obj.data.polygons))
        if tri_count(obj) > 0.9 * n or quads < 0.9:  # rejilla irregular: no avanza o rompe los quads
            break
        done += 1
        respaldo = obj.data.copy()
    viejo, obj.data = obj.data, respaldo  # se queda la última pasada buena
    if viejo is not respaldo and viejo.users == 0:
        bpy.data.meshes.remove(viejo)
    return done


def voxel(obj, height, res):
    obj.data.remesh_voxel_size = max(height, 1e-3) / res
    obj.data.use_remesh_preserve_volume = True
    select_only(obj)
    bpy.ops.object.voxel_remesh()


def quadriflow(obj, target_tris) -> bool:
    # QuadriFlow rechaza muchas mallas de vóxel densas: se prediezma antes
    decimate(obj, target_tris * 6)
    select_only(obj)
    try:
        r = bpy.ops.object.quadriflow_remesh(target_faces=max(50, int(target_tris // 2)), use_mesh_symmetry=False,
                                             use_preserve_sharp=False, use_preserve_boundary=True,
                                             seed=0)
        return "FINISHED" in r
    except RuntimeError as e:
        print("QuadriFlow falló:", e)
        return False


def has_qremeshify(path=None) -> bool:
    """QRemeshify (GPL-3, gratis) instalado como extensión; o cargado desde una carpeta."""
    try:
        bpy.ops.qremeshify.remesh.get_rna_type()
        return True
    except (AttributeError, KeyError, RuntimeError):
        pass
    if path and os.path.isdir(os.path.join(path, "QRemeshify")):
        sys.path.insert(0, path)
        try:
            import QRemeshify  # noqa: PLC0415
            QRemeshify.register()
            bpy.ops.qremeshify.remesh.get_rna_type()
            return True
        except Exception as e:  # noqa: BLE001
            print("No se pudo cargar QRemeshify:", e)
    return False


def _qremesh_once(obj, scale, sharp_angle):
    sc = bpy.context.scene
    sc.quadwild_props.enableSharp = bool(sharp_angle)  # 0 = sin aristas vivas (rejilla más regular)
    sc.quadwild_props.sharpAngle = sharp_angle or 35
    sc.quadwild_props.enableSmoothing = True
    sc.quadpatches_props.scaleFact = scale
    obj.hide_set(False)
    select_only(obj)
    before = set(bpy.data.objects)
    try:
        r = bpy.ops.qremeshify.remesh()
    except RuntimeError as e:  # QuadWild/quadPatches fallan con algunas mallas: que no tumbe el proceso
        print("QRemeshify falló:", e)
        r = set()
    new = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    obj.hide_set(False)
    if "FINISHED" not in r or not new:
        return None
    return new[-1]


def qremeshify(obj, target_tris, sharp_angle=0) -> dict | None:
    """Retopología en quads con QRemeshify. Ajusta la escala de los quads hasta acercarse
    al presupuesto (caras ~ escala^-1.5, medido) y sustituye la malla de obj."""
    target = max(40, int(target_tris // 2))
    # QuadWild sigue la densidad de la entrada más que la escala (medido: 20k tris -> ~8.4k quads en 30 s;
    # 125k se atasca horas). Prediezmar cerca del presupuesto da una rejilla limpia sin tener que recortar después.
    decimate(obj, max(int(target_tris * 1.25), 800))
    scale, exp, tries, best = 1.0, 0.9, [], None  # exponente medido en personajes: ~0.9
    for _ in range(5):
        new = _qremesh_once(obj, scale, sharp_angle)
        if new is None and not tries:  # primer intento fallido: malla de entrada limpia (vóxel) y repetir
            dims = obj.dimensions
            voxel(obj, max(dims), 160)
            decimate(obj, max(int(target_tris * 1.25), 800))
            new = _qremesh_once(obj, scale, sharp_angle)
            if new is None:  # y si no, con las aristas vivas al revés
                sharp_angle = 0 if sharp_angle else 35
                new = _qremesh_once(obj, scale, sharp_angle)
        if new is None:
            break
        n = face_count(new)
        tries.append({"escala": round(scale, 3), "caras": n, "entrada": tri_count(obj)})
        if best is None or abs(n - target) < abs(face_count(best) - target):
            if best is not None:
                bpy.data.objects.remove(best, do_unlink=True)
            best = new
        else:
            bpy.data.objects.remove(new, do_unlink=True)
        if 0.88 * target <= n <= 1.12 * target:
            break
        saturado = False
        if len(tries) >= 2:  # exponente medido con las dos últimas pasadas
            (s1, n1), (s2, n2) = [(t["escala"], t["caras"]) for t in tries[-2:]]
            if s1 != s2 and n1 > 0 and n2 > 0 and n1 != n2:
                med = -math.log(n2 / n1) / math.log(s2 / s1)
                saturado = med < 0.5 and n > target  # la escala ya apenas baja caras
                exp = max(0.5, min(3.0, med))
        if saturado:  # QuadWild sigue la densidad de la entrada: se aligera la entrada y se repite
            decimate(obj, max(800, int(tri_count(obj) * target / n)))
            continue
        nxt = max(0.05, min(40.0, scale * (n / target) ** (1 / exp)))
        if abs(nxt - scale) < 1e-3:  # ya en el límite: repetir daría lo mismo
            break
        scale = nxt
    if best is None:
        return None
    old = obj.data
    obj.data = best.data.copy()
    for m in list(best.modifiers):  # simetría opcional
        best.modifiers.remove(m)
    bpy.data.objects.remove(best, do_unlink=True)
    bpy.data.meshes.remove(old)
    flipped = recalc_normals_outside(obj)  # QuadWild devuelve muchas caras del revés: el horneado saldría negro
    quads = sum(1 for p in obj.data.polygons if len(p.vertices) == 4)
    return {"intentos": tries, "aristas_vivas": sharp_angle, "caras": face_count(obj), "normales_corregidas": flipped,
            "quads_pct": round(100 * quads / max(1, face_count(obj)))}


def recalc_normals_outside(obj) -> int:
    """Orienta todas las caras hacia fuera. Devuelve cuántas se han dado la vuelta."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    before = [f.normal.copy() for f in bm.faces]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    flipped = sum(1 for f, n in zip(bm.faces, before) if f.normal.dot(n) < 0)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return flipped


def mean_brightness(img) -> float:
    """Brillo medio (0-1) de una imagen de Blender, mirando una muestra de píxeles."""
    px = list(img.pixels[:])
    if not px:
        return 0.0
    step = max(4, (len(px) // 4 // 20000) * 4)
    vals = [(px[i] + px[i + 1] + px[i + 2]) / 3 for i in range(0, len(px) - 3, step)]
    return sum(vals) / max(1, len(vals))


def smooth_shading(obj, angle_deg=40):
    me = obj.data
    for p in me.polygons:
        p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(angle_deg))
    except AttributeError:
        pass


def uv_unwrap(obj, margin):
    me = obj.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=margin)
    fc.pack_uvs(margin)
    bpy.ops.object.mode_set(mode="OBJECT")


def new_material(obj, name, tex, normal_tex=None, nearest=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.85
    img_node = nt.nodes.new("ShaderNodeTexImage")
    img_node.image = tex
    img_node.interpolation = "Closest" if nearest else "Linear"
    nt.links.new(img_node.outputs["Color"], bsdf.inputs["Base Color"])
    nmap_node = None
    if normal_tex is not None:
        nimg = nt.nodes.new("ShaderNodeTexImage")
        nimg.image = normal_tex
        nmap_node = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(nimg.outputs["Color"], nmap_node.inputs["Color"])
        nt.links.new(nmap_node.outputs["Normal"], bsdf.inputs["Normal"])
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    return mat, img_node


def source_images(obj) -> dict:
    """Imágenes de color y de normales del material original (Principled BSDF), si las tiene."""
    out = {}
    for m in obj.data.materials:
        if not m or not m.node_tree:
            continue
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        bc = bsdf.inputs["Base Color"]
        if bc.is_linked and bc.links[0].from_node.type == "TEX_IMAGE" and bc.links[0].from_node.image:
            out.setdefault("base", bc.links[0].from_node.image)
        nm = bsdf.inputs["Normal"]
        if nm.is_linked and nm.links[0].from_node.type == "NORMAL_MAP":
            col = nm.links[0].from_node.inputs["Color"]
            if col.is_linked and col.links[0].from_node.type == "TEX_IMAGE" and col.links[0].from_node.image:
                out.setdefault("normal", col.links[0].from_node.image)
    return out


def zero_metallic(obj) -> int:
    """Quita el metal a los materiales de la malla original antes de hornear: el pase de color difuso de Cycles
    sale negro en superficies metálicas, y TRELLIS exporta metallicFactor 1 con un mapa de metal."""
    n = 0
    for m in obj.data.materials:
        if not m or not m.node_tree:
            continue
        for node in m.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                inp = node.inputs["Metallic"]
                for link in list(inp.links):
                    m.node_tree.links.remove(link)
                inp.default_value = 0.0
                n += 1
    return n


def has_tex_source(obj) -> bool:
    return any(n.type == "TEX_IMAGE" for m in obj.data.materials if m and m.node_tree for n in m.node_tree.nodes)


def bake(scene, high, low, img_node, image, kind, extrusion, margin):
    nt = low.active_material.node_tree
    for n in nt.nodes:
        n.select = False
    img_node.select = True
    nt.nodes.active = img_node
    select_only(high, low, active=low)
    b = scene.render.bake
    b.use_selected_to_active = True
    b.cage_extrusion = extrusion
    b.margin = margin
    if kind == "DIFFUSE":
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=True,
                            cage_extrusion=extrusion, margin=margin)
    else:
        bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT", use_selected_to_active=True,
                            cage_extrusion=extrusion, margin=margin)


def save_image(img, path, size=None):
    if size and img.size[0] != size:
        img.scale(size, size)
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()


def stats(obj) -> dict:
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    nm = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    bm.free()
    mn, mx = fc.world_bbox([obj])
    d = mx - mn
    return {"verts": len(me.vertices), "faces": len(me.polygons),
            "tris": sum(len(p.vertices) - 2 for p in me.polygons),
            "quads_pct": round(100 * sum(1 for p in me.polygons if len(p.vertices) == 4)
                               / max(1, len(me.polygons)), 1),
            "non_manifold_edges": nm, "dims_m": [round(d.x, 3), round(d.y, 3), round(d.z, 3)]}


def stats_many(objs) -> dict:
    per = [stats(o) for o in objs]
    mn, mx = fc.world_bbox(objs)
    d = mx - mn
    out = {k: sum(p[k] for p in per) for k in ("verts", "faces", "tris", "non_manifold_edges")}
    out["quads_pct"] = round(sum(p["quads_pct"] * p["faces"] for p in per) / max(1, out["faces"]), 1)
    out["dims_m"] = [round(d.x, 3), round(d.y, 3), round(d.z, 3)]
    if len(objs) > 1:
        out["parts"] = {o.name: p["tris"] for o, p in zip(objs, per)}
    return out


def previews(scene, objs, out_dir, name, size=384) -> list:
    os.makedirs(out_dir, exist_ok=True)
    fc.setup_cycles(scene, samples=24)
    fc.add_light_rig(scene)
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.film_transparent = False
    mn, mx = fc.world_bbox(objs)
    center = (mn + mx) / 2
    radius = max((mx - mn).length / 2, 1e-3)
    cam = bpy.data.objects.new("sparkloom_cam", bpy.data.cameras.new("sparkloom_cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.lens = 50
    dist = radius / math.tan(cam.data.angle / 2) * 0.95

    def shoot(label, ang):
        a = math.radians(ang)
        cam.location = center + mathutils.Vector((math.sin(a) * dist, -math.cos(a) * dist, dist * 0.35))
        fc.look_at(cam, center)
        p = os.path.join(out_dir, f"{name}_{label}.png")
        scene.render.filepath = p
        bpy.ops.render.render(write_still=True)
        return p

    paths = [shoot(lbl, ang) for lbl, ang in (("front", 0), ("34", 45), ("side", 90), ("back", 180))]
    # Vista de alambre para revisar la topología
    wmat = bpy.data.materials.new("sparkloom_wire")
    wmat.use_nodes = True
    bs = next(n for n in wmat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
    wires = []
    for obj in objs:
        wire = obj.copy()
        wire.data = obj.data.copy()
        scene.collection.objects.link(wire)
        m = wire.modifiers.new("w", "WIREFRAME")
        m.thickness = radius * 0.004
        m.use_replace = True
        m.use_even_offset = False  # con grosor uniforme, las caras diminutas sacan picos enormes en la vista
        m.use_relative_offset = False
        wire.data.materials.clear()
        wire.data.materials.append(wmat)
        wires.append(wire)
    paths.append(shoot("wire", 45))
    for w in wires:
        bpy.data.objects.remove(w, do_unlink=True)
    bpy.data.objects.remove(cam, do_unlink=True)
    return paths


# ----------------------------------------------------------- colisión, origen
def make_collider(low, kind: str, budget: int):
    """Godot crea la colisión al importar: sufijo -convcolonly (convexa) o -colonly (exacta)."""
    if kind not in ("convex", "trimesh"):
        return None
    col = low.copy()
    col.data = low.data.copy()
    col.data.materials.clear()
    while col.data.uv_layers:
        col.data.uv_layers.remove(col.data.uv_layers[0])
    bpy.context.scene.collection.objects.link(col)
    if kind == "convex":
        bm = bmesh.new()
        bm.from_mesh(col.data)
        res = bmesh.ops.convex_hull(bm, input=bm.verts)
        interior = [g for g in res.get("geom_interior", []) if isinstance(g, bmesh.types.BMVert)]
        unused = [g for g in res.get("geom_unused", []) if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.delete(bm, geom=list(set(interior + unused)), context="VERTS")
        bm.to_mesh(col.data)
        bm.free()
        decimate(col, 250)
        col.name = f"{low.name}_col-convcolonly"   # _col: evita choque de nombres en Godot
    else:
        decimate(col, max(200, budget))
        col.name = f"{low.name}_col-colonly"
    col.data.name = col.name
    return col


def find_grip(obj, slices: int = 24):
    """Empuñadura: la zona más estrecha a lo largo del eje más largo (el mango),
    tomando dentro de ella el punto más alejado de la parte más ancha (hoja, cabeza)."""
    co = [v.co.copy() for v in obj.data.vertices]
    mn, mx = fc.world_bbox([obj])
    dims = mx - mn
    ax = max(range(3), key=lambda i: dims[i])
    other = [i for i in range(3) if i != ax]
    lo, length = mn[ax], max(dims[ax], 1e-6)
    prof = []
    for k in range(slices):
        a, b = lo + k * length / slices, lo + (k + 1) * length / slices
        pts = [c for c in co if a <= c[ax] <= b]
        if not pts:
            prof.append(None)
            continue
        ext = [(min(p[i] for p in pts), max(p[i] for p in pts)) for i in other]
        prof.append((sum(e[1] - e[0] for e in ext), ext))
    valid = [k for k, p in enumerate(prof) if p]
    inner = [k for k in valid if 0 < k < slices - 1] or valid
    wmin = min(prof[k][0] for k in inner)
    widest = max(valid, key=lambda k: prof[k][0])
    thin = [k for k in inner if prof[k][0] <= wmin * 1.15]
    k = max(thin, key=lambda k: abs(k - widest))
    # medio paso hacia dentro del mango para no quedar en el pomo
    k = min(max(k + (1 if k < widest else -1), 0), slices - 1) if prof[min(max(k + (1 if k < widest else -1), 0), slices - 1)] else k
    g = mathutils.Vector((0.0, 0.0, 0.0))
    g[ax] = lo + (k + 0.5) * length / slices
    for i, (a, b) in zip(other, prof[k][1]):
        g[i] = (a + b) / 2
    return g


def set_origin(objs, mode, grip_ref=None):
    if mode == "base" or not objs:
        return None
    if mode == "center":
        mn, mx = fc.world_bbox(objs)
        pivot = (mn + mx) / 2
    elif mode == "grip":
        pivot = grip_ref if grip_ref is not None else find_grip(objs[0])
    else:
        return None
    for o in objs:
        o.data.transform(mathutils.Matrix.Translation(-pivot))
        o.data.update()
    return [round(x, 4) for x in pivot]


def pivot_to_center(obj):
    """Cada pieza gira sobre su centro (ruedas, puertas): mueve el origen sin moverla."""
    mn, mx = fc.world_bbox([obj])
    c = (mn + mx) / 2
    obj.data.transform(mathutils.Matrix.Translation(-c))
    obj.location = obj.location + c
    return c


# ------------------------------------------------------------- kits modulares
def fit_to(obj, dims):
    """Escala por ejes para medir exactamente dims (x, y, z) con el origen en el centro de la base."""
    mn, mx = fc.world_bbox([obj])
    cur = mx - mn
    sx, sy, sz = (d / c if c > 1e-6 else 1.0 for d, c in zip(dims, cur))
    center = mathutils.Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
    obj.data.transform(mathutils.Matrix.Diagonal((sx, sy, sz, 1)) @ mathutils.Matrix.Translation(-center))
    obj.data.update()


def snap_bounds(obj, dims, tol=0.03):
    """Lleva a la cara exacta los vértices que casi tocan el límite: las piezas encajan sin rendijas."""
    half = (dims[0] / 2, dims[1] / 2)
    lim = {0: (-half[0], half[0]), 1: (-half[1], half[1]), 2: (0.0, dims[2])}
    moved = 0
    for v in obj.data.vertices:
        for ax, (lo, hi) in lim.items():
            span = (hi - lo) or 1.0
            if abs(v.co[ax] - lo) < tol * span:
                v.co[ax] = lo
                moved += 1
            elif abs(v.co[ax] - hi) < tol * span:
                v.co[ax] = hi
                moved += 1
    obj.data.update()
    return moved


# --------------------------------------------------------------------- piezas
def split_parts(high, min_part: float):
    """Separa islas sueltas. Es pieza si su tamaño (diagonal) supera min_part del total;
    las demás (tornillos, basura) se unen a la pieza más grande."""
    whole = (lambda b: (b[1] - b[0]).length)(fc.world_bbox([high])) or 1.0
    select_only(high)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")
    pieces = [o for o in bpy.context.selected_objects if o.type == "MESH"]

    def diag(o):
        a, b = fc.world_bbox([o])
        return (b - a).length

    big = [o for o in pieces if diag(o) >= whole * min_part]
    if not big:
        big = [max(pieces, key=diag)]
    small = [o for o in pieces if o not in big]
    if small:
        main = max(big, key=diag)
        select_only(main, *small, active=main)
        bpy.ops.object.join()
    return [o for o in big if o.name in bpy.data.objects]


def process_part(scene, high, name, target, tex, a, size, out_dir, retopo):
    low = high.copy()
    low.data = high.data.copy()
    low.name = name
    scene.collection.objects.link(low)
    mn, mx = fc.world_bbox([high])
    used = retopo
    if retopo == "auto":
        retopo = "qremeshify" if has_qremeshify(a.get("qremeshify_path")) else "quadriflow"
        used = retopo
    if retopo == "qremeshify":
        info = qremeshify(low, target, a.get("qr_sharp", 0)) if has_qremeshify(a.get("qremeshify_path")) else None
        if info:
            used = "qremeshify"
            if tri_count(low) > 1.5 * target:  # QuadWild no baja más: primero sin romper los quads
                info["unsubdivide"] = unsubdivide(low, target)
                if info["unsubdivide"]:
                    used = "qremeshify+unsubdivide"
                    info["tris_tras_unsubdivide"] = tri_count(low)
            if tri_count(low) > 1.5 * target:  # y si aún sobra, manda el presupuesto
                decimate(low, target)
                recalc_normals_outside(low)
                used = "qremeshify+decimate (QRemeshify no bajó del presupuesto)"
                info["tris_tras_decimate"] = tri_count(low)
            a.setdefault("_qremeshify", []).append({"pieza": name, **info})
        else:
            used, retopo = "quadriflow (QRemeshify no disponible o falló)", "quadriflow"
    if retopo in ("voxel", "quadriflow"):
        voxel(low, max((mx - mn).z, (mx - mn).length * 0.5), a.get("voxel_res", 256))
    if retopo == "quadriflow":
        if not quadriflow(low, target):
            used = "voxel+decimate (QuadriFlow falló)"
            decimate(low, target)
    elif retopo in ("decimate", "voxel"):
        decimate(low, target)
    smooth_shading(low, a.get("sharp_angle", 40))
    baked = {}
    psx_tex = int(a.get("psx_tex") or 0)
    src = source_images(high)
    if retopo == "decimate" and low.data.uv_layers and src.get("base"):
        # Simplificar conserva las UVs: se reutiliza la textura original (sin hornear, sin pérdida). El horneado
        # selected-to-active fallaba a veces con mallas de TRELLIS (textura negra) y aquí no hace falta.
        color = src["base"].copy()
        color.name = f"{name}_albedo"
        if color.size[0] > tex:
            color.scale(tex, tex)
        normal = None
        if src.get("normal") is not None and a.get("normal_bake", True) and not psx_tex:
            normal = src["normal"].copy()
            normal.name = f"{name}_normal"
            normal.colorspace_settings.name = "Non-Color"
            if normal.size[0] > tex:
                normal.scale(tex, tex)
        new_material(low, f"M_{name}", color, normal, nearest=bool(psx_tex))
        small = max(16, psx_tex * tex // int(a.get("tex", tex))) if psx_tex else None
        save_image(color, os.path.join(out_dir, f"{name}_albedo.png"), small)
        baked["albedo"] = f"{name}_albedo.png"
        if normal is not None:
            save_image(normal, os.path.join(out_dir, f"{name}_normal.png"))
            baked["normal"] = f"{name}_normal.png"
        baked["metodo"] = "textura original (UVs conservadas)"
        return low, used, baked
    if retopo != "none" or not high.data.uv_layers:
        uv_unwrap(low, margin=a.get("uv_margin", 0.01))
        fc.setup_cycles(scene, samples=4)
        color = bpy.data.images.new(f"{name}_albedo", tex, tex, alpha=False)
        normal = None
        if a.get("normal_bake", True) and not psx_tex:
            normal = bpy.data.images.new(f"{name}_normal", tex, tex, alpha=False)
            normal.colorspace_settings.name = "Non-Color"
        mat, cnode = new_material(low, f"M_{name}", color, normal, nearest=bool(psx_tex))
        ext = size * a.get("cage", 0.015)
        margin = max(4, tex // 128)
        zero_metallic(high)
        bake(scene, high, low, cnode, color, "DIFFUSE", ext, margin)
        if mean_brightness(color) < 0.02 and has_tex_source(high):  # casi negro: el bake no encontró la malla
            recalc_normals_outside(low)
            bake(scene, high, low, cnode, color, "DIFFUSE", ext * 3, margin)
            if mean_brightness(color) < 0.02:
                a.setdefault("_avisos", []).append(f"{name}: la textura horneada sale casi negra; revisa la malla")
        small = max(16, psx_tex * tex // int(a.get("tex", tex))) if psx_tex else None
        save_image(color, os.path.join(out_dir, f"{name}_albedo.png"), small)
        baked["albedo"] = f"{name}_albedo.png"
        if normal is not None:
            nnode = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image == normal)
            bake(scene, high, low, nnode, normal, "NORMAL", ext, margin)
            save_image(normal, os.path.join(out_dir, f"{name}_normal.png"))
            baked["normal"] = f"{name}_normal.png"
    return low, used, baked


# --------------------------------------------------------------------- main
def run(a):
    fc.reset_scene()
    scene = bpy.context.scene
    name = a.get("name") or os.path.splitext(os.path.basename(a["output"]))[0]
    out_dir = os.path.dirname(os.path.abspath(a["output"]))
    os.makedirs(out_dir, exist_ok=True)

    high = join_meshes(fc.import_any(a["input"]))
    high.name = f"{name}_high"
    in_stats = {"faces": face_count(high), "tris": tri_count(high)}
    scale = normalize(high, a.get("height"))
    mn, mx = fc.world_bbox([high])
    size = max((mx - mn).length, 1e-3)
    cleaned = clean(high, merge_dist=size * 1e-5, min_island=a.get("min_island", 0.002))
    fit_dims = a.get("fit_dims")
    if fit_dims:
        fit_to(high, fit_dims)
        mn, mx = fc.world_bbox([high])
        size = max((mx - mn).length, 1e-3)
    has_source_tex = any(n.type == "TEX_IMAGE" for m in high.data.materials
                         if m and m.node_tree for n in m.node_tree.nodes)

    highs = split_parts(high, a.get("min_part", 0.12)) if a.get("keep_parts") else [high]
    names = a.get("part_names") or []
    total = sum(tri_count(h) for h in highs) or 1
    target = int(a.get("tris", 3000))
    tex = int(a.get("tex", 1024))
    lows, baked, used = [], {}, a.get("retopo", "decimate")
    def _diag(o):
        lo_, hi_ = fc.world_bbox([o])
        return (hi_ - lo_).length
    for i, h in enumerate(sorted(highs, key=lambda o: -_diag(o))):
        pname = name if len(highs) == 1 else (names[i] if i < len(names) else f"{name}_part{i:02d}")
        share = tri_count(h) / total
        ptex = tex if len(highs) == 1 else max(256, int(tex * max(share, 0.25) ** 0.5) // 64 * 64)
        low, used, b = process_part(scene, h, pname, max(60, int(target * share)), ptex, a, size,
                                    out_dir, a.get("retopo", "decimate"))
        lows.append(low)
        if b:
            baked[pname] = b
    grip = find_grip(highs[0]) if a.get("origin") == "grip" else None  # malla densa: perfil fiable
    for h in highs:
        bpy.data.objects.remove(h, do_unlink=True)

    if fit_dims and len(lows) == 1:
        fit_to(lows[0], fit_dims)  # la simplificación encoge un poco: se reajusta a la medida exacta
    snapped = sum(snap_bounds(low, fit_dims) for low in lows) if fit_dims and a.get("snap", True) else 0
    pivot = set_origin(lows, a.get("origin", "base"), grip)
    if len(lows) > 1:
        for low in lows:
            pivot_to_center(low)
    colliders = [c for c in (make_collider(low, a.get("collision", "none"),
                                           max(200, int(target * 0.15 / len(lows))))
                             for low in lows) if c]

    select_only(*lows, *colliders)
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(a["output"]), export_format="GLB",
                              use_selection=True, export_apply=True, export_yup=True)
    out_stats = stats_many(lows)
    for c in colliders:
        bpy.data.objects.remove(c, do_unlink=True)
    prev = previews(scene, lows, a.get("preview_dir") or out_dir, name) if a.get("preview", True) else []
    cerca = []
    if a.get("preview", True) and a.get("cerca", True):   # revisión de cerca obligatoria (plan A, A4.2)
        cerca = fc.vistas_cerca(scene, lows, a.get("preview_dir") or out_dir, name)
    return {"output": os.path.abspath(a["output"]), "retopo": used, "scale_applied": scale,
            "input": in_stats, "cleanup": cleaned, "result": out_stats, "textures": baked,
            "source_had_textures": has_source_tex, "parts": [lo.name for lo in lows],
            "collision": a.get("collision", "none"), "origin": a.get("origin", "base"),
            "fit_dims": fit_dims, "snapped_verts": snapped,
            "grip_point": pivot if a.get("origin") == "grip" else None, "previews": prev, "previews_cerca": cerca,
            "qremeshify": a.get("_qremeshify"), "avisos": a.get("_avisos", [])}


if __name__ == "__main__":
    fc.main_guard(run)
