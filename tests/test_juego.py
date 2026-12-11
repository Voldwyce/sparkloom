"""Playtest (con un Godot falso), tráilers, notas, chequeo de publicación y puente con CCGS."""
import json
import shutil
import stat
import sys
from pathlib import Path

import numpy as np
import pytest

from sparkloom import audio, ccgs, cli, notes, playtest, publish, review, trailer

FAKE_GODOT = r'''#!{py}
import json, subprocess, sys
from pathlib import Path
from PIL import Image
args = sys.argv[1:]
scen = next(a.split("=", 1)[1] for a in args if a.startswith("--sparkloom-playtest="))
data = json.loads(Path(scen).read_text(encoding="utf-8"))
out = Path(data["out_dir"]); shots = []
for i, st in enumerate(data["steps"]):
    if "screenshot" in st:
        p = out / f"{{len(shots):02d}}_{{st['screenshot']}}.png"
        Image.new("RGB", (64, 36), (40 * i % 255, 90, 120)).save(p); shots.append(str(p))
fails = [{{"step": s, "msg": "no existe el nodo"}} for s in data["steps"] if s.get("expect") == "/root/NoExiste"]
(out / "report.json").write_text(json.dumps({{"screenshots": shots, "failures": fails, "fps": [{{"t": 1, "fps": 60}}]}}), encoding="utf-8")
if "--write-movie" in args:
    mv = args[args.index("--write-movie") + 1]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=3",
                    "-c:v", "mjpeg", mv], check=True)
print("SPARKLOOM_PLAYTEST start")
if data.get("boom"):
    print("SCRIPT ERROR: Invalid call. Nonexistent function 'foo'.")
    print("   at: _ready (res://main.gd:3)")
print("SPARKLOOM_PLAYTEST done failures=%d" % len(fails))
sys.exit(1 if fails else 0)
'''


def fake_exe(ruta: Path, script: str) -> Path:
    """Un ejecutable falso que funcione en Linux, macOS y Windows (en Windows, un .cmd que llama a Python)."""
    if sys.platform == "win32":
        py = ruta.with_suffix(".py")
        py.write_text(script.split("\n", 1)[1], encoding="utf-8")
        cmd = ruta.with_suffix(".cmd")
        cmd.write_text(f'@"{sys.executable}" "{py}" %*\r\n', encoding="utf-8")
        return cmd
    ruta.write_text(script, encoding="utf-8")
    ruta.chmod(ruta.stat().st_mode | stat.S_IEXEC)
    return ruta


@pytest.fixture()
def game(tmp_path):
    proj = tmp_path / "juego"
    proj.mkdir()
    (proj / "project.godot").write_text('[application]\nconfig/name="Prueba"\n\n[autoload]\n\nOtro="*res://o.gd"\n', encoding="utf-8")
    exe = fake_exe(tmp_path / "godot", FAKE_GODOT.format(py=sys.executable))
    cfg = tmp_path / "sparkloom.toml"
    cfg.write_text(f'out_dir = "{(tmp_path / "out").as_posix()}"\n[godot]\nproject = "{proj.as_posix()}"\n'
                   f'exe = "{exe.as_posix()}"\n', encoding="utf-8")
    return tmp_path, proj, cfg


def test_autoload_registration(tmp_path):
    pg = tmp_path / "project.godot"
    pg.write_text('[application]\n\n[autoload]\n\nOtro="*res://o.gd"\n\n[display]\nx=1\n', encoding="utf-8")
    assert playtest.register_autoload(pg) and not playtest.register_autoload(pg)
    txt = pg.read_text(encoding="utf-8")
    assert txt.count("SparkloomPlaytest=") == 1 and 'Otro="*res://o.gd"' in txt and "[display]" in txt
    pg2 = tmp_path / "p2.godot"
    pg2.write_text("[application]\n", encoding="utf-8")
    playtest.register_autoload(pg2)
    assert "[autoload]" in pg2.read_text(encoding="utf-8")


def test_scenario_and_log():
    s = playtest.load_scenario(None, "res://main.tscn", 3)
    assert s["steps"][0] == {"scene": "res://main.tscn"} and sum("screenshot" in x for x in s["steps"]) == 3
    log = "x\nSCRIPT ERROR: boom\n   at: f (res://a.gd:1)\nWARNING: w\nSPARKLOOM_PLAYTEST done failures=0\n"
    p = playtest.parse_log(log)
    assert p["errores"] == ["boom at: f (res://a.gd:1)"] and p["avisos"] == ["w"] and p["terminado"]
    # el renderizador vacío de --headless no es un error del juego
    nulo = ("ERROR: Parameter \"image\" is null.\n"
            "   at: texture_2d_initialize (./servers/rendering/dummy/storage/texture_storage.h:85)\n")
    p = playtest.parse_log(nulo)
    assert p["errores"] == [] and len(p["avisos"]) == 1
    fuga = "ERROR: 1 RID allocations of type 'PN13RendererDummy14TextureStorage12DummyTextureE' were leaked at exit.\n"
    assert playtest.parse_log(fuga)["errores"] == []
    cmd = playtest.command("godot", Path("/p"), Path("/s.json"), Path("/m.avi"))
    assert "--write-movie" in cmd and cmd[-1] == f"--sparkloom-playtest={Path('/s.json')}" and "--" in cmd
    assert cmd.index("--") < len(cmd) - 1 and "--write-movie" in cmd[:cmd.index("--")]


def test_gdscript_present():
    gd = (Path(playtest.HERE) / "sparkloom_playtest.gd").read_text(encoding="utf-8")
    for k in ("--sparkloom-playtest=", "save_png", "Input.parse_input_event", "report.json", "get_tree().quit"):
        assert k in gd
    # lo que devuelve un "call" llega al informe y "equals" lo comprueba
    assert 'entrada["value"]' in gd and 'step.has("equals")' in gd


def test_playtest_run(game, capsys):
    tmp, proj, cfg = game
    scen = tmp / "esc.toml"
    scen.write_text('[[steps]]\nwait = 0.5\n[[steps]]\nscreenshot = "menu"\n[[steps]]\nexpect = "/root/NoExiste"\n', encoding="utf-8")
    rc = cli.main(["--config", str(cfg), "playtest", str(scen)])
    res = json.loads(capsys.readouterr().out)
    assert rc == 1 and not res["ok"] and res["fallos"] and len(res["capturas"]) == 1
    assert (proj / "addons/sparkloom_playtest/sparkloom_playtest.gd").is_file()
    assert "SparkloomPlaytest=" in (proj / "project.godot").read_text(encoding="utf-8")
    rc = cli.main(["--config", str(cfg), "playtest", "--seconds", "2"])
    res = json.loads(capsys.readouterr().out)
    assert rc == 0 and res["ok"] and Path(res["hoja"]).is_file()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")
def test_record_and_trailer(game, capsys):
    tmp, proj, cfg = game
    cli.main(["--config", str(cfg), "record", "--seconds", "1"])
    res = json.loads(capsys.readouterr().out)
    assert res["video"].endswith(".mp4") and Path(res["video"]).is_file()
    sr = audio.SR
    t = np.arange(sr * 10) / sr
    x = np.zeros((len(t), 2), np.float32)
    for b in np.arange(0, 10, 0.6):
        i = int(b * sr)
        x[i:i + 2000] += 0.8 * np.sin(2 * np.pi * 70 * t[:2000])[:, None]
    audio.write(tmp / "m.ogg", x)
    cli.main(["--config", str(cfg), "trailer", "--music", str(tmp / "m.ogg"), "--seconds", "6", "--title", "Prueba",
              "--format", "16x9", "9x16", "--name", "t1"])
    res = json.loads(capsys.readouterr().out)
    assert len(res["videos"]) == 2
    for v in res["videos"]:
        assert Path(v["video"]).is_file() and 5 <= v["segundos"] <= 7 and Path(v["fotogramas"]).is_file()
    # la revisión enseña vídeos y sonidos con reproductor
    items = review.assets(tmp / "out")
    assert any(i["name"] == "trailers/t1" and i["media"] for i in items)


def test_cut_plan_follows_beats():
    beats = np.arange(0.5, 20, 0.5)
    plan = trailer.cut_plan(beats, 8.0)
    assert abs(sum(plan) - 8.0) < 0.3 and all(0.25 <= c <= 3.0 for c in plan)
    assert abs(sum(trailer.cut_plan(np.array([]), 5.0)) - 5.0) < 0.1


def test_notes(tmp_path):
    notes.add("Cámara cenital rota", "a 90 grados la cámara pierde el arriba; usar 89.9", ["sprites", "camara"],
              root=tmp_path)
    notes.add("Otra cosa", "nada que ver", root=tmp_path)
    hits = notes.search("camara cenital", root=tmp_path)
    assert hits and hits[0]["titulo"] == "Cámara cenital rota"
    notes.add("Cámara cenital rota", "también pasa en Blender 5", root=tmp_path)
    assert "Blender 5" in notes.search("cenital", root=tmp_path)[0]["texto"]


def test_publish_check(tmp_path):
    root = tmp_path / "juego"
    (root / "assets").mkdir(parents=True)
    (root / "project.godot").write_text('[application]\nconfig/name="X"\n', encoding="utf-8")
    (root / "assets" / "Mala Imagen.png").write_bytes(b"x")
    (root / "config.gd").write_text('var k = "sk-ant-abcdefghijklmnopqrstuvwxyz123456"\n', encoding="utf-8")
    (root / ".env").write_text("A=1", encoding="utf-8")
    (root / ".godot").mkdir()
    (root / ".godot" / "cache.json").write_text('"sk-ant-abcdefghijklmnopqrstuvwxyz000000"', encoding="utf-8")
    wf = tmp_path / "audio_music_api.json"
    wf.write_text('{"1": {"inputs": {"ckpt_name": "ace_step_v1.5_turbo.safetensors"}}}', encoding="utf-8")
    wf2 = tmp_path / "concept_api.json"
    wf2.write_text('{"1": {"inputs": {"unet_name": "flux-2-klein-9b.safetensors"}}}', encoding="utf-8")
    out = tmp_path / "out" / "a"
    out.mkdir(parents=True)
    (out / "sparkloom_log.jsonl").write_text(json.dumps({"step": "audio_music", "workflow": "audio_music"}) + "\n" +
                                         json.dumps({"step": "concept"}) + "\n", encoding="utf-8")
    res = publish.check(root, [tmp_path / "out"], [wf, wf2], naming="snake")
    assert [s["archivo"] for s in res["secretos"]] == ["config.gd"]
    assert any(f["archivo"] == ".env" for f in res["prohibidos"])
    assert res["nombres_incorrectos"] == ["assets/Mala Imagen.png"]
    names = {m["modelo"] for m in res["modelos"]}
    assert "ACE-Step" in names and "FLUX.2 klein 9B" in names
    assert res["licencias_problema"] and "problema" in res["resumen"]
    assert "música" in res["steam_ia"] and "ACE-Step" in res["creditos_md"]
    assert any("main_scene" in g for g in res["godot"])


SPEC = """# Assets: Player

## ASSET-001 — Hero Idle

| Field | Value |
|-------|-------|
| Category | Sprite |
| Dimensions | 32×32px, 4-frame sprite sheet |
| Format | PNG |
| Naming | spr_hero_idle_01.png |
| Polycount | — |
| Texture Res | — |

**Visual Description:**
A small knight in blue armor.

**Art Bible Anchors:**
- §3 Shape Language: round

**Generation Prompt:**
pixel art knight, blue armor, side view

**Status:** Needed

## ASSET-002 — Sword Swing

| Field | Value |
|-------|-------|
| Category | Audio |
| Dimensions | — |
| Format | OGG |
| Naming | sfx_sword_swing_01.ogg |

**Visual Description:**
Fast metallic whoosh.

**Generation Prompt:**
fast sword whoosh, metallic

**Status:** Needed

## ASSET-003 — Barrel

| Field | Value |
|-------|-------|
| Category | 3D |
| Polycount | <800 tris |
| Naming | mdl_barrel.glb |

**Generation Prompt:**
old wooden barrel

**Status:** Approved
"""

MANIFEST = """# Asset Manifest

| Asset ID | Name | Category | Status | Spec File |
|----------|------|----------|--------|-----------|
| ASSET-001 | Hero Idle | Sprite | Needed | design/assets/specs/player-assets.md |
| ASSET-002 | Sword Swing | Audio | Needed | design/assets/specs/player-assets.md |
"""


@pytest.fixture()
def ccgs_proj(tmp_path):
    root = tmp_path / "MiJuego"
    (root / ".claude").mkdir(parents=True)
    (root / "project.yaml").write_text("schema_version: 1\nengine:\n  name: Godot\n  version: '4.5'\n", encoding="utf-8")
    (root / "project.godot").write_text("[application]\n", encoding="utf-8")
    (root / "design/assets/specs").mkdir(parents=True)
    (root / "design/assets/specs/player-assets.md").write_text(SPEC, encoding="utf-8")
    (root / "design/assets/asset-manifest.md").write_text(MANIFEST, encoding="utf-8")
    (root / "design/art").mkdir(parents=True)
    (root / "design/art/art-bible.md").write_text("Primary #1A2B3C, accent #FF8800 and #ff8800 again, #FFFFFF", encoding="utf-8")
    return root


def test_ccgs_specs_batch_status(ccgs_proj, tmp_path):
    specs = ccgs.parse_specs(ccgs_proj)
    assert [s["id"] for s in specs] == ["ASSET-001", "ASSET-002", "ASSET-003"]
    assert specs[0]["categoria"] == "Sprite" and specs[0]["prompt"].startswith("pixel art knight")
    assert specs[2]["estado"] == "Approved"
    conv = ccgs.to_batch(specs)
    assert conv["lote"]["sprite"][0] == {"name": "spr_hero_idle", "desc": "pixel art knight, blue armor, side view",
                                         "asset_id": "ASSET-001", "size": 32}
    assert conv["lote"]["sfx"][0]["name"] == "sfx_sword_swing" and "model" not in conv["lote"]
    toml = ccgs.batch_toml(conv["lote"])
    import tomllib
    parsed = tomllib.loads(toml)
    assert parsed["sfx"][0]["asset_id"] == "ASSET-002"
    touched = ccgs.set_status(ccgs_proj, "ASSET-002", "In Progress")
    assert len(touched) == 2
    assert "| ASSET-002 | Sword Swing | Audio | In Progress |" in (ccgs_proj / "design/assets/asset-manifest.md").read_text(encoding="utf-8")
    again = ccgs.parse_specs(ccgs_proj)
    assert again[1]["estado"] == "In Progress" and again[0]["estado"] == "Needed"
    assert ccgs.engine(ccgs_proj) == "godot"
    assert ccgs.palette_from_art_bible(ccgs_proj) == ["1a2b3c", "ff8800", "ffffff"]


def test_provenance(ccgs_proj):
    f = ccgs_proj / "assets" / "sfx" / "a.ogg"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"x")
    ccgs.add_provenance(ccgs_proj, [f], "Sparkloom", ["ACE-Step"])
    ccgs.add_provenance(ccgs_proj, [f], "Sparkloom", ["Stable Audio"])
    txt = (ccgs_proj / "assets/provenance.yaml").read_text(encoding="utf-8")
    assert txt.count("- path: assets/sfx/a.ogg") == 1 and "Stable Audio" in txt and "origin: ai" in txt


def test_link_profile_and_naming(ccgs_proj, tmp_path, monkeypatch):
    toml = ccgs.profile_toml(ccgs_proj, "mijuego")
    import tomllib
    p = tomllib.loads(toml)
    assert p["project"] == {"engine": "godot", "naming": "snake"} and p["godot"]["assets_subdir"] == "assets"
    (ccgs_proj / "project.yaml").write_text("engine:\n  name: Unity\n", encoding="utf-8")
    p = tomllib.loads(ccgs.profile_toml(ccgs_proj, "x"))
    assert p["project"]["naming"] == "pascal" and p["godot"]["assets_subdir"] == "Assets/Sparkloom"
    monkeypatch.setattr(cli, "NAMING", "pascal")
    assert cli.slugify("metal door slam") == "MetalDoorSlam"
    monkeypatch.setattr(cli, "NAMING", "snake")
    monkeypatch.setattr(cli, "SEP", "_")
    assert cli.slugify("Metal door-slam") == "metal_door_slam"


def test_playtest_ventana_sin_foco(tmp_path):
    """Por defecto la ventana no roba el foco (override.cfg temporal), sale en una esquina y suelta el ratón."""
    proj = tmp_path / "juego"
    proj.mkdir()
    una = [(0, 0, 1920, 1080, True)]
    dos = [(0, 0, 2560, 1440, True), (-1080, -206, 0, 1714, False)]
    assert playtest.elegir_monitor(una, "vertical") == una[0]          # sin vertical: la principal
    assert playtest.elegir_monitor(dos, "vertical") == dos[1]          # la vertical que no es la principal
    assert playtest.elegir_monitor(dos, "principal") == dos[0]
    assert playtest.elegir_monitor(dos, "1") == dos[1] and playtest.elegir_monitor(dos, "7") == dos[0]
    assert playtest.elegir_monitor([], "vertical") is None
    # sin override previo: se crea y se borra
    with playtest.ventana_sin_foco(proj):
        txt = (proj / "override.cfg").read_text(encoding="utf-8")
        assert txt.startswith(playtest.MARCA_OVERRIDE) and "window/size/no_focus=true" in txt
    assert not (proj / "override.cfg").exists()
    # con override del juego: se conserva dentro y vuelve igual al acabar, aunque falle la prueba
    (proj / "override.cfg").write_text("[application]\n\nconfig/name=\"X\"\n", encoding="utf-8")
    try:
        with playtest.ventana_sin_foco(proj):
            assert 'config/name="X"' in (proj / "override.cfg").read_text(encoding="utf-8")
            raise RuntimeError("se corta")
    except RuntimeError:
        pass
    assert (proj / "override.cfg").read_text(encoding="utf-8") == "[application]\n\nconfig/name=\"X\"\n"
    assert not (proj / "override.cfg.sparkloom").exists()
    # si una prueba anterior se quedó a medias, se limpia sola
    playtest.poner_override(proj)
    playtest.restaurar_override(proj)
    assert (proj / "override.cfg").read_text(encoding="utf-8") == "[application]\n\nconfig/name=\"X\"\n"
    # con_foco: nada de override ni --position
    with playtest.ventana_sin_foco(proj, activo=False):
        assert playtest.MARCA_OVERRIDE not in (proj / "override.cfg").read_text(encoding="utf-8")
    cmd = playtest.command("godot", proj, Path("/s.json"), sin_foco=False)
    assert "--screen" not in cmd and not any(c.startswith("--sparkloom-pantalla") for c in cmd)
    assert playtest.args_ventana(False) == ([], [])
    _, user = playtest.args_ventana(True, "principal")
    assert user == ["--sparkloom-pantalla=principal"]
    gd = (Path(playtest.HERE) / "sparkloom_playtest.gd").read_text(encoding="utf-8")
    assert "_colocar_ventana" in gd and "raton_libre" in gd and "--sparkloom-raton-libre" in gd and "MOUSE_MODE_VISIBLE" in gd
