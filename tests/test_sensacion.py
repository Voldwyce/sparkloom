"""Plan A, tarea A5: el playtest mide la sensación, no solo que no falle. Rendimiento fotograma a fotograma con
presupuesto, luz (`iluminado`), objetos que se atraviesan (`solapes`), sonidos (`sonido`) y aviso si ComfyUI
ocupa la GPU. Sin Godot: lo que se puede comprobar en Python y que el autoload trae cada pieza."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from sparkloom import playtest

GD = (Path(__file__).resolve().parent.parent / "godot_files/playtest/sparkloom_playtest.gd").read_text(encoding="utf-8")

REND = {"fotogramas": 3000, "fps_medio": 58.0, "fps_min": 41, "fps_1pc": 30.3, "peor_ms": 120.0, "tirones": 7,
        "lista_tirones": [{"t": 12.5, "ms": 120.0, "paso": '{"key":"E"}'}, {"t": 30.1, "ms": 45.0, "paso": '{"wait":1}'}]}


def test_presupuesto_que_se_pasa():
    fallos = playtest.presupuesto(REND, {"fps_min": 50, "fps_medio_min": 60, "tirones_max": 3, "peor_ms_max": 100})
    assert len(fallos) == 4
    assert "FPS mínimo 41 (presupuesto 50)" in fallos[0]
    assert "7 tirones" in fallos[2] and '12.5 s (120.0 ms) en {"key":"E"}' in fallos[2]   # dice dónde


def test_presupuesto_que_se_cumple_o_no_hay():
    assert playtest.presupuesto(REND, {"fps_min": 40, "tirones_max": 10}) == []
    assert playtest.presupuesto(REND, {}) == []
    assert playtest.presupuesto({"fotogramas": 0}, {"fps_min": 50}) == []   # nada medido: no inventa fallos


def test_el_escenario_lleva_el_presupuesto(tmp_path):
    f = tmp_path / "g.toml"
    f.write_text('[presupuesto]\nfps_min = 50\ncalentamiento = 4\n\n[[steps]]\nwait = 1\n', encoding="utf-8")
    sc = playtest.load_scenario(f)
    assert sc["presupuesto"] == {"fps_min": 50, "calentamiento": 4} and sc["steps"] == [{"wait": 1}]


def test_el_autoload_trae_las_comprobaciones():
    for trozo in ('step.has("iluminado")', 'step.has("solapes")', 'step.has("sonido")', "func _cada_fotograma",
                  '_report["rendimiento"] = _resumen_rendimiento()', '_report["sonidos"] = _sonidos',
                  "comprobar_solapes", "aumento_min", "_pausa = true"):   # las capturas no cuentan como tirones
        assert trozo in GD, trozo


class _Comfy(BaseHTTPRequestHandler):
    ocupada = False

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({"queue_running": [["x"]] if _Comfy.ocupada else [], "queue_pending": []}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture()
def comfy():
    s = HTTPServer(("127.0.0.1", 0), _Comfy)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


def test_comfy_ocupada(comfy):
    _Comfy.ocupada = True
    assert playtest.comfy_ocupada(comfy) is True
    _Comfy.ocupada = False
    assert playtest.comfy_ocupada(comfy) is False
    assert playtest.comfy_ocupada("http://127.0.0.1:9") is None   # no responde: no se sabe
