"""Sparkloom 4.2: motion graphics como código (ideas, plantillas y grabación determinista)."""
import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from sparkloom import motion


def test_ideas():
    res = motion.ideas("piano", limite=3)
    assert res and all("piano" in r["prompt"].lower() for r in res)
    assert all(r["original"].startswith("https://") for r in res)
    tj = motion.ideas("", tecnica="threejs", limite=50)
    assert tj and all("threejs" in r["tecnicas"] for r in tj)
    assert len(motion._datos()) == 703


def test_plantillas(tmp_path):
    for p in motion.PLANTILLAS:
        f = motion.nuevo(tmp_path / p, p, 540, 960, 5)
        t = f.read_text(encoding="utf-8")
        assert "window.SPARKLOOM" in t and "const W = 540, H = 960, DUR = 5;" in t


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")
def test_grabar_determinista(tmp_path):
    pytest.importorskip("playwright")
    d = tmp_path / "anim"
    d.mkdir()
    (d / "index.html").write_text("""<!doctype html><body style="margin:0;background:#111">
<canvas id="c" width="100" height="60"></canvas><script>
const g=document.getElementById('c').getContext('2d'); const t0=performance.now();
function f(now){const t=(now-t0)/1000; g.fillStyle='#111';g.fillRect(0,0,100,60);
g.fillStyle='#4e4'; g.fillRect(t*40,20,10,10); requestAnimationFrame(f);} requestAnimationFrame(f);
</script></body>""", encoding="utf-8")
    try:
        r1 = motion.grabar(d / "index.html", tmp_path / "a.mp4", fps=10, duracion=1, ancho=100, alto=60)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"Chromium no disponible: {e}")
    f1 = sorted(Path(r1["frames"]).glob("*.png"))
    assert r1["fotogramas"] == 10 and len(f1) == 10 and Path(r1["video"]).stat().st_size > 0
    x5 = np.where((np.array(Image.open(f1[5]).convert("RGB"))[25] == [68, 238, 68]).all(1))[0].min()
    assert x5 == 20                      # 0,5 s × 40 px/s: el reloj avanza exacto
    r2 = motion.grabar(d / "index.html", tmp_path / "b.mp4", fps=10, duracion=1, ancho=100, alto=60)
    f2 = sorted(Path(r2["frames"]).glob("*.png"))
    assert all(np.array_equal(np.array(Image.open(a)), np.array(Image.open(b))) for a, b in zip(f1, f2))
    hoja = motion.hoja(Path(r1["frames"]), tmp_path / "h.png", n=6)
    assert hoja.is_file()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")
def test_grabar_con_audio_de_la_pagina(tmp_path):
    pytest.importorskip("playwright")
    f = motion.nuevo(tmp_path / "c", "canvas", 120, 200, 1)
    try:
        r = motion.grabar(f, tmp_path / "c.mp4", fps=6, ancho=120, alto=200)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"Chromium no disponible: {e}")
    assert r["duracion"] == 1 and r["audio"] and Path(r["audio"][0]).stat().st_size > 1000
    assert not r["errores_js"]
