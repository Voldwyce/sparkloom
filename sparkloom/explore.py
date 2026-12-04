"""Explorador automático: juega al azar con los controles del juego buscando fallos sin guion.

Detecta errores del motor o de la consola, pantallas negras, imagen congelada (el juego no responde),
caídas de FPS y el momento en que ocurrió cada cosa, con capturas. Godot (Input Map del proyecto) y web.
"""
from __future__ import annotations

import random
import re
from pathlib import Path

import numpy as np
from PIL import Image

WEB_KEYS = ["W", "A", "S", "D", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space", "Enter", "Escape",
            "E", "Q", "Shift"]


def godot_actions(project: Path) -> list[str]:
    """Acciones del Input Map de project.godot (sin las ui_* de serie)."""
    pg = project / "project.godot"
    if not pg.is_file():
        return []
    text = pg.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"^\[input\]\s*$(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if not m:
        return []
    return [a for a in re.findall(r"^([A-Za-z0-9_]+)\s*=", m.group(1), re.M) if not a.startswith("ui_")]


def random_steps(n: int, actions: list[str], keys: list[str], size: tuple[int, int], every: int = 5,
                 seed: int | None = None, clicks: bool = True) -> list[dict]:
    rnd = random.Random(seed)
    steps: list[dict] = [{"wait": 1.0}, {"screenshot": "inicio"}]
    for i in range(n):
        r = rnd.random()
        if actions and r < 0.6:
            steps.append({"action": rnd.choice(actions), "hold": round(rnd.uniform(0.05, 0.9), 2)})
        elif clicks and r > 0.9:
            steps.append({"click": [rnd.randrange(size[0]), rnd.randrange(size[1])]})
        else:
            steps.append({"key": rnd.choice(keys), "hold": round(rnd.uniform(0.05, 0.9), 2)})
        if (i + 1) % every == 0:
            steps.append({"screenshot": f"paso{i + 1:04d}"})
    steps.append({"screenshot": "final"})
    return steps


def analyze_frames(paths: list[str], frozen_after: int = 4) -> dict:
    """Pantallas negras e imagen congelada a partir de las capturas en orden."""
    issues, frozen_run, prev = [], 0, None
    for p in paths:
        im = np.asarray(Image.open(p).convert("L").resize((160, 90)), np.float32)
        if im.mean() < 4:
            issues.append({"captura": p, "problema": "pantalla negra"})
        if prev is not None:
            diff = float(np.abs(im - prev).mean())
            frozen_run = frozen_run + 1 if diff < 0.3 else 0
            if frozen_run == frozen_after:
                issues.append({"captura": p, "problema": f"imagen sin cambios en {frozen_after + 1} capturas seguidas "
                                                         "(¿atascado, pausa o juego colgado?)"})
        prev = im
    return {"problemas": issues}


def fps_drops(fps: list[dict], floor: float = 30) -> list[dict]:
    return [f for f in fps if f.get("fps") and f["fps"] < floor]


def performance(fps: list[dict], target: float = 55) -> dict | None:
    """Resumen de la prueba de rendimiento por calidades (paso `perf`)."""
    runs = [f["rendimiento"] for f in fps if "rendimiento" in f]
    if not runs:
        return None
    r = runs[-1]
    lv = r.get("niveles", [])
    out = {"objetivo_fps": target, "motor_grafico": r.get("backend"), "niveles": lv}
    if r.get("recomendada") is not None:
        out["calidad_recomendada"] = r["recomendada"]
        if all(n["fps"] < target for n in lv):
            out["aviso"] = ("ni en calidad baja llega al objetivo: reduce draw calls (sparkloom optimize), "
                            "usa LODs y lightmaps en vez de luces en tiempo real")
    elif lv and lv[0]["fps"] < target:
        out["aviso"] = "no llega a los FPS objetivo y el juego no expone setQuality para bajar la calidad"
    return out
