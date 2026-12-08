"""Sparkloom 4.2: clasificación de addons descargados, generadores de nodos y render."""
import contextlib
import io
import json
import runpy
import sys
import zipfile
from pathlib import Path

import pytest

from sparkloom import addons

SCRIPTS = Path(__file__).resolve().parent.parent / "blender_scripts"


def _zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)
    return path


def test_clasificar_descargas(tmp_path):
    ext = _zip(tmp_path / "Bagapie-11.zip", {"blender_manifest.toml": "id='x'", "__init__.py": ""})
    add = _zip(tmp_path / "EasyHDRI.zip", {"EasyHDRI/__init__.py": "bl_info={}"})
    interno = io.BytesIO()
    with zipfile.ZipFile(interno, "w") as z:
        z.writestr("grt/blender_manifest.toml", "id='grt'")
    nest = _zip(tmp_path / "Game_Rig_Tools_-_Core_Module.zip", {
        "GRT_Blender_4_2.zip": interno.getvalue(), "GRT_Blender_5_0_5_1_5_2.zip": interno.getvalue(),
        "GRT_Blender_3_3.zip": interno.getvalue()})
    blend = tmp_path / "buildify_1.0.blend"
    blend.write_bytes(b"BLENDER")
    clave = tmp_path / "Key Algo.txt"
    clave.write_text("SECRETO", encoding="utf-8")
    rd = _zip(tmp_path / "RetroDiffusion15.zip", {"README.txt": "x"})
    py = tmp_path / "PixelArtAddon_v_3_2.py"
    py.write_text("bl_info = {'name': 'x'}", encoding="utf-8")
    assert addons.clasificar(ext)["tipo"] == "extension"
    assert addons.clasificar(add)["tipo"] == "addon"
    c = addons.clasificar(nest, (5, 2))
    assert c["tipo"] == "anidado" and c["interno"] == "GRT_Blender_5_0_5_1_5_2.zip"
    assert addons.clasificar(nest, (4, 4))["interno"] == "GRT_Blender_4_2.zip"
    assert addons.clasificar(blend)["tipo"] == "blend" and "comercial" in addons.clasificar(blend)["licencia"]
    assert addons.clasificar(clave)["tipo"] == "clave"
    assert addons.clasificar(rd)["tipo"] == "descartado"
    assert addons.clasificar(py)["tipo"] == "addon"
    plan = addons.preparar(tmp_path, (5, 2), tmp_path / "tmp")
    assert {Path(x["instalar"]).name for x in plan["blender"]} >= {"Bagapie-11.zip", "EasyHDRI.zip",
                                                                     "GRT_Blender_5_0_5_1_5_2.zip"}
    assert all("Key" not in json.dumps(v) for v in plan.values())   # las claves no entran en el plan
    out = addons.copiar_blends(plan, tmp_path / "assets")
    assert (tmp_path / "assets" / "buildify_1.0.blend").is_file() and len(out) == 1


def test_aseprite_ext(tmp_path):
    e = _zip(tmp_path / "CleanRotate.aseprite-extension", {"package.json": "{}", "x.lua": ""})
    plan = {"aseprite": [addons.clasificar(e)]}
    assert addons.instalar_aseprite(plan, tmp_path / "ext") == ["CleanRotate"]
    assert (tmp_path / "ext" / "CleanRotate" / "package.json").is_file()


bpy = None


def _run(name, args, tmp_path):
    argfile = tmp_path / f"{name}.json"
    argfile.write_text(json.dumps(args), encoding="utf-8")
    old = sys.argv
    sys.argv = ["blender", "--", str(argfile)]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.suppress(SystemExit):
            runpy.run_path(str(SCRIPTS / name), run_name="__main__")
    finally:
        sys.argv = old
    line = [ln for ln in buf.getvalue().splitlines() if ln.startswith("SPARKLOOM_RESULT ")][-1]
    return json.loads(line[len("SPARKLOOM_RESULT "):])


def _torre(path):
    import bpy as b
    b.ops.wm.read_homefile(use_empty=True)
    ng = b.data.node_groups.new("Torre", "GeometryNodeTree")
    ng.use_fake_user = True
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Pisos", in_out="INPUT", socket_type="NodeSocketInt").default_value = 3
    i, o = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    cube = ng.nodes.new("GeometryNodeMeshCube")
    comb = ng.nodes.new("ShaderNodeCombineXYZ")
    comb.inputs[0].default_value = comb.inputs[1].default_value = 1
    ng.links.new(i.outputs["Pisos"], comb.inputs[2])
    ng.links.new(comb.outputs[0], cube.inputs["Size"])
    ng.links.new(cube.outputs[0], o.inputs[0])
    b.ops.wm.save_as_mainfile(filepath=str(path))


def test_generar_y_render(tmp_path):
    pytest.importorskip("bpy")
    blend = tmp_path / "torre.blend"
    _torre(blend)
    glb = tmp_path / "torre.glb"
    r = _run("render_escena.py", {"generadores": [{"blend": str(blend), "grupo": "Torre", "params": {"Pisos": 6},
                                                    "aplicar": True}], "exportar": str(glb)}, tmp_path)
    assert r["generadores"][0]["params"] == {"Pisos": True} and glb.is_file()
    import bpy as b
    b.ops.wm.read_homefile(use_empty=True)
    b.ops.import_scene.gltf(filepath=str(glb))
    assert round(max(o.dimensions[1] for o in b.data.objects if o.type == "MESH"), 1) == 6.0 or \
        round(max(o.dimensions[2] for o in b.data.objects if o.type == "MESH"), 1) == 6.0
    png = tmp_path / "t.png"
    r = _run("render_escena.py", {"modelos": [str(glb)], "salida": str(png), "motor": "cycles", "muestras": 1,
                                   "resolucion": [64, 36], "suelo": "sombra", "gpu": False}, tmp_path)
    assert png.is_file() and r["importados"] >= 1 and r["motor"] == "CYCLES"


def test_cli_render_registrado():
    from sparkloom.cli import build_parser
    p = build_parser()
    for o in (["render", "x.glb", "--giratoria", "12"], ["generar", "Buildify", "--param", "Pisos=4"],
              ["addons", "lista"]):
        assert p.parse_args(o).fn


def test_zip_blend_ignora_metadatos_de_mac(tmp_path):
    z = _zip(tmp_path / "Tiny Eye.zip", {"Tiny Eye.blend": "BLENDER", "__MACOSX/._Tiny Eye.blend": "x",
                                         "._Otro.blend": "x"})
    (tmp_path / "._suelto.blend").write_text("x", encoding="utf-8")
    plan = addons.preparar(tmp_path, (5, 2), tmp_path / "tmp")
    out = addons.copiar_blends(plan, tmp_path / "assets")
    assert [Path(b["blend"]).name for b in out] == ["Tiny Eye.blend"]
    assert addons.clasificar(z)["tipo"] == "zip_blend"
