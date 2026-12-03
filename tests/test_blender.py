"""Prueba de los scripts de Blender. Se salta si no está el módulo `bpy` (pip install bpy)."""
import contextlib
import io
import json
import runpy
import sys
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")
SCRIPTS = Path(__file__).resolve().parent.parent / "blender_scripts"


def run_script(name, args, tmp_path):
    argfile = tmp_path / "args.json"
    argfile.write_text(json.dumps(args))
    old = sys.argv
    sys.argv = ["blender", "--", str(argfile)]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            with contextlib.suppress(SystemExit):
                runpy.run_path(str(SCRIPTS / name), run_name="__main__")
    finally:
        sys.argv = old
    line = [ln for ln in buf.getvalue().splitlines() if ln.startswith("FORJA_RESULT ")][-1]
    return json.loads(line[len("FORJA_RESULT "):])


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


def test_render_sprites(tmp_path):
    src = tmp_path / "raw.glb"
    make_glb(src)
    res = run_script("render_sprites.py", {"input": str(src), "out_dir": str(tmp_path / "r"),
                                            "dirs": 4, "size": 64}, tmp_path)
    assert set(res["animations"]) == {"idle_s", "idle_e", "idle_n", "idle_w"}
