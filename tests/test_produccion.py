"""Producción completa: verify, play/explore/sim, vfx, ui, fuentes, lanzamiento, voces, idiomas, niveles,
optimización, música por capas, animación 2D, accesibilidad, variantes, estado y radar."""
import json
import shutil
import struct
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from sparkloom import (anim, audio, cli, engines, explore, extras, i18n, levels, music_layers, optimize, release, sim,
                   speech, tileset, ui, verify, vfx)

HAS_FFMPEG = shutil.which("ffmpeg") is not None


@pytest.fixture()
def godot_proj(tmp_path):
    proj = tmp_path / "juego"
    proj.mkdir()
    (proj / "project.godot").write_text('config_version=5\n\n[application]\n\nconfig/name="Prueba"\n\n[input]\n\n'
                                        'jump={"deadzone": 0.5}\nshoot={"deadzone": 0.5}\nui_accept={}\n', encoding="utf-8")
    cfg = tmp_path / "sparkloom.toml"
    cfg.write_text(f'out_dir = "{(tmp_path / "out").as_posix()}"\n[godot]\nproject = "{proj.as_posix()}"\n'
                   'assets_subdir = "assets/sparkloom"\nexe = "no-existe-godot"\n', encoding="utf-8")
    return tmp_path, proj, cfg


def run_cli(cfg, *args, capsys):
    rc = cli.main(["--config", str(cfg), *args])
    out = capsys.readouterr().out
    return rc, json.loads(out)


# ------------------------------------------------------------------ verify
def test_verify_static(godot_proj, capsys):
    tmp, proj, cfg = godot_proj
    rc, res = run_cli(cfg, "vfx", "explosion", "--size", "32", "--godot", capsys=capsys)
    assert Path(res["particulas_godot"]).is_file() and res["juice"].endswith("sparkloom_juice.gd")
    p3 = Path(res["particulas_godot_3d"]).read_text(encoding="utf-8")
    assert "GPUParticles3D" in p3 and "explosion_sheet.png" in p3
    rc, res = run_cli(cfg, "ui", "--style", "pixel", "--font-size", "8", "--godot", capsys=capsys)
    assert Path(res["tema_godot"]).is_file() and res["contraste_texto"] >= 4.5
    rc, res = run_cli(cfg, "verify", capsys=capsys)
    assert rc == 0 and res["ok"] and res["estatico"]["revisados"] > 10 and res["godot"]["estado"] == "saltado", res
    # romper cosas: un .tres que apunta a un archivo que no existe y un GLB falso
    t = next((proj / "assets/sparkloom/vfx").rglob("*_particulas.tscn"))
    t.write_text(t.read_text(encoding="utf-8").replace(".png", "_no.png"), encoding="utf-8")
    (proj / "assets/sparkloom/roto.glb").write_bytes(b"glTF" + b"\0" * 30)
    rc, res = run_cli(cfg, "verify", capsys=capsys)
    errs = {Path(e["archivo"]).name: e["error"] for e in res["estatico"]["errores"]}
    assert rc == 1 and "roto.glb" in errs and any("no existe" in v for v in errs.values())


def test_verify_checks(tmp_path):
    good = tmp_path / "a.png"
    Image.new("RGBA", (32, 16)).save(good)
    atlas = tmp_path / "a.json"
    atlas.write_text(json.dumps({"frames": {"f0": {"frame": {"x": 16, "y": 0, "w": 32, "h": 16}}},
                                 "animations": {"x": ["f0", "f1"]}, "meta": {"image": "a.png"}}), encoding="utf-8")
    assert "se sale" in verify.check_atlas(atlas)
    g = {}
    m1, m2 = tmp_path / "a.png.meta", tmp_path / "b.png.meta"
    Image.new("RGBA", (4, 4)).save(tmp_path / "b.png")
    m1.write_text("fileFormatVersion: 2\nguid: " + "a" * 32 + "\n", encoding="utf-8")
    m2.write_text("fileFormatVersion: 2\nguid: " + "a" * 32 + "\n", encoding="utf-8")
    assert verify.check_unity_meta(m1, g) is None and "repetido" in verify.check_unity_meta(m2, g)
    js = json.dumps({"asset": {"version": "2.0"}, "meshes": [{}]}).encode()
    js += b" " * (-len(js) % 4)
    glb = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(js)) + struct.pack("<I4s", len(js), b"JSON") + js
    (tmp_path / "ok.glb").write_bytes(glb)
    assert verify.check_glb(tmp_path / "ok.glb") is None


# ------------------------------------------------------------------ explorar, jugar, simular
def test_explore_helpers(tmp_path, godot_proj):
    _, proj, _ = godot_proj
    assert explore.godot_actions(proj) == ["jump", "shoot"]
    steps = explore.random_steps(30, ["jump"], ["W"], (100, 100), every=10, seed=3)
    assert sum("screenshot" in s for s in steps) == 5 and steps == explore.random_steps(30, ["jump"], ["W"], (100, 100),
                                                                                       every=10, seed=3)
    paths = []
    for i in range(7):
        p = tmp_path / f"{i}.png"
        Image.new("RGB", (64, 36), (0, 0, 0) if i == 0 else (90, 90, 90)).save(p)
        paths.append(str(p))
    probs = [x["problema"] for x in explore.analyze_frames(paths)["problemas"]]
    assert probs[0] == "pantalla negra" and any("sin cambios" in p for p in probs)
    assert explore.fps_drops([{"fps": 60}, {"fps": 12}]) == [{"fps": 12}]


WEB_GAME = """<!doctype html><body style="margin:0"><canvas id=c width=640 height=360></canvas><script>
const g=document.getElementById('c').getContext('2d'); window.state={x:20, frozen:false};
addEventListener('keydown',e=>{ if(e.code==='KeyD') state.x+=15; if(e.code==='KeyF') state.frozen=true;
  if(e.code==='KeyE') console.error('error al pulsar E'); });
(function f(){ if(!state.frozen){ g.fillStyle='#123'; g.fillRect(0,0,640,360); g.fillStyle='#fc3';
  g.fillRect(state.x,150,40,40); g.fillStyle='#'+((Date.now()/50|0)%4096).toString(16).padStart(3,'0');
  g.fillRect(600,0,40,40);} requestAnimationFrame(f); })();
</script>"""


@pytest.fixture()
def web_proj(tmp_path):
    pytest.importorskip("playwright")
    proj = tmp_path / "web"
    proj.mkdir()
    (proj / "index.html").write_text(WEB_GAME, encoding="utf-8")
    cfg = tmp_path / "sparkloom.toml"
    cfg.write_text(f'out_dir = "{(tmp_path / "out").as_posix()}"\n[project]\nengine = "web"\n'
                   f'[godot]\nproject = "{proj.as_posix()}"\n', encoding="utf-8")
    return tmp_path, proj, cfg


def test_play_session_web(web_proj, capsys):
    tmp, proj, cfg = web_proj
    try:
        rc, res = run_cli(cfg, "play", "start", "--resolution", "640x360", capsys=capsys)
    except SystemExit as e:
        pytest.skip(str(e))
    try:
        assert Path(res["captura"]).is_file()
        rc, res = run_cli(cfg, "play", "do", '[{"key": "D"}, {"key": "D"}, {"eval": "state.x"}]', capsys=capsys)
        assert res["resultados"][-1]["value"] == 50 and Path(res["captura"]).is_file()
        rc, res = run_cli(cfg, "play", "do", '{"key": "E"}', capsys=capsys)
        assert res["errores_nuevos"] == ["error al pulsar E"]
        rc, res = run_cli(cfg, "play", "look", capsys=capsys)
        assert res["errores_nuevos"] == []
    finally:
        cli.main(["--config", str(cfg), "play", "stop"])
        capsys.readouterr()


def test_explore_web_finds_problems(web_proj, capsys):
    tmp, proj, cfg = web_proj
    try:
        rc, res = run_cli(cfg, "explore", "--steps", "24", "--every", "3", "--keys", "D", "E", "F",
                          "--resolution", "640x360", "--seed", "2", capsys=capsys)
    except SystemExit as e:
        pytest.skip(str(e))
    assert rc == 1 and not res["ok"]
    assert "error al pulsar E" in res["errores_motor"]
    assert any("sin cambios" in p["problema"] for p in res["problemas"])
    assert Path(res["hoja"]).is_file()


def test_sim(tmp_path, capsys):
    script = tmp_path / "combate.py"
    script.write_text("import random,sys,json\nr=random.Random(int(sys.argv[1]))\nhp=r.randint(5,30)\n"
                      "print('log'); print(json.dumps({'gana': hp>12, 'turnos': hp//3, 'final': r.choice(['a','b'])}))\n", encoding="utf-8")
    cfg = tmp_path / "sparkloom.toml"
    cfg.write_text(f'out_dir = "{(tmp_path / "out").as_posix()}"\n', encoding="utf-8")
    rc, res = run_cli(cfg, "sim", f'"{sys.executable}" "{script}" {{seed}}', "--runs", "40", capsys=capsys)
    m = res["por_parametros"][0]["metricas"]
    assert res["por_parametros"][0]["fallidas"] == 0
    assert 0 < m["gana"]["tasa"] < 1 and m["turnos"]["n"] == 40 and set(m["final"]["frecuencias"]) <= {"a", "b"}
    assert Path(res["por_parametros"][0]["graficas"]["turnos"]).is_file()
    s = sim.summarize([{"x": 1}, {"_error": "boom", "_seed": 3}])
    assert s["fallidas"] == 1 and s["ejemplo_error"] == "boom"


# ------------------------------------------------------------------ efectos e interfaz
def test_vfx_all_presets_loop_and_alpha(tmp_path):
    for p in vfx.PRESETS:
        r = vfx.make(p, tmp_path / p, p, size=24, frames=6)
        frames = sorted((tmp_path / p / "frames" / p).glob("*.png"))
        assert len(frames) == 6
        alphas = [np.asarray(Image.open(f))[..., 3] for f in frames]
        assert max(a.max() for a in alphas) == 255, p          # se ve algo
        assert set(np.unique(np.concatenate([a.ravel() for a in alphas]))) <= {0, 255}, p   # pixel art: alfa duro
        assert r["loop"] == vfx.PRESETS[p]["loop"]
    smooth = vfx.make("magia", tmp_path / "s", "s", size=24, frames=4, pixel_art=False)
    assert Path(smooth["particula"]).is_file()
    em = vfx.phaser_emitter("explosion", "k")
    assert em["config"]["frequency"] == -1 and em["texture"] == "k"


def test_ui_styles_and_themes(tmp_path):
    for st in ui.STYLES:
        meta = ui.build(tmp_path / st, st, None, 16)
        assert {"panel", "boton_normal", "boton_hover", "boton_pulsado", "barra_relleno", "cursor"} <= set(meta["piezas"])
        assert Path(ui.preview(tmp_path / st, meta)).is_file()
    th = ui.godot_theme(meta, "res://ui/x")
    assert th.startswith('[gd_resource type="Theme"') and "Button/styles/hover" in th and "texture_margin_left" in th
    css = ui.css_theme(meta, "/assets/ui")
    assert ".sparkloom-boton:hover" in css and "border-image" in css
    assert ui.contrast((0, 0, 0), (255, 255, 255)) == 21.0


def test_bitmap_font(tmp_path):
    r = ui.bitmap_font(ui.find_font(None), 10, tmp_path / "f.png")
    fnt = Path(r["fnt"]).read_text(encoding="utf-8")
    assert "common lineHeight=" in fnt and f"char id={ord('ñ')} " in fnt and f"char id={ord('¿')} " in fnt
    import xml.etree.ElementTree as ET
    assert len(ET.parse(r["xml"]).getroot().find("chars")) == r["glifos"]
    im = Image.new("RGBA", (80, 20))
    ui.draw_bitmap_text(im, Path(r["fnt"]), "Año", (0, 0))
    assert im.getbbox() is not None


# ------------------------------------------------------------------ lanzamiento
def test_release(tmp_path):
    proj = tmp_path / "g"
    proj.mkdir()
    (proj / "export_presets.cfg").write_text('[preset.0]\n\nname="Windows Desktop"\nplatform="Windows Desktop"\n'
                                             'export_path="build/juego.exe"\n\n[preset.0.options]\n\nx=1\n\n'
                                             '[preset.1]\n\nname="Web"\nplatform="Web"\nexport_path=""\n', encoding="utf-8")
    cmds = release.build_commands("godot", proj, tmp_path / "b")
    assert [c["nombre"] for c in cmds] == ["Windows Desktop", "Web"]
    assert cmds[0]["cmd"][3:6] == [str(proj), "--export-release", "Windows Desktop"]
    assert cmds[1]["cmd"][-1].endswith(".html")
    with pytest.raises(SystemExit):
        release.build_commands("love2d", proj, tmp_path)
    vdf = release.steam_scripts(tmp_path / "steam", "480", {"481": str(tmp_path / "b")})
    assert '"AppID" "480"' in Path(vdf["archivos"][-1]).read_text(encoding="utf-8") and "steamcmd" in vdf["comando"]
    assert release.butler_command(Path("b"), "yo/juego", "windows", "1.0")[-2:] == ["--userversion", "1.0"]
    art = tmp_path / "art.png"
    im = Image.new("RGB", (1600, 900), (30, 40, 90))
    ImageDraw.Draw(im).ellipse([1200, 300, 1400, 500], fill=(250, 200, 50))
    im.save(art)
    cx, cy = release.interest_center(im)
    assert cx > 0.6
    made = release.store_art(art, "Prueba", tmp_path / "tienda")
    for k, (w, h, _) in release.STORE_SIZES.items():
        assert Image.open(made[k]).size == (w, h), k
    assert Image.open(made["steam_library_logo"]).mode == "RGBA"
    shots = []
    for i in range(5):
        p = tmp_path / f"s{i}.png"
        Image.fromarray((np.random.default_rng(i % 3).random((90, 160, 3)) * 255).astype(np.uint8)).save(p)
        shots.append(p)
    picked = release.pick_screenshots(shots, 3)
    assert len(picked) == 3
    page = release.presskit(tmp_path / "prensa", {"titulo": "Prueba <b>", "caracteristicas": ["Uno"],
                                                  "datos": {"Precio": "5 €"}}, [str(shots[0])])
    html = page.read_text(encoding="utf-8")
    assert "Prueba &lt;b&gt;" in html and "5 €" in html


# ------------------------------------------------------------------ voces, subtítulos, idiomas
def test_lipsync_and_subs(tmp_path):
    sr = audio.SR
    t = np.arange(sr) / sr
    env = (np.sin(2 * np.pi * 3 * t) > 0).astype(np.float32)
    x = np.stack([0.5 * np.sin(2 * np.pi * 200 * t) * env] * 2, 1)
    cues = speech.amplitude_cues(x)
    vals = {c["value"] for c in cues["mouthCues"]}
    assert "X" in vals and vals & {"C", "D", "E"} and cues["mouthCues"][-1]["end"] == pytest.approx(1.0, abs=0.05)
    assert speech.wrap("a " * 60) and all(len(line) <= 42 for b in speech.wrap("palabra " * 30)
                                          for line in b.split("\n"))
    cs = speech.build_cues([{"texto": "Hola, ¿qué tal?", "segundos": 1.5},
                            {"texto": "Bien " * 30, "segundos": 6, "personaje": "Ana", "mostrar_nombre": True}])
    s = speech.srt(cs)
    assert s.startswith("1\n00:00:00,000 --> 00:00:01,500\nHola") and "Ana: Bien" in s
    assert speech.vtt(cs).startswith("WEBVTT")


def test_i18n(tmp_path):
    proj = tmp_path / "p"
    (proj / "scenes").mkdir(parents=True)
    (proj / "project.godot").write_text("[application]\n", encoding="utf-8")
    (proj / "player.gd").write_text('label.text = tr("MENU_PLAY")\nprint(tr("Hola {nombre}"))\n', encoding="utf-8")
    (proj / "scenes/menu.tscn").write_text('[gd_scene format=3]\n[node name="L" type="Label"]\ntext = "Opciones"\n', encoding="utf-8")
    (proj / "ui.js").write_text("el.textContent = t('Salir');", encoding="utf-8")
    table = proj / "i18n/textos.csv"
    r = i18n.merge(table, i18n.extract(proj), "es", ["en"])
    assert r["nuevos"] == 4 and r["idiomas"] == ["es", "en"]
    langs, rows = i18n.load_table(table)
    rows["Opciones"]["en"] = "Options"
    rows["Hola {nombre}"]["en"] = "Hello"          # marcador perdido
    i18n.save_table(table, langs, rows)
    r = i18n.merge(table, i18n.extract(proj), "es", [])
    assert r["nuevos"] == 0 and i18n.load_table(table)[1]["Opciones"]["en"] == "Options"   # se conservan
    st = i18n.status(table)
    assert st["por_idioma"]["en"]["faltan"] == 2
    bad = i18n.check_placeholders(table)
    assert bad and bad[0]["clave"] == "Hola {nombre}"
    ex = i18n.export(table, "godot", proj)
    assert 'locale/translations=PackedStringArray("res://i18n/textos.es.translation", ' in (proj / "project.godot").read_text(encoding="utf-8")
    ex = i18n.export(table, "web", proj)
    assert json.loads((proj / "i18n/en.json").read_text(encoding="utf-8"))["Opciones"] == "Options"
    assert json.loads((proj / "i18n/en.json").read_text(encoding="utf-8"))["Salir"] == "Salir"   # sin traducir: el texto base
    assert len(ex["archivos"]) == 2


# ------------------------------------------------------------------ niveles
@pytest.mark.parametrize("kind", list(levels.KINDS))
def test_levels(tmp_path, kind):
    w, h = (60, 18) if kind == "plataformas" else (40, 28)
    lv = levels.generate(kind, w, h, 5, enemies=4, items=3)
    g = np.array(lv["rejilla"])
    assert g.shape == (h, w) and lv["completable"]
    tipos = [e["tipo"] for e in lv["entidades"]]
    assert tipos.count("inicio") == 1 and tipos.count("salida") == 1 and tipos.count("enemigo") <= 4
    for e in lv["entidades"]:
        if kind == "plataformas":
            assert g[e["y"], e["x"]] == 0 and g[e["y"] + 1, e["x"]] == 1      # de pie sobre suelo
        else:
            assert g[e["y"], e["x"]] == 1
    png = tmp_path / "t.png"
    tileset.build(Image.new("RGB", (16, 16), (0, 150, 0)), Image.new("RGB", (16, 16), (120, 80, 40)), 16, png)
    r = levels.save(lv, tmp_path / "out", "n", png)
    tmj = json.loads(Path(r["tiled"]).read_text(encoding="utf-8"))
    data = np.array(tmj["layers"][0]["data"]).reshape(h, w)
    meta = json.loads(png.with_suffix(".json").read_text(encoding="utf-8"))
    fill_gid = next(t["y"] * meta["cols"] + t["x"] for t in meta["tiles"] if t.get("fill_b")) + 1
    assert (data[g == 0] == fill_gid).all() and (data[g == 1] != fill_gid).all()
    assert tmj["tilesets"][0]["image"] == "t.png" and len(tmj["layers"][1]["objects"]) == len(lv["entidades"])
    assert Path(r["preview"]).is_file()


def test_level_godot_install(godot_proj, capsys):
    tmp, proj, cfg = godot_proj
    rc, res = run_cli(cfg, "level", "cueva", "--seed", "3", "--godot", capsys=capsys)
    assert res["completable"] and res["cargador"].endswith("sparkloom_level.gd")
    assert (proj / "assets/sparkloom/niveles" / res["nivel"] / f"{res['nivel']}.json").is_file()


# ------------------------------------------------------------------ optimizar, música, animación
def test_optimize(tmp_path):
    d = tmp_path / "a"
    d.mkdir()
    Image.fromarray((np.random.default_rng(0).random((2400, 1200, 3)) * 255).astype(np.uint8)).save(d / "big.png")
    Image.new("RGBA", (1500, 40), (10, 20, 30, 255)).save(d / "pix.png")
    rep = optimize.report(d, budget_mb=0.5)
    assert rep["dentro"] is False and rep["por_tipo_mb"]["texturas"] > 0
    t = optimize.textures(d, apply=True)
    assert {x["archivo"] for x in t["demasiado_grandes"]} == {"big.png", "pix.png"}
    assert max(Image.open(d / "big.png").size) == 2048 and max(Image.open(d / "pix.png").size) == 1024


@pytest.mark.skipif(not HAS_FFMPEG, reason="sin ffmpeg")
def test_music_layers(tmp_path):
    sr = audio.SR
    t = np.arange(sr * 8) / sr
    x = 0.2 * np.sin(2 * np.pi * 440 * t) + 0.3 * np.sin(2 * np.pi * 60 * t)
    for b in np.arange(0, 8, 0.5):
        i = int(b * sr)
        x[i:i + 2000] += np.random.default_rng(int(b * 10)).normal(0, 0.5, 2000) * np.exp(-np.arange(2000) / 300)
    src = tmp_path / "tema.ogg"
    audio.write(src, np.stack([x, x], 1).astype(np.float32))
    res = music_layers.build(src, tmp_path / "capas", "tema", use_demucs=False)
    assert res["metodo"] == "bandas" and list(res["capas"]) == ["calma", "tension", "combate"]
    lens = {len(audio.read(Path(f))) for f in res["archivos"]}
    assert len(lens) == 1                                  # todas iguales: suenan sincronizadas
    assert res["bpm"] and abs(res["bpm"] - 120) < 3
    bar = int(round(sr * 60 / res["bpm"] * 4))
    assert music_layers.bars_trim(np.zeros((bar * 3 + 100, 2)), res["bpm"]).shape[0] == bar * 3
    tres = music_layers.godot_synchronized(["res://a.ogg", "res://b.ogg"])
    assert 'type="AudioStreamSynchronized"' in tres and "stream_1/volume = -60.0" in tres


def test_anim2d(tmp_path, godot_proj, capsys):
    spr = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    ImageDraw.Draw(spr).ellipse([2, 4, 13, 15], fill=(80, 200, 90, 255))
    for k in anim.ANIMS_2D:
        fr = anim.frames_2d(spr, k, 6)
        assert len(fr) == 6 and len({f.size for f in fr}) == 1
    assert anim.frames_2d(spr, "golpe", 4)[0].getpixel((12, 14))[:3] != (80, 200, 90)    # destello
    p = tmp_path / "slime.png"
    spr.save(p)
    _, proj, cfg = godot_proj
    rc, res = run_cli(cfg, "anim", str(p), "--anims", "respirar", "saltitos", "muerte", "--godot", capsys=capsys)
    assert set(res["sheet"]["animations"]) == {"respirar", "saltitos", "muerte"}
    assert any(f.endswith(".tres") for f in res["instalado"])


# ------------------------------------------------------------------ accesibilidad, variantes, estado, radar
def test_a11y_and_recolor(tmp_path):
    im = Image.new("RGB", (100, 50), (200, 40, 40))
    ImageDraw.Draw(im).rectangle([50, 0, 100, 50], fill=(40, 160, 40))
    im.save(tmp_path / "c.png")
    r = extras.cvd_sheet(tmp_path / "c.png", tmp_path / "cvd.png")
    assert set(r["cambio_medio"]) == {"protanopia", "deuteranopia", "tritanopia"} and Path(r["hoja"]).is_file()
    deut = extras.simulate_cvd(im, "deuteranopia")
    a, b = np.asarray(deut)[25, 10][:3].astype(int), np.asarray(deut)[25, 90][:3].astype(int)
    assert np.abs(a - b).sum() < np.abs(np.asarray(im)[25, 10].astype(int) - np.asarray(im)[25, 90]).sum()
    spr = Image.new("RGBA", (8, 8), (200, 40, 40, 255))
    vs = extras.variants(spr, 3)
    hues = {tuple(np.asarray(v)[0, 0][:3]) for v in vs}
    assert len(hues) == 3 and all(np.asarray(v)[0, 0][3] == 255 for v in vs)


def test_status_and_radar(tmp_path):
    out = tmp_path / "out"
    (out / "silla").mkdir(parents=True)
    (out / "silla/sparkloom_log.jsonl").write_text("{}\n", encoding="utf-8")
    (out / "sonido/golpe").mkdir(parents=True)
    data = extras.status(out, None, None, [{"id": "ASSET-001", "nombre": "x", "estado": "Needed"}],
                         {"silla": {"estado": "aprobado"}})
    assert data["por_estado"] == {"aprobado": 1, "sin revisar": 1} and data["fichas_pendientes"] == ["ASSET-001 x"]
    assert "aprobado" in extras.status_html(data, out / "e.html", "Juego").read_text(encoding="utf-8")

    def fake(url):
        assert "huggingface.co/api/models" in url and "pipeline_tag=" in url
        now = __import__("time").strftime("%Y-%m-%dT%H:%M:%S")
        return [{"id": "org/bueno", "likes": 10, "createdAt": now, "cardData": {"license": "apache-2.0"}},
                {"id": "org/raro", "likes": 5, "createdAt": now, "tags": ["license:cc-by-nc-4.0"]},
                {"id": "org/viejo", "likes": 99, "createdAt": "2020-01-01T00:00:00"}]
    r = extras.radar(30, 5, fetch=fake)
    rows = r["por_tarea"]["3d"]
    assert [x["modelo"] for x in rows] == ["org/bueno", "org/raro"]
    assert rows[0]["uso_comercial"] == "probable" and rows[1]["uso_comercial"] == "probablemente no"


def test_unity_ui_border(tmp_path):
    img = tmp_path / "panel.png"
    Image.new("RGBA", (48, 48)).save(img)
    meta = engines.unity_texture_meta(img, (48, 48), 16, None, border=4)
    assert "spriteBorder: {x: 4, y: 4, z: 4, w: 4}" in meta


def test_profile_examples_parse():
    for f in ("sparkloom.example.toml", "profiles/_ejemplo.toml", "lotes/ejemplo.toml",
              "godot_files/playtest/ejemplo.toml"):
        tomllib.loads((Path(__file__).resolve().parent.parent / f).read_text(encoding="utf-8"))


# ------------------------------------------------------------------ spritefx e IA (sin ejecutar modelos)
def test_spritefx_sheet_conversion(tmp_path):
    from sparkloom import vfx_engines
    sheets = tmp_path / "fx" / "boom" / "sheets"
    sheets.mkdir(parents=True)
    strip = Image.new("RGBA", (16 * 5, 16))
    for i in range(5):
        ImageDraw.Draw(strip).ellipse([i * 16 + 4 - i // 2, 4, i * 16 + 11 + i // 2, 11], fill=(255, 150 - 20 * i, 40, 255))
    strip.save(sheets / "boom.png")
    meta = {"image": "boom.png", "frame_size": [16, 16], "anchor": [8, 15], "fps": 12, "loop": False,
            "frames": [{"x": i * 16, "y": 0, "w": 16, "h": 16, "ticks": 2 if i == 1 else 1, "duration": 83}
                       for i in range(5)],
            "frameTags": [{"name": "boom", "from": 0, "to": 4}, {"name": "loop", "from": 2, "to": 3}],
            "events": [{"frame": 1, "name": "hit"}], "images": {"base": "boom.png", "add": "boom_add.png"}}
    (sheets / "boom.json").write_text(json.dumps(meta), encoding="utf-8")
    info = vfx_engines.spritefx_to_frames(sheets / "boom.json", tmp_path / "frames", "boom")
    assert info["animaciones"] == {"boom": 6, "boom_bucle": 2}          # el frame de 2 ticks se repite
    assert info["eventos"] == [{"frame": 1, "name": "hit"}] and info["capas"]["add"].endswith("boom_add.png")
    assert len(list((tmp_path / "frames" / "boom").glob("*.png"))) == 6
    home = tmp_path / "spritefx"
    (home / "fx").mkdir(parents=True)
    (home / "fx" / "__main__.py").write_text("", encoding="utf-8")
    (home / "examples").mkdir()
    (home / "examples" / "explosion.json").write_text("{}", encoding="utf-8")
    assert vfx_engines.spritefx_home(str(home)) == home
    assert vfx_engines.spritefx_spec(home, "explosion").name == "explosion.json"
    with pytest.raises(SystemExit):
        vfx_engines.spritefx_spec(home, "no_existe")


def test_black_to_alpha():
    from sparkloom import vfx_engines
    im = Image.new("RGB", (8, 8), (0, 0, 0))
    im.putpixel((4, 4), (255, 200, 50))
    a = np.asarray(vfx_engines.black_to_alpha(im))
    assert a[0, 0, 3] == 0 and a[4, 4, 3] == 255 and tuple(a[4, 4, :3]) == (255, 200, 50)


def test_ui_ai_pieces_and_kit(tmp_path, godot_proj, capsys):
    from sparkloom import ui_ai
    sheet = Image.new("RGB", (400, 300), (255, 0, 255))
    d = ImageDraw.Draw(sheet)
    d.rectangle([20, 20, 180, 140], fill=(60, 50, 40), outline=(200, 170, 90), width=4)    # panel
    d.rectangle([220, 30, 340, 70], fill=(90, 70, 50), outline=(220, 190, 110), width=3)   # botón
    d.rectangle([220, 100, 380, 116], fill=(40, 30, 30), outline=(200, 170, 90), width=2)  # barra
    d.rectangle([40, 200, 90, 250], fill=(50, 45, 40), outline=(200, 170, 90), width=3)    # casilla
    pieces = ui_ai.extract_pieces(sheet, tmp_path / "piezas")
    roles = sorted(ui_ai.guess_role(p) for p in pieces)
    assert roles == ["barra", "boton", "casilla", "panel"]
    panel = Image.open(pieces[0]["archivo"]) if pieces[0]["tam"][0] > 150 else Image.open(
        next(p["archivo"] for p in pieces if p["tam"][0] > 150))
    assert 3 <= ui_ai.nine_slice_margin(panel) <= 8
    tmp, proj, cfg = godot_proj
    by = {ui_ai.guess_role(p): p["n"] for p in pieces}
    kit = tmp / "out" / "ui-ia"
    (kit / "piezas").mkdir(parents=True)
    for p in pieces:
        shutil.copy2(p["archivo"], kit / "piezas" / Path(p["archivo"]).name)
    rc, res = run_cli(cfg, "ui", "--name", "ui-ia", "--style", "madera", "--from-pieces", "--map",
                      f"panel={by['panel']}", f"boton_normal={by['boton']}", f"barra_fondo={by['barra']}",
                      f"barra_relleno={by['barra']}", f"casilla={by['casilla']}", "--godot", capsys=capsys)
    assert {"boton_hover", "boton_pulsado", "boton_desactivado", "panel_oscuro", "cursor"} <= set(res["piezas"])
    assert Path(res["tema_godot"]).is_file()
    rc, res = run_cli(cfg, "verify", capsys=capsys)
    assert res["ok"], res
