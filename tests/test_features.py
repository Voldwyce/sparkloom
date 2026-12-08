"""Tilesets, cartas, iconos, autoelección, perfiles, normales e instalación en Godot."""
import numpy as np
from PIL import Image, ImageDraw

from sparkloom import cards, config, godot, pixel, sheet, tileset

from .test_core import fake_ai_sprite


def test_blob47_and_tres(tmp_path):
    assert len(tileset.blob_masks()) == 47
    rng = np.random.default_rng(0)
    a = Image.fromarray(rng.integers(0, 255, (64, 64, 3)).astype("uint8"))
    res = tileset.build(tileset.texture_from_image(a, 16, 4), tileset.texture_from_image(a, 16, 4),
                        16, tmp_path / "t.png", "hierba")
    tres = (tmp_path / "t.tres").read_text(encoding="utf-8")
    assert res["tiles"] == 48 and Image.open(res["png"]).size == (128, 96)
    assert tres.count("/0/terrain = 0") == 47 and "terrains_peering_bit/top_side" in tres


def test_seamless_wraps():
    grad = np.repeat(np.linspace(0, 255, 64)[:, None], 64, 1)       # oscuro arriba, claro abajo
    img = Image.fromarray(np.dstack([grad] * 3).astype("uint8"))
    a = np.array(pixel.make_seamless(img))[..., :3].astype(int)
    assert np.abs(a[0] - a[-1]).mean() < np.abs(np.array(img)[0].astype(int) - np.array(img)[-1]).mean()


def test_spanish_deck(tmp_path):
    res = cards.build("spanish", None, tmp_path, 64, 96)
    assert res["cards"] == 41                       # 40 cartas + reverso
    assert len(cards.missing_art("spanish", tmp_path)) == 16
    assert Image.open(tmp_path / "oros_07.png").size == (64, 96)


def test_icon_plate_and_score():
    good = fake_ai_sprite()
    s_good = pixel.asset_score(good)["score"]
    cut = good.crop((0, 0, 200, 200))               # objeto cortado por el borde
    assert s_good > pixel.asset_score(cut)["score"]
    icon = pixel.icon_plate(pixel.pixelize(good, size=16)[0], 24)
    assert icon.size == (24, 24) and icon.getpixel((12, 0))[3] == 255


def test_profile_merge(tmp_path, monkeypatch):
    cfg = config.load(str(tmp_path / "no.toml"), "_ejemplo")
    assert cfg.profile == "_ejemplo"
    assert cfg.get("kinds", "building") == "psx_building"
    assert cfg.get("pixel", "colors") == 12
    assert cfg.out_dir.name == "_ejemplo"


def test_sheet_with_normals(tmp_path):
    for sub in ("f/walk", "n/walk"):
        (tmp_path / sub).mkdir(parents=True)
        for i in range(2):
            Image.new("RGBA", (8, 8), (128, 128, 255, 255)).save(tmp_path / sub / f"{i:03d}.png")
    res = sheet.build(tmp_path / "f", tmp_path / "x_sheet.png", res_path="res://a/x_sheet.png",
                      normals_dir=tmp_path / "n")
    mat = (tmp_path / "x_sheet_material.tres").read_text(encoding="utf-8")
    assert res["normals_png"].endswith("x_sheet_n.png") and "res://a/x_sheet_n.png" in mat


def test_godot_install(tmp_path):
    proj = tmp_path / "juego"
    proj.mkdir()
    (proj / "project.godot").write_text("", encoding="utf-8")
    src = tmp_path / "src"
    src.mkdir()
    (src / "barril.glb").write_bytes(b"glTF")
    Image.new("RGBA", (8, 8)).save(src / "pj_sheet.png")
    (src / "pj_sheet.tres").write_text('[ext_resource type="Texture2D" path="res://pj_sheet.png" id="1_tex"]', encoding="utf-8")
    out = godot.install(proj, "assets/sparkloom", "models", "barril", [src / "barril.glb"])
    tscn = proj / "assets/sparkloom/models/barril/barril.tscn"
    assert tscn.is_file() and 'path="res://assets/sparkloom/models/barril/barril.glb"' in tscn.read_text(encoding="utf-8")
    godot.install(proj, "assets/sparkloom", "sprites", "pj", [src / "pj_sheet.png"])
    t = (proj / "assets/sparkloom/sprites/pj/pj_sheet.tres").read_text(encoding="utf-8")
    assert 'path="res://assets/sparkloom/sprites/pj/pj_sheet.png"' in t and len(out) == 2


def test_icon_draw_text():
    im = Image.new("RGBA", (20, 10))
    cards.draw_text(im, "12", 1, 1, (255, 0, 0))
    assert sum(1 for p in im.getdata() if p[3]) > 10
    ImageDraw.Draw(im)
