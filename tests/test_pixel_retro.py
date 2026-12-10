"""Retro Diffusion como motor de pixel art (prueba C3): workflow propio y motores sin modelo que se saltan."""
import json
from pathlib import Path

from sparkloom import comfy
from sparkloom.config import load

WF = Path(__file__).resolve().parent.parent / "workflows" / "pixel_retro_api.json"


class _Falso(comfy.Comfy):
    def __init__(self, opciones):
        self.opciones = opciones

    def combo_options(self, class_type, field):
        return self.opciones.get((class_type, field))


def test_workflow_retro_tiene_marcadores_y_negativo_fijo():
    wf = json.loads(WF.read_text(encoding="utf-8"))
    assert {"SPARKLOOM_PROMPT", "SPARKLOOM_NEG", "SPARKLOOM_SEED", "SPARKLOOM_SIZE"} <= comfy.markers(wf)
    p = comfy.patch(wf, prompt="barril", negative="borroso", seed=3)
    neg = p[p["5"]["inputs"]["negative"][0]]
    assert neg["class_type"] == "ConditioningCombine"  # el «sin suelo» se suma al negativo de Sparkloom
    assert "floor" in p["8"]["inputs"]["text"] and p["3"]["inputs"]["text"] == "borroso"


def test_retro_es_motor_por_defecto():
    assert load().get("workflows", "pixel_retro") == "workflows/pixel_retro_api.json"


def test_modelos_que_faltan():
    wf = json.loads(WF.read_text(encoding="utf-8"))
    sin = _Falso({("CheckpointLoaderSimple", "ckpt_name"): ["otro.safetensors"]})
    con = _Falso({("CheckpointLoaderSimple", "ckpt_name"): ["RetroDiffusion24x-64xModel.safetensors"]})
    nose = _Falso({})
    assert sin.modelos_que_faltan(wf) == ["RetroDiffusion24x-64xModel.safetensors"]
    assert con.modelos_que_faltan(wf) == []
    assert nose.modelos_que_faltan(wf) == []  # sin saber las opciones no se descarta nada
