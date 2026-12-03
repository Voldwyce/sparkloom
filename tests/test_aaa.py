"""Gráficos 3D de alto nivel: HDRI 360°, modelos web (KTX2/LOD), lightmaps, splats, partículas y sonido 3D,
plantilla three-aaa y prueba de rendimiento."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from forja import aaa, engines, explore, godot, newgame, vfx

ROOT = Path(__file__).resolve().parent.parent


def panorama(w=256, seam=True) -> np.ndarray:
    x = np.linspace(0, 1, w, dtype=np.float32)
    img = np.zeros((w // 2, w, 3), np.float32)
    img[..., 0] = x * 200          # rojo que crece de izquierda a derecha: costura fuerte
    img[..., 2] = 120
    img[w // 8: w // 8 + 6, w // 2: w // 2 + 6] = 255  # "sol"
    return img.astype(np.uint8)


def test_costura_y_polos():
    img = panorama()
    assert aaa.seam_error(img) > 0.2
    fixed = aaa.fix_seam(img)
    assert aaa.seam_error(fixed) < 0.01
    # lejos del borde no cambia nada
    assert np.array_equal(fixed[:, 100:150], img[:, 100:150])
    poles = aaa.fix_poles(fixed)
    assert np.ptp(poles[0].astype(int), axis=0).max() <= np.ptp(fixed[0].astype(int), axis=0).max()


def test_hdr_ida_y_vuelta(tmp_path):
    lin = aaa.to_hdr(panorama(), peak=16)
    assert lin.max() > 10            # el sol pasa a ser una fuente de luz de verdad
    assert lin[40, 10].max() < 1.0   # el resto se queda en rango normal
    p = aaa.write_hdr(tmp_path / "x.hdr", lin)
    assert p.read_bytes().startswith(b"#?RADIANCE")
    back = aaa.read_hdr(p)
    assert back.shape == lin.shape
    assert np.allclose(back, lin, rtol=0.02, atol=0.01)


def test_process_hdri(tmp_path):
    Image.fromarray(panorama(300)).resize((300, 120)).save(tmp_path / "p.png")  # no es 2:1
    r = aaa.process_hdri(tmp_path / "p.png", tmp_path / "out", "cielo", width=256)
    assert r["tam"] == [256, 128]
    assert r["costura_despues"] < r["costura_antes"]
    assert Path(r["hdr"]).is_file() and Path(r["preview"]).is_file()
    tres = aaa.godot_environment("res://cielo.hdr")
    assert "PanoramaSkyMaterial" in tres and 'path="res://cielo.hdr"' in tres


def fake_gltf_transform(calls):
    def run(cmd, **kw):
        calls.append(cmd)
        out = Path(cmd[cmd.index("optimize") + 2])
        out.write_bytes(b"x" * (10 if "--simplify-ratio" in cmd else 50))
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return run


def test_web_model_lods_y_texturas(tmp_path, monkeypatch):
    src = tmp_path / "cofre.glb"
    src.write_bytes(b"y" * 100)
    monkeypatch.setattr(aaa, "_gltf_transform", lambda: ["gltf-transform"])
    monkeypatch.setattr(aaa, "ktx_available", lambda: False)
    calls = []
    r = aaa.web_model(src, tmp_path / "web" / "cofre.glb", lods=(0.5, 0.2), run=fake_gltf_transform(calls))
    assert r["ok"] and r["texturas"] == "webp" and len(r["lods"]) == 2
    assert [Path(x["archivo"]).name for x in r["lods"]] == ["cofre_lod50.glb", "cofre_lod20.glb"]
    assert all("--prune-attributes" in c and c[c.index("--prune-attributes") + 1] == "false" for c in calls)
    assert any("KTX-Software" in w for w in r["avisos"])
    monkeypatch.setattr(aaa, "ktx_available", lambda: True)
    calls.clear()
    r = aaa.web_model(src, tmp_path / "web2" / "cofre.glb", lods=(), run=fake_gltf_transform(calls))
    assert r["texturas"] == "ktx2" and "avisos" not in r
    assert calls[0][calls[0].index("--texture-compress") + 1] == "ktx2"


def test_install_web_con_lods(tmp_path):
    proj = tmp_path / "juego"
    (proj / "public").mkdir(parents=True)
    glb = tmp_path / "cofre.glb"
    glb.write_bytes(b"glb")

    def conv(src, dest, colliders, target):
        Path(dest).write_bytes(b"model")
        return {"output": str(dest)}

    def web_model(p):
        lod = p.with_name(p.stem + "_lod50.glb")
        lod.write_bytes(b"l")
        return {"ok": True, "texturas": "ktx2", "lods": [{"ratio": 0.5, "archivo": str(lod)}]}
    res = engines.install(proj, "public/assets/forja", "models", "cofre", [glb], "web", conv, web_model=web_model)
    e = res["entrada"]
    assert e["texturas"] == "ktx2"
    assert e["lods"] == [{"ratio": 0.5, "archivo": "models/cofre/cofre_lod50.glb"}]
    # en Godot no se toca: Godot genera sus LOD al importar
    res = engines.install(proj, "public/assets/forja", "models", "cofre2", [glb], "web", conv,
                          web_model=lambda p: {"ok": False, "motivo": "sin Node"})
    assert "sin Node" in res["entrada"]["avisos"]


def test_splat_info(tmp_path):
    p = tmp_path / "s.ply"
    p.write_bytes(b"ply\nformat binary_little_endian 1.0\nelement vertex 262144\nproperty float x\nend_header\n"
                  + b"\0" * 64)
    assert aaa.splat_info(p)["gaussianas"] == 262144


def test_particulas_3d_godot():
    t = vfx.godot_particles_3d("explosion", "res://fx/explosion_sheet.png", "explosion", 8, 1, 14)
    assert 'type="GPUParticles3D"' in t
    assert "particles_anim_h_frames = 8" in t and "billboard_mode = 3" in t
    assert "draw_pass_1 = SubResource(\"QuadMesh_1\")" in t
    assert "one_shot = true" in t  # la explosión no es un bucle


def test_sonido_3d_godot():
    t = godot.audio_player_3d("pasos", "res://audio/sfx/pasos/pasos.tres")
    assert 'type="AudioStreamPlayer3D"' in t and 'type="AudioStreamRandomizer"' in t


def test_rendimiento_explore():
    fps = [{"fps": 60}, {"rendimiento": {"backend": "WebGPU", "recomendada": 2,
                                         "niveles": [{"calidad": 3, "fps": 40}, {"calidad": 2, "fps": 70}]}}]
    r = explore.performance(fps, 55)
    assert r["calidad_recomendada"] == 2 and r["motor_grafico"] == "WebGPU" and "aviso" not in r
    r = explore.performance([{"rendimiento": {"niveles": [{"calidad": None, "fps": 20}]}}], 55)
    assert "setQuality" in r["aviso"]
    assert explore.performance([{"fps": 60}]) is None


def test_plantilla_three_aaa(tmp_path):
    files = newgame.scaffold_web(tmp_path, "Mi Juego", "three-aaa")
    assert "src/graficos.js" in files or (tmp_path / "src" / "graficos.js").is_file()
    g = (tmp_path / "src" / "graficos.js").read_text(encoding="utf-8")
    for k in ("WebGPURenderer", "RenderPipeline", "GTAONode", "TRAANode", "BloomNode", "HDRLoader", "setQuality"):
        assert k in g
    pkg = json.loads((tmp_path / "package.json").read_text(encoding="utf-8"))
    assert "three" in pkg["dependencies"]
    assert "pixelated" not in (tmp_path / "index.html").read_text(encoding="utf-8")
    assert engines.get("three-aaa").id == "web"


def test_forja_js_sin_imports_dinamicos():
    # forja.js se copia a juegos Phaser/Pixi/Babylon: no puede importar paquetes que quizá no estén
    js = (ROOT / "engine_files" / "web" / "forja.js").read_text(encoding="utf-8")
    assert "import(" not in js
    for fn in ("threeLoadModelLOD", "threeApplyLightmap", "threeEnvironment", "threeLoadSplat", "threeFlipbook",
               "threeBurst", "threePositionalSound", "threeOptimizedLoader"):
        assert f"export async function {fn}" in js or f"export function {fn}" in js
    if shutil.which("node"):
        assert subprocess.run(["node", "--check", str(ROOT / "engine_files" / "web" / "forja.js")]).returncode == 0


def _has_bpy():
    return subprocess.run([sys.executable, "-c", "import bpy"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _has_bpy(), reason="sin bpy")
def test_lightmap_blender(tmp_path):
    scene = tmp_path / "escena.glb"
    subprocess.run([sys.executable, "-c", f"""
import bpy
bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.mesh.primitive_plane_add(size=6)
bpy.ops.mesh.primitive_cube_add(location=(0, 0, 1))
bpy.ops.export_scene.gltf(filepath=r"{scene}", export_format="GLB")
"""], check=True, capture_output=True)
    args = tmp_path / "a.json"
    args.write_text(json.dumps({"input": str(scene), "output": str(tmp_path / "o.glb"),
                                "lightmap": str(tmp_path / "lm.png"), "size": 128, "samples": 4}))
    p = subprocess.run([sys.executable, str(ROOT / "blender_scripts" / "bake_lightmap.py"), "--", str(args)],
                       capture_output=True, text=True, env={**os.environ})
    line = [x for x in p.stdout.splitlines() if x.startswith("FORJA_RESULT ")]
    assert line, p.stdout[-2000:] + p.stderr[-2000:]
    r = json.loads(line[-1][len("FORJA_RESULT "):])
    assert r["mallas"] == 2 and r["uv"] == 1
    lm = np.asarray(Image.open(tmp_path / "lm.png").convert("L"))
    assert lm.max() > 100 and lm.min() < 60   # hay luz y hay sombra del cubo
    d = (tmp_path / "o.glb").read_bytes()
    n = int.from_bytes(d[12:16], "little")
    j = json.loads(d[20:20 + n])
    assert all("TEXCOORD_1" in pr["attributes"] for m in j["meshes"] for pr in m["primitives"])


def test_importar_frames_de_fuera(tmp_path):
    from PIL import ImageDraw
    from forja import vfx_engines
    sh = Image.new("RGB", (256, 128), "black")
    d = ImageDraw.Draw(sh)
    for i in range(6):  # 4x2 con las dos últimas celdas vacías (como exporta EmberGen)
        c, r = i % 4, i // 4
        d.ellipse((c * 64 + 20, r * 64 + 20, c * 64 + 44, r * 64 + 44), fill=(255, 140, 30))
    sh.save(tmp_path / "fuego.png")
    frames = vfx_engines.import_frames(tmp_path / "fuego.png", tmp_path / "out", 32, "4x2")
    assert len(frames) == 6
    im = Image.open(frames[0])
    assert im.size == (32, 32) and im.mode == "RGBA"
    assert im.getchannel("A").getextrema()[0] == 0  # el negro pasa a transparente
    with pytest.raises(SystemExit):
        vfx_engines.import_frames(tmp_path / "fuego.png", tmp_path / "o2", 32)


def test_negativo_en_el_mismo_nodo():
    from forja import comfy
    wf = {"1": {"class_type": "MossSoundEffectV2Generate", "_meta": {"title": "FORJA_PROMPT"},
                "inputs": {"prompt": "", "negative_prompt": "", "seconds": 10.0}}}
    out = comfy.patch(wf, prompt="door creak", negative="music")
    assert out["1"]["inputs"]["prompt"] == "door creak" and out["1"]["inputs"]["negative_prompt"] == "music"
