"""doctor dice si ComfyUI está arrancado con --fast (prueba C2)."""
from sparkloom import cli, comfy


def test_modo_fast():
    m = comfy.modo_arranque({"system": {"argv": ["ComfyUI/main.py", "--windows-standalone-build", "--fast"]}})
    assert m.startswith("--fast") and "COMFYUI.md" in m


def test_modo_fast_con_opciones():
    m = comfy.modo_arranque({"system": {"argv": ["main.py", "--fast", "fp16_accumulation", "--listen"]}})
    assert m.startswith("--fast fp16_accumulation")


def test_modo_normal_y_desconocido():
    assert comfy.modo_arranque({"system": {"argv": ["main.py", "--enable-manager"]}}).startswith("normal")
    assert comfy.modo_arranque({}).startswith("desconocido")


def test_doctor_falta_no_lo_cuenta():
    rep = {"comfyui": "OK", "comfyui_modo": "normal (sin --fast)", "listo": True}
    assert "comfyui_modo" not in str(cli.doctor_falta(rep))
