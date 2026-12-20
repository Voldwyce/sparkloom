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

from sparkloom import audio, ccgs, cli, engines, sheet, tileset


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
        p.write_text(txt, encoding="utf-8")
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
    assert sub == "public/assets/sparkloom"
    r = engines.install(proj, sub, "sprites", "heroe", [sh], "web")
    tp = json.loads((proj / sub / "sprites/heroe/heroe_sheet.json").read_text(encoding="utf-8"))
    assert tp["animations"]["walk_s"] == ["walk_s_000", "walk_s_001", "walk_s_002"]
    assert tp["frames"]["walk_s_001"]["frame"] == {"x": 16, "y": 24, "w": 16, "h": 24}  # filas por orden alfabético
    assert tp["meta"]["image"] == "heroe_sheet.png" and tp["meta"]["sparkloom"]["fps"] == 10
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
    man = json.loads((proj / sub / "sparkloom_manifest.json").read_text(encoding="utf-8"))["assets"]
    assert man["models/cofre"]["colision"] == "models/cofre/cofre_collision.glb"
    assert man["audio/sfx/golpe"]["audio"] == [["audio/sfx/golpe/golpe_01.ogg", "audio/sfx/golpe/golpe_01.m4a"]]
    assert man["sprites/heroe"]["atlas"] == "sprites/heroe/heroe_sheet.json"
    js = proj / sub / "_sparkloom/sparkloom.js"
    assert js.is_file() and "__SPARKLOOM_ASSETS__" not in js.read_text(encoding="utf-8")
    assert "/" + sub in js.read_text(encoding="utf-8")
    if shutil.which("node"):
        assert subprocess.run(["node", "--check", str(js)]).returncode == 0
    assert r["entrada"]["animaciones"] == {"idle_s": 3, "walk_s": 3}


def test_unity_install(tmp_path):
    proj = tmp_path / "u"
    (proj / "Assets").mkdir(parents=True)
    src = tmp_path / "src"
    src.mkdir()
    sh = make_sheet(src)
    engines.install(proj, "Assets/Sparkloom", "sprites", "Heroe", [sh], "unity", ppu=16)
    meta_f = proj / "Assets/Sparkloom/sprites/Heroe/heroe_sheet.png.meta"
    meta = meta_f.read_text(encoding="utf-8")
    guid = meta.split("guid: ")[1].split()[0]
    assert len(guid) == 32 and "spriteMode: 2" in meta and "filterMode: 0" in meta
    assert meta.count("    - serializedVersion: 2") == 6 and "spritePixelsToUnits: 16" in meta
    # Unity cuenta la Y desde abajo: la fila de arriba (idle_s) está en y = 48 - 0 - 24 = 24
    first = meta.split("name: heroe_sheet_idle_s_000")[1]
    assert "        y: 24" in first.split("alignment")[0]
    engines.install(proj, "Assets/Sparkloom", "sprites", "Heroe", [sh], "unity", ppu=16)
    assert meta_f.read_text(encoding="utf-8").split("guid: ")[1].split()[0] == guid   # el GUID no cambia al reinstalar
    glb = src / "Cofre.glb"
    glb.write_bytes(b"x")
    calls = []
    engines.install(proj, "Assets/Sparkloom", "models", "Cofre", [glb], "unity", convert_model=fake_convert(calls))
    assert calls == [("separate", "unity", ".fbx")]
    assert (proj / "Assets/Sparkloom/models/Cofre/Cofre.fbx.meta").is_file()
    assert (proj / "Assets/Sparkloom/_sparkloom/Editor/SparkloomAnimations.cs").is_file()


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
    engines.install(ue, "Content/Sparkloom", "models", "X", [glb], "unreal", convert_model=fake_convert(calls))
    engines.install(ue, "Content/Sparkloom", "sprites", "Heroe", [sh], "unreal")
    engines.install(ue, "Content/Sparkloom", "audio/musica", "Tema", [ogg], "unreal", transcode=tc)
    assert calls == [("ucx", "unreal", ".fbx")]
    assert (ue / "Content/Sparkloom/sprites/Heroe/heroe_sheet.paper2dsprites").is_file()
    assert (ue / "Content/Sparkloom/audio/musica/Tema/musica.wav").is_file()
    assert not (ue / "Content/Sparkloom/audio/musica/Tema/musica.ogg").exists()
    assert (ue / "Content/Sparkloom/_sparkloom/sparkloom_unreal_import.py").is_file()
    df = tmp_path / "df"
    engines.install(df, "assets/sparkloom", "sprites", "heroe", [sh], "defold")
    atlas = (df / "assets/sparkloom/sprites/heroe/heroe_sheet.atlas").read_text(encoding="utf-8")
    assert 'id: "walk_s"' in atlas and 'image: "/assets/sparkloom/sprites/heroe/heroe_sheet_frames/walk_s_002.png"' in atlas
    assert (df / "assets/sparkloom/sprites/heroe/heroe_sheet_frames/walk_s_002.png").is_file()
    lv = tmp_path / "love"
    r = engines.install(lv, "assets/sparkloom", "models", "x", [glb], "love2d")
    assert "no usa modelos 3D" in r["entrada"]["avisos"][0] and not (lv / "assets/sparkloom/models/x/x.glb").exists()


def test_tiled_tsx(tmp_path):
    png = make_tiles(tmp_path)
    proj = tmp_path / "p"
    engines.install(proj, "assets/sparkloom", "tilesets", "hierba", [png], "bevy")
    tsx = proj / "assets/sparkloom/tilesets/hierba/hierba.tsx"
    root = ET.parse(tsx).getroot()
    assert root.get("tilewidth") == "16"
    tiles = root.findall(".//wangtile")
    assert len(tiles) == 47     # 46 piezas con A + relleno de B (la isla aislada sería ambigua)
    ids = {t.get("wangid") for t in tiles}
    assert "1,1,1,1,1,1,1,1" in ids and "2,2,2,2,2,2,2,2" in ids and len(ids) == 47
    assert not (proj / "assets/sparkloom/tilesets/hierba/hierba.tres").exists()
    assert engines.wangid(1 | 4 | 2) == "1,1,1,2,2,2,2,2"


def test_link_any_project(tmp_path, monkeypatch, capsys):
    proj = tmp_path / "mi-juego-three"
    (proj / "public").mkdir(parents=True)
    (proj / "package.json").write_text('{"dependencies": {"three": "0.180.0", "vite": "7"}}', encoding="utf-8")
    prof_dir = tmp_path / "profiles"
    prof_dir.mkdir()
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "sparkloom" / "cli.py"))
    (tmp_path / "palettes").mkdir()
    cli.main(["link", str(proj)])
    res = json.loads(capsys.readouterr().out)
    assert res["framework"] == "three" and "Web" in res["motor"]
    p = tomllib.loads((prof_dir / "mi-juego-three.toml").read_text(encoding="utf-8"))
    assert p["project"] == {"engine": "web", "naming": "kebab", "framework": "three"}
    assert p["godot"]["assets_subdir"] == "public/assets/sparkloom" and "web" in p
    t = tomllib.loads(ccgs.profile_toml(proj, "x", eng="unreal"))
    assert t["godot"]["assets_subdir"] == "Content/Sparkloom" and t["project"]["naming"] == "pascal"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")
def test_web_playtest_cli(tmp_path, capsys):
    pytest.importorskip("playwright")
    proj = tmp_path / "web"
    proj.mkdir()
    (proj / "index.html").write_text("""<!doctype html><canvas id=c width=640 height=360></canvas><script>
const gl=document.getElementById('c').getContext('webgl2'); window.ok=!!gl; let x=0;
addEventListener('keydown',e=>{ if(e.code==='KeyD') x+=10; window.x=x; });
function f(){ if(gl){gl.clearColor(0.1,0.5,0.2,1);gl.clear(gl.COLOR_BUFFER_BIT);} requestAnimationFrame(f);} f();
</script>""", encoding="utf-8")
    cfg = tmp_path / "sparkloom.toml"
    cfg.write_text(f'out_dir = "{(tmp_path / "out").as_posix()}"\n[project]\nengine = "web"\n'
                   f'[godot]\nproject = "{proj.as_posix()}"\n', encoding="utf-8")
    scen = tmp_path / "e.toml"
    scen.write_text('[keys]\nright = "D"\n[[steps]]\nwait = 0.3\n[[steps]]\naction = "right"\n'
                    '[[steps]]\nscreenshot = "gl"\n[[steps]]\nexpect = "js:window.ok && window.x >= 10"\n', encoding="utf-8")
    try:
        rc = cli.main(["--config", str(cfg), "record", str(scen), "--resolution", "640x360"])
    except SystemExit as e:  # sin navegador en esta máquina
        pytest.skip(str(e))
    res = json.loads(capsys.readouterr().out)
    assert rc == 0 and res["ok"], res
    px = Image.open(res["capturas"][0]).convert("RGB").getpixel((320, 180))
    assert px[1] > 100 and px[0] < 60          # WebGL dibujó el verde
    assert res["video"].endswith(".mp4") and Path(res["video"]).is_file()


@pytest.fixture()
def repo_tmp(tmp_path, monkeypatch):
    (tmp_path / "profiles").mkdir()
    (tmp_path / "palettes").mkdir()
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "sparkloom" / "cli.py"))
    return tmp_path


def test_new_from_template(repo_tmp, capsys):
    tpl = repo_tmp / "plantilla"
    (tpl / ".claude").mkdir(parents=True)
    (tpl / "project.yaml").write_text("schema_version: 1\n", encoding="utf-8")
    (tpl / "CLAUDE.md").write_text("# CCGS\n", encoding="utf-8")
    (tpl / ".claude/settings.json").write_text('{"hooks": {}}', encoding="utf-8")
    (tpl / ".gitignore").write_text(".claude/settings.local.json\n", encoding="utf-8")
    cli.main(["new", "Mi Juego", "--template", str(tpl), "--engine", "phaser", "--dir", str(repo_tmp / "juegos")])
    res = json.loads(capsys.readouterr().out)
    dest = repo_tmp / "juegos" / "mi-juego"
    assert (dest / "CLAUDE.md").is_file() and res["perfil"]["ccgs"]
    loc = json.loads((dest / ".claude/settings.local.json").read_text(encoding="utf-8"))
    assert loc["enabledPlugins"] == {"sparkloom@sparkloom": True, "router@awesome-gamedev-agent-skills": True,
                                     "web-engines@awesome-gamedev-agent-skills": True,
                                     "disciplines@awesome-gamedev-agent-skills": True,
                                     "genres@awesome-gamedev-agent-skills": True,
                                     "workflows@awesome-gamedev-agent-skills": True, "pixelfx@pixelfx": True}
    claude_md = (dest / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude_md.startswith("# CCGS") and claude_md.count("load the `router` skill first") == 1
    assert loc["extraKnownMarketplaces"]["awesome-gamedev-agent-skills"]["source"]["repo"] == \
        "gamedev-skills/awesome-gamedev-agent-skills"
    assert loc["extraKnownMarketplaces"]["sparkloom"]["source"]["source"] == "directory"
    assert json.loads((dest / ".claude/settings.json").read_text(encoding="utf-8")) == {"hooks": {}}   # la de CCGS intacta
    p = tomllib.loads((repo_tmp / "profiles/mi-juego.toml").read_text(encoding="utf-8"))
    assert p["project"]["engine"] == "web" and p["project"]["framework"] == "phaser"
    assert p["ccgs"]["root"].endswith("mi-juego") and p["web"]["start"] == "npm run dev"
    assert any("/setup-engine web" in s for s in res["siguiente"])
    with pytest.raises(SystemExit):   # no pisa una carpeta con cosas
        cli.main(["new", "Mi Juego", "--template", str(tpl), "--dir", str(repo_tmp / "juegos")])


def test_new_trae_ccgs_fijado_y_luego_usa_la_cache(repo_tmp, capsys, monkeypatch):
    """`sparkloom new` sin --template descarga CCGS en la versión de plantillas/ccgs.toml (etiqueta + commit),
    lo guarda en la caché y, la segunda vez, lo usa sin git ni internet."""
    import shutil as _sh
    if not _sh.which("git"):
        pytest.skip("sin git")
    from sparkloom import newgame
    orig = repo_tmp / "ccgs_original"
    (orig / ".claude/skills/start").mkdir(parents=True)
    (orig / ".claude/skills/start/SKILL.md").write_text("# start\n", encoding="utf-8")
    (orig / "src").mkdir()
    (orig / "src/.gitkeep").write_text("", encoding="utf-8")
    (orig / "CLAUDE.md").write_text("# CCGS\n", encoding="utf-8")
    (orig / "project.yaml").write_text("schema_version: 1\n", encoding="utf-8")
    (orig / ".gitignore").write_text("build/\n", encoding="utf-8")
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                 ["add", "-A"], ["commit", "-q", "-m", "v1"], ["tag", "v1.0.0"]):
        subprocess.run(["git", *args], cwd=orig, check=True, capture_output=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=orig, capture_output=True, text=True).stdout.strip()
    pin = repo_tmp / "ccgs.toml"
    pin.write_text(f'url = "{orig.as_posix()}"\nversion = "v1.0.0"\ncommit = "{commit}"\n', encoding="utf-8")
    monkeypatch.setattr(newgame, "CCGS_PIN", pin)
    monkeypatch.setattr(newgame, "CCGS_CACHE", repo_tmp / "cache")
    cli.main(["new", "Primero", "--engine", "godot", "--dir", str(repo_tmp / "juegos")])
    res = json.loads(capsys.readouterr().out)
    dest = repo_tmp / "juegos" / "primero"
    assert (dest / ".claude/skills/start/SKILL.md").is_file() and (dest / "src/.gitkeep").is_file()
    assert (dest / ".gitignore").read_text(encoding="utf-8").startswith("build/")
    assert not (dest / ".ccgs-ok").exists() and res["perfil"]["ccgs"]
    claude = (dest / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude.startswith("# CCGS") and claude.count("@.claude/sparkloom/normas.md") == 1
    assert (dest / ".claude/sparkloom/normas.md").is_file()
    assert any("capa de Sparkloom" in s for s in res["pasos"])
    assert (repo_tmp / "cache/v1.0.0/CLAUDE.md").read_text(encoding="utf-8") == "# CCGS\n"   # la caché no se toca
    real_run = subprocess.run

    def sin_clonar(cmd, *a, **k):   # git init sí; git clone no
        assert "clone" not in cmd, cmd
        return real_run(cmd, *a, **k)
    monkeypatch.setattr(newgame.subprocess, "run", sin_clonar)
    cli.main(["new", "Segundo", "--engine", "godot", "--dir", str(repo_tmp / "juegos")])
    capsys.readouterr()
    assert (repo_tmp / "juegos/segundo/.claude/skills/start/SKILL.md").is_file()


def test_new_no_usa_una_etiqueta_que_ha_cambiado(repo_tmp, monkeypatch):
    import shutil as _sh
    if not _sh.which("git"):
        pytest.skip("sin git")
    from sparkloom import newgame
    orig = repo_tmp / "up"
    orig.mkdir()
    (orig / "README.md").write_text("x\n", encoding="utf-8")
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                 ["add", "-A"], ["commit", "-q", "-m", "v1"], ["tag", "v1.0.0"]):
        subprocess.run(["git", *args], cwd=orig, check=True, capture_output=True)
    pin = repo_tmp / "ccgs.toml"
    pin.write_text(f'url = "{orig.as_posix()}"\nversion = "v1.0.0"\ncommit = "0000000"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="ya no apunta"):
        newgame.ccgs_local(pin, repo_tmp / "cache")
    assert not (repo_tmp / "cache/v1.0.0").exists()


def test_capa_sparkloom_solo_anade_y_avisa_si_no_encaja(tmp_path):
    from sparkloom import newgame
    capa = tmp_path / "capa"
    (capa / "archivos/_claude/sparkloom").mkdir(parents=True)
    (capa / "archivos/_claude/sparkloom/normas.md").write_text("# normas\n", encoding="utf-8")
    (capa / "anexos.toml").write_text(
        '[[anexo]]\narchivo = "CLAUDE.md"\nancla = "## Reglas\\n"\ntexto = "<!-- sparkloom -->\\nnuestro\\n"\n', encoding="utf-8")
    juego = tmp_path / "juego"
    juego.mkdir()
    (juego / "CLAUDE.md").write_text("# CCGS\n## Reglas\nsuyas\n", encoding="utf-8")
    hecho = newgame.aplicar_capa(juego, capa)
    assert ".claude/sparkloom/normas.md" in hecho
    assert (juego / "CLAUDE.md").read_text(encoding="utf-8") == "# CCGS\n## Reglas\n<!-- sparkloom -->\nnuestro\nsuyas\n"
    newgame.aplicar_capa(juego, capa)   # dos veces no duplica
    assert (juego / "CLAUDE.md").read_text(encoding="utf-8").count("nuestro") == 1
    (juego / "CLAUDE.md").write_text("# CCGS v2\nsin ancla\n", encoding="utf-8")   # una versión nueva de CCGS cambió el texto
    with pytest.raises(SystemExit, match="no encaja"):
        newgame.aplicar_capa(juego, capa)
    assert (juego / "CLAUDE.md").read_text(encoding="utf-8") == "# CCGS v2\nsin ancla\n"   # no se rompe nada


def test_capa_real_encaja_con_el_ccgs_fijado(tmp_path):
    """La capa de verdad (plantillas/ccgs-sparkloom) encaja con la versión de CCGS fijada (necesita la caché o red)."""
    from sparkloom import newgame
    try:
        src = newgame.ccgs_local()
    except SystemExit as e:
        pytest.skip(f"sin CCGS: {e}")
    juego = tmp_path / "juego"
    shutil.copytree(src, juego, ignore=shutil.ignore_patterns(".ccgs-ok"))
    newgame.aplicar_capa(juego)
    assert "@.claude/sparkloom/normas.md" in (juego / "CLAUDE.md").read_text(encoding="utf-8")
    assert (juego / ".claude/sparkloom/normas.md").is_file()


@pytest.mark.parametrize("engine,expect", [
    ("godot", ["project.godot", "main.tscn"]),
    ("three", ["package.json", "index.html", "src/main.js", "src/sparkloom/sparkloom.js",
               "public/assets/sparkloom/_sparkloom/sparkloom.js"]),
    ("pixi", ["src/main.js"]),
    ("bevy", ["LEEME_SPARKLOOM.md"]),
])
def test_new_without_template(repo_tmp, capsys, engine, expect):
    cli.main(["new", f"Prueba {engine}", "--template", "ninguna", "--engine", engine, "--dir", str(repo_tmp)])
    res = json.loads(capsys.readouterr().out)
    dest = repo_tmp / f"prueba-{engine}"
    for rel in expect:
        assert (dest / rel).is_file(), rel
    p = tomllib.loads((repo_tmp / f"profiles/prueba-{engine}.toml").read_text(encoding="utf-8"))
    assert p["project"]["engine"] == engines.get(engine).id
    if engine == "godot":
        assert "SparkloomPlaytest=" in (dest / "project.godot").read_text(encoding="utf-8")
    if engine == "three":
        pkg = json.loads((dest / "package.json").read_text(encoding="utf-8"))
        assert "three" in pkg["dependencies"] and pkg["scripts"]["dev"] == "vite"
        if shutil.which("node"):
            for js in ("src/main.js", "src/sparkloom/sparkloom.js"):
                assert subprocess.run(["node", "--check", str(dest / js)]).returncode == 0
    assert res["perfil"]["perfil"] == f"prueba-{engine}"


def test_new_needs_engine_without_template(repo_tmp):
    with pytest.raises(SystemExit):
        cli.main(["new", "X", "--template", "ninguna", "--dir", str(repo_tmp)])


def test_enable_plugin_unreal_y_linea_router(tmp_path):
    from sparkloom import newgame
    newgame.enable_plugin(tmp_path, "unreal")
    loc = json.loads((tmp_path / ".claude/settings.local.json").read_text(encoding="utf-8"))
    assert loc["enabledPlugins"][newgame.UNREAL_PLUGIN] is True
    assert loc["enabledPlugins"]["unreal@awesome-gamedev-agent-skills"] is True
    assert "claude-plugins-official" not in loc["extraKnownMarketplaces"]   # viene de serie en Claude Code
    newgame.enable_plugin(tmp_path, "godot", gamedev_skills=False)
    sin = json.loads((tmp_path / ".claude/settings.local.json").read_text(encoding="utf-8"))
    assert "godot@awesome-gamedev-agent-skills" not in sin["enabledPlugins"]
    otro = tmp_path / "otro"
    otro.mkdir()
    newgame.enable_plugin(otro, "godot")
    assert newgame.UNREAL_PLUGIN not in json.loads(
        (otro / ".claude/settings.local.json").read_text(encoding="utf-8"))["enabledPlugins"]
    assert newgame.linea_router(otro) is True and newgame.linea_router(otro) is False   # no duplica
    (otro / "CLAUDE.md").write_text("# Mi juego\n\nNormas.\n", encoding="utf-8")
    assert newgame.linea_router(otro) is True
    t = (otro / "CLAUDE.md").read_text(encoding="utf-8")
    assert t.startswith("# Mi juego\n\nNormas.\n\n<!-- awesome-gamedev -->") and t.count(newgame.ROUTER_LINEA) == 1
