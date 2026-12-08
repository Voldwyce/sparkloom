"""Pruebas rápidas (sin GPU, sin ComfyUI, sin Blender): python -m pytest -q"""
import json

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from sparkloom import comfy, pixel, sheet


def fake_ai_sprite(offset=(23, 29), cell=16, noise=12):
    s = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    d.ellipse([6, 4, 25, 20], fill=(200, 60, 60, 255))
    d.rectangle([10, 18, 21, 29], fill=(60, 90, 200, 255))
    d.rectangle([12, 8, 14, 10], fill=(255, 255, 255, 255))
    d.rectangle([17, 8, 19, 10], fill=(255, 255, 255, 255))
    big = s.resize((32 * cell, 32 * cell), Image.NEAREST)
    bg = Image.new("RGBA", (32 * cell + 48, 32 * cell + 48), (245, 245, 240, 255))
    bg.paste(big, offset, big)
    bg = bg.convert("RGB").filter(ImageFilter.GaussianBlur(1.5))
    rng = np.random.default_rng(1)
    a = np.array(bg).astype(int) + rng.integers(-noise, noise, (bg.height, bg.width, 3))
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


def test_detect_cell_and_offset():
    im = pixel.remove_background(fake_ai_sprite())
    assert pixel.detect_cell(im) == (16, 23 % 16, 29 % 16)


def test_pixelize_recovers_exact_sprite():
    out, _ = pixel.pixelize(fake_ai_sprite(), size=32, colors=6)
    cols = {c[:3]: n for n, c in out.getcolors() if c[3] == 255}
    assert out.size == (22, 28)  # 20x26 + contorno
    assert cols[(254, 254, 254)] == 18  # dos ojos de 3x3
    assert len(cols) == 4  # rojo, azul, blanco, contorno


def test_palettes():
    assert len(pixel.load_palette("pico8")) == 16
    assert len(pixel.load_palette("gameboy")) == 4
    assert pixel.load_palette("ff0000,00ff00").tolist() == [[255, 0, 0], [0, 255, 0]]


def test_sheet_and_tres(tmp_path):
    for anim in ("walk_s", "walk_n"):
        (tmp_path / "f" / anim).mkdir(parents=True)
        for i in range(3):
            Image.new("RGBA", (16, 20), (255, 0, 0, 255)).save(tmp_path / "f" / anim / f"{i:03d}.png")
    res = sheet.build(tmp_path / "f", tmp_path / "s.png", fps=8, res_path="res://s.png")
    assert Image.open(res["png"]).size == (48, 40)
    tres = (tmp_path / "s.tres").read_text(encoding="utf-8")
    assert tres.count("AtlasTexture\" id") == 6 and '&"walk_s"' in tres


def test_comfy_patch_markers():
    wf = {
        "1": {"class_type": "CLIPTextEncode", "inputs": {"text": "x", "clip": ["2", 0]},
              "_meta": {"title": "SPARKLOOM_PROMPT"}},
        "3": {"class_type": "KSampler", "inputs": {"seed": 1, "model": ["4", 0]}, "_meta": {"title": "KSampler"}},
        "5": {"class_type": "LoadImage", "inputs": {"image": "a.png"}, "_meta": {"title": "Load Image"}},
    }
    out = comfy.patch(wf, prompt="hola", image="b.png", seed=42)
    assert out["1"]["inputs"]["text"] == "hola" and out["1"]["inputs"]["clip"] == ["2", 0]
    assert out["3"]["inputs"]["seed"] == 42 + 1 or out["3"]["inputs"]["seed"] >= 42
    assert out["5"]["inputs"]["image"] == "b.png"
    assert wf["1"]["inputs"]["text"] == "x"  # no muta el original
    assert comfy.markers(wf) == {"SPARKLOOM_PROMPT"}


def test_ui_format_rejected(tmp_path):
    p = tmp_path / "w.json"
    p.write_text(json.dumps({"nodes": [], "links": []}), encoding="utf-8")
    try:
        comfy.load_workflow(p)
        raise AssertionError("debía fallar")
    except comfy.ComfyError as e:
        assert "API" in str(e)
