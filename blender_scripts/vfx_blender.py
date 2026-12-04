"""Efectos visuales hechos en Blender, sin intervención: una simulación de fluidos (Mantaflow) o un volumen de
ruido animado, renderizados con Cycles como frames con transparencia para una hoja de frames (flipbook).

args: modo ("sim" | "ruido"), tipo, out_dir, frames, size (px del render), res (resolución de la simulación),
      samples, seed, loop, ramp (lista de colores hex para el fuego/brillo), duracion (frames de simulación)

  sim:   explosion · humo · polvo · fuego_sim         (de un solo disparo; humo con luz, fuego con emisión)
  ruido: fuego · aura · niebla · humo_bucle            (bucles perfectos: se funde el final con el principio)
"""
import os
import random
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import sparkloom_common as fc  # noqa: E402

SIM_KINDS = {
    #             flujo   flotación calor  vorticidad  disolver  emite(frames) velocidad
    "explosion": ("BOTH", 0.6, 1.6, 0.35, 0, 4, 3.0),
    "humo": ("SMOKE", 0.9, 0.4, 0.25, 50, 6, 0.6),
    "polvo": ("SMOKE", -0.1, 0.0, 0.3, 40, 3, 1.8),
    "fuego_sim": ("BOTH", 0.4, 1.4, 0.4, 0, 999, 0.4),
}
NOISE_KINDS = ("fuego", "aura", "niebla", "humo_bucle")
DEFAULT_RAMP = ["2b0a05", "8c1d06", "e8590c", "ffb238", "fff3c4"]


def hex_rgba(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, 1.0)


def _ramp(nt, colors):
    cr = nt.nodes.new("ShaderNodeValToRGB")
    els = cr.color_ramp.elements
    while len(els) < len(colors):
        els.new(0.5)
    for i, c in enumerate(colors):
        els[i].position = i / max(1, len(colors) - 1)
        els[i].color = hex_rgba(c)
    return cr


def _camera(scene, half_w, center_z):
    cam = bpy.data.objects.new("sparkloom_cam", bpy.data.cameras.new("sparkloom_cam"))
    scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = half_w * 2
    cam.location = (0, -10, center_z)
    cam.rotation_euler = (np.pi / 2, 0, 0)
    scene.camera = cam
    return cam


def _lights(scene, smoke):
    world = bpy.data.worlds.new("sparkloom_vfx")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35 if smoke else 0.0
    scene.world = world
    if smoke:
        sun = bpy.data.objects.new("sparkloom_sun", bpy.data.lights.new("sparkloom_sun", "SUN"))
        sun.data.energy = 4.0
        sun.rotation_euler = (0.9, 0.4, 0.6)
        scene.collection.objects.link(sun)


def _render_setup(scene, size, samples):
    fc.setup_cycles(scene, samples)
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    try:  # OIDN quita el grano del volumen sin subir muestras
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except (AttributeError, TypeError):
        pass
    scene.cycles.volume_bounces = 1
    scene.cycles.volume_step_rate = 2.0
    try:
        scene.view_settings.view_transform = "Standard"
    except TypeError:
        pass


def _volume_material(name, smoke, colors, emission_attr=None, density_attr="density", density=4.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    out = nt.nodes["Material Output"]
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Density"].default_value = density
    pv.inputs["Density Attribute"].default_value = density_attr
    pv.inputs["Color"].default_value = (0.55, 0.55, 0.57, 1) if smoke else (0.08, 0.06, 0.05, 1)
    pv.inputs["Blackbody Intensity"].default_value = 0.0
    if emission_attr:
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = emission_attr
        cr = _ramp(nt, colors)
        nt.links.new(at.outputs["Fac"], cr.inputs["Fac"])
        nt.links.new(cr.outputs["Color"], pv.inputs["Emission Color"])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = 12.0
        nt.links.new(at.outputs["Fac"], mul.inputs[0])
        nt.links.new(mul.outputs[0], pv.inputs["Emission Strength"])
    nt.links.new(pv.outputs["Volume"], out.inputs["Volume"])
    return mat


# ------------------------------------------------------------------ simulación (Mantaflow)
def run_sim(a, scene):
    kind = a.get("tipo", "explosion")
    flow_type, alpha, beta, vort, dissolve, emit_frames, vel = SIM_KINDS[kind]
    dur = int(a.get("duracion", 48))
    res = int(a.get("res", 64))
    tmp = a.get("cache") or tempfile.mkdtemp(prefix="sparkloom_manta_")

    bpy.ops.mesh.primitive_cube_add(size=4, location=(0, 0, 1.6))
    dom = bpy.context.object
    dom.name = "sparkloom_domain"
    md = dom.modifiers.new("Fluid", "FLUID")
    md.fluid_type = "DOMAIN"
    ds = md.domain_settings
    ds.domain_type = "GAS"
    ds.resolution_max = res
    ds.cache_type = "ALL"
    ds.cache_directory = tmp
    ds.cache_frame_start = 1
    ds.cache_frame_end = dur
    ds.use_adaptive_domain = False
    ds.alpha, ds.beta, ds.vorticity = alpha, beta, vort
    ds.flame_vorticity = 0.6
    ds.burning_rate = 0.9 if kind == "explosion" else 0.6
    ds.flame_smoke = 1.2 if kind == "explosion" else 0.6
    if dissolve:
        ds.use_dissolve_smoke = True
        ds.dissolve_speed = dissolve

    if kind == "polvo":
        bpy.ops.mesh.primitive_cylinder_add(radius=0.9, depth=0.15, location=(0, 0, 0.1))
    else:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.45 if kind == "explosion" else 0.35,
                                              location=(0, 0, 0.5))
    em = bpy.context.object
    em.name = "sparkloom_emisor"
    fm = em.modifiers.new("Fluid", "FLUID")
    fm.fluid_type = "FLOW"
    fs = fm.flow_settings
    fs.flow_type = flow_type
    fs.flow_behavior = "INFLOW"
    fs.flow_source = "MESH"
    fs.surface_distance = 0.6
    fs.use_initial_velocity = True
    fs.velocity_normal = vel
    fs.velocity_random = 0.4
    fs.smoke_color = (0.6, 0.6, 0.6) if kind != "polvo" else (0.55, 0.45, 0.33)
    if flow_type != "SMOKE":
        fs.fuel_amount = 1.6 if kind == "explosion" else 1.0
        fs.temperature = 2.5
    random.seed(int(a.get("seed", 1)))
    em.rotation_euler = (random.random(), random.random(), random.random())
    if emit_frames < dur:  # apaga el emisor: la explosión es un estallido, no un chorro
        for prop in ("density", "fuel_amount", "temperature"):
            fs.keyframe_insert(prop, frame=emit_frames)
            setattr(fs, prop, 0.0)
            fs.keyframe_insert(prop, frame=emit_frames + 1)
    em.hide_render = True

    smoke = kind in ("humo", "polvo")
    mat = _volume_material("sparkloom_gas", smoke or kind == "explosion", a.get("ramp") or DEFAULT_RAMP,
                           emission_attr=None if smoke else "flame", density=6.0 if smoke else 5.0)
    dom.data.materials.append(mat)
    _lights(scene, True)
    _camera(scene, 2.0, 1.6)
    scene.frame_start, scene.frame_end = 1, dur
    if not bpy.app.binary_path:
        raise RuntimeError("Mantaflow no funciona con Blender como módulo de Python (bpy de pip): usa el programa "
                           "Blender ([blender] exe en sparkloom.toml) o el modo 'ruido'")
    bpy.context.view_layer.objects.active = dom
    try:  # hornear antes de renderizar es lo más fiable en segundo plano
        with bpy.context.temp_override(object=dom, active_object=dom, selected_objects=[dom]):
            bpy.ops.fluid.bake_all()
    except RuntimeError:
        ds.cache_type = "REPLAY"  # si no deja hornear, simula al avanzar frame a frame
    n = int(a.get("frames", 16))
    start = 2 if kind != "fuego_sim" else dur // 3
    picks = sorted(set(int(round(x)) for x in np.linspace(start, dur, n)))
    return picks


# ------------------------------------------------------------------ volumen de ruido (bucles)
def run_noise(a, scene):
    kind = a.get("tipo", "fuego")
    n = int(a.get("frames", 16))
    extra = max(4, n // 3)  # frames de más para fundir el final con el principio
    total = n + extra
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))
    vol = bpy.context.object
    vol.name = "sparkloom_volumen"
    mat = bpy.data.materials.new("sparkloom_ruido")
    mat.use_nodes = True
    nt = mat.node_tree
    for nd in list(nt.nodes):
        if nd.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(nd)
    out = nt.nodes["Material Output"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.noise_dimensions = "4D"
    nz.inputs["Scale"].default_value = {"fuego": 2.2, "aura": 3.0, "niebla": 1.2, "humo_bucle": 1.8}[kind]
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.6
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    # forma: separa x, y, z del espacio del objeto (-1..1)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    def math(op, a_, b_=None, clamp=False):
        m = nt.nodes.new("ShaderNodeMath")
        m.operation = op
        m.use_clamp = clamp
        for i, v in enumerate((a_, b_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                nt.links.new(v, m.inputs[i])
        return m.outputs[0]

    h01 = math("MULTIPLY", math("ADD", sep.outputs["Z"], 1.0), 0.5)          # 0 abajo, 1 arriba
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs["X"], comb.inputs["X"])
    nt.links.new(sep.outputs["Y"], comb.inputs["Y"])
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(comb.outputs["Vector"], ln.inputs[0])
    r_xy = ln.outputs["Value"]
    # segundo ruido, más grande, para que el contorno tenga lenguas y jirones en vez de una forma geométrica
    nz2 = nt.nodes.new("ShaderNodeTexNoise")
    nz2.noise_dimensions = "4D"
    nz2.inputs["Scale"].default_value = 1.3
    nz2.inputs["Detail"].default_value = 3.0
    nt.links.new(mp.outputs["Vector"], nz2.inputs["Vector"])
    big = math("MULTIPLY", math("SUBTRACT", nz2.outputs["Fac"], 0.5), 1.4)
    if kind == "fuego":          # llama: cono que se estrecha hacia arriba, roto por el ruido grande
        taper = math("POWER", math("SUBTRACT", 1.0, h01, clamp=True), 1.3)
        raw = math("ADD", math("SUBTRACT", math("MULTIPLY", taper, 0.75), r_xy), math("MULTIPLY", big, taper))
        shape = math("MULTIPLY", math("MULTIPLY", raw, 5.0, clamp=True), math("MULTIPLY", h01, 10.0, clamp=True))
    elif kind == "aura":         # cáscara alrededor de un personaje
        ln3 = nt.nodes.new("ShaderNodeVectorMath")
        ln3.operation = "LENGTH"
        nt.links.new(tc.outputs["Object"], ln3.inputs[0])
        shape = math("SUBTRACT", 1.0, math("MULTIPLY", math("ABSOLUTE", math("SUBTRACT", ln3.outputs["Value"], 0.65)),
                                                  5.0), clamp=True)
    elif kind == "niebla":       # capa baja
        shape = math("SUBTRACT", 1.0, math("MULTIPLY", h01, 2.2), clamp=True)
    else:                        # columna de humo que se abre al subir
        raw = math("ADD", math("SUBTRACT", math("MULTIPLY", math("ADD", h01, 0.4), 0.55), r_xy), big)
        shape = math("MULTIPLY", raw, 3.0, clamp=True)
    noise_c = math("MULTIPLY", math("SUBTRACT", nz.outputs["Fac"], 0.38), 3.5, clamp=True)
    dens = math("MULTIPLY", noise_c, shape)
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Density Attribute"].default_value = ""
    nt.links.new(math("MULTIPLY", dens, 8.0 if kind != "niebla" else 3.0), pv.inputs["Density"])
    pv.inputs["Blackbody Intensity"].default_value = 0.0
    if kind in ("fuego", "aura"):
        heat = math("MULTIPLY", dens, math("SUBTRACT", 1.15, h01) if kind == "fuego" else 1.0, clamp=True)
        cr = _ramp(nt, a.get("ramp") or (DEFAULT_RAMP if kind == "fuego" else ["10063a", "5b2bd6", "b78cff", "f1e6ff"]))
        nt.links.new(heat, cr.inputs["Fac"])
        nt.links.new(cr.outputs["Color"], pv.inputs["Emission Color"])
        nt.links.new(math("MULTIPLY", heat, 14.0), pv.inputs["Emission Strength"])
        pv.inputs["Color"].default_value = (0.05, 0.04, 0.04, 1)
    else:
        pv.inputs["Color"].default_value = (0.7, 0.7, 0.72, 1)
    nt.links.new(pv.outputs["Volume"], out.inputs["Volume"])
    vol.data.materials.append(mat)

    # movimiento: el ruido sube (fuego, humo), deriva (niebla) o gira (aura) y además evoluciona (W)
    speed = {"fuego": -1.6, "aura": -0.5, "niebla": 0.0, "humo_bucle": -0.8}[kind]
    for f, t in ((1, 0.0), (total, 1.0)):
        mp.inputs["Location"].default_value = (0.6 * t if kind == "niebla" else 0.0, 0.0, speed * t)
        mp.inputs["Location"].keyframe_insert("default_value", frame=f)
        nz.inputs["W"].default_value = 1.4 * t + float(a.get("seed", 1))
        nz.inputs["W"].keyframe_insert("default_value", frame=f)
        nz2.inputs["W"].default_value = 0.9 * t + float(a.get("seed", 1)) * 3
        nz2.inputs["W"].keyframe_insert("default_value", frame=f)
    if mat.node_tree.animation_data and mat.node_tree.animation_data.action:
        _linear(mat.node_tree.animation_data.action)
    _lights(scene, kind in ("niebla", "humo_bucle"))
    _camera(scene, 1.0, 1.0)
    scene.frame_start, scene.frame_end = 1, total
    return list(range(1, total + 1)), extra


def _linear(action):
    curves = getattr(action, "fcurves", None)
    if curves is None:  # Blender 5: acciones por capas
        curves = [fc_ for layer in action.layers for strip in layer.strips
                  for bag in strip.channelbags for fc_ in bag.fcurves]
    for cu in curves:
        for k in cu.keyframe_points:
            k.interpolation = "LINEAR"


def _loop_blend(paths, n, extra):
    """Bucle sin salto: los primeros `extra` frames se funden con los que vienen después del final."""
    from PIL import Image  # noqa: PLC0415  (Pillow viene con bpy de pip; si no, no se funde)
    imgs = [np.asarray(Image.open(p).convert("RGBA")).astype(np.float32) for p in paths]
    outs = []
    for i in range(n):
        if i < extra:
            w = i / extra
            px = imgs[i] * w + imgs[i + n] * (1 - w)
        else:
            px = imgs[i]
        outs.append(px)
    return outs


def run(a):
    fc.reset_scene()
    scene = bpy.context.scene
    _render_setup(scene, int(a.get("size", 256)), int(a.get("samples", 32)))
    out_dir = a["out_dir"]
    os.makedirs(out_dir, exist_ok=True)
    mode = a.get("modo", "sim")
    extra = 0
    if mode == "sim":
        picks = run_sim(a, scene)
        dur = scene.frame_end
    else:
        picks, extra = run_noise(a, scene)
        dur = scene.frame_end
    raw = []
    for f in range(scene.frame_start, dur + 1):
        scene.frame_set(f)  # en simulación hay que pasar por todos (Replay)
        if f in picks:
            p = os.path.join(out_dir, f"raw_{f:04d}.png")
            scene.render.filepath = p
            bpy.ops.render.render(write_still=True)
            raw.append(p)
    frames = []
    if mode == "ruido":
        n = len(raw) - extra
        try:
            from PIL import Image
            for i, px in enumerate(_loop_blend(raw, n, extra)):
                p = os.path.join(out_dir, f"{i:03d}.png")
                Image.fromarray(np.clip(px, 0, 255).astype(np.uint8)).save(p)
                frames.append(p)
        except ImportError:
            raw = raw[:n]
    if not frames:
        for i, p in enumerate(raw):
            q = os.path.join(out_dir, f"{i:03d}.png")
            os.replace(p, q)
            frames.append(q)
    for p in raw:
        if os.path.exists(p):
            os.remove(p)
    return {"frames": frames, "out_dir": out_dir, "modo": mode, "tipo": a.get("tipo"),
            "bucle": mode == "ruido", "dispositivo": scene.cycles.device}


fc.main_guard(run)
