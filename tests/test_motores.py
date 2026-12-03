"""Otros motores: detección, formatos (atlas, .meta, Tiled, Paper2D, Defold), audio, manifiesto y playtest web."""
import json
import shutil
import subprocess
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from forja import audio, ccgs, cli, engines, sheet, tileset


def make_sheet(tmp: Path) -> Path:
    for anim in ("walk_s", "idle_s"):
        d = tmp / "frames" / anim
        d.mkdir(parents=True)
        for i in range(3):
            im = Image.new("RGBA", (16, 24), (0, 0, 0, 0))
            im.paste((200, 40 * i, 60, 255), (4, 4, 12, 24))
            im.save(d / f"{i:03d}.png")
    sheet.build(tmp / "frames", tmp / "heroe_sheet.png", fps=10)
    return tmp / "heroe_sheet.png"


def make_tiles(tmp: Path) -> Path:
    a = Image.new("RGB", (16, 16), (60, 140, 50))
    b = Image.new("RGB", (16, 16), (140, 100, 60))
    tileset.build(a, b, 16, tmp / "hierba.png", name="hierba")
    return tmp / "hierba.png"


def fake_convert(calls):
    def conv(src, dest, colliders, target):
        calls.append((colliders, target, Path(dest).suffix))
        Path(dest).write_bytes(b"model")
        res = {"output": str(dest), "animations": ["walk"]}
        if colliders == "separate":
            c = Path(dest).with_name(Path(dest).stem + "_collision" + Path(dest).suffix)
            c.write_bytes(b"col")
            res.update(collision=str(c), collision_shapes={"x_convex": "convex"})
        if colliders == "ucx":
            res["ucx"] = ["UCX_x_01"]
        return res
    return conv


def tone(path: Path):
    sr = audio.SR
    t = np.arange(sr // 2) / sr
    audio.write(path, np.stack([0.3 * np.sin(2 * np.pi * 440 * t)] * 2, 1))


@pytest.mark.parametrize("files,expected", [
    ({"project.godot": ""}, ("godot", None)),
    ({"ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6000.0"}, ("unity", None)),
    ({"Juego.uproject": "{}"}, ("unreal", None)),
    ({"game.project": ""}, ("defold", None)),
    ({"Cargo.toml": '[dependencies]\nbevy = "0.16"\n'}, ("bevy", None)),
    ({"package.json": '{"dependencies": {"three": "^0.180.0"}}'}, ("web", "three")),
    ({"package.json": '{"dependencies": {"phaser": "^3.90.0"}}'}, ("web", "phaser")),
    ({"package.json": '{"devDependencies": {"pixi.js": "^8"}}'}, ("web", "pixi")),
    ({"main.lua": "", "conf.lua": ""}, ("love2d", None)),
    ({"Juego.csproj": '<PackageReference Include="MonoGame.Framework.DesktopGL" />'}, ("monogame", None)),
    ({"CMakeLists.txt": "find_package(raylib)"}, ("raylib", None)),
    ({"requirements.txt": "pygame-ce\n"}, ("pygame", None)),
    ({"index.html": '<script src="babylon.js"></script>'}, ("web", None)),
    ({}, ("otro", None)),
])
def test_detect(tmp_path, files, expected):
    for rel, txt in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt)
    got = engines.detect(tmp_path)
    assert got[0] == expected[0] and (expected[1] is None or got[1] == expected[1])


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")
def test_web_install(tmp_path):
    proj = tmp_path / "juego"
    (proj / "public").mkdir(parents=True)
    src = tmp_path / "src"
    src.mkdir()
    sh = make_sheet(src)
    calls = []
    sub = engines.assets_dir(proj, engines.get("web"))
    assert sub == "public/assets/forja"
    r = engines.install(proj, sub, "sprites", "heroe", [sh], "web")
    tp = json.loads((proj / sub / "sprites/heroe/heroe_sheet.json").read_text())
    assert tp["animations"]["walk_s"] == ["walk_s_000", "walk_s_001", "walk_s_002"]
    assert tp["frames"]["walk_s_001"]["frame"] == {"x": 16, "y": 24, "w": 16, "h": 24}  # filas por orden alfabético
    assert tp["meta"]["image"] == "heroe_sheet.png" and tp["meta"]["forja"]["fps"] == 10
    glb = src / "cofre.glb"
    glb.write_bytes(b"glb")
    engines.install(proj, sub, "models", "cofre", [glb], "web", convert_model=fake_convert(calls))
    assert calls == [("separate", "generic", ".glb")]
    ogg = src / "golpe_01.ogg"
    tone(ogg)
    engines.install(proj, sub, "audio/sfx", "golpe", [ogg], "web",
                    transcode=lambda a, b: audio.write(Path(b), audio.read(Path(a))), extra={"variaciones": True})
    m4a = proj / sub / "audio/sfx/golpe/golpe_01.m4a"
    assert m4a.is_file() and 0.4 < audio.analyze(audio.read(m4a))["segundos"] < 0.7
    man = json.loads((proj / sub / "forja_manifest.json").read_text())["assets"]
    assert man["models/cofre"]["colision"] == "models/cofre/cofre_collision.glb"
    assert man["audio/sfx/golpe"]["audio"] == [["audio/sfx/golpe/golpe_01.ogg", "audio/sfx/golpe/golpe_01.m4a"]]
    assert man["sprites/heroe"]["atlas"] == "sprites/heroe/heroe_sheet.json"
    js = proj / sub / "_forja/forja.js"
    assert js.is_file() and "__FORJA_ASSETS__" not in js.read_text()
    assert "/" + sub in js.read_text()
    if shutil.which("node"):
        assert subprocess.run(["node", "--check", str(js)]).returncode == 0
    assert r["entrada"]["animaciones"] == {"idle_s": 3, "walk_s": 3}


def test_unity_install(tmp_path):
    proj = tmp_path / "u"
    (proj / "Assets").mkdir(parents=True)
    src = tmp_path / "src"
    src.mkdir()
    sh = make_sheet(src)
    engines.install(proj, "Assets/Forja", "sprites", "Heroe", [sh], "unity", ppu=16)
    meta_f = proj / "Assets/Forja/sprites/Heroe/heroe_sheet.png.meta"
    meta = meta_f.read_text()
    guid = meta.split("guid: ")[1].split()[0]
    assert len(guid) == 32 and "spriteMode: 2" in meta and "filterMode: 0" in meta
    assert meta.count("    - serializedVersion: 2") == 6 and "spritePixelsToUnits: 16" in meta
    # Unity cuenta la Y desde abajo: la fila de arriba (idle_s) está en y = 48 - 0 - 24 = 24
    first = meta.split("name: heroe_sheet_idle_s_000")[1]
    assert "        y: 24" in first.split("alignment")[0]
    engines.install(proj, "Assets/Forja", "sprites", "Heroe", [sh], "unity", ppu=16)
    assert meta_f.read_text().split("guid: ")[1].split()[0] == guid   # el GUID no cambia al reinstalar
    glb = src / "Cofre.glb"
    glb.write_bytes(b"x")
    calls = []
    engines.install(proj, "Assets/Forja", "models", "Cofre", [glb], "unity", convert_model=fake_convert(calls))
    assert calls == [("separate", "unity", ".fbx")]
    assert (proj / "Assets/Forja/models/Cofre/Cofre.fbx.meta").is_file()
    assert (proj / "Assets/Forja/_forja/Editor/ForjaAnimations.cs").is_file()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")
def test_unreal_and_defold_and_love(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    sh = make_sheet(src)
    ogg = src / "musica.ogg"
    tone(ogg)
    ue = tmp_path / "ue"
    calls = []
    tc = lambda a, b: audio.write(Path(b), audio.read(Path(a)))  # noqa: E731
    glb = src / "x.glb"
    glb.write_bytes(b"x")
    engines.install(ue, "Content/Forja", "models", "X", [glb], "unreal", convert_model=fake_convert(calls))
    engines.install(ue, "Content/Forja", "sprites", "Heroe", [sh], "unreal")
    engines.install(ue, "Content/Forja", "audio/musica", "Tema", [ogg], "unreal", transcode=tc)
    assert calls == [("ucx", "unreal", ".fbx")]
    assert (ue / "Content/Forja/sprites/Heroe/heroe_sheet.paper2dsprites").is_file()
    assert (ue / "Content/Forja/audio/musica/Tema/musica.wav").is_file()
    assert not (ue / "Content/Forja/audio/musica/Tema/musica.ogg").exists()
    assert (ue / "Content/Forja/_forja/forja_unreal_import.py").is_file()
    df = tmp_path / "df"
    engines.install(df, "assets/forja", "sprites", "heroe", [sh], "defold")
    atlas = (df / "assets/forja/sprites/heroe/heroe_sheet.atlas").read_text()
    assert 'id: "walk_s"' in atlas and 'image: "/assets/forja/sprites/heroe/heroe_sheet_frames/walk_s_002.png"' in atlas
    assert (df / "assets/forja/sprites/heroe/heroe_sheet_frames/walk_s_002.png").is_file()
    lv = tmp_path / "love"
    r = engines.install(lv, "assets/forja", "models", "x", [glb], "love2d")
    assert "no usa modelos 3D" in r["entrada"]["avisos"][0] and not (lv / "assets/forja/models/x/x.glb").exists()


def test_tiled_tsx(tmp_path):
    png = make_tiles(tmp_path)
    proj = tmp_path / "p"
    engines.install(proj, "assets/forja", "tilesets", "hierba", [png], "bevy")
    tsx = proj / "assets/forja/tilesets/hierba/hierba.tsx"
    root = ET.parse(tsx).getroot()
    assert root.get("tilewidth") == "16"
    tiles = root.findall(".//wangtile")
    assert len(tiles) == 47     # 46 piezas con A + relleno de B (la isla aislada sería ambigua)
    ids = {t.get("wangid") for t in tiles}
    assert "1,1,1,1,1,1,1,1" in ids and "2,2,2,2,2,2,2,2" in ids and len(ids) == 47
    assert not (proj / "assets/forja/tilesets/hierba/hierba.tres").exists()
    assert engines.wangid(1 | 4 | 2) == "1,1,1,2,2,2,2,2"


def test_link_any_project(tmp_path, monkeypatch, capsys):
    proj = tmp_path / "mi-juego-three"
    (proj / "public").mkdir(parents=True)
    (proj / "package.json").write_text('{"dependencies": {"three": "0.180.0", "vite": "7"}}')
    prof_dir = tmp_path / "profiles"
    prof_dir.mkdir()
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "forja" / "cli.py"))
    (tmp_path / "palettes").mkdir()
    cli.main(["link", str(proj)])
    res = json.loads(capsys.readouterr().out)
    assert res["framework"] == "three" and "Web" in res["motor"]
    p = tomllib.loads((prof_dir / "mi-juego-three.toml").read_text())
    assert p["project"] == {"engine": "web", "naming": "kebab", "framework": "three"}
    assert p["godot"]["assets_subdir"] == "public/assets/forja" and "web" in p
    t = tomllib.loads(ccgs.profile_toml(proj, "x", eng="unreal"))
    assert t["godot"]["assets_subdir"] == "Content/Forja" and t["project"]["naming"] == "pascal"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")
def test_web_playtest_cli(tmp_path, capsys):
    pytest.importorskip("playwright")
    proj = tmp_path / "web"
    proj.mkdir()
    (proj / "index.html").write_text("""<!doctype html><canvas id=c width=640 height=360></canvas><script>
const gl=document.getElementById('c').getContext('webgl2'); window.ok=!!gl; let x=0;
addEventListener('keydown',e=>{ if(e.code==='KeyD') x+=10; window.x=x; });
function f(){ if(gl){gl.clearColor(0.1,0.5,0.2,1);gl.clear(gl.COLOR_BUFFER_BIT);} requestAnimationFrame(f);} f();
</script>""")
    cfg = tmp_path / "forja.toml"
    cfg.write_text(f'out_dir = "{(tmp_path / "out").as_posix()}"\n[project]\nengine = "web"\n'
                   f'[godot]\nproject = "{proj.as_posix()}"\n')
    scen = tmp_path / "e.toml"
    scen.write_text('[keys]\nright = "D"\n[[steps]]\nwait = 0.3\n[[steps]]\naction = "right"\n'
                    '[[steps]]\nscreenshot = "gl"\n[[steps]]\nexpect = "js:window.ok && window.x >= 10"\n')
    try:
        rc = cli.main(["--config", str(cfg), "record", str(scen), "--resolution", "640x360"])
    except SystemExit as e:  # sin navegador en esta máquina
        pytest.skip(str(e))
    res = json.loads(capsys.readouterr().out)
    assert rc == 0 and res["ok"], res
    px = Image.open(res["capturas"][0]).convert("RGB").getpixel((320, 180))
    assert px[1] > 100 and px[0] < 60          # WebGL dibujó el verde
    assert res["video"].endswith(".mp4") and Path(res["video"]).is_file()
