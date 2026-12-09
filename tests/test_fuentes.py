"""Bibliotecas gratis (ambientCG, Poly Pizza, Freesound) con un servidor falso, y paquetes CC0."""
import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from sparkloom import biblioteca, fuentes
from sparkloom.config import Config


def _zip_bytes(files: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files.items():
            z.writestr(n, d)
    return b.getvalue()


class F(BaseHTTPRequestHandler):
    log = []

    def log_message(self, *a):
        pass

    def _j(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b)

    def _b(self, data):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        F.log.append((u.path, q, dict(self.headers)))
        host = f"http://127.0.0.1:{self.server.server_port}"
        if u.path == "/acg/full_json":
            asset = {"assetId": "Wood051", "displayName": "Wood 051", "dataType": "Material", "tags": ["wood", "planks"],
                     "downloadFolders": {"default": {"downloadFiletypeCategories": {"zip": {"downloads": [
                         {"attribute": "1K-PNG", "fileName": "Wood051_1K-PNG.zip", "fullDownloadPath": f"{host}/files/acg.zip"},
                         {"attribute": "2K-JPG", "fileName": "Wood051_2K-JPG.zip", "fullDownloadPath": f"{host}/files/acg.zip"}]}}}}}
            return self._j({"foundAssets": [asset] if ("id" in q or "q" in q) else []})
        if u.path == "/files/acg.zip":
            return self._b(_zip_bytes({"Wood051_1K_Color.png": b"png", "Wood051_1K_NormalGL.png": b"png"}))
        if u.path.startswith("/pp/search/"):
            if self.headers.get("X-Auth-Token") != "pp-clave":
                return self._j({"error": "auth"}, 401)
            return self._j({"total": 2, "results": [
                {"ID": "abc", "Title": "Barrel", "Creator": {"Username": "Quaternius"}, "Licence": "CC0 1.0",
                 "TriangleCount": 300, "Animated": False, "Tags": ["barrel"]},
                {"ID": "nc1", "Title": "Barrel NC", "Creator": {"Username": "x"}, "Licence": "CC-BY-NC 4.0"}]})
        if u.path == "/pp/model/abc":
            return self._j({"ID": "abc", "Title": "Barrel", "Creator": {"Username": "Quaternius"}, "Licence": "CC-BY 4.0",
                            "Download": f"{host}/files/b.glb", "Thumbnail": f"{host}/files/b.jpg", "TriangleCount": 300,
                            "Tags": ["barrel", "wood"]})
        if u.path.startswith("/files/"):
            return self._b(b"glTF" if u.path.endswith(".glb") else b"data")
        if u.path == "/fs/search/":
            assert q["token"] == ["fs-clave"]
            assert "Attribution NonCommercial" not in q["filter"][0]
            return self._j({"results": [{"id": 7, "name": "door creak.wav", "username": "pepe",
                                         "license": "https://creativecommons.org/licenses/by/4.0/", "duration": 1.5,
                                         "previews": {}, "url": "https://freesound.org/s/7/", "tags": ["door"]}]})
        if u.path in ("/fs/sounds/7/", "/fs/sounds/8/"):
            lic = "http://creativecommons.org/publicdomain/zero/1.0/" if "7" in u.path else "https://creativecommons.org/licenses/by-nc/4.0/"
            return self._j({"id": 7, "name": "door creak.wav", "username": "pepe", "license": lic, "duration": 1.5,
                            "previews": {"preview-hq-ogg": f"{host}/files/7-hq.ogg"}, "url": "https://freesound.org/s/7/",
                            "tags": ["door"]})
        self._j({"detail": "no"}, 404)


@pytest.fixture()
def srv(tmp_path, monkeypatch):
    s = ThreadingHTTPServer(("127.0.0.1", 0), F)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_port}"
    monkeypatch.setattr(fuentes, "AMBIENTCG", base + "/acg")
    monkeypatch.setattr(fuentes, "POLYPIZZA", base + "/pp")
    monkeypatch.setattr(fuentes, "FREESOUND", base + "/fs")
    monkeypatch.setenv("POLYPIZZA_API_KEY", "pp-clave")
    monkeypatch.setenv("FREESOUND_API_KEY", "fs-clave")
    F.log.clear()
    cfg = Config({"biblioteca": {"ruta": str(tmp_path / "bib")}})
    yield cfg, base
    s.shutdown()


def test_ambientcg(srv):
    cfg, base = srv
    r = fuentes.ambientcg_buscar("wood", "textura", base=base + "/acg")
    assert r[0]["id"] == "Wood051" and r[0]["licencia"] == "CC0"
    f = fuentes.ambientcg_importar(cfg, "Wood051", base=base + "/acg")
    d = biblioteca.carpeta(cfg, f) / "Wood051"
    assert (d / "Wood051_1K_NormalGL.png").is_file() and f["tipo"] == "textura" and f["licencia"] == "CC0"


def test_polypizza(srv):
    cfg, base = srv
    r = fuentes.polypizza_buscar("barrel", base=base + "/pp")
    assert r[0]["licencia"] == "CC0" and r[1]["comercial"] is False
    f = fuentes.polypizza_importar(cfg, "abc", base=base + "/pp", proyecto="terror")
    assert f["licencia"] == "CC-BY-4.0" and f["autor"] == "Quaternius"
    assert "Quaternius" in biblioteca.creditos_md(cfg, "terror")
    assert all("pp-clave" not in json.dumps(q) for _, q, _ in F.log)   # la clave va en cabecera


def test_polypizza_sin_clave(monkeypatch):
    monkeypatch.delenv("POLYPIZZA_API_KEY", raising=False)
    with pytest.raises(fuentes.FuenteError, match="setx POLYPIZZA_API_KEY"):
        fuentes.polypizza_buscar("x")


def test_freesound(srv):
    cfg, base = srv
    r = fuentes.freesound_buscar("door", base=base + "/fs")
    assert r[0]["licencia"] == "CC-BY-4.0"
    f = fuentes.freesound_importar(cfg, 7, base=base + "/fs")
    assert f["licencia"] == "CC0" and f["tipo"] == "sonido"
    with pytest.raises(fuentes.FuenteError, match="no vale para vender"):
        fuentes.freesound_importar(cfg, 8, base=base + "/fs")


def test_paquete(tmp_path):
    cfg = Config({"biblioteca": {"ruta": str(tmp_path / "bib")}})
    z = tmp_path / "kenney_furniture.zip"
    z.write_bytes(_zip_bytes({"Models/GLB format/chair.glb": b"g", "Models/FBX format/chair.fbx": b"f",
                              "Models/GLB format/table_round.glb": b"g", "Audio/door_open.ogg": b"o",
                              "Previews/chair.png": b"p", "License.txt": b"CC0"}))
    r = fuentes.importar_paquete(cfg, z, autor="Kenney", url="https://kenney.nl")
    assert r["añadidos"] == 3                                   # silla (solo glb), mesa y sonido
    sillas = biblioteca.buscar(cfg, "chair")
    assert len(sillas) == 1 and sillas[0]["archivos"] == ["chair.glb"] and sillas[0]["licencia"] == "CC0"
    assert biblioteca.buscar(cfg, "door", tipo="sonido")


def test_ambientcg_resolucion_sin_formato():
    assert fuentes.resolucion_ambientcg("2K") == "2K-PNG"
    assert fuentes.resolucion_ambientcg("4k") == "4K-PNG"
    assert fuentes.resolucion_ambientcg("2K-JPG") == "2K-JPG"
    assert fuentes.resolucion_ambientcg("") == "1K-PNG"


def test_ambientcg_resolucion_que_no_existe_avisa(srv):
    cfg, base = srv
    with pytest.raises(fuentes.FuenteError, match="no tiene 8K-PNG"):
        fuentes.ambientcg_importar(cfg, "Wood051", "8K", base=base + "/acg")
