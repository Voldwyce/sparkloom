"""Prueba de los scripts de Blender. Se salta si no está el módulo `bpy` (pip install bpy)."""
import contextlib
import io
import json
import runpy
import sys
from pathlib import Path

import pytest
from PIL import Image

bpy = pytest.importorskip("bpy")
SCRIPTS = Path(__file__).resolve().parent.parent / "blender_scripts"


def run_script(name, args, tmp_path):
    argfile = tmp_path / "args.json"
    argfile.write_text(json.dumps(args), encoding="utf-8")
    old = sys.argv
    sys.argv = ["blender", "--", str(argfile)]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            with contextlib.suppress(SystemExit):
                runpy.run_path(str(SCRIPTS / name), run_name="__main__")
    finally:
        sys.argv = old
    line = [ln for ln in buf.getvalue().splitlines() if ln.startswith("SPARKLOOM_RESULT ")][-1]
    return json.loads(line[len("SPARKLOOM_RESULT "):])


def make_glb(path):
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mesh.primitive_monkey_add()
    m = bpy.context.object
    mod = m.modifiers.new("s", "SUBSURF")
    mod.levels = 2
    bpy.ops.object.modifier_apply(modifier="s")
    bpy.ops.mesh.primitive_ico_sphere_add(radius=0.02, location=(2, 0, 0))  # basura flotante
    for o in bpy.data.objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True)


@pytest.mark.parametrize("retopo,tris", [("decimate", 1500), ("quadriflow", 1500)])
def test_process_mesh(tmp_path, retopo, tris):
    src = tmp_path / "raw.glb"
    make_glb(src)
    res = run_script("process_mesh.py", {"input": str(src), "output": str(tmp_path / "o" / "m.glb"),
                                          "height": 1.0, "tris": tris, "tex": 128, "retopo": retopo,
                                          "voxel_res": 96, "preview": False, "min_island": 0.01}, tmp_path)
    assert "error" not in res, res
    assert res["cleanup"]["junk_faces_removed"] > 0
    assert abs(res["result"]["dims_m"][2] - 1.0) < 0.02
    assert res["result"]["tris"] <= tris * 1.3
    assert (tmp_path / "o" / "m.glb").stat().st_size > 1000
    if retopo == "quadriflow":
        assert res["retopo"] == "quadriflow" and res["result"]["quads_pct"] > 90


QR = Path(__file__).resolve().parent.parent / "externos" / "qremeshify"


@pytest.mark.skipif(not (QR / "QRemeshify" / "__init__.py").exists(),
                    reason="sin QRemeshify (sparkloom herramienta qremeshify)")
def test_process_mesh_qremeshify(tmp_path):
    src = tmp_path / "raw.glb"
    make_glb(src)
    res = run_script("process_mesh.py", {"input": str(src), "output": str(tmp_path / "o" / "m.glb"),
                                          "height": 1.0, "tris": 2000, "tex": 128, "retopo": "auto",
                                          "qremeshify_path": str(QR), "preview": False,
                                          "min_island": 0.01}, tmp_path)
    assert "error" not in res, res
    assert res["retopo"] == "qremeshify", res
    assert res["result"]["quads_pct"] >= 99  # rejilla limpia: sin diezmado final que triangule
    assert 0.5 * 2000 <= res["result"]["tris"] <= 1.5 * 2000, res["qremeshify"]


def test_sprite_stack(tmp_path):
    src = tmp_path / "raw.glb"
    make_glb(src)
    res = run_script("sprite_stack.py", {"input": str(src), "out": str(tmp_path / "capas.png"), "width": 16}, tmp_path)
    assert "error" not in res, res
    im = Image.open(tmp_path / "capas.png")
    assert im.width == res["ancho"] * res["capas"] and im.height == res["alto"]
    assert res["voxeles"] > 50 and im.getchannel("A").getbbox()


def test_render_sprites(tmp_path):
    src = tmp_path / "raw.glb"
    make_glb(src)
    res = run_script("render_sprites.py", {"input": str(src), "out_dir": str(tmp_path / "r"),
                                            "dirs": 4, "size": 64}, tmp_path)
    assert set(res["animations"]) == {"idle_s", "idle_e", "idle_n", "idle_w"}


def test_render_cameras(tmp_path):
    from sparkloom import presets
    src = tmp_path / "raw.glb"
    make_glb(src)
    side = presets.camera("lateral")
    res = run_script("render_sprites.py", {"input": str(src), "out_dir": str(tmp_path / "l"), "dirs": side["dirs"],
                                            "elev": side["elev"], "size": 32}, tmp_path)
    assert set(res["animations"]) == {"idle_e", "idle_w"}
    res = run_script("render_sprites.py", {"input": str(src), "out_dir": str(tmp_path / "t"), "dirs": 1,
                                            "elev": 90, "size": 32}, tmp_path)   # cenital sin romper la cámara
    assert (tmp_path / "t" / "idle_s" / "000.png").is_file()
    views = {f"g{i * 90:03d}": i * 90 for i in range(4)}
    res = run_script("render_sprites.py", {"input": str(src), "out_dir": str(tmp_path / "g"), "views": views,
                                            "elev": 20, "size": 32}, tmp_path)
    assert set(res["animations"]) == {"idle_g000", "idle_g090", "idle_g180", "idle_g270"}


def _arm(prefix, scale, name):
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = bpy.context.object
    arm.name = name
    eb = arm.data.edit_bones
    b = eb[0]
    b.name, b.head, b.tail = prefix + "Hips", (0, 0, 100), (0, 0, 120)
    s = eb.new(prefix + "Spine")
    s.head, s.tail, s.parent = (0, 0, 120), (0, 0, 160), b
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.scale = (scale,) * 3
    return arm


def test_apply_animations(tmp_path):
    import math
    bpy.ops.wm.read_homefile(use_empty=True)
    arm = _arm("mixamorig:", 0.01, "Char")
    bpy.ops.mesh.primitive_cube_add(size=30, location=(0, 0, 1.3))
    cube = bpy.context.object
    cube.parent, cube.parent_type, cube.parent_bone = arm, "BONE", "mixamorig:Spine"
    for o in bpy.data.objects:
        o.select_set(True)
    char = tmp_path / "char.fbx"
    bpy.ops.export_scene.fbx(filepath=str(char), use_selection=True, add_leaf_bones=False)
    anims = tmp_path / "anims"
    anims.mkdir()
    for nm in ("Walking", "Idle"):
        bpy.ops.wm.read_homefile(use_empty=True)
        a = _arm("mixamorig1:", 0.01, "Armature")
        a.animation_data_create()
        a.animation_data.action = bpy.data.actions.new(nm)
        pb = a.pose.bones["mixamorig1:Spine"]
        pb.rotation_mode = "XYZ"
        for f, v in ((1, 0), (10, 1), (20, 0)):
            pb.rotation_euler = (math.radians(30 * v), 0, 0)
            pb.keyframe_insert("rotation_euler", frame=f)
        for o in bpy.data.objects:
            o.select_set(True)
        bpy.ops.export_scene.fbx(filepath=str(anims / f"{nm}.fbx"), use_selection=True,
                                 bake_anim=True, add_leaf_bones=False)
    res = run_script("apply_animations.py", {"input": str(char), "anims_dir": str(anims),
                                              "output": str(tmp_path / "out.glb")}, tmp_path)
    assert "error" not in res, res
    assert set(res["animations"]) == {"walking", "idle"}
    assert all(abs(v["escala_cadera"] - 1.0) < 0.05 for v in res["animations"].values())
    assert all(not v["huesos_sin_pareja"] for v in res["animations"].values())


def test_vehicle_parts_and_collision(tmp_path):
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.7))
    body = bpy.context.object
    body.scale = (2, 1, 0.5)
    for x in (-0.7, 0.7):
        for y in (-0.6, 0.6):
            bpy.ops.mesh.primitive_cylinder_add(radius=0.3, depth=0.2, location=(x, y, 0.3), rotation=(1.5708, 0, 0))
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.transform_apply(scale=True)
    bpy.ops.object.join()
    src = tmp_path / "car.glb"
    bpy.ops.export_scene.gltf(filepath=str(src), export_format="GLB")
    res = run_script("process_mesh.py", {"input": str(src), "output": str(tmp_path / "o" / "car.glb"),
                                          "height": 1.5, "tris": 2000, "tex": 128, "keep_parts": True,
                                          "collision": "convex", "normal_bake": False, "preview": False,
                                          "part_names": ["body", "w1", "w2", "w3", "w4"]}, tmp_path)
    assert res["parts"] == ["body", "w1", "w2", "w3", "w4"], res
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(tmp_path / "o" / "car.glb"))
    names = {o.name for o in bpy.data.objects}
    assert "w1_col-convcolonly" in names and "body_col-convcolonly" in names
    wheel = bpy.data.objects["w1"]
    assert abs(wheel.location.z - 0.47) < 0.1      # pivote en el centro de la rueda


def test_weapon_grip(tmp_path):
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0))
    h = bpy.context.object
    h.scale = (0.2, 0.04, 0.04)
    bpy.ops.mesh.primitive_cube_add(location=(1.1, 0, 0))
    b = bpy.context.object
    b.scale = (0.9, 0.15, 0.02)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.transform_apply(scale=True)
    bpy.ops.object.join()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.subdivide(number_cuts=12)
    bpy.ops.object.mode_set(mode="OBJECT")
    src = tmp_path / "sword.glb"
    bpy.ops.export_scene.gltf(filepath=str(src), export_format="GLB")
    res = run_script("process_mesh.py", {"input": str(src), "output": str(tmp_path / "s.glb"), "tris": 400,
                                          "tex": 64, "origin": "grip", "collision": "convex",
                                          "normal_bake": False, "preview": False}, tmp_path)
    gx = res["grip_point"][0]
    assert -1.1 < gx < -0.7                          # dentro del mango, no en la hoja


def test_sprite_normals(tmp_path):
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=(0, 0, 1))
    bpy.ops.object.shade_smooth()
    src = tmp_path / "sphere.glb"
    bpy.ops.export_scene.gltf(filepath=str(src), export_format="GLB")
    run_script("render_sprites.py", {"input": str(src), "out_dir": str(tmp_path / "r"), "dirs": 1,
                                      "size": 64, "elev": 0, "normals": True}, tmp_path)
    from PIL import Image
    im = Image.open(tmp_path / "r" / "idle_s__n" / "000.png").convert("RGBA")
    c = im.getpixel((32, 32))
    left, right = im.getpixel((8, 32)), im.getpixel((55, 32))
    assert c[2] > 240 and left[0] < 80 and right[0] > 180   # Z hacia ti; X izquierda/derecha


def test_module_fit_to_grid(tmp_path):
    src = tmp_path / "raw.glb"
    make_glb(src)
    res = run_script("process_mesh.py", {"input": str(src), "output": str(tmp_path / "w.glb"), "tris": 300,
                                          "tex": 64, "fit_dims": [2.0, 0.2, 3.0], "collision": "trimesh",
                                          "normal_bake": False, "preview": False, "min_island": 0.01}, tmp_path)
    assert res["result"]["dims_m"] == [2.0, 0.2, 3.0] and res["snapped_verts"] > 0


def test_fix_texture_mask_and_apply(tmp_path):
    import numpy as np
    from PIL import Image
    src = tmp_path / "raw.glb"
    make_glb(src)
    run_script("process_mesh.py", {"input": str(src), "output": str(tmp_path / "m" / "m.glb"), "tris": 800,
                                    "tex": 128, "normal_bake": False, "preview": False, "min_island": 0.01}, tmp_path)
    glb = tmp_path / "m" / "m.glb"
    mk = run_script("fix_texture.py", {"mode": "mask", "input": str(glb), "out_dir": str(tmp_path),
                                        "view": "front", "box": [0.35, 0.25, 0.65, 0.5]}, tmp_path)
    info = mk["images"]["m_albedo"]
    assert 0.01 < info["coverage"] < 0.6
    a = np.array(Image.open(info["albedo"]).convert("RGBA"))
    m = np.array(Image.open(info["mask"]).convert("L")) > 127
    a[m, :3] = [255, 0, 255]
    fixed = tmp_path / "fixed.png"
    Image.fromarray(a).save(fixed)
    run_script("fix_texture.py", {"mode": "apply", "input": str(glb), "output": str(glb),
                                   "images": {"m_albedo": str(fixed)}}, tmp_path)
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb))
    img = next(i for i in bpy.data.images if i.size[0] == 128)
    px = np.array(img.pixels[:]).reshape(-1, 4)
    assert ((px[:, 0] > 0.9) & (px[:, 1] < 0.1) & (px[:, 2] > 0.9)).mean() > 0.01


def test_vistas_cerca(tmp_path):
    """Vistas de cerca de un modelo ya hecho, sin las mallas de colisión (que lo taparían)."""
    src = tmp_path / "raw.glb"
    make_glb(src)
    res = run_script("vistas_cerca.py", {"input": str(src), "out_dir": str(tmp_path / "v"), "name": "mono",
                                         "size": 128}, tmp_path)
    assert "error" not in res, res
    assert [Path(p).name for p in res["vistas_cerca"]] == [f"mono_cerca_{v}.png" for v in
                                                          ("front", "34", "side", "back", "arriba")]
    assert Image.open(res["vistas_cerca"][0]).size == (128, 128)


def test_qa_asset(tmp_path):
    """Control de calidad con qa_check (blender-skills, MIT): un modelo limpio pasa y uno con una pieza suelta no."""
    src = tmp_path / "bien.glb"
    make_glb(src)
    res = run_script("qa_asset.py", {"input": str(src), "perfil": "game"}, tmp_path)
    assert "error" not in res, res
    assert "errors" in res["qa"] and "objects" in res["qa"]
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))  # dos cubos exactamente encima: z-fighting
    mal = tmp_path / "mal.glb"
    bpy.ops.export_scene.gltf(filepath=str(mal))
    res = run_script("qa_asset.py", {"input": str(mal), "perfil": "game", "out_dir": str(tmp_path / "qa")}, tmp_path)
    assert res["ok"] is False and res["qa"]["errors"], res
    # con out_dir: vistas con los fallos marcados y de cerca, para comprobar a ojo que son reales
    assert res["marcas"]["zfighting"] > 0 and len(res["vistas"]) == 5 and res["cerca"], res
    assert all(Path(v).is_file() for v in res["vistas"] + res["cerca"])


def test_qa_ignora_la_esfera_de_huesos(tmp_path):
    """El importador de glTF dibuja los huesos con una Icosphere sin material, colgada lejos: no es del modelo."""
    src = _muneco(tmp_path / "muneco.glb")
    res = run_script("qa_asset.py", {"input": str(src), "perfil": "game"}, tmp_path)
    assert "error" not in res, res
    assert not [e for e in res["qa"]["errors"] if "Icosphere" in e], res["qa"]["errors"]


def _muneco(path):
    """Personaje riggeado mínimo: tronco, cabeza, brazos y piernas con pesos automáticos, y un gorro unido al rig."""
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = bpy.context.object
    eb = arm.data.edit_bones
    raiz = eb[0]
    raiz.name, raiz.head, raiz.tail = "pelvis", (0, 0, 0.9), (0, 0, 1.0)
    huesos = {"spine_01": ((0, 0, 1.0), (0, 0, 1.4), "pelvis"), "head": ((0, 0, 1.45), (0, 0, 1.75), "spine_01"),
              "upperarm_l": ((0.15, 0, 1.35), (0.6, 0, 1.35), "spine_01"), "hand_l": ((0.6, 0, 1.35), (0.7, 0, 1.35), "upperarm_l"),
              "upperarm_r": ((-0.15, 0, 1.35), (-0.6, 0, 1.35), "spine_01"), "hand_r": ((-0.6, 0, 1.35), (-0.7, 0, 1.35), "upperarm_r"),
              "thigh_l": ((0.1, 0, 0.9), (0.1, 0, 0.15), "pelvis"), "foot_l": ((0.1, 0, 0.15), (0.1, -0.15, 0.0), "thigh_l"),
              "thigh_r": ((-0.1, 0, 0.9), (-0.1, 0, 0.15), "pelvis"), "foot_r": ((-0.1, 0, 0.15), (-0.1, -0.15, 0.0), "thigh_r")}
    for n, (h, t, p) in huesos.items():
        b = eb.new(n)
        b.head, b.tail, b.parent = h, t, eb[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    partes = []
    for loc, esc in (((0, 0, 1.15), (0.17, 0.1, 0.27)), ((0, 0, 1.6), (0.1, 0.1, 0.13)), ((0.4, 0, 1.35), (0.3, 0.05, 0.05)),
                     ((-0.4, 0, 1.35), (0.3, 0.05, 0.05)), ((0.1, 0, 0.5), (0.06, 0.06, 0.42)), ((-0.1, 0, 0.5), (0.06, 0.06, 0.42)),
                     ((0.1, -0.05, 0.04), (0.05, 0.1, 0.04)), ((-0.1, -0.05, 0.04), (0.05, 0.1, 0.04)),
                     ((0.66, 0, 1.35), (0.05, 0.04, 0.04)), ((-0.66, 0, 1.35), (0.05, 0.04, 0.04))):
        bpy.ops.mesh.primitive_cube_add(location=loc)
        o = bpy.context.object
        o.scale = esc
        bpy.ops.object.transform_apply(scale=True)
        bpy.ops.object.modifier_add(type="SUBSURF")
        o.modifiers[-1].levels = 2
        bpy.ops.object.modifier_apply(modifier=o.modifiers[-1].name)
        partes.append(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in partes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = partes[0]
    bpy.ops.object.join()
    cuerpo = bpy.context.object
    cuerpo.name = "Cuerpo"
    bpy.ops.mesh.primitive_cylinder_add(radius=0.12, depth=0.12, location=(0, 0, 1.78))
    gorro = bpy.context.object
    gorro.name = "Gorro"
    for o in (cuerpo, gorro):
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=str(path), export_skins=True)
    return path


def test_personaje_kit_y_vestir(tmp_path):
    src = _muneco(tmp_path / "muneco.glb")
    out = tmp_path / "kit"
    res = run_script("personaje.py", {"modo": "kit", "input": str(src), "out_dir": str(out), "nombre": "muneco"}, tmp_path)
    assert "error" not in res, res
    assert {"torso", "cabeza", "brazos", "piernas", "pies", "manos"} <= set(res["zonas"]), res
    gorro = [p for p in res["prendas"] if p["id"] == "gorro"][0]
    assert gorro["ranura"] == "cabeza" and "cabeza" not in gorro["tapa"]  # la cara nunca se oculta
    assert (out / "muneco_base.glb").is_file() and (out / "muneco_gorro.glb").is_file()
    # una camiseta sin rig, un poco dentro del cuerpo: vestir la saca fuera, le da pesos y dice qué tapa
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mesh.primitive_cube_add(location=(0, 0, 1.15))
    c = bpy.context.object
    c.scale = (0.175, 0.105, 0.24)
    bpy.ops.object.transform_apply(scale=True)
    bpy.ops.object.modifier_add(type="SUBSURF")
    c.modifiers[-1].levels = 3
    bpy.ops.object.modifier_apply(modifier=c.modifiers[-1].name)
    bpy.ops.export_scene.gltf(filepath=str(tmp_path / "camiseta.glb"))
    res = run_script("personaje.py", {"modo": "vestir", "base": str(out / "muneco_base.glb"), "prenda": str(tmp_path / "camiseta.glb"),
                                      "out_dir": str(out), "nombre": "muneco", "id": "camiseta"}, tmp_path)
    assert "error" not in res, res
    assert res["prenda"]["ranura"] == "torso" and "torso" in res["prenda"]["tapa"] and res["vertices_empujados"] > 0
    kit = json.loads((out / "muneco_kit.json").read_text(encoding="utf-8"))
    assert {p["id"] for p in kit["prendas"]} == {"gorro", "camiseta"}
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(out / "muneco_camiseta.glb"))
    cam = [o for o in bpy.data.objects if o.type == "MESH"][0]
    assert cam.find_armature() is not None and "spine_01" in [g.name for g in cam.vertex_groups]


def test_materiales_de_biblioteca(tmp_path):
    """Una caja con dos materiales: el de la tapa pasa a madera de biblioteca (estilo ambientCG) y todo se hornea
    a una sola textura con las UV del modelo."""
    from PIL import Image as PImage
    mad = tmp_path / "Wood049_1K-PNG"
    mad.mkdir()
    PImage.new("RGB", (64, 64), (150, 90, 40)).save(mad / "Wood049_1K-PNG_Color.png")
    PImage.new("RGB", (64, 64), (128, 128, 255)).save(mad / "Wood049_1K-PNG_NormalGL.png")
    PImage.new("L", (64, 64), 200).save(mad / "Wood049_1K-PNG_Roughness.png")
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mesh.primitive_cube_add()
    o = bpy.context.object
    for nombre, color in (("Cuerpo", (0.1, 0.1, 0.8, 1)), ("Tapa", (0.9, 0.9, 0.9, 1))):
        m = bpy.data.materials.new(nombre)
        m.use_nodes = True
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = color
        o.data.materials.append(m)
    o.data.polygons[0].material_index = 1
    src = tmp_path / "caja.glb"
    bpy.ops.export_scene.gltf(filepath=str(src))
    res = run_script("materiales_biblioteca.py", {"input": str(src), "ver": True}, tmp_path)
    assert {z["material"] for z in res["zonas"]} == {"Cuerpo", "Tapa"}
    out = tmp_path / "out" / "caja_mat.glb"
    res = run_script("materiales_biblioteca.py", {"input": str(src), "out": str(out), "res": 128,
                                                  "zonas": [{"slot": "Tapa", "carpeta": str(mad), "escala": 0.5}]}, tmp_path)
    assert "error" not in res, res
    assert out.is_file() and res["zonas"][0]["ahora"] == "Wood049_1K-PNG"
    col = PImage.open(res["texturas"]["color"]).convert("RGB")
    px = set(col.getdata())
    assert any(abs(r - 150) < 40 and abs(g - 90) < 40 and b < 90 for r, g, b in px), "falta la madera horneada"
    assert any(b > 150 and r < 80 for r, g, b in px), "falta el azul del cuerpo"


def test_materiales_veta_a_lo_largo_de_cada_pieza(tmp_path):
    """Una pata (alta y estrecha) y un tablero (largo y plano) separados: la u de la capa de veta sigue el eje largo
    de cada pieza, así la madera va en vertical en la pata y a lo largo en el tablero."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("mb", SCRIPTS / "materiales_biblioteca.py")
    mb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mb)
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.mesh.primitive_cube_add(scale=(0.05, 0.05, 0.4), location=(0, 0, 0.4))     # pata
    bpy.ops.mesh.primitive_cube_add(scale=(0.6, 0.35, 0.02), location=(0, 0, 0.82))   # tablero
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.join()
    o = bpy.context.object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    assert mb.uv_veta(o) == 2
    uv = o.data.uv_layers[mb.UV_VETA]
    for p in o.data.polygons:
        if abs(p.normal.z) > 0.9:
            continue   # tapas de la pata y caras de arriba/abajo
        us = [uv.data[i].uv.x for i in p.loop_indices]
        vs = [uv.data[i].uv.y for i in p.loop_indices]
        zs = [o.data.vertices[v].co.z for v in p.vertices]
        if p.center.z < 0.8:   # lado de la pata: u = altura
            assert max(us) - min(us) == pytest.approx(max(zs) - min(zs), abs=1e-4)
        elif abs(p.normal.y) > 0.9:   # canto largo del tablero: u = largo (1,2 m)
            assert max(us) - min(us) == pytest.approx(1.2, abs=1e-3) and max(vs) - min(vs) < 0.05
