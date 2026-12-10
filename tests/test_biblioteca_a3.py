"""Plan A, tarea A3: elegir viendo (lámina de miniaturas), Sketchfab (solo CC0/CC-BY) e instalar en el motor
desde la biblioteca como un asset generado. Todo con servidores y funciones falsas (sin internet ni Blender)."""
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from PIL import Image

from sparkloom import biblioteca, biblioteca_motor, fuentes
from sparkloom.config import Config


def _png(color="red", size=(64, 64)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "PNG")
    return b.getvalue()


SF_MODELOS = {
    "cc0uid": {"uid": "cc0uid", "name": "Old Desk", "license": {"label": "CC0 Public Domain"}, "likeCount": 5},
    "byuid": {"uid": "byuid", "name": "Nice Desk", "license": {"label": "CC Attribution"}, "likeCount": 50},
    "ncuid": {"uid": "ncuid", "name": "NC Desk", "license": {"label": "CC Attribution-NonCommercial"}, "likeCount": 99},
}


class S(BaseHTTPRequestHandler):
    log = []

    def log_message(self, *a):
        pass

    def _j(self, obj, code=200):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(obj).encode())

    def _b(self, data):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        S.log.append((u.path, q, dict(self.headers)))
        host = f"http://127.0.0.1:{self.server.server_port}"

        def modelo(m):
            return {**m, "user": {"username": "autor_" + m["uid"]}, "faceCount": 1000, "animationCount": 0,
                    "viewerUrl": f"https://sketchfab.com/3d-models/{m['uid']}",
                    "thumbnails": {"images": [{"width": 1024, "url": f"{host}/img/big.png"},
                                              {"width": 256, "url": f"{host}/img/{m['uid']}.png"}]}}
        if u.path == "/sf/search":
            assert q["downloadable"] == ["true"]
            # la API filtra por licencia; el servidor falso además "se equivoca" y cuela una NC con la de by
            lic = q["license"][0]
            res = [SF_MODELOS["cc0uid"]] if lic == "cc0" else [SF_MODELOS["byuid"], SF_MODELOS["ncuid"]]
            return self._j({"results": [modelo(m) for m in res]})
        if u.path.startswith("/sf/models/") and u.path.endswith("/download"):
            if self.headers.get("Authorization") != "Token sf-token":
                return self._j({"detail": "auth"}, 401)
            return self._j({"glb": {"url": f"{host}/files/desk.glb"}})
        if u.path.startswith("/sf/models/"):
            return self._j(modelo(SF_MODELOS[u.path.rsplit("/", 1)[1]]))
        if u.path.startswith("/img/"):
            return self._b(_png("blue" if "cc0" in u.path else "green"))
        if u.path.startswith("/files/"):
            return self._b(b"glTF")
        self._j({"detail": "no"}, 404)


@pytest.fixture()
def srv(tmp_path, monkeypatch):
    s = ThreadingHTTPServer(("127.0.0.1", 0), S)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_port}"
    monkeypatch.setenv("SKETCHFAB_API_TOKEN", "sf-token")
    S.log.clear()
    cfg = Config({"biblioteca": {"ruta": str(tmp_path / "bib")}})
    yield cfg, base
    s.shutdown()


def test_sketchfab_solo_cc0_y_cc_by(srv):
    cfg, base = srv
    r = fuentes.sketchfab_buscar("desk", base=base + "/sf")
    assert [x["id"] for x in r] == ["byuid", "cc0uid"]            # la NC no pasa; ordenadas por likes
    assert r[0]["licencia"] == "CC-BY-4.0" and r[1]["licencia"] == "CC0"
    assert r[0]["miniatura"].endswith("/img/byuid.png")            # la de 256, no la grande
    assert all("Authorization" not in h for p, _, h in S.log if p == "/sf/search")   # buscar no pide token
    f = fuentes.sketchfab_importar(cfg, "byuid", base=base + "/sf", proyecto="juego")
    assert f["licencia"] == "CC-BY-4.0" and f["autor"] == "autor_byuid" and f["origen"] == "sketchfab"
    assert (biblioteca.carpeta(cfg, f) / "Nice_Desk.glb").read_bytes() == b"glTF"
    assert "autor_byuid" in biblioteca.creditos_md(cfg, "juego")
    with pytest.raises(fuentes.FuenteError, match="solo se importan CC0 y CC-BY"):
        fuentes.sketchfab_importar(cfg, "ncuid", base=base + "/sf")


def test_sketchfab_importar_sin_token(srv, monkeypatch):
    cfg, base = srv
    monkeypatch.delenv("SKETCHFAB_API_TOKEN")
    with pytest.raises(fuentes.FuenteError, match="setx SKETCHFAB_API_TOKEN"):
        fuentes.sketchfab_importar(cfg, "cc0uid", base=base + "/sf")


def test_lamina_de_resultados(srv, tmp_path):
    cfg, base = srv
    res = {"sketchfab": fuentes.sketchfab_buscar("desk", base=base + "/sf"),
           "polypizza": {"error": "Falta la clave"},
           "freesound": [{"id": 1, "nombre": "sonido sin miniatura"}]}
    lam = fuentes.lamina_resultados(res, tmp_path / "lam")
    assert Image.open(lam["lamina"]).size[0] > 0
    assert lam["numeros"] == {0: {"fuente": "sketchfab", "id": "byuid", "nombre": "Nice Desk", "licencia": "CC-BY-4.0"},
                              1: {"fuente": "sketchfab", "id": "cc0uid", "nombre": "Old Desk", "licencia": "CC0"}}
    assert fuentes.lamina_resultados({"freesound": []}, tmp_path / "vacia")["lamina"] is None


@pytest.mark.parametrize("archivos,esperado", [
    # Poly Haven
    (["wood_floor_diff_1k.png", "wood_floor_nor_gl_1k.png", "wood_floor_nor_dx_1k.png", "wood_floor_rough_1k.png",
      "wood_floor_ao_1k.png", "wood_floor_disp_1k.png"],
     {"albedo": "wood_floor_diff_1k.png", "normal": "wood_floor_nor_gl_1k.png", "roughness": "wood_floor_rough_1k.png",
      "ao": "wood_floor_ao_1k.png", "height": "wood_floor_disp_1k.png"}),
    # ambientCG (con la normal de DirectX, que Godot no usa, y su miniatura)
    (["WoodFloor051_1K-PNG_Color.png", "WoodFloor051_1K-PNG_NormalDX.png", "WoodFloor051_1K-PNG_NormalGL.png",
      "WoodFloor051_1K-PNG_Roughness.png", "WoodFloor051_1K-PNG_AmbientOcclusion.png", "WoodFloor051.png"],
     {"albedo": "WoodFloor051_1K-PNG_Color.png", "normal": "WoodFloor051_1K-PNG_NormalGL.png",
      "roughness": "WoodFloor051_1K-PNG_Roughness.png", "ao": "WoodFloor051_1K-PNG_AmbientOcclusion.png"}),
])
def test_mapas_de_textura(tmp_path, archivos, esperado):
    for a in archivos:
        (tmp_path / a).write_bytes(_png())
    m = biblioteca_motor.mapas_textura(tmp_path)
    assert {k: v.name for k, v in m.items()} == esperado


def _cfg(tmp_path):
    return Config({"biblioteca": {"ruta": str(tmp_path / "bib")}, "out_dir": str(tmp_path / "out"),
                   "godot": {"assets_subdir": "assets/sparkloom"}, "profile": "juego"})


def test_instalar_textura_con_material(tmp_path):
    cfg = _cfg(tmp_path)
    src = tmp_path / "descarga"
    src.mkdir()
    (src / "Wood_Color.jpg").write_bytes(_png("brown"))   # en .jpg: se pasa a .png
    (src / "Wood_NormalGL.png").write_bytes(_png((128, 128, 255)))
    f = biblioteca.añadir(cfg, [src], nombre="Wood Floor", tipo="textura", licencia="CC0", origen="ambientcg")
    instalados = []

    def install(cfg_, files, kind, name):
        instalados.append((kind, name, sorted(Path(x).name for x in files)))
        return [str(x) for x in files]
    res = biblioteca_motor.instalar(cfg, f["id"], process=None, install=install, nombre="suelo")
    assert instalados == [("materials", "suelo", ["suelo.tres", "suelo_albedo.png", "suelo_normal.png",
                                                  "suelo_roughness.png"])]
    tres = next(Path(x) for x in res["instalado"] if x.endswith(".tres")).read_text(encoding="utf-8")
    assert 'path="res://assets/sparkloom/materials/suelo/suelo_albedo.png"' in tres
    rough = next(Path(x) for x in res["instalado"] if x.endswith("_roughness.png"))
    assert Image.open(rough).mode == "L"                         # sin rugosidad: una mate inventada
    assert "juego" in biblioteca.cargar(cfg)[0]["proyectos"] and "credito" not in res


def test_instalar_modelo_sin_retopologia(tmp_path):
    cfg = _cfg(tmp_path)
    src = tmp_path / "mesa"
    (src / "textures").mkdir(parents=True)
    (src / "mesa.gltf").write_text("{}", encoding="utf-8")
    f = biblioteca.añadir(cfg, [src], nombre="Wooden Table", tipo="modelo3d", licencia="CC-BY-4.0",
                          origen="sketchfab", autor="ana", url="https://sketchfab.com/x")
    llamadas = {}

    def process(cfg_, mesh, name, preset, over):
        llamadas["process"] = (Path(mesh).name, name, preset, over)
        return {"output": str(tmp_path / f"{name}.glb")}

    def install(cfg_, files, kind, name):
        llamadas["install"] = (kind, name, [Path(x).name for x in files])
        return ["ok"]
    res = biblioteca_motor.instalar(cfg, f["id"], process=process, install=install, altura=0.75)
    assert llamadas["process"] == ("mesa.gltf", "wooden_table", "prop",
                                   {"retopo": "none", "normal_bake": False, "height": 0.75, "collision": "convex"})
    assert llamadas["install"] == ("models", "wooden_table", ["wooden_table.glb"])
    assert "ana" in res["credito"]                               # CC-BY: pide crédito


def test_no_instala_lo_no_comercial(tmp_path):
    cfg = _cfg(tmp_path)
    (tmp_path / "x.glb").write_bytes(b"g")
    f = biblioteca.añadir(cfg, [tmp_path / "x.glb"], nombre="X", tipo="modelo3d", licencia="CC-BY-NC", origen="manual")
    with pytest.raises(SystemExit, match="no deja vender"):
        biblioteca_motor.instalar(cfg, f["id"], process=None, install=None)


def test_instalar_textura_con_relieve(tmp_path):
    cfg = _cfg(tmp_path)
    src = tmp_path / "descarga"
    src.mkdir()
    for n, c in (("brick_diff_1k.png", "brown"), ("brick_nor_gl_1k.png", (128, 128, 255)),
                 ("brick_rough_1k.png", "gray"), ("brick_disp_1k.png", "white")):
        (src / n).write_bytes(_png(c))
    f = biblioteca.añadir(cfg, [src], nombre="Brick", tipo="textura", licencia="CC0", origen="polyhaven")

    def install(cfg_, files, kind, name):
        return [str(x) for x in files]
    res = biblioteca_motor.instalar(cfg, f["id"], process=None, install=install, nombre="muro", relieve=5.0)
    nombres = sorted(Path(x).name for x in res["instalado"])
    assert "muro_height.png" in nombres and res["relieve"] == 5.0 and "UV" in res["ojo"]
    assert Image.open(next(x for x in res["instalado"] if x.endswith("_height.png"))).mode == "L"
    tres = next(Path(x) for x in res["instalado"] if x.endswith(".tres")).read_text(encoding="utf-8")
    assert "heightmap_enabled = true" in tres and "uv1_triplanar" not in tres
    plano = biblioteca_motor.instalar(cfg, f["id"], process=None, install=install, nombre="muro2")
    assert "muro2_height.png" not in [Path(x).name for x in plano["instalado"]] and "relieve" not in plano
    cfg_psx = Config({"biblioteca": {"ruta": str(tmp_path / "bib")}, "out_dir": str(tmp_path / "out2"),
                      "godot": {"assets_subdir": "assets/sparkloom", "psx": True}, "profile": "terror"})
    psx = biblioteca_motor.instalar(cfg_psx, f["id"], process=None, install=install, nombre="muro3", relieve=5.0)
    assert "PSX" in psx["aviso"] and "relieve" not in psx


def test_relieve_sin_mapa_de_altura(tmp_path):
    cfg = _cfg(tmp_path)
    src = tmp_path / "descarga"
    src.mkdir()
    (src / "Wood_Color.png").write_bytes(_png("brown"))
    f = biblioteca.añadir(cfg, [src], nombre="Wood", tipo="textura", licencia="CC0", origen="ambientcg")
    with pytest.raises(SystemExit, match="altura"):
        biblioteca_motor.instalar(cfg, f["id"], process=None, install=lambda *a: [], relieve=5.0)
