"""Nano Banana 3: vía Antigravity (agy sin ventana) y vía API de Gemini, sin red ni agy de verdad."""
import base64
import io
import json
import subprocess

import pytest
from PIL import Image

from sparkloom import nanobanana as nb
from sparkloom import pago
from sparkloom.config import Config


def _png(alpha=True) -> bytes:
    im = Image.new("RGBA" if alpha else "RGB", (8, 8), (255, 0, 0, 0) if alpha else (255, 0, 0))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def test_antigravity_genera_en_la_carpeta(tmp_path, monkeypatch):
    monkeypatch.setattr(nb, "agy_exe", lambda: "agy")
    ref = tmp_path / "estilo.png"
    ref.write_bytes(_png())
    visto = {}

    def run(cmd, cwd=None, **kw):
        visto["cmd"], visto["cwd"] = cmd, cwd
        (tmp_path / "out" / "barril_1.png").write_bytes(_png())
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"status": "SUCCESS", "conversation_id": "c1"}), "")
    r = nb.con_antigravity("wooden barrel sprite", tmp_path / "out", "barril", transparente=True,
                           referencias=[ref], run=run)
    cmd = visto["cmd"]
    assert visto["cwd"] == str(tmp_path / "out")            # el agente trabaja solo dentro de la carpeta
    assert "--dangerously-skip-permissions" not in cmd     # nunca se saltan sus permisos
    assert "--output-format" in cmd and "--json-schema" in cmd
    texto = cmd[cmd.index("-p") + 1]
    assert "Nano Banana 3" in texto and "transparent" in texto and "ref_estilo.png" in texto
    assert (tmp_path / "out" / "ref_estilo.png").is_file()
    assert r["archivos"] == [str(tmp_path / "out" / "barril_1.png")] and r["conversacion"] == "c1"
    assert nb.revisar(r["archivos"], transparente=True) == []


def test_antigravity_sin_imagen_explica(tmp_path, monkeypatch):
    monkeypatch.setattr(nb, "agy_exe", lambda: "agy")
    run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, json.dumps({"status": "ERROR", "error": "quota"}),  # noqa: E731
                                                        "write_file denied")
    with pytest.raises(nb.NanoBananaError, match="quota"):
        nb.con_antigravity("x", tmp_path, "x", run=run)
    monkeypatch.setattr(nb, "agy_exe", lambda: None)
    with pytest.raises(nb.NanoBananaError, match="agy"):
        nb.con_antigravity("x", tmp_path, "x")


def test_api_gemini(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(pago, "REGISTRO", tmp_path / "registro")
    pedidos = []

    def pedir(self, metodo, ruta, cuerpo=None, crudo=False):
        pedidos.append((ruta, cuerpo, self._headers()))
        return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png",
                                                                       "data": base64.b64encode(_png()).decode()}}]}}]}
    monkeypatch.setattr(pago.Http, "pedir", pedir)
    r = nb.con_api(Config({}), "icon of a potion", tmp_path / "out", "pocion", n=2, transparente=True)
    ruta, cuerpo, cab = pedidos[0]
    assert ruta == f"/models/{nb.MODELO_API}:generateContent" and cab["x-goog-api-key"] == "clave-de-prueba"
    assert cuerpo["generationConfig"]["responseModalities"] == ["IMAGE"] and "Transparent" in cuerpo["contents"][0]["parts"][0]["text"]
    assert len(r["archivos"]) == 2 and "clave-de-prueba" not in json.dumps(cuerpo)
    g = pago.gastos()[-1]
    assert g["servicio"] == "gemini" and g["coste"] == round(nb.COSTE_1K * 2, 3)


def test_revisar_avisa_sin_transparencia(tmp_path):
    f = tmp_path / "x.png"
    f.write_bytes(_png(alpha=False))
    assert "transparente" in nb.revisar([str(f)], transparente=True)[0]


def test_agy_en_localappdata_y_cuota(tmp_path, monkeypatch):
    """Instalado pero fuera del PATH de esta consola: se busca donde lo deja el instalador. La cuota sale de
    `agy usage` (columnas separadas por tabuladores)."""
    monkeypatch.setattr(nb.shutil, "which", lambda n: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert nb.agy_exe() is None
    (tmp_path / "agy" / "bin").mkdir(parents=True)
    (tmp_path / "agy" / "bin" / "agy.exe").write_bytes(b"")
    assert nb.agy_exe() == str(tmp_path / "agy" / "bin" / "agy.exe")
    salida = ("Gemini Models\tWeekly Limit Remaining\t97%\t2026-12-16T21:34:19Z\n"
              "Gemini Models\tFive Hour Limit Remaining\t90%\t2026-12-10T02:34:19Z\n"
              "Claude and GPT models\tWeekly Limit Remaining\t100%\t\n")
    run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, salida, "")  # noqa: E731
    assert nb.uso("agy", run=run)["Gemini Models"] == {"Weekly Limit Remaining": "97%",
                                                       "Five Hour Limit Remaining": "90%"}
    assert nb.uso("agy", run=lambda *a, **k: subprocess.CompletedProcess(a, 1, "Please sign in", "")) is None


def test_limpiar_alfa_quita_el_polvo_del_fondo(tmp_path):
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    im.putpixel((0, 0), (10, 10, 10, 3))       # polvo casi invisible en una esquina
    im.putpixel((8, 8), (200, 100, 50, 255))   # el sprite
    im.putpixel((9, 8), (200, 100, 50, 40))    # borde suave: se queda
    f = tmp_path / "s.png"
    im.save(f)
    assert nb.limpiar_alfa(str(f)) == 1
    a = Image.open(f).getchannel("A")
    assert a.getbbox() == (8, 8, 10, 9) and a.getpixel((9, 8)) == 40
    assert nb.limpiar_alfa(str(f)) == 0
