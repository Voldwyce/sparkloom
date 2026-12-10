"""Elección de modelo en la plantilla «Pixal3D & TRELLIS.2» (TRELLIS.2 oscurecía la textura: prueba C1)."""
import json
from pathlib import Path

import pytest

from sparkloom import comfy
from sparkloom.config import load

WF = Path(__file__).resolve().parent.parent / "workflows" / "trellis2_api.json"


def _modelo_elegido(wf: dict) -> str:
    sw = next(n for n in wf.values() if n["class_type"] == "ComfySwitchNode"
              and isinstance(n["inputs"].get("on_true"), list)
              and wf[n["inputs"]["on_true"][0]]["class_type"] == "UNETLoader")
    rama = "on_true" if wf[sw["inputs"]["switch"][0]]["inputs"]["value"] else "on_false"
    return wf[sw["inputs"][rama][0]]["inputs"]["unet_name"]


@pytest.mark.parametrize("motor,esperado", [("pixal3d", "pixal3d"), ("trellis2", "trellis_2")])
def test_elige_modelo(motor, esperado):
    wf = json.loads(WF.read_text(encoding="utf-8"))
    p = comfy.patch(wf, image="x.png", motor_3d=motor)
    assert esperado in _modelo_elegido(p)
    assert "trellis_2" in _modelo_elegido(wf)  # la copia del workflow no se toca


def test_sin_interruptor_no_toca_nada():
    wf = {"1": {"class_type": "LoadImage", "inputs": {"image": "a.png"}}}
    assert comfy.elegir_motor_3d(wf, "pixal3d") is None


def test_motor_desconocido():
    with pytest.raises(comfy.ComfyError):
        comfy.elegir_motor_3d({}, "hunyuan")


def test_por_defecto_pixal3d():
    assert load().get("comfy", "motor_3d") in comfy.MOTORES_3D
