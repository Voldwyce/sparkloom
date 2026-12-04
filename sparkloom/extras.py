"""Utilidades pequeñas: accesibilidad (daltonismo y contraste), variantes de color, panel de estado del
proyecto y radar de modelos nuevos con licencia permisiva.
"""
from __future__ import annotations

import html
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import pixel

# ------------------------------------------------------------------ daltonismo (Machado, Oliveira y Fernandes 2009, severidad 1.0)
CVD = {
    "protanopia": np.array([[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216],
                            [-0.003882, -0.048116, 1.051998]]),
    "deuteranopia": np.array([[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413],
                              [-0.011820, 0.042940, 0.968881]]),
    "tritanopia": np.array([[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602],
                            [0.004733, 0.691367, 0.303900]]),
}


def _lin(a):
    a = a / 255.0
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def _srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055) * 255


def simulate_cvd(img: Image.Image, kind: str) -> Image.Image:
    rgba = np.asarray(img.convert("RGBA"), np.float32)
    lin = _lin(rgba[..., :3])
    out = _srgb(lin @ CVD[kind].T)
    return Image.fromarray(np.dstack([out, rgba[..., 3]]).astype(np.uint8), "RGBA")


def cvd_sheet(img_path: Path, out: Path) -> dict:
    im = Image.open(img_path).convert("RGBA")
    views = [("normal", im)] + [(k, simulate_cvd(im, k)) for k in CVD]
    w, h = im.size
    scale = min(1.0, 640 / w)
    tw, th = int(w * scale), int(h * scale)
    sheet = Image.new("RGBA", (tw * 2 + 10, (th + 22) * 2 + 10), (20, 20, 24, 255))
    d = ImageDraw.Draw(sheet)
    diffs = {}
    for i, (name, v) in enumerate(views):
        x, y = (i % 2) * (tw + 10), (i // 2) * (th + 22)
        sheet.alpha_composite(v.resize((tw, th)), (x, y + 18))
        d.text((x + 4, y + 2), name, fill=(230, 230, 230))
        if name != "normal":
            diffs[name] = round(float(np.abs(np.asarray(v, np.float32) - np.asarray(im, np.float32))[..., :3].mean()), 2)
    sheet.save(out)
    return {"hoja": str(out), "cambio_medio": diffs,
            "nota": "Mira si lo importante (enemigos, peligros, estados) se sigue distinguiendo en cada vista."}


def palette_confusions(colors: list[str], threshold: float = 0.06) -> list[dict]:
    """Pares de colores de la paleta que un tipo de daltonismo confunde (distancia OKLab pequeña)."""
    rgb = np.array([[int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in colors], np.float32)
    out = []
    for kind, m in CVD.items():
        sim = _srgb(_lin(rgb) @ m.T)
        lab = pixel.to_oklab(np.clip(sim, 0, 255))
        lab0 = pixel.to_oklab(rgb)
        for i in range(len(colors)):
            for j in range(i + 1, len(colors)):
                d0 = float(np.linalg.norm(lab0[i] - lab0[j]))
                d1 = float(np.linalg.norm(lab[i] - lab[j]))
                if d0 > threshold * 2 and d1 < threshold:
                    out.append({"tipo": kind, "colores": [colors[i], colors[j]], "distancia": round(d1, 3)})
    return out


# ------------------------------------------------------------------ variantes de color
def recolor(img: Image.Image, hue_shift: float, palette: np.ndarray | None = None, sat: float = 1.0,
            light: float = 0.0) -> Image.Image:
    """Gira el tono en OKLab (mantiene luces y sombras) y, si hay paleta, vuelve a ella."""
    rgba = np.asarray(img.convert("RGBA"), np.float32)
    lab = pixel.to_oklab(rgba[..., :3])
    L, a, b = lab[..., 0] + light, lab[..., 1], lab[..., 2]
    ang = np.arctan2(b, a) + hue_shift
    c = np.hypot(a, b) * sat
    new = np.dstack([L, c * np.cos(ang), c * np.sin(ang)])
    rgb = pixel.from_oklab(new)
    out = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), rgba[..., 3]]).astype(np.uint8), "RGBA")
    return pixel.map_to_palette(out, palette) if palette is not None else out


def variants(img: Image.Image, n: int, palette: np.ndarray | None = None) -> list[Image.Image]:
    shifts = [2 * np.pi * (i + 1) / (n + 1) for i in range(n)]
    return [recolor(img, s, palette, sat=1.0 + 0.1 * (i % 2), light=(-0.04 if i % 3 == 2 else 0.0))
            for i, s in enumerate(shifts)]


# ------------------------------------------------------------------ panel de estado
def status(out_dir: Path, project: Path | None, subdir: str | None, specs: list[dict] | None,
           review: dict | None) -> dict:
    review = review or {}
    assets = []
    for d in sorted(p for p in out_dir.iterdir() if p.is_dir() and not p.name.startswith("_")):
        if (d / "sparkloom_log.jsonl").is_file():
            assets.append({"nombre": d.name, "estado": review.get(d.name, {}).get("estado", "sin revisar")})
    for g in ("sonido", "voces"):
        for d in sorted((out_dir / g).glob("*")) if (out_dir / g).is_dir() else []:
            if d.is_dir():
                key = f"{g}/{d.name}"
                assets.append({"nombre": key, "estado": review.get(key, {}).get("estado", "sin revisar")})
    installed = {}
    if project and subdir and (project / subdir / "sparkloom_manifest.json").is_file():
        installed = json.loads((project / subdir / "sparkloom_manifest.json").read_text(encoding="utf-8"))["assets"]
    counts: dict[str, int] = {}
    for a in assets:
        counts[a["estado"]] = counts.get(a["estado"], 0) + 1
    res = {"generados": len(assets), "por_estado": counts, "instalados": len(installed), "assets": assets}
    if specs is not None:
        st: dict[str, int] = {}
        for s in specs:
            st[s["estado"]] = st.get(s["estado"], 0) + 1
        res["fichas_ccgs"] = st
        res["fichas_pendientes"] = [f"{s['id']} {s['nombre']}" for s in specs if s["estado"].lower() == "needed"]
    return res


def status_html(data: dict, path: Path, title: str) -> Path:
    e = html.escape
    rows = "".join(f"<tr><td>{e(a['nombre'])}</td><td class='{e(a['estado'].replace(' ', '_'))}'>{e(a['estado'])}</td></tr>"
                   for a in data["assets"])
    pend = "".join(f"<li>{e(x)}</li>" for x in data.get("fichas_pendientes", []))
    chips = "".join(f"<span class=chip>{e(k)}: {v}</span>" for k, v in data["por_estado"].items())
    ccgs = "".join(f"<span class=chip>{e(k)}: {v}</span>" for k, v in data.get("fichas_ccgs", {}).items())
    page = f"""<!doctype html><html lang=es><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>{e(title)} · estado</title><style>body{{font-family:system-ui,sans-serif;background:#16151b;color:#eee;max-width:900px;margin:auto;padding:16px}}
.chip{{display:inline-block;background:#2a2934;border-radius:12px;padding:4px 10px;margin:3px}}table{{width:100%;border-collapse:collapse}}
td{{padding:6px;border-bottom:1px solid #333}}.aprobado{{color:#6c6}}.rehacer{{color:#e66}}.sin_revisar{{color:#cc6}}</style>
<h1>{e(title)}</h1><p>Generado {time.strftime('%Y-%m-%d %H:%M')} · {data['generados']} assets · {data['instalados']} instalados</p>
<p>{chips}</p>{'<h2>Fichas de CCGS</h2><p>' + ccgs + '</p><ul>' + pend + '</ul>' if ccgs else ''}
<h2>Assets</h2><table>{rows}</table></html>"""
    path.write_text(page, encoding="utf-8")
    return path


# ------------------------------------------------------------------ radar de modelos
RADAR_TASKS = {"3d": "image-to-3d", "texto-3d": "text-to-3d", "imagen": "text-to-image", "audio": "text-to-audio",
               "voz": "text-to-speech", "video": "image-to-video"}
PERMISSIVE = {"apache-2.0", "mit", "bsd-3-clause", "bsd-2-clause", "cc-by-4.0", "openrail++", "openrail",
              "creativeml-openrail-m", "cc0-1.0", "unlicense"}
WATCH = {"other", "unknown", None}


def radar(days: int = 30, limit: int = 30, fetch=None) -> dict:
    """Modelos recientes y populares en Hugging Face por tarea, con su licencia (sin cuentas ni datos personales)."""
    fetch = fetch or _fetch
    since = time.time() - days * 86400
    out = {}
    for label, task in RADAR_TASKS.items():
        q = urllib.parse.urlencode({"pipeline_tag": task, "sort": "likes7d", "direction": -1, "limit": limit,
                                    "full": "false", "cardData": "true"})
        try:
            items = fetch(f"https://huggingface.co/api/models?{q}")
        except Exception as e:  # noqa: BLE001
            out[label] = {"error": str(e)[:200]}
            continue
        rows = []
        for m in items:
            created = m.get("createdAt") or m.get("lastModified") or ""
            try:
                ts = time.mktime(time.strptime(created[:19], "%Y-%m-%dT%H:%M:%S"))
            except ValueError:
                ts = 0
            lic = (m.get("cardData") or {}).get("license") or next(
                (t.split(":", 1)[1] for t in m.get("tags", []) if t.startswith("license:")), None)
            if ts and ts < since:
                continue
            rows.append({"modelo": m.get("id") or m.get("modelId"), "licencia": lic, "likes": m.get("likes", 0),
                         "uso_comercial": "probable" if (lic or "").lower() in PERMISSIVE else
                         "revisar" if lic in WATCH or lic is None else "probablemente no"})
        out[label] = rows
    return {"dias": days, "por_tarea": out,
            "nota": "La licencia viene de la ficha del modelo: léela siempre antes de usarlo en un juego que vendas."}


def _fetch(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "sparkloom-radar"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())
