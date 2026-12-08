import io
import json

import pytest
from PIL import Image

from sparkloom import tarjeta

KIT = {"nombre": "ana", "prendas": [{"id": "camiseta", "ranura": "torso"}, {"id": "melena", "ranura": "pelo"}]}


def _png(tmp_path):
    p = tmp_path / "retrato.png"
    Image.new("RGB", (10, 14), (200, 100, 50)).save(p)
    return p


def test_ida_y_vuelta_y_sigue_siendo_png(tmp_path):
    p = _png(tmp_path)
    datos = tarjeta.desde_estado({"puestas": {"torso": "camiseta"}, "tintes": {"pelo": "#7a3b2e"}}, "ana")
    datos["bloques"]["vrm"] = {"version": 1, "modelo": "ana.vrm"}   # bloque de otro sistema
    tarjeta.escribir(p, datos)
    assert tarjeta.leer(p) == datos
    img = Image.open(p)
    img.load()
    assert img.size == (10, 14)
    # reescribir sustituye, no duplica
    tarjeta.escribir(p, tarjeta.desde_estado({}, "ana"))
    assert tarjeta.leer(p)["bloques"]["ropa"]["puestas"] == {}
    assert p.read_bytes().count(b"iTXt") == 1


def test_png_sin_tarjeta_y_no_png(tmp_path):
    assert tarjeta.leer(_png(tmp_path)) is None
    with pytest.raises(tarjeta.TarjetaError):
        tarjeta.leer_bytes(b"no soy un png")


def test_validar_contra_el_kit():
    datos = tarjeta.desde_estado({"puestas": {"torso": "camiseta", "pelo": "gorro", "piernas": "melena"},
                                  "tintes": {"pelo": "zz", "piel": "f2d0b8"}}, "otro")
    limpio, avisos = tarjeta.validar(datos, KIT)
    assert limpio["bloques"]["ropa"]["puestas"] == {"torso": "camiseta", "pelo": "melena"}
    assert limpio["bloques"]["colores"]["tintes"] == {"piel": "#f2d0b8"}
    assert len(avisos) == 4   # otro kit, gorro, melena mal ranurada, color roto
    assert datos["bloques"]["ropa"]["puestas"]["pelo"] == "gorro"   # no muta la entrada


def test_validar_rechaza_lo_que_no_es_tarjeta():
    with pytest.raises(tarjeta.TarjetaError):
        tarjeta.validar({"formato": "otra-cosa"})


def test_itxt_comprimido_de_otras_herramientas():
    buf = io.BytesIO()
    Image.new("RGB", (4, 4)).save(buf, format="PNG")
    from PIL import PngImagePlugin
    info = PngImagePlugin.PngInfo()
    info.add_itxt("sparkloom", json.dumps(tarjeta.desde_estado({}, "ana")), zip=True)
    buf2 = io.BytesIO()
    Image.open(io.BytesIO(buf.getvalue())).save(buf2, format="PNG", pnginfo=info)
    assert tarjeta.leer_bytes(buf2.getvalue())["bloques"]["kit"]["nombre"] == "ana"


def test_bloque_vrm_solo_apunta_al_modelo(tmp_path):
    m = tmp_path / "ana.vrm"
    m.write_bytes(b"glTF falso")
    b = tarjeta.bloque_vrm(m, "happy")
    assert set(b) == {"version", "modelo", "sha256", "expresion"} and len(b["sha256"]) == 64
    with pytest.raises(tarjeta.TarjetaError):
        tarjeta.bloque_vrm(m, "3")


def test_parse_tintes():
    assert tarjeta.parse_tintes(["pelo=#AA3311", "piel=ffe0cc"]) == {"pelo": "#AA3311", "piel": "#ffe0cc"}
    with pytest.raises(tarjeta.TarjetaError):
        tarjeta.parse_tintes(["pelo=rojo"])
