"""Control de calidad de un modelo ya hecho con qa_check de blender-skills (MIT): `sparkloom qa`.
Busca caras que se pisan (z-fighting), piezas sueltas, normales invertidas, geometría abierta o degenerada, escala sin
aplicar, UV, pesos del rig y materiales. Con "out_dir", renderiza el modelo con lo que falla marcado (rojo: caras que se
pisan; naranja: caras pegadas espalda con espalda; amarillo: piezas sueltas) para mirarlo y decidir si es real.
Args JSON: {"input": ruta, "perfil": "game|render|print", "max_tris": 300000, "out_dir": carpeta}"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
QA = os.path.join(os.path.dirname(AQUI), ".claude", "skills", "blender-asset-qa", "scripts")
sys.path.insert(0, QA)

import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402


COLORES = {"zfighting": (1.0, 0.02, 0.02), "back_to_back": (1.0, 0.45, 0.0), "floating": (1.0, 0.9, 0.0)}


def formas_de_hueso() -> set:
    """El importador de glTF crea una esfera (Icosphere) para dibujar los huesos: no es parte del modelo, y sin
    quitarla salía como «material vacío» y como punto más bajo del modelo."""
    return {pb.custom_shape for o in bpy.context.scene.objects if o.type == "ARMATURE"
            for pb in o.pose.bones if pb.custom_shape}


def marcas(puntos: dict, radio: float) -> list:
    """Una malla de esferitas de color por tipo de fallo, en los puntos que da qa_check."""
    out = []
    for tipo, pts in puntos.items():
        if not pts:
            continue
        mat = bpy.data.materials.new(f"qa_{tipo}")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*COLORES[tipo], 1.0)
        em.inputs["Strength"].default_value = 3.0
        salida = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        nt.links.new(em.outputs[0], salida.inputs["Surface"])
        nt.nodes.remove(bsdf)
        for p in pts:
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=radio, location=p)
            o = bpy.context.object
            o.name = f"qa_{tipo}"
            o.data.materials.append(mat)
            out.append(o)
    return out


def run(a: dict) -> dict:
    import qa_check  # noqa: PLC0415  (vive en la skill blender-asset-qa)
    fc.reset_scene()
    fc.import_any(a["input"])
    for o in formas_de_hueso():
        bpy.data.objects.remove(o, do_unlink=True)
    for o in list(bpy.context.scene.objects):  # las colisiones (-colonly) solapan el modelo a propósito
        if o.type == "MESH" and "colonly" in o.name.lower():
            bpy.data.objects.remove(o, do_unlink=True)
    mallas = [o.name for o in bpy.context.scene.objects if o.type == "MESH"]
    if not mallas:
        raise RuntimeError("el archivo no tiene mallas")
    res = qa_check.run(objects=mallas, profile=a.get("perfil", "game"), max_tris=int(a.get("max_tris", 300000)))
    if a["input"].lower().endswith((".glb", ".gltf")):   # glTF parte los vértices en cada costura de UV y de normales
        res["warnings"] = [w + " (normal en glTF: costuras de UV y normales; no los sueldes, romperías las UV)"
                           if "duplicate verts" in w else w for w in res.get("warnings", [])]
    out = {"qa": res, "ok": bool(res.get("pass"))}
    puntos = {k: v for k, v in (res.get("points") or {}).items() if v}
    if a.get("out_dir") and puntos:
        import process_mesh as pm  # noqa: PLC0415  (mismas vistas que el procesado)
        objs = [bpy.data.objects[n] for n in mallas]
        lo, hi = fc.world_bbox(objs)
        nuevos = marcas(puntos, max((hi - lo).length * 0.006, 1e-3))
        out["vistas"] = pm.previews(bpy.context.scene, objs + nuevos, a["out_dir"], "qa", size=640)
        out["marcas"] = {k: len(v) for k, v in puntos.items()}
        out["cerca"] = de_cerca(objs, puntos.get("zfighting", []) or puntos.get("floating", []), a["out_dir"], lo, hi)
    return out


def de_cerca(objs, pts: list, out_dir: str, lo, hi, n: int = 3) -> list:
    """Vistas de cerca de los primeros fallos (los más separados entre sí): cámara fuera del modelo, en la
    dirección del centro al punto, para ver si la cara parpadea de verdad."""
    import math  # noqa: PLC0415
    from mathutils import Vector  # noqa: PLC0415
    elegidos = []
    for p in pts:
        v = Vector(p)
        if all((v - e).length > (hi - lo).length * 0.08 for e in elegidos):
            elegidos.append(v)
        if len(elegidos) >= n:
            break
    sc = bpy.context.scene
    centro, tam = (lo + hi) / 2, (hi - lo).length
    cam = bpy.data.objects.new("qa_cam", bpy.data.cameras.new("qa_cam"))   # la de las vistas ya se borró
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.clip_start = tam * 0.001
    rutas = []
    for i, p in enumerate(elegidos):
        d = p - centro
        d = (d if d.length > 1e-6 else Vector((0, -1, 0.3))).normalized()
        cam.location = p + d * tam * 0.18
        fc.look_at(cam, p)
        cam.data.lens = 50
        sc.render.filepath = os.path.join(out_dir, f"qa_cerca_{i}.png")
        bpy.ops.render.render(write_still=True)
        rutas.append(sc.render.filepath)
    return rutas


if __name__ == "__main__":
    fc.main_guard(run)
