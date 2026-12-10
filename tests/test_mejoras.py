"""Referencias/refinado, similitud, materiales, PSX en Godot, LoRA y revisión."""
import json
import threading
import urllib.request
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageDraw

from sparkloom import comfy, godot, materials, pixel, review, training

from .test_core import fake_ai_sprite


def test_lora_patch_and_disable():
    wf = {"1": {"class_type": "LoraLoader", "inputs": {"lora_name": "a.safetensors", "strength_model": 1.0,
                                                       "strength_clip": 1.0, "model": ["2", 0]},
                "_meta": {"title": "SPARKLOOM_LORA"}}}
    on = comfy.patch(wf, lora=("juego.safetensors", 0.7))
    assert on["1"]["inputs"]["lora_name"] == "juego.safetensors" and on["1"]["inputs"]["strength_model"] == 0.7
    off = comfy.patch(wf)
    assert off["1"]["inputs"]["strength_model"] == 0.0 and off["1"]["inputs"]["lora_name"] == "a.safetensors"


def test_similarity_prefers_same_object():
    a = fake_ai_sprite()
    other = Image.new("RGB", a.size, (245, 245, 240))
    ImageDraw.Draw(other).rectangle([100, 300, 500, 380], fill=(30, 160, 40))
    assert pixel.similarity(a, a)["score"] > 0.95
    assert pixel.similarity(a, a)["score"] > pixel.similarity(other, a)["score"] + 0.3


def test_material_maps(tmp_path):
    rng = np.random.default_rng(0)
    img = Image.fromarray(rng.integers(80, 200, (256, 256, 3)).astype("uint8"))
    res = materials.build(img, tmp_path, "piedra", 128, psx_size=32, res_base="res://m/piedra")
    n = np.array(Image.open(res["normal"]))
    assert n.shape == (32, 32, 3) and n[..., 2].mean() > 200      # normales mirando hacia fuera
    t = Path(res["material"]).read_text(encoding="utf-8")
    assert 'path="res://m/piedra/piedra_normal.png"' in t and "texture_filter = 0" in t


def test_seam_ratio():
    grad = np.repeat(np.linspace(0, 255, 64)[:, None], 64, 1)
    img = Image.fromarray(np.dstack([grad] * 3).astype("uint8"))
    assert pixel.seam_ratio(img) > 10 and pixel.seam_ratio(pixel.make_seamless(img)) < pixel.seam_ratio(img)


def test_psx_scene_overrides(tmp_path):
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "project.godot").write_text("", encoding="utf-8")
    src = tmp_path / "s"
    src.mkdir()
    (src / "barril.glb").write_bytes(b"glTF")
    Image.new("RGB", (8, 8)).save(src / "barril_albedo.png")
    godot.install(proj, "assets/sparkloom", "models", "barril", [src / "barril.glb"], psx_nodes=["barril"])
    tscn = (proj / "assets/sparkloom/models/barril/barril.tscn").read_text(encoding="utf-8")
    assert '[node name="barril" parent="."]' in tscn and "material_override" in tscn
    assert (proj / "assets/sparkloom/_psx/psx_lit.gdshader").is_file()
    imp = (proj / "assets/sparkloom/_psx/sparkloom_psx_import.gd").read_text(encoding="utf-8")
    assert 'preload("res://assets/sparkloom/_psx/psx_lit.gdshader")' in imp


def test_training_dataset_and_config(tmp_path):
    imgs = []
    for i in range(13):
        p = tmp_path / f"a{i}.png"
        fake_ai_sprite().resize((64, 64)).save(p)
        imgs.append((p, f"thing {i}"))
    ds = training.build_dataset(imgs, tmp_path / "ds", "mijuego style")
    assert ds["ok"] and (tmp_path / "ds" / "000.txt").read_text(encoding="utf-8").startswith("mijuego style")
    assert Image.open(tmp_path / "ds" / "000.png").size[0] >= 512      # ampliado sin suavizar
    tk = tmp_path / "ai-toolkit" / "config" / "examples"
    tk.mkdir(parents=True)
    (tk / "train_lora_zimage_24gb.yaml").write_text(yaml.safe_dump({
        "job": "extension", "config": {"name": "x", "process": [{"type": "sd_trainer", "network": {"linear": 32},
                                                                  "datasets": [{"folder_path": "/x"}], "train": {"steps": 3000},
                                                                  "sample": {"prompts": ["a"]}}]}}), encoding="utf-8")
    ex = training.find_example(tmp_path / "ai-toolkit", "Tongyi-MAI/Z-Image")
    out = training.make_config(ex, tmp_path / "c.yaml", "estilo", tmp_path / "ds", "mijuego style", 1500, 16,
                               tmp_path / "o")
    c = yaml.safe_load(out.read_text(encoding="utf-8"))["config"]
    p = c["process"][0]
    assert c["name"] == "estilo" and p["train"]["steps"] == 1500 and p["network"]["linear"] == 16
    assert p["datasets"][0]["folder_path"].endswith("ds") and p["trigger_word"] == "mijuego style"


def test_review_server(tmp_path):
    out = tmp_path / "out"
    (out / "silla" / "preview").mkdir(parents=True)
    Image.new("RGB", (8, 8)).save(out / "silla" / "preview" / "_contact.png")
    (out / "silla" / "silla.glb").write_bytes(b"glTF")
    (tmp_path / "secreto.png").write_bytes(b"x")
    from http.server import ThreadingHTTPServer
    srv = ThreadingHTTPServer(("127.0.0.1", 0), review.make_handler(out, "tok", "test"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    page = urllib.request.urlopen(f"{base}/?t=tok").read().decode()
    assert "silla" in page and "Aprobar" in page
    for bad in ("/?t=mal", "/img?t=tok&p=../secreto.png"):
        try:
            urllib.request.urlopen(base + bad)
            raise AssertionError("debía fallar")
        except urllib.error.HTTPError as e:
            assert e.code in (403, 404)
    req = urllib.request.Request(f"{base}/mark?t=tok", data=json.dumps(
        {"name": "silla", "estado": "rehacer", "comentario": "más vieja"}).encode(),
        headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req)
    srv.shutdown()
    assert review.pending(out)["rehacer"] == {"silla": "más vieja"}


def test_material_con_relieve(tmp_path):
    """--relieve: el .tres activa el paralaje con el mapa de altura y deja la proyección triplanar (Godot no los junta)."""
    rng = np.random.default_rng(1)
    img = Image.fromarray(rng.integers(80, 200, (128, 128, 3)).astype("uint8"))
    res = materials.build(img, tmp_path, "ladrillo", 64, res_base="res://m/ladrillo", relieve=5.0)
    t = Path(res["material"]).read_text(encoding="utf-8")
    assert "heightmap_enabled = true" in t and "heightmap_deep_parallax = true" in t and "heightmap_scale = 5.0" in t
    assert 'path="res://m/ladrillo/ladrillo_height.png" id="4_alt"' in t and "load_steps=5" in t
    assert "uv1_triplanar" not in t
    plano = Path(materials.build(img, tmp_path / "b", "ladrillo", 64)["material"]).read_text(encoding="utf-8")
    assert "heightmap" not in plano and "uv1_triplanar = true" in plano and "load_steps=4" in plano
    psx = materials.build(img, tmp_path / "c", "ladrillo", 64, psx_size=32, relieve=5.0)   # PSX: texturas planas
    assert psx["relieve"] == 0.0 and "heightmap" not in Path(psx["material"]).read_text(encoding="utf-8")
