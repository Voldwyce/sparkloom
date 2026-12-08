"""Pruebas con Godot de verdad (sin ventana para cargar recursos; con servidor X virtual para jugar).
Se ejecutan solo si SPARKLOOM_GODOT apunta al ejecutable de Godot 4 (lo hace el CI de GitHub Actions).
"""
import json
import os
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from sparkloom import cli, playtest

GODOT = os.environ.get("SPARKLOOM_GODOT")
pytestmark = pytest.mark.skipif(not GODOT or not (shutil.which(GODOT) or Path(GODOT).is_file()),
                                reason="sin Godot (define SPARKLOOM_GODOT)")


@pytest.fixture()
def proj(tmp_path, monkeypatch):
    (tmp_path / "profiles").mkdir()
    (tmp_path / "palettes").mkdir()
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "sparkloom" / "cli.py"))
    cli.main(["new", "Real", "--template", "ninguna", "--engine", "godot", "--dim", "2d", "--dir", str(tmp_path)])
    p = tmp_path / "real"
    cfg = tmp_path / "sparkloom.toml"
    cfg.write_text(f'out_dir = "{(tmp_path / "out").as_posix()}"\n[godot]\nproject = "{p.as_posix()}"\n'
                   f'assets_subdir = "assets/sparkloom"\nexe = "{GODOT}"\n', encoding="utf-8")
    return p, cfg


def j(capsys):
    return json.loads(capsys.readouterr().out)


def test_resources_load_in_godot(proj, tmp_path, capsys):
    p, cfg = proj
    capsys.readouterr()
    for args in (["vfx", "chispas", "--size", "32", "--godot"], ["ui", "--font-size", "8", "--godot"],
                 ["level", "mazmorra", "--godot"], ["font", "--size", "10", "--godot"]):
        assert cli.main(["--config", str(cfg), *args]) == 0
        capsys.readouterr()
    spr = tmp_path / "s.png"
    im = Image.new("RGBA", (16, 16))
    ImageDraw.Draw(im).ellipse([2, 2, 13, 15], fill=(200, 80, 80, 255))
    im.save(spr)
    cli.main(["--config", str(cfg), "anim", str(spr), "--anims", "respirar", "golpe", "--godot"])
    capsys.readouterr()
    rc = cli.main(["--config", str(cfg), "verify"])
    res = j(capsys)
    assert rc == 0 and res["godot"]["estado"] == "ok", res


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="jugar necesita pantalla (xvfb-run en el CI)")
def test_playtest_and_control(proj, capsys):
    p, cfg = proj
    capsys.readouterr()
    rc = cli.main(["--config", str(cfg), "playtest", "--seconds", "2"])
    res = j(capsys)
    assert rc == 0 and res["ok"] and len(res["capturas"]) == 2, res
    assert "SparkloomPlaytest=" in (p / "project.godot").read_text(encoding="utf-8")
    cli.main(["--config", str(cfg), "play", "start"])
    res = j(capsys)
    try:
        assert Path(res["captura"]).is_file()
        cli.main(["--config", str(cfg), "play", "do", '[{"actions": true}, {"get": "/root/Main", "props": ["name"]}]'])
        res = j(capsys)
        assert res["resultados"][1]["ok"] and "Main" in res["resultados"][1]["value"]["name"]
    finally:
        cli.main(["--config", str(cfg), "play", "stop"])
        capsys.readouterr()
    assert playtest.parse_log("")["errores"] == []
