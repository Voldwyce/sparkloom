"""Monta una escena y la renderiza (imagen, giratoria o frames), o genera geometría para exportar.

args:
  modelos: [ruta | "archivo.blend:Coleccion"]          lo que se importa
  generadores: [{blend, grupo, params{nombre: valor}, sobre: "plano"|"cubo"|"curva"|nombre_objeto,
                 tam: [x, y], aplicar: bool}]           nodos de geometría de un .blend (Buildify, hiedra...)
  ops: [{op: "categoria.operador", args{}, objeto: nombre|null}]   operadores de addons (BagaPie, Grungit...)
  hdri: ruta .hdr/.exr | null (cielo físico con sol)   fuerza_hdri, rotacion_hdri (grados)
  suelo: "sombra" | "plano" | null
  camara: {modo: "auto", elevacion: 20, azimut: 35, lente: 50, margen: 1.15} o {ubicacion, mirar}
  motor: "eevee" | "cycles" | "workbench"   muestras, gpu (bool)
  resolucion: [w, h]   salida: .png | carpeta (si giratoria)   giratoria: N fotogramas (0 = foto)
  niebla: densidad volumétrica (0 = nada)   dof: distancia focal f/ (0 = nada)
  contorno: bool (líneas tipo cómic con Freestyle)
  exportar: .glb (exporta la escena generada en lugar de renderizar o además)
  guardar_blend: ruta .blend para retocar a mano
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import sparkloom_common as fc  # noqa: E402


def _importar(spec):
    if ".blend:" in spec or spec.lower().endswith(".blend"):
        ruta, _, col = spec.partition(".blend:")
        ruta = ruta + ".blend" if not ruta.lower().endswith(".blend") else ruta
        antes = set(bpy.data.objects)
        with bpy.data.libraries.load(ruta, link=False) as (src, dst):
            dst.collections = [c for c in src.collections if not col or c == col] if src.collections else []
            if not dst.collections:
                dst.objects = list(src.objects)
        for c in dst.collections:
            if c is not None and c.name not in bpy.context.scene.collection.children:
                bpy.context.scene.collection.children.link(c)
        for o in dst.objects if not dst.collections else []:
            if o is not None:
                bpy.context.scene.collection.objects.link(o)
        return [o for o in bpy.data.objects if o not in antes]
    return fc.import_any(spec)


def _set_inputs(mod, grupo, params):
    hechos = {}
    for it in grupo.interface.items_tree:
        if getattr(it, "item_type", "") == "SOCKET" and it.in_out == "INPUT" and it.name in params:
            v = params[it.name]
            if isinstance(v, str) and v in bpy.data.objects:
                v = bpy.data.objects[v]
            elif isinstance(v, str) and v in bpy.data.materials:
                v = bpy.data.materials[v]
            elif isinstance(v, str) and v in bpy.data.collections:
                v = bpy.data.collections[v]
            try:
                props = getattr(mod, "properties", None)
                if props is not None and hasattr(props, "inputs"):   # Blender 5.x
                    getattr(props.inputs, it.identifier).value = v
                else:                                               # Blender 4.x
                    mod[it.identifier] = v
                hechos[it.name] = True
            except Exception as e:  # noqa: BLE001
                hechos[it.name] = f"{type(e).__name__}: {e}"
    return hechos


def _entradas(grupo):
    return [it.name for it in grupo.interface.items_tree
            if getattr(it, "item_type", "") == "SOCKET" and it.in_out == "INPUT"]


def _generador(g):
    with bpy.data.libraries.load(g["blend"], link=False) as (src, dst):
        if g["grupo"] not in src.node_groups:
            raise ValueError(f"{g['grupo']} no está en {g['blend']}. Hay: {', '.join(src.node_groups)}")
        dst.node_groups = [g["grupo"]]
    grupo = dst.node_groups[0]
    sobre = g.get("sobre", "plano")
    if sobre in bpy.data.objects:
        obj = bpy.data.objects[sobre]
    elif sobre == "cubo":
        bpy.ops.mesh.primitive_cube_add()
        obj = bpy.context.object
    elif sobre == "curva":
        bpy.ops.curve.primitive_bezier_curve_add()
        obj = bpy.context.object
    else:
        bpy.ops.mesh.primitive_plane_add()
        obj = bpy.context.object
    tam = g.get("tam")
    if tam:
        obj.scale = (tam[0], tam[1] if len(tam) > 1 else tam[0], tam[2] if len(tam) > 2 else 1)
    obj.name = g.get("nombre") or grupo.name
    mod = obj.modifiers.new(grupo.name, "NODES")
    mod.node_group = grupo
    hechos = _set_inputs(mod, grupo, g.get("params", {}))
    if g.get("aplicar"):
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return {"objeto": obj.name, "grupo": grupo.name, "entradas": _entradas(grupo), "params": hechos}


def _operador(o):
    cat, _, nom = o["op"].partition(".")
    op = getattr(getattr(bpy.ops, cat), nom)
    obj = bpy.data.objects.get(o.get("objeto") or "") or bpy.context.view_layer.objects.active
    if obj:
        for x in bpy.context.selected_objects:
            x.select_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
    win = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
    if win:
        area = next((a for a in win.screen.areas if a.type == "VIEW_3D"), None)
        with bpy.context.temp_override(window=win, area=area):
            r = op(**o.get("args", {}))
    else:
        r = op(**o.get("args", {}))
    return {"op": o["op"], "resultado": list(r) if isinstance(r, set) else str(r)}


def _formas_de_hueso():
    """Mallas que solo dibujan huesos (el importador de glTF crea una esfera por esqueleto): no cuentan."""
    return {pb.custom_shape for o in bpy.context.scene.objects if o.type == "ARMATURE"
            for pb in o.pose.bones if pb.custom_shape}


def _caja(objs):
    fuera = _formas_de_hueso()
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type in ("MESH", "CURVE", "FONT", "META") and o not in fuera
           for c in o.bound_box]
    if not pts:
        return Vector((0, 0, 0)), 1.0, 0.0
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return (mn + mx) / 2, max((mx - mn).length / 2, 0.01), mn.z


def _mundo(a):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("sparkloom")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    if a.get("hdri"):
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(a["hdri"])
        mp = nt.nodes.new("ShaderNodeMapping")
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp.inputs["Rotation"].default_value[2] = math.radians(a.get("rotacion_hdri", 0))
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
        nt.links.new(mp.outputs[0], env.inputs[0])
        nt.links.new(env.outputs[0], bg.inputs[0])
        bg.inputs[1].default_value = a.get("fuerza_hdri", 1.0)
    else:
        # estudio neutro: cielo suave + sol. (El cielo físico de Blender quema la imagen sin ajustar exposición.)
        bg.inputs[0].default_value = tuple(a.get("color_fondo", (0.42, 0.45, 0.5))) + (1,)
        bg.inputs[1].default_value = a.get("fuerza_fondo", 0.6)
        bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(-40)))
        bpy.context.object.data.energy = a.get("sol", 3.0)
        bpy.context.object.data.angle = math.radians(3)
    if a.get("niebla"):
        vol = nt.nodes.new("ShaderNodeVolumePrincipled")
        vol.inputs["Density"].default_value = float(a["niebla"])
        nt.links.new(vol.outputs[0], nt.nodes["World Output"].inputs["Volume"])


def run(a):
    fc.reset_scene()
    sc = bpy.context.scene
    importados, gens, ops = [], [], []
    for m in a.get("modelos", []):
        importados += _importar(m)
    for g in a.get("generadores", []):
        gens.append(_generador(g))
    for o in a.get("ops", []):
        try:
            ops.append(_operador(o))
        except Exception as e:  # noqa: BLE001
            ops.append({"op": o.get("op"), "error": f"{type(e).__name__}: {e}"})

    if a.get("exportar"):
        bpy.ops.export_scene.gltf(filepath=a["exportar"], export_format="GLB", export_apply=True)

    res = {"importados": len(importados), "generadores": gens, "ops": ops, "exportado": a.get("exportar")}
    if not a.get("salida"):
        if a.get("guardar_blend"):
            bpy.ops.wm.save_as_mainfile(filepath=a["guardar_blend"])
        return res

    escena = [o for o in sc.objects if o.type in ("MESH", "CURVE", "FONT", "META")]
    centro, radio, suelo_z = _caja(escena)
    _mundo(a)
    if a.get("suelo"):
        bpy.ops.mesh.primitive_plane_add(size=radio * 20, location=(centro.x, centro.y, suelo_z))
        pl = bpy.context.object
        pl.name = "suelo_sparkloom"
        if a["suelo"] == "sombra":
            pl.is_shadow_catcher = True
            sc.render.film_transparent = True

    cam = a.get("camara") or {}
    bpy.ops.object.camera_add()
    camo = bpy.context.object
    sc.camera = camo
    camo.data.lens = cam.get("lente", 50)
    if cam.get("ubicacion"):
        camo.location = cam["ubicacion"]
        objetivo = Vector(cam.get("mirar", list(centro)))
    else:
        el, az = math.radians(cam.get("elevacion", 20)), math.radians(cam.get("azimut", 35))
        fov = 2 * math.atan(36 / (2 * camo.data.lens))
        dist = radio * cam.get("margen", 1.15) / math.sin(fov / 2)
        camo.location = centro + Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * dist
        objetivo = centro
    camo.rotation_euler = (objetivo - camo.location).to_track_quat("-Z", "Y").to_euler()
    if a.get("dof"):
        camo.data.dof.use_dof = True
        camo.data.dof.focus_distance = (objetivo - camo.location).length
        camo.data.dof.aperture_fstop = float(a["dof"])

    motor = a.get("motor", "eevee")
    motores = [e.identifier for e in sc.render.bl_rna.properties["engine"].enum_items]
    eevee = next((m for m in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE") if m in motores), "CYCLES")
    sc.render.engine = {"eevee": eevee, "cycles": "CYCLES", "workbench": "BLENDER_WORKBENCH"}.get(motor, "CYCLES")
    if sc.render.engine == "CYCLES":
        sc.cycles.samples = int(a.get("muestras", 64))
        sc.cycles.device = "GPU" if a.get("gpu", True) and fc.enable_gpu() else "CPU"
        sc.cycles.use_denoising = True
    elif "EEVEE" in sc.render.engine:
        try:
            sc.eevee.taa_render_samples = int(a.get("muestras", 64))
            sc.eevee.use_raytracing = True
        except AttributeError:
            pass
    w, h = a.get("resolucion", [1920, 1080])
    sc.render.resolution_x, sc.render.resolution_y = int(w), int(h)
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = a.get("transformada", "AgX") if "AgX" in [
        x.identifier for x in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    if a.get("contorno"):
        sc.render.use_freestyle = True
        sc.render.line_thickness = a.get("grosor", 1.5)

    if a.get("guardar_blend"):
        bpy.ops.wm.save_as_mainfile(filepath=a["guardar_blend"])

    n = int(a.get("giratoria", 0))
    if n:
        piv = bpy.data.objects.new("pivote", None)
        sc.collection.objects.link(piv)
        piv.location = centro
        camo.parent = piv
        camo.location = camo.location - centro
        os.makedirs(a["salida"], exist_ok=True)
        rutas = []
        for i in range(n):
            piv.rotation_euler[2] = 2 * math.pi * i / n
            sc.render.filepath = os.path.join(a["salida"], f"{i:04d}.png")
            bpy.ops.render.render(write_still=True)
            rutas.append(sc.render.filepath)
        res.update(fotogramas=rutas)
    else:
        sc.render.filepath = a["salida"]
        bpy.ops.render.render(write_still=True)
        res.update(salida=a["salida"])
    res.update(motor=sc.render.engine, radio=radio)
    return res


fc.main_guard(run)
