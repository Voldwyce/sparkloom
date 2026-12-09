"""Ajuste en vivo, lista de assets, multijugador y puente local (OhMyGame)."""
import json
import shutil
import subprocess
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image

from sparkloom import assetlist, bridge, newgame, playtest, tuning, webplay

ROOT = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------------ ajuste en vivo
def test_tuning_formato_ohmygame(tmp_path):
    data = tuning.load(tmp_path / "no.json")
    data = tuning.add(data, "player.jump", 420, "Salto")
    data = tuning.add(data, "world.doubleJump", False)
    data = tuning.add(data, "enemy.speed", -3.5)
    assert tuning.validate(data) == []
    j = next(v for v in data["values"] if v["id"] == "player.jump")
    assert j == {"id": "player.jump", "label": "Salto", "value": 420, "min": 0, "max": 840, "step": 1}
    e = next(v for v in data["values"] if v["id"] == "enemy.speed")
    assert e["min"] == -7.0 and e["max"] == 7.0
    # actualizar conserva la posición y los campos extra que hubiera puesto OhMyGame
    data["values"][0]["notas"] = "x"
    data = tuning.add(data, "player.jump", 500, "Salto")
    assert data["values"][0]["id"] == "player.jump" and data["values"][0]["notas"] == "x"
    p = tuning.save(tmp_path / "public" / "tuning.json", data)
    assert json.loads(p.read_text(encoding="utf-8"))["schemaVersion"] == 1
    assert tuning.parse_value("true") is True and tuning.parse_value("2.5") == 2.5 and tuning.parse_value("3") == 3


def test_tuning_rechaza_lo_que_no_vale():
    bad = {"schemaVersion": 1, "values": [{"id": "1abc", "value": 5, "min": 0, "max": 1},
                                          {"id": "ok", "value": "texto"}, {"id": "ok2", "value": 3}]}
    errs = " ".join(tuning.validate(bad))
    assert "empieza por letra" in errs and "fuera de" in errs and "número o true/false" in errs and "min y max" in errs
    with pytest.raises(SystemExit):
        tuning.save(Path("/tmp/no-se-escribe.json"), bad)


def test_tuning_ruta_por_motor(tmp_path):
    (tmp_path / "public").mkdir()
    assert tuning.tuning_path(tmp_path, "web") == tmp_path / "public" / "tuning.json"
    assert tuning.tuning_path(tmp_path, "godot") == tmp_path / "tuning.json"


def test_autoload_generico(tmp_path):
    pg = tmp_path / "project.godot"
    pg.write_text('config_version=5\n[application]\nconfig/name="X"\n', encoding="utf-8")
    assert playtest.add_autoload(pg, "Tune", "res://assets/sparkloom/_sparkloom/sparkloom_tune.gd")
    assert not playtest.add_autoload(pg, "Tune", "res://otra.gd")
    assert playtest.add_autoload(pg, "Red", "res://assets/sparkloom/_sparkloom/sparkloom_net.gd")
    txt = pg.read_text(encoding="utf-8")
    assert txt.count("[autoload]") == 1 and 'Tune="*res://assets/sparkloom/_sparkloom/sparkloom_tune.gd"' in txt and "Red=" in txt


def test_plantilla_web_carga_ajuste(tmp_path):
    newgame.scaffold_web(tmp_path, "X", "phaser")
    main = (tmp_path / "src" / "main.js").read_text(encoding="utf-8")
    assert "loadTuning" in main and (tmp_path / "public" / "tuning.json").is_file()
    assert "vite-plugin-sparkloom" in (tmp_path / "vite.config.js").read_text(encoding="utf-8")
    assert (tmp_path / "src" / "sparkloom" / "tune.js").is_file() and (tmp_path / "src" / "sparkloom" / "net.js").is_file()


def test_ayudantes_web_sin_imports_dinamicos():
    for f in ("tune.js", "net.js", "vite-plugin-sparkloom.js"):
        js = (ROOT / "engine_files" / "web" / f).read_text(encoding="utf-8")
        assert "import(" not in js
        if shutil.which("node"):
            assert subprocess.run(["node", "--check", str(ROOT / "engine_files" / "web" / f)]).returncode == 0


# ------------------------------------------------------------------ lista de assets
def test_lista_de_assets(tmp_path):
    proj = tmp_path / "juego"
    assets = proj / "assets" / "sparkloom"
    for kind, name in (("models", "zorro"), ("vfx", "hoguera"), ("audio", "pasos")):
        d = assets / kind / name
        d.mkdir(parents=True)
        (d / f"{name}.bin").write_bytes(b"x")
    (assets / "vfx" / "hoguera" / "hoguera.tscn").write_text("zorro", encoding="utf-8")   # lo de Sparkloom no cuenta como uso
    (proj / "main.gd").write_text('var z = preload("res://assets/sparkloom/models/zorro/zorro.glb")\n', encoding="utf-8")
    (proj / "ui.js").write_text("load('farol')\n", encoding="utf-8")
    assetlist.save(proj, [])
    for id_, k in (("zorro", "modelo"), ("hoguera", "vfx"), ("farol", "modelo"), ("cofre", "modelo")):
        assetlist.add(proj, id_, k, rol="r")
    res = assetlist.check(proj, assets)
    est = {r["id"]: r["estado"] for r in res["assets"]}
    assert est == {"zorro": "en uso", "hoguera": "instalado sin usar", "farol": "usado pero no existe",
                   "cofre": "pendiente"}
    assert res["fuera_de_la_lista"] == ["pasos"] and not res["terminado"]
    with pytest.raises(SystemExit):
        assetlist.add(proj, "x", "cosa")
    # la lista se puede releer tal cual
    assert [a["id"] for a in assetlist.load(proj)] == ["zorro", "hoguera", "farol", "cofre"]


def test_skills_de_trabajo():
    for name in ("sparkloom-juego", "sparkloom-multijugador"):
        s = (ROOT / ".claude" / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
        assert s.startswith("---\nname: " + name)
    assert "Apache 2.0" in (ROOT / ".claude" / "skills" / "sparkloom-juego" / "SKILL.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------ multijugador
def test_comparar_lo_que_ve_cada_jugador():
    a = {"fase": "jugando", "jugadores": {"p1": {"x": 10, "y": 5}, "p2": {"x": 50, "y": 5}}}
    assert webplay.compare_snapshots([a, json.loads(json.dumps(a))]) == []
    b = {"fase": "jugando", "jugadores": {"p1": {"x": 30, "y": 5}, "p2": {"x": 50, "y": 5}}}
    assert "p1.x" in webplay.compare_snapshots([a, b], 2)[0]
    c = {"fase": "esperando", "jugadores": {"p1": {"x": 10, "y": 5}}}
    probs = webplay.compare_snapshots([a, c])
    assert any("fase" in p for p in probs) and any("jugadores" in p for p in probs)
    assert "no está conectado" in webplay.compare_snapshots([a, None])[0]


def test_escenario_por_jugador():
    sc = {"steps": [{"wait": 1}, {"jugador": 1, "key": "Enter"}, {"jugador": 2, "key": "Space"}]}
    assert playtest.player_scenario(sc, 1)["steps"] == [{"wait": 1}, {"key": "Enter"}]
    assert playtest.player_scenario(sc, 2)["steps"] == [{"wait": 1}, {"key": "Space"}]


def test_plantilla_de_servidor():
    srv = ROOT / "engine_files" / "multiplayer" / "server"
    pkg = json.loads((srv / "package.json").read_text(encoding="utf-8"))
    assert pkg["dependencies"]["colyseus"].startswith("^0.18") and "test/*.test.mjs" in pkg["scripts"]["test"]
    sala = (srv / "sala.mjs").read_text(encoding="utf-8")
    assert "allowReconnection" in sala and "this.lock()" in sala and "messages = {" in sala
    if shutil.which("node"):
        for f in ("index.mjs", "sala.mjs", "estado.mjs", "test/sala.test.mjs"):
            assert subprocess.run(["node", "--check", str(srv / f)]).returncode == 0, f


@pytest.mark.skipif(not shutil.which("npm"), reason="sin npm")
def test_servidor_multijugador_real(tmp_path):
    """Las reglas de la plantilla con jugadores reales (Colyseus); necesita poder instalar paquetes de npm."""
    srv = tmp_path / "server"
    shutil.copytree(ROOT / "engine_files" / "multiplayer" / "server", srv)
    inst = subprocess.run([shutil.which("npm"), "install", "--silent", "--no-audit", "--no-fund"], cwd=srv, capture_output=True,
                          text=True, timeout=600)
    if inst.returncode != 0:
        pytest.skip("npm install no disponible: " + inst.stderr[-200:])
    p = subprocess.run([shutil.which("npm"), "test"], cwd=srv, capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-1000:]


# ------------------------------------------------------------------ puente local para OhMyGame
def test_puente_construye_comandos_seguros(tmp_path):
    import base64
    png = tmp_path / "r.png"
    Image.new("RGB", (8, 8)).save(png)
    ref = {"mediaType": "image/png", "base64": base64.b64encode(png.read_bytes()).decode()}
    c = bridge.build_command({"id": "a" * 32, "kind": "3d", "model": "sparkloom-3d", "operation": "image",
                              "references": [ref], "targetPolycount": 3000}, tmp_path)
    assert c[3:5] == ["make3d", "--auto"] and "--image" in c and c[c.index("--tris") + 1] == "3000"
    c = bridge.build_command({"id": "b" * 32, "kind": "audio", "model": "sparkloom-musica", "prompt": "calma; rm -rf /",
                              "durationSeconds": 9999, "loop": True}, tmp_path)
    assert c[c.index("--seconds") + 1] == "240.0" and "--loop" in c and all("`" not in x for x in c)
    with pytest.raises(SystemExit):
        bridge.build_command({"id": "c" * 32, "kind": "image", "model": "otro", "prompt": "x"}, tmp_path)
    with pytest.raises(SystemExit):
        bridge.build_command({"id": "d" * 32, "kind": "image", "model": "sparkloom-pixel", "prompt": ""}, tmp_path)


def test_puente_http_de_punta_a_punta(tmp_path):
    out = tmp_path / "gen.png"
    Image.new("RGB", (16, 16), "blue").save(out)

    def fake(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"imagenes": [str(out)]}), "")
    jobs = bridge.Jobs(tmp_path / "jobs", runner=fake)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), bridge.make_handler(jobs))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{port}"
        req = urllib.request.Request(base + "/v1/jobs", data=json.dumps(
            {"kind": "image", "model": "sparkloom-concepto", "prompt": "zorro"}).encode(), method="POST")
        jid = json.loads(urllib.request.urlopen(req).read())["id"]
        for _ in range(100):
            st = json.loads(urllib.request.urlopen(f"{base}/v1/jobs/{jid}").read())
            if st["status"] in ("done", "error"):
                break
            threading.Event().wait(0.05)
        assert st["status"] == "done", st
        data = urllib.request.urlopen(base + st["outputs"][0]).read()
        assert data[:4] == b"\x89PNG"
        assert "sparkloom-3d" in json.loads(urllib.request.urlopen(base + "/v1/models").read())["3d"]
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{base}/v1/files/{jid}/..%2F..%2Fsecreto")
    finally:
        srv.shutdown()


def test_plugin_ohmygame():
    d = ROOT / "integrations" / "ohmygame" / "sparkloom-local"
    m = json.loads((d / ".ohmygame-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert m["capabilities"]["network"] == ["127.0.0.1:8765"]          # solo el puente local
    assert m["engines"]["ohmygame-api"] == "^2.28.0"                   # HTTP local permitido desde la 2.28
    media = m["contributes"]["providers"][0]["media"]
    ids = {k: [x["id"] for x in media[k]["models"]] for k in ("image", "audio", "3d")}
    assert set(sum(ids.values(), [])) == {m_ for ms in bridge.MODELS.values() for m_ in ms}
    js = (d / "media.js").read_text(encoding="utf-8")
    assert "import " not in js and "export default" in js and "setTimeout" not in js   # sandbox de OhMyGame


def test_lista_de_assets_encuentra_el_audio_anidado(tmp_path):
    proj = tmp_path / "juego"
    assets = proj / "assets" / "sparkloom"
    d = assets / "audio" / "sfx" / "clic"  # el sonido se instala un nivel más abajo que los modelos
    d.mkdir(parents=True)
    (d / "clic.ogg").write_bytes(b"x")
    (proj / "main.gd").write_text('var s = sfx("clic")\n', encoding="utf-8")
    assetlist.save(proj, [])
    assetlist.add(proj, "clic", "sfx", rol="r")
    res = assetlist.check(proj, assets)
    assert res["assets"][0]["estado"] == "en uso"
    assert "sfx" not in assetlist.installed(assets)  # las carpetas intermedias no son assets


def test_playtest_importa_antes_si_hace_falta(tmp_path):
    """Un proyecto recién creado, o con un modelo o un script que Sparkloom acaba de copiar, se importa antes de jugar."""
    import os
    import time
    assert "nunca" in playtest.necesita_importar(tmp_path)
    cache = tmp_path / ".godot" / "global_script_class_cache.cfg"
    cache.parent.mkdir()
    cache.write_text("", encoding="utf-8")
    assert playtest.necesita_importar(tmp_path) == ""
    glb = tmp_path / "assets" / "silla.glb"
    glb.parent.mkdir()
    glb.write_bytes(b"glTF")
    assert "silla.glb" in playtest.necesita_importar(tmp_path)
    (tmp_path / "assets" / "silla.glb.import").write_text("", encoding="utf-8")
    assert playtest.necesita_importar(tmp_path) == ""
    gd = tmp_path / "nuevo.gd"
    gd.write_text("class_name Nuevo\n", encoding="utf-8")
    os.utime(gd, (time.time() + 60, time.time() + 60))
    assert "nuevo.gd" in playtest.necesita_importar(tmp_path)
    assert playtest.sin_informe("a\n\nError: no main scene\n") == "a | Error: no main scene"
