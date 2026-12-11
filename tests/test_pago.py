"""Sparkloom 4.2: servicios de pago (con un servidor falso), créditos, cola, biblioteca, normales y limpieza."""
import base64
import datetime as dt
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from sparkloom import biblioteca, creditos, limpiar, normales, pago
from sparkloom.config import Config


def _png(color=(200, 40, 40, 255), size=32, forma=True) -> bytes:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    a = np.array(im)
    if forma:
        a[6:28, 10:22] = color
        a[4:8, 12:20] = (240, 220, 200, 255)
    else:
        a[:] = color
    b = io.BytesIO()
    Image.fromarray(a).save(b, "PNG")
    return b.getvalue()


PNG64 = base64.b64encode(_png()).decode()


class Falso(BaseHTTPRequestHandler):
    log = []
    sondeos = {}
    usados = [4000]   # créditos gastados en ElevenLabs (sube con cada audio)
    fallar = []       # rutas de ElevenLabs que fallan una vez (después de cobrar)
    codigo = [500]

    def log_message(self, *a):
        pass

    def _json(self, code, obj, headers=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _bin(self, data, ctype="audio/mpeg"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(data)

    def _cuerpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        p = self.path
        Falso.log.append(("GET", p, dict(self.headers)))
        host = f"http://127.0.0.1:{self.server.server_port}"
        if p == "/meshy/balance":
            return self._json(200, {"balance": 400, "monthly_credits": 300, "permanent_credits": 100,
                                    "monthly_resets_at": int((dt.datetime.now() + dt.timedelta(days=2)).timestamp() * 1000)})
        if p.startswith("/meshy/tasks/"):
            tid = p.rsplit("/", 1)[1]
            n = Falso.sondeos.get(tid, 0)
            Falso.sondeos[tid] = n + 1
            if n == 0:
                return self._json(200, {"id": tid, "status": "IN_PROGRESS"})
            return self._json(200, {"id": tid, "status": "SUCCEEDED", "consumed_credits": 30,
                                    "output": {"model_urls": {"glb": f"{host}/files/model.glb"},
                                               "thumbnail_url": f"{host}/files/thumb.png"}})
        if p.startswith("/files/"):
            return self._bin(b"glTF-falso" if p.endswith(".glb") else _png(), "application/octet-stream")
        if p == "/pl/balance":
            return self._json(200, {"type": "usd", "usd": 7.5})
        if p.startswith("/pl2/background-jobs/"):
            return self._json(200, {"status": "completed", "usage": {"usd": 0.02},
                                    "images": {d: {"type": "base64", "base64": PNG64}
                                               for d in ("south", "east", "north", "west")}})
        if p == "/el/v1/user/subscription":
            return self._json(200, {"tier": "starter", "character_count": Falso.usados[0], "character_limit": 30000,
                                    "next_character_count_reset_unix": int((dt.datetime.now() + dt.timedelta(days=20)).timestamp())})
        if p == "/ph/assets?t=models":
            return self._json(200, {"wooden_crate": {"name": "Wooden Crate", "tags": ["crate", "wood"],
                                                     "categories": ["props"], "download_count": 50},
                                    "rock_01": {"name": "Rock", "tags": ["rock"], "categories": ["nature"]}})
        if p == "/ph/info/wooden_crate":
            return self._json(200, {"name": "Wooden Crate", "authors": {"Jane Doe": "All"}, "tags": ["crate"],
                                    "categories": ["props"]})
        if p == "/ph/files/wooden_crate":
            return self._json(200, {"gltf": {"1k": {"gltf": {"url": f"{host}/files/crate.gltf", "include": {
                "textures/crate_diff.png": {"url": f"{host}/files/crate_diff.png"}}}}}})
        self._json(404, {"detail": "no"})

    def do_POST(self):
        p = self.path
        body = self._cuerpo()
        Falso.log.append(("POST", p, body))
        if p == "/meshy/rigging" and body.get("input_task_id") == "quad-t3" and body.get("skeleton_template") != "meshyrig":
            return self._json(400, {"type": "invalid_input", "code": "input_task_unsupported",
                                    "message": 'skeleton_template "mixamo" cannot keep the quads of a Meshy T3 Preview '
                                               'quad mesh yet. Set skeleton_template to meshyrig to rig it.'})
        if p in ("/meshy/image-to-3d", "/meshy/multi-image-to-3d", "/meshy/rigging", "/meshy/retexture",
                 "/meshy/text-to-motion", "/meshy/animations"):
            return self._json(202, {"result": "t-" + p.rsplit("/", 1)[1]})
        if p == "/pl/generate-image-pixflux":
            return self._json(200, {"image": {"type": "base64", "base64": PNG64}, "usage": {"type": "usd", "usd": 0.01}})
        if p == "/pl/animate-with-text":
            return self._json(200, {"images": [{"type": "base64", "base64": PNG64}] * 4, "usage": {"usd": 0.015}})
        if p == "/pl2/create-character-with-4-directions":
            return self._json(200, {"background_job_id": "job1"})
        if p.startswith("/el/v1/sound-generation") or p.startswith("/el/v1/music") or p.startswith("/el/v1/text-to-speech"):
            coste = 33 if "music" in p else 11 if "sound" in p else len(body.get("text", ""))
            Falso.usados[0] += coste
            if Falso.fallar and p.startswith(Falso.fallar[0]):
                Falso.fallar.pop(0)
                if Falso.codigo[0] == 429:
                    Falso.usados[0] -= coste   # un 429 no se cobra
                return self._json(Falso.codigo[0], {"detail": "se cortó"})
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            if "music" not in p:   # la música no trae cabecera: se mide con el saldo
                self.send_header("character-cost", str(coste))
            self.end_headers()
            self.wfile.write(b"ID3fake-mp3")
            return
        if p.startswith("/el/v1/text-to-voice/design"):
            prev = base64.b64encode(b"ID3voz").decode()
            return self._json(200, {"previews": [{"generated_voice_id": f"g{i}", "audio_base_64": prev,
                                                  "duration_secs": 5} for i in (1, 2, 3)], "text": "x" * 120})
        if p == "/el/v1/text-to-voice":
            return self._json(200, {"voice_id": "voz-nueva"})
        self._json(404, {"detail": "no"})


@pytest.fixture()
def servidor(tmp_path, monkeypatch):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Falso)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    base = f"http://127.0.0.1:{srv.server_port}"
    for k in ("MESHY_API_KEY", "PIXELLAB_API_KEY", "ELEVENLABS_API_KEY"):
        monkeypatch.setenv(k, "clave-de-prueba")
    monkeypatch.setattr(pago, "REGISTRO", tmp_path / "registro")
    monkeypatch.setattr(creditos, "COLA", tmp_path / "registro" / "cola.json")
    Falso.log.clear()
    Falso.sondeos.clear()
    Falso.usados[0] = 4000
    Falso.fallar.clear()
    Falso.codigo[0] = 500
    cfg = Config({"pago": {"meshy": {"url": base + "/meshy"}, "pixellab": {"url": base + "/pl", "url_v2": base + "/pl2"},
                           "elevenlabs": {"url": base + "/el"}},
                  "biblioteca": {"ruta": str(tmp_path / "biblio")}, "out_dir": str(tmp_path / "out"),
                  "creditos": {"pixellab_renueva": 15, "dias_aviso": 5}})
    yield cfg, base, tmp_path
    srv.shutdown()


def test_sin_aprobacion_no_gasta(monkeypatch):
    monkeypatch.delenv("SPARKLOOM_SI", raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    with pytest.raises(pago.SinAprobacion) as e:
        pago.aprobar("meshy", "imagen→3D", "~30 créditos")
    assert "--si" in str(e.value)
    pago.aprobar("meshy", "imagen→3D", "~30 créditos", si=True)  # no lanza


def test_falta_clave(monkeypatch):
    monkeypatch.delenv("MESHY_API_KEY", raising=False)
    with pytest.raises(pago.PagoError, match="setx MESHY_API_KEY"):
        pago.clave("meshy")


def test_meshy_imagen_a_3d(servidor):
    cfg, base, tmp = servidor
    img = tmp / "frente.png"
    img.write_bytes(_png())
    m = pago.Meshy(cfg, espera=0.01)
    tid = m.imagen_a_3d([img], poligonos=8000, pose="a-pose")
    assert tid == "t-image-to-3d"
    post = [l for l in Falso.log if l[0] == "POST"][0][2]
    assert post["image_url"].startswith("data:image/png;base64,")
    assert post["target_polycount"] == 8000 and post["should_remesh"] and post["pose_mode"] == "a-pose"
    assert post["texture_model"] == "meshy-7"
    t = m.esperar(tid)
    files = m.bajar(t, tmp / "dl", "caja")
    assert {f.suffix for f in files} == {".glb", ".png"}
    # la clave va en la cabecera y nunca en el cuerpo
    get = [l for l in Falso.log if l[0] == "GET"][0][2]
    assert get.get("Authorization") == "Bearer clave-de-prueba"
    assert "clave-de-prueba" not in json.dumps(post)


def test_meshy_varias_vistas_y_retextura(servidor):
    cfg, base, tmp = servidor
    imgs = []
    for n in ("f", "l", "b"):
        p = tmp / f"{n}.png"
        p.write_bytes(_png())
        imgs.append(p)
    m = pago.Meshy(cfg)
    assert m.imagen_a_3d(imgs) == "t-multi-image-to-3d"
    assert len([l for l in Falso.log if l[1].endswith("multi-image-to-3d")][0][2]["image_urls"]) == 3
    glb = tmp / "x.glb"
    glb.write_bytes(b"glTF")
    m.retexturizar(glb, prompt="madera vieja")
    body = [l for l in Falso.log if l[1].endswith("retexture")][0][2]
    assert body["texture_prompt"] == "madera vieja" and body["model_url"].startswith("data:model/gltf-binary")
    assert "text_style_prompt" not in body


def test_pixellab_imagen_animar_y_v2(servidor):
    cfg, base, tmp = servidor
    p = pago.PixelLab(cfg, espera=0.01)
    out = p.imagen("anime swordswoman", 64, 64, tmp / "pl", "chica")
    assert out[0].is_file() and Image.open(out[0]).size == (32, 32)
    ref = out[0]
    frames = p.animar(ref, "walk", "anime swordswoman", tmp / "pl", "chica_walk", direccion="east")
    assert len(frames) == 4
    dirs = p.llamar_v2("create-character-with-4-directions", {"description": "x"}, tmp / "pl", "chica4")
    assert len(dirs) == 4 and (tmp / "pl" / "chica4.json").is_file()
    assert len(pago.gastos()) == 3


def test_elevenlabs(servidor):
    cfg, base, tmp = servidor
    e = pago.ElevenLabs(cfg)
    f = e.efecto("puerta oxidada", tmp / "a" / "puerta.mp3", segundos=2, bucle=False)
    assert f.read_bytes().startswith(b"ID3")
    m = e.musica("dark ambient", tmp / "a" / "tema.mp3", segundos=1)
    body = [l for l in Falso.log if l[1].startswith("/el/v1/music")][0][2]
    assert body["music_length_ms"] == 3000 and body["force_instrumental"]
    assert m.is_file()
    get = [l for l in Falso.log if l[0] == "GET"]
    assert not get  # ninguna consulta extra
    e.suscripcion()
    assert [l for l in Falso.log if l[0] == "GET"][0][2].get("Xi-Api-Key") == "clave-de-prueba"


def test_creditos_y_propuesta(servidor):
    cfg, base, tmp = servidor
    est = {f["servicio"]: f for f in creditos.estado(cfg)}
    assert est["meshy"]["saldo"] == 400 and est["meshy"]["dias"] <= 2
    assert creditos.modo(est["meshy"], cfg) == "sobrado"
    assert est["pixellab"]["renueva"].day == 15
    assert est["elevenlabs"]["saldo"] == 26000 and creditos.modo(est["elevenlabs"], cfg) == "normal"
    creditos.cola_añadir("jefe-bosque", "meshy", "imagen3d", importancia="alta")
    creditos.cola_añadir("barril", "meshy", "imagen3d", importancia="baja")
    creditos.cola_añadir("sfx-puerta", "elevenlabs", "efecto")
    prop = creditos.propuesta(list(est.values()), cfg)
    assert len(prop) == 1 and prop[0]["servicio"] == "meshy"
    assert [e["asset"] for e in prop[0]["lote"]] == ["jefe-bosque", "barril"]
    txt = creditos.texto_estado(list(est.values()), cfg)
    assert "caducan" in txt and "modo sobrado" in txt
    ident = creditos.cola()[0]["id"]
    creditos.cola_marcar(ident)
    assert len(creditos.cola()) == 2


def test_proxima_renovacion():
    assert creditos.proxima_renovacion(15, dt.date(2026, 12, 7)) == dt.date(2026, 12, 15)
    assert creditos.proxima_renovacion(5, dt.date(2026, 12, 7)) == dt.date(2027, 1, 5)


def test_biblioteca(servidor):
    cfg, base, tmp = servidor
    a = tmp / "barril.glb"
    a.write_bytes(b"glTF")
    f = biblioteca.añadir(cfg, [a], nombre="Barril de madera", tipo="modelo3d", licencia="cc-by 4.0",
                          origen="poly.pizza", autor="Quaternius", url="https://x", tags=["barril", "madera"],
                          estilo="low poly")
    biblioteca.añadir(cfg, [a], nombre="Barril NC", tipo="modelo3d", licencia="CC-BY-NC", origen="x", tags=["barril"])
    res = biblioteca.buscar(cfg, "barril madera")
    assert [r["nombre"] for r in res] == ["Barril de madera"]  # la NC no sale por defecto
    assert len(biblioteca.buscar(cfg, "barril", solo_comercial=False)) == 2
    biblioteca.usar(cfg, f["id"], "terror", tmp / "proj")
    assert (tmp / "proj" / "barril.glb").is_file()
    md = biblioteca.creditos_md(cfg, "terror")
    assert "Quaternius" in md and "Requieren atribución" in md


def test_polyhaven(servidor):
    cfg, base, tmp = servidor
    res = biblioteca.polyhaven_buscar("crate", base=base + "/ph")
    assert res[0]["id"] == "wooden_crate"
    f = biblioteca.polyhaven_importar(cfg, "wooden_crate", base=base + "/ph", proyecto="terror")
    assert f["licencia"] == "CC0" and f["origen"] == "polyhaven"
    d = biblioteca.carpeta(cfg, f) / "wooden_crate"
    assert (d / "crate.gltf").is_file() and (d / "textures" / "crate_diff.png").is_file()


def test_normales_sprite_y_tile(tmp_path):
    s = tmp_path / "sprite.png"
    s.write_bytes(_png())
    m = normales.generar(s)
    n = np.array(Image.open(m["normal"]))
    a = np.array(Image.open(s))[..., 3]
    assert (n[a == 0] == (128, 128, 255)).all()           # fuera del sprite: normal plana
    assert n[a > 0][:, 2].min() > 128                       # todas miran hacia la cámara
    assert n[a > 0][:, 0].std() > 3                         # y hay volumen
    t = tmp_path / "tile.png"
    rng = np.random.default_rng(0)
    arr = (rng.integers(60, 200, (16, 16, 1)) * np.ones((1, 1, 3))).astype(np.uint8)
    Image.fromarray(np.dstack([arr, np.full((16, 16), 255, np.uint8)])).save(t)
    mt = normales.generar(t, repetible=True)
    nt = np.array(Image.open(mt["normal"])).astype(int)
    assert abs(nt[:, 0].mean() - nt[:, -1].mean()) < 40     # sin costura fuerte en los bordes
    g = normales.godot_recursos(t, mt, "res://tiles", tmp_path)
    assert 'normal_texture = ExtResource("2")' in Path(g["canvas_texture"]).read_text(encoding="utf-8")
    assert "res://tiles/tile_rugosidad.png" in Path(g["material_3d"]).read_text(encoding="utf-8")


def test_limpiar_alinea_y_paleta(tmp_path):
    src = tmp_path / "walk"
    src.mkdir()
    for i in range(4):
        im = Image.new("RGBA", (88, 88), (0, 0, 0, 0))
        a = np.array(im)
        y = 20 + (i % 2)                                   # bote al caminar: se conserva
        a[y:y + 40, 30:52] = (200 + i, 40, 40, 255)         # tonos casi iguales: se unifican
        a[y + 2, 31] = (10, 250, 10, 255)                   # píxel huérfano
        Image.fromarray(a).save(src / f"{i}.png")
    out = limpiar.limpiar([src], tmp_path / "out", colores=4, lado=64, fps=10, normales_luz=True)
    fr = sorted((tmp_path / "out" / "frames" / "walk").glob("*.png"))
    assert len(fr) == 4 and Image.open(fr[0]).size == (64, 64)
    a0, a1 = (np.array(Image.open(f)) for f in fr[:2])
    assert a0[..., 3].any() and not np.array_equal(a0[..., 3], a1[..., 3])  # el bote sigue ahí
    cols = {tuple(c) for f in fr for c in np.array(Image.open(f)).reshape(-1, 4) if c[3]}
    assert len(cols) <= 4 and (10, 250, 10, 255) not in cols
    assert (tmp_path / "out" / "hoja.png").is_file() and (tmp_path / "out" / "walk.gif").is_file()
    assert (tmp_path / "out" / "normales" / "walk" / "0.png").is_file()
    assert out["animaciones"] == {"walk": 4}


def test_cli_registra_ordenes():
    from sparkloom.cli import build_parser
    p = build_parser()
    for o in (["creditos"], ["cola"], ["meshy", "saldo"], ["pixellab", "saldo"], ["eleven", "saldo"],
              ["biblioteca", "ruta"], ["normales", "x.png"], ["limpiar", "x"], ["vista-material", "x.png"], ["gastos"]):
        assert p.parse_args(o).fn


def test_pixellab_suscripcion_cuenta_generaciones(monkeypatch):
    monkeypatch.setattr(pago, "configurado", lambda s: s == "pixellab")
    monkeypatch.setattr(pago.PixelLab, "saldo", lambda self: {
        "credits": {"type": "usd", "usd": 0.0},
        "subscription": {"type": "generations", "status": "active", "plan": "Tier 1", "generations": 1500.0,
                         "total": 2000.0}})
    fila = [f for f in creditos.estado(None) if f["servicio"] == "pixellab"][0]
    assert fila["saldo"] == 1500 and fila["unidad"] == "generaciones" and creditos.modo(fila) == "normal"
    txt = creditos.texto_estado([fila])
    assert "1500.0 generaciones de 2000.0 [Tier 1]" in txt and "justo" not in txt


def test_coste_con_suscripcion_y_cabeceras():
    assert pago.coste_pixellab({"usage": {"type": "generations", "generations": 1}}) == {
        "coste": 1, "unidad": "generaciones", "usage": {"type": "generations", "generations": 1}}
    assert pago.coste_pixellab({"usage": {"type": "usd", "usd": 0.01}})["unidad"] == "USD"
    assert pago.coste_pixellab({}) == {"coste": None}
    assert pago.coste_eleven({"Character-Cost": "20"}) == {"coste": 20, "unidad": "créditos"}
    assert pago.coste_eleven({}) == {"coste": None}


def test_animar_usa_la_descripcion_de_la_referencia(tmp_path, monkeypatch):
    from sparkloom import cli_pago
    from sparkloom.cli import build_parser
    ref = tmp_path / "heroe.png"
    Image.new("RGBA", (64, 64)).save(ref)
    visto = {}

    def animar(self, referencia, accion, dest, nombre, **kw):
        visto.update(accion=accion, **kw)
        return []
    monkeypatch.setattr(pago.PixelLab, "animar_imagen_v3", animar)
    a = build_parser().parse_args(["pixellab", "animar", "--referencia", str(ref), "--accion-texto", "walk",
                                   "--si", "--sin-biblioteca", "--out", str(tmp_path / "o")])
    with pytest.raises(SystemExit, match="--prompt"):   # sin descripción no se gasta nada
        cli_pago.cmd_pixellab(None, a)
    assert not visto
    cli_pago._guardar_meta_pl([ref], prompt="caballero de plata", vista=None, direccion="south")
    cli_pago.cmd_pixellab(None, a)
    assert visto["accion"] == "caballero de plata, walk" and visto["fotogramas"] == 8


def test_biblioteca_añadir_no_pierde_el_primer_archivo(monkeypatch):
    from sparkloom import cli_pago
    from sparkloom.cli import build_parser
    visto = {}
    monkeypatch.setattr(biblioteca, "añadir", lambda cfg, archivos, **kw: visto.setdefault("a", archivos))
    monkeypatch.setattr(cli_pago, "say", lambda x: None)
    a = build_parser().parse_args(["biblioteca", "añadir", "f0.png", "f1.png", "--nombre", "x"])
    cli_pago.cmd_biblioteca(type("C", (), {"profile": "p"})(), a)
    assert [p.name for p in visto["a"]] == ["f0.png", "f1.png"]


def test_personaje_v2_y_animacion(tmp_path, monkeypatch):
    """Personaje v3 guardado en PixelLab y animado por su id; el gasto sale de la diferencia de saldo."""
    import zipfile as zf
    from sparkloom import cli_pago
    from sparkloom.cli import build_parser

    def zip_de(anims):
        b = io.BytesIO()
        with zf.ZipFile(b, "w") as z:
            for d in pago.PixelLab.DIRECCIONES:
                z.writestr(f"heroe/rotations/{d}.png", _png())
            for (an, d), n in anims.items():
                for i in range(n):
                    z.writestr(f"heroe/animations/{an}/{d}/frame_{i:03d}.png", _png())
        return b.getvalue()
    estado = {"gen": 100.0, "anims": {}, "posts": []}

    def pedir(self, metodo, ruta, cuerpo=None, crudo=False):
        if ruta == "/balance":
            return {"credits": {"usd": 0}, "subscription": {"status": "active", "generations": estado["gen"]}}
        if metodo == "POST":
            estado["posts"].append((ruta, cuerpo))
            if ruta == "/create-character-v3":
                estado["gen"] -= 2
                return {"character_id": "c1", "background_job_id": "j1"}
            if ruta == "/characters/animations":
                estado["gen"] -= 1
                estado["anims"][("caminar-abc", "south")] = 8
                return {"background_job_ids": ["j2"], "directions": ["south"]}
        if ruta.startswith("/background-jobs/"):
            return {"status": "completed", "last_response": {}}
        if ruta.endswith("/zip"):
            return zip_de(estado["anims"]), {}
        raise AssertionError(ruta)
    monkeypatch.setattr(pago.Http, "pedir", pedir)
    monkeypatch.setattr(pago, "REGISTRO", tmp_path / "reg")
    monkeypatch.setattr(cli_pago, "say", lambda x: estado.setdefault("dicho", []).append(x))
    out = tmp_path / "o"
    a = build_parser().parse_args(["pixellab", "personaje", "--prompt", "heroe", "--si", "--sin-biblioteca",
                                   "--out", str(out), "--nombre", "heroe"])
    cli_pago.cmd_pixellab(None, a)
    assert (out / "heroe_south.png").is_file() and len(list(out.glob("heroe_*.png"))) == 8
    assert json.loads((out / "heroe_east.pixellab.json").read_text(encoding="utf-8"))["character_id"] == "c1"
    a = build_parser().parse_args(["pixellab", "animar", "--referencia", str(out / "heroe_south.png"),
                                   "--accion-texto", "walk", "--si", "--sin-biblioteca", "--out", str(out),
                                   "--nombre", "heroe-walk"])
    cli_pago.cmd_pixellab(None, a)
    assert len(list(out.glob("heroe-walk_south_*.png"))) == 8
    cuerpo = estado["posts"][-1][1]
    assert cuerpo["character_id"] == "c1" and cuerpo["directions"] == ["south"] and cuerpo["mode"] == "v3"
    g = pago.gastos()
    assert [(x["accion"], x["coste"], x["unidad"]) for x in g] == [("personaje-v3", 2.0, "generaciones"),
                                                                 ("animar-v3", 1.0, "generaciones")]


def test_meshy_smart_topology_y_coste(monkeypatch):
    enviado = {}
    monkeypatch.setattr(pago.Meshy, "_crear", lambda self, ruta, cuerpo: enviado.update(ruta=ruta, **cuerpo) or "t")
    img = Path(__file__)
    pago.Meshy(None).imagen_a_3d([img], pose="a-pose", topologia="quad", realce=False)
    assert "model_type" not in enviado and enviado["ai_model"] == "meshy-t3-preview"
    assert enviado["topology"] == "quad" and "image_enhancement" not in enviado and "fbx" in enviado["target_formats"] and enviado["pose_mode"] == "a-pose"
    enviado.clear()
    pago.Meshy(None).imagen_a_3d([img], ultra="4k", realce=False)
    assert enviado["ai_model"] == "latest" and enviado["geometry_resolution"] == "4k"
    assert enviado["image_enhancement"] is False and "model_type" not in enviado
    assert creditos.coste_meshy_3d() == 30 and creditos.coste_meshy_3d(topologia="quad") == 20
    assert creditos.coste_meshy_3d(topologia="triangle") == 15 and creditos.coste_meshy_3d(ultra="2k", low_poly=True) == 45


def test_meshy_rechaza_pixel_art(tmp_path):
    from sparkloom.cli_pago import parece_pixel_art
    sprite = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    a = np.array(sprite)
    a[10:50, 20:44] = (200, 40, 40, 255)
    a[10:20, 24:40] = (230, 230, 240, 255)
    Image.fromarray(a).save(tmp_path / "s.png")
    assert "64x64" in parece_pixel_art(tmp_path / "s.png")
    Image.fromarray(a).resize((512, 512), Image.NEAREST).save(tmp_path / "s4.png")
    assert parece_pixel_art(tmp_path / "s4.png")
    rng = np.random.default_rng(0)
    ilus = (rng.random((512, 512, 3)) * 255).astype(np.uint8)
    Image.fromarray(ilus).save(tmp_path / "i.png")
    assert parece_pixel_art(tmp_path / "i.png") is None


def test_meshy_movimiento_desde_texto(servidor):
    cfg, base, tmp = servidor
    m = pago.Meshy(cfg, espera=0.01)
    assert m.movimiento("a tired soldier sits down on a crate", duracion=12.3) == "t-text-to-motion"
    body = [l for l in Falso.log if l[1].endswith("text-to-motion")][0][2]
    assert body == {"prompt": "a tired soldier sits down on a crate", "mode": "prime", "duration": 10.0}
    m.animar("rig-1", [], movimiento="t-text-to-motion")
    body = [l for l in Falso.log if l[1].endswith("animations")][0][2]
    assert body == {"rig_task_id": "rig-1", "motion_task_id": "t-text-to-motion"}


def test_meshy_rig_quad_repite_con_meshyrig(servidor):
    cfg, base, tmp = servidor
    m = pago.Meshy(cfg, espera=0.01)
    assert m.rig(tarea="quad-t3", altura=1.6) == "t-rigging"
    rigs = [l[2] for l in Falso.log if l[1].endswith("/rigging")]
    assert len(rigs) == 2 and "skeleton_template" not in rigs[0] and rigs[1]["skeleton_template"] == "meshyrig"
    with pytest.raises(pago.PagoError):        # con un esqueleto pedido a mano no se cambia por otro
        m.rig(tarea="quad-t3", esqueleto="mixamo")
    Falso.log.clear()
    m.rig(tarea="otra", esqueleto="ue5_mannequin")
    assert [l[2] for l in Falso.log if l[1].endswith("/rigging")][0]["skeleton_template"] == "ue5_mannequin"
    m.rig(tarea="otra", tipo="quadruped", esqueleto="mixamo")   # cuadrúpedos: Meshy no admite plantilla
    assert "skeleton_template" not in [l[2] for l in Falso.log if l[1].endswith("/rigging")][-1]


def test_eleven_diseñar_y_crear_voz(servidor):
    cfg, base, tmp = servidor
    e = pago.ElevenLabs(cfg)
    res = e.diseñar_voz("anciana ronca, habla despacio", tmp / "v", "abuela")
    assert [r["generated_voice_id"] for r in res] == ["g1", "g2", "g3"]
    assert all(Path(r["archivo"]).read_bytes() == b"ID3voz" for r in res)
    body = [l for l in Falso.log if l[1].startswith("/el/v1/text-to-voice/design")][0][2]
    assert body["auto_generate_text"] and body["voice_description"].startswith("anciana")
    assert e.crear_voz("Abuela", "anciana", "g2") == "voz-nueva"
    assert pago.gastos()[-1]["accion"] == "diseñar-voz"


def test_eleven_lote_reanuda_mide_y_no_repite(servidor):
    from sparkloom import eleven_lote
    cfg, base, tmp = servidor
    lote = tmp / "prueba.toml"
    lote.write_text("""
[lote]
nombre = "prueba"
sufijo = "dry, no reverb"
licencia_nota = "ElevenLabs starter"
[[pieza]]
tipo = "efecto"
nombre = "paso-hierba"
texto = "footstep on grass"
segundos = 0.5
n = 3
tags = ["pasos"]
juegos = ["aldea", "rogue"]
[[pieza]]
tipo = "musica"
nombre = "tema-menu"
texto = "calm lute"
segundos = 10
[[pieza]]
tipo = "voz"
nombre = "hola"
texto = "Hola, buenos días."
voz = "v1"
""", encoding="utf-8")
    Falso.fallar.append("/el/v1/sound-generation")   # la 1ª llamada cobra y falla
    res = eleven_lote.correr(cfg, lote, tmp / "out", tope=1000)
    p = res["piezas"]
    assert p["paso-hierba"]["fallos"] == 1 and p["paso-hierba"]["archivos"] == 3 - 1
    assert p["paso-hierba"]["biblioteca"] is None          # incompleta: aún no va a la biblioteca
    assert p["tema-menu"]["coste"] == 33                   # sin cabecera: medido con el saldo
    assert p["hola"]["coste"] == len("Hola, buenos días.") and p["hola"]["biblioteca"]
    assert res["gastado_ahora"] == res["saldo_dice"] == 11 * 3 + 33 + 18
    primera = [l for l in Falso.log if l[1].startswith("/el/v1/sound-generation")][0][2]
    assert primera["text"].endswith("dry, no reverb") and primera["duration_seconds"] == 0.5
    # repetir: solo hace lo que falta y ahora sí va a la biblioteca con sus etiquetas
    n_antes = len([l for l in Falso.log if l[0] == "POST"])
    res2 = eleven_lote.correr(cfg, lote, tmp / "out")
    assert len([l for l in Falso.log if l[0] == "POST"]) == n_antes + 1
    bid = res2["piezas"]["paso-hierba"]["biblioteca"]
    fila = [f for f in biblioteca.cargar(cfg) if f["id"] == bid][0]
    assert {"juego:aldea", "juego:rogue", "pasos", "efecto"} <= set(fila["tags"])
    assert len(fila["archivos"]) == 3 and "créditos" in fila["coste"] and fila["nota"] == "ElevenLabs starter"
    assert (tmp / "out" / "prueba" / "_informe.json").is_file()


def test_eleven_lote_tope_y_errores(servidor, tmp_path):
    from sparkloom import eleven_lote
    cfg, base, tmp = servidor
    lote = tmp / "l.toml"
    lote.write_text('[[pieza]]\ntipo = "efecto"\nnombre = "a"\ntexto = "x"\nn = 4\n', encoding="utf-8")
    res = eleven_lote.correr(cfg, lote, tmp / "o", tope=20)
    assert res["piezas"]["a"]["archivos"] == 2 and "tope" in res["parado"]
    malo = tmp / "m.toml"
    malo.write_text('[[pieza]]\ntipo = "voz"\nnombre = "a"\ntexto = "x"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="falta voz"):
        eleven_lote.cargar(malo)
    assert eleven_lote.estimar({"tipo": "efecto", "segundos": 2, "n": 3}) == 60


def test_eleven_lote_429_reintenta_sin_consultar_saldo(servidor):
    from sparkloom import eleven_lote
    cfg, base, tmp = servidor
    lote = tmp / "r.toml"
    lote.write_text('[[pieza]]\ntipo = "efecto"\nnombre = "a"\ntexto = "x"\nn = 3\n', encoding="utf-8")
    Falso.codigo[0] = 429
    Falso.fallar.append("/el/v1/sound-generation")
    res = eleven_lote.correr(cfg, lote, tmp / "o", espera_429=0)
    assert res["piezas"]["a"]["archivos"] == 3 and res["piezas"]["a"]["fallos"] == 0
    assert res["gastado_ahora"] == 33
    # saldo: al empezar y al acabar, nunca por cada efecto
    assert len([l for l in Falso.log if l[1] == "/el/v1/user/subscription"]) == 2


def test_eleven_lote_toma_en_silencio_no_va_a_la_biblioteca(servidor, monkeypatch):
    from sparkloom import audio, eleven_lote
    cfg, base, tmp = servidor
    lote = tmp / "s.toml"
    lote.write_text('[[pieza]]\ntipo = "efecto"\nnombre = "clic"\ntexto = "x"\nsegundos = 0.5\nn = 2\n', encoding="utf-8")

    def proceso(src, dest, kind, **kw):
        if src.stem.endswith("_2"):
            raise audio.AudioError(f"{src.name} está en silencio: el modelo no generó sonido; vuelve a generarlo")
        return {"segundos": 0.5, "avisos": []}
    monkeypatch.setattr(audio, "process", proceso)
    monkeypatch.setattr(audio, "read", lambda p: np.zeros((10, 2)))
    monkeypatch.setattr(audio, "waveform_png", lambda x, p, **k: p)
    res = eleven_lote.correr(cfg, lote, tmp / "o")
    assert res["piezas"]["clic"]["silenciosas"] == ["clic_2.mp3"]
    fila = [f for f in biblioteca.cargar(cfg) if f["id"] == res["piezas"]["clic"]["biblioteca"]][0]
    assert fila["archivos"] == ["clic_1.mp3"]


def test_eleven_lote_no_corre_dos_veces(servidor):
    import os
    from sparkloom import eleven_lote
    cfg, base, tmp = servidor
    lote = tmp / "c.toml"
    lote.write_text('[lote]\nnombre = "c"\n[[pieza]]\ntipo = "efecto"\nnombre = "a"\ntexto = "x"\n', encoding="utf-8")
    (tmp / "o" / "c").mkdir(parents=True)
    (tmp / "o" / "c" / "_lote.lock").write_text(str(os.getppid()))   # otro proceso vivo
    with pytest.raises(SystemExit, match="ya se está generando"):
        eleven_lote.correr(cfg, lote, tmp / "o")
    assert not [l for l in Falso.log if l[0] == "POST"]
    (tmp / "o" / "c" / "_lote.lock").write_text("999999")             # cerrojo viejo: sigue
    res = eleven_lote.correr(cfg, lote, tmp / "o")
    assert res["piezas"]["a"]["archivos"] == 1 and not (tmp / "o" / "c" / "_lote.lock").exists()
