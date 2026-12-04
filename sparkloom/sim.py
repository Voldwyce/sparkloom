"""`sparkloom sim`: corre la lógica del juego muchas veces y resume los números (balance).

El comando de tu juego se ejecuta una vez por semilla y debe imprimir al final una línea JSON con lo que
quieras medir, p. ej. {"gana": true, "turnos": 14, "oro": 320}. Funciona con cualquier lenguaje:
  sparkloom sim "node sim/combate.js --seed {seed}" --runs 500
  sparkloom sim "godot --headless -s res://sim/economia.gd -- --seed={seed}" --runs 200 --cwd ../mi-juego
  sparkloom sim "python sim.py {seed} --dificultad {dificultad}" --param dificultad=1,2,3
"""
from __future__ import annotations

import itertools
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def last_json(text: str) -> dict | None:
    for line in reversed(text.strip().splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return None


def run_once(cmd: str, seed: int, params: dict, cwd: Path | None, timeout: float) -> dict:
    full = cmd.format(seed=seed, **params)
    try:
        p = subprocess.run(full, shell=True, capture_output=True, text=True, cwd=cwd, timeout=timeout,
                           errors="replace")
        data = last_json(p.stdout)
        if data is None:
            return {"_error": (p.stderr or p.stdout)[-300:] or "sin línea JSON", "_seed": seed}
        return {**data, "_seed": seed}
    except subprocess.TimeoutExpired:
        return {"_error": "tiempo agotado", "_seed": seed}


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if "_error" not in r]
    out = {"partidas": len(rows), "fallidas": len(rows) - len(ok), "metricas": {}}
    keys = sorted({k for r in ok for k in r if not k.startswith("_")})
    for k in keys:
        vals = [r[k] for r in ok if k in r]
        if all(isinstance(v, bool) for v in vals):
            out["metricas"][k] = {"tasa": round(sum(vals) / len(vals), 4), "n": len(vals)}
        elif all(isinstance(v, (int, float)) for v in vals):
            a = np.array(vals, float)
            out["metricas"][k] = {"media": round(float(a.mean()), 3), "desv": round(float(a.std()), 3),
                                  "min": float(a.min()), "p5": float(np.percentile(a, 5)),
                                  "mediana": float(np.median(a)), "p95": float(np.percentile(a, 95)),
                                  "max": float(a.max()), "n": len(vals)}
        else:
            counts: dict = {}
            for v in vals:
                counts[str(v)] = counts.get(str(v), 0) + 1
            out["metricas"][k] = {"frecuencias": dict(sorted(counts.items(), key=lambda t: -t[1])[:20])}
    if out["fallidas"]:
        out["ejemplo_error"] = next(r["_error"] for r in rows if "_error" in r)
    return out


def histogram(values: list[float], path: Path, title: str, w: int = 480, h: int = 200) -> Path:
    a = np.array(values, float)
    im = Image.new("RGB", (w, h), (24, 23, 30))
    d = ImageDraw.Draw(im)
    if len(a) and a.max() > a.min():
        counts, edges = np.histogram(a, bins=24)
        bw = (w - 20) / len(counts)
        for i, c in enumerate(counts):
            bh = (h - 50) * c / counts.max()
            d.rectangle([10 + i * bw, h - 25 - bh, 10 + (i + 1) * bw - 2, h - 25], fill=(90, 160, 220))
        d.text((10, h - 20), f"{edges[0]:.4g}", fill=(200, 200, 200))
        d.text((w - 70, h - 20), f"{edges[-1]:.4g}", fill=(200, 200, 200))
    d.text((10, 6), title[:70], fill=(240, 240, 240))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def run(cmd: str, runs: int, out: Path, params: dict[str, list[str]] | None = None, cwd: Path | None = None,
        workers: int = 4, timeout: float = 120) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    grid = [dict(zip(params, combo)) for combo in itertools.product(*params.values())] if params else [{}]
    results = []
    for combo in grid:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            rows = list(ex.map(lambda s: run_once(cmd, s, combo, cwd, timeout), range(runs)))
        summ = summarize(rows)
        tag = "_".join(f"{k}{v}" for k, v in combo.items()) or "base"
        charts = {}
        for k, m in summ["metricas"].items():
            if "media" in m:
                charts[k] = str(histogram([r[k] for r in rows if k in r and "_error" not in r],
                                          out / f"{tag}_{k}.png", f"{k} ({tag})"))
        (out / f"{tag}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
        results.append({"parametros": combo, **summ, "graficas": charts})
    return {"comando": cmd, "por_parametros": results, "carpeta": str(out)}
