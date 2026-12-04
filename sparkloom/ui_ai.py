"""Interfaz con IA: el modelo de imagen del perfil (Z-Image, Qwen-Image o FLUX.2 klein 4B, todos con uso
comercial) dibuja una hoja de elementos de interfaz con el estilo del juego; Sparkloom recorta cada pieza, Claude
elige cuál es cada cosa y Sparkloom calcula los márgenes 9-slice y monta el kit y el tema del motor.

No usamos LoRAs de UI basados en FLUX.1 dev (no comercial) ni los entrenados con capturas de juegos
comerciales sin licencia clara.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from . import pixel

UI_SHEET_PROMPT = ("game user interface kit sprite sheet, {style}, set of separate UI elements laid out in a grid "
                   "with space between them: large empty window panel, small panel, dialog box, rectangular buttons "
                   "in normal hover pressed and disabled states, health bar frame and fill, square inventory slots, "
                   "checkbox, slider, all elements empty with no text and no icons, flat orthographic front view, "
                   "isolated on a plain solid {bg} background")
UI_NEG = "text, letters, words, numbers, logo, watermark, perspective, mockup, screenshot, scene, character, icons"


def extract_pieces(sheet: Image.Image, out: Path, min_px: int = 24) -> list[dict]:
    """Recorta cada elemento separado por el fondo liso (componentes conectados)."""
    from scipy import ndimage
    im = pixel.remove_background(sheet.convert("RGBA"))
    a = np.asarray(im)[..., 3] > 16
    a = ndimage.binary_closing(a, iterations=2)
    lab, n = ndimage.label(a)
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("pieza_*.png"):
        f.unlink()
    pieces = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        if sl is None:
            continue
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if min(h, w) < 6 or h * w < min_px * min_px:
            continue
        crop = im.crop((sl[1].start, sl[0].start, sl[1].stop, sl[0].stop))
        mask = (lab[sl] == i)
        arr = np.array(crop)
        arr[..., 3] = np.where(mask, arr[..., 3], 0)
        p = out / f"pieza_{len(pieces) + 1:02d}.png"
        Image.fromarray(arr, "RGBA").save(p)
        pieces.append({"n": len(pieces) + 1, "archivo": str(p), "tam": [w, h], "ratio": round(w / h, 2)})
    return pieces


def guess_role(p: dict) -> str:
    r, (w, h) = p["ratio"], p["tam"]
    if r > 4:
        return "barra"
    if 0.8 < r < 1.25 and max(w, h) < 140:
        return "casilla"
    if 1.6 < r < 4.5 and h < 160:
        return "boton"
    return "panel"


def nine_slice_margin(img: Image.Image, tol: float = 10.0) -> int:
    """Margen 9-slice: hasta dónde llega el borde desde fuera hasta que las filas/columnas se repiten."""
    a = np.asarray(img.convert("RGBA"), np.float32)
    h, w = a.shape[:2]
    mid_r, mid_c = a[h // 2], a[:, w // 2]

    def edge(lines, ref):
        for k, line in enumerate(lines):
            if np.abs(line - ref).mean() < tol:
                return k
        return len(lines) // 3
    top = edge([a[y] for y in range(h // 2)], mid_r)
    left = edge([a[:, x] for x in range(w // 2)], mid_c)
    bottom = edge([a[h - 1 - y] for y in range(h // 2)], mid_r)
    right = edge([a[:, w - 1 - x] for x in range(w // 2)], mid_c)
    m = max(top, left, bottom, right, 2)
    return int(min(m + 1, min(w, h) // 3))


def kit_from_pieces(pieces_dir: Path, mapping: dict[str, int], out: Path, unit: int, pixel_art: bool = True,
                    palette: np.ndarray | None = None) -> dict:
    """mapping = {"panel": 3, "boton_normal": 5, ...} con los números de las piezas recortadas.
    Escala a la unidad del juego (pixel art: sin suavizado y con la paleta), calcula márgenes y escribe ui.json."""
    out.mkdir(parents=True, exist_ok=True)
    parts = {}
    target = {"panel": 6, "panel_oscuro": 6, "dialogo": 6, "boton_normal": 3, "boton_hover": 3, "boton_pulsado": 3,
              "boton_desactivado": 3, "barra_fondo": 1, "barra_relleno": 1, "casilla": 2, "casilla_sel": 2}
    for role, n in mapping.items():
        src = Image.open(pieces_dir / f"pieza_{int(n):02d}.png").convert("RGBA")
        units_h = target.get(role, 3)
        scale = unit * units_h / src.height
        im = src.resize((max(4, round(src.width * scale)), max(4, round(src.height * scale))),
                        Image.Resampling.BOX if pixel_art else Image.Resampling.LANCZOS)
        if pixel_art:
            im = pixel.binarize_alpha(im)
            im = pixel.map_to_palette(im, palette if palette is not None else pixel.kmeans_palette(
                np.asarray(im.convert("RGB")).reshape(-1, 3), 8))
        p = out / f"{role}.png"
        im.save(p)
        parts[role] = {"archivo": p.name, "margen": nine_slice_margin(im), "tam": list(im.size)}
    # lo que falte se deriva: hover más claro, pulsado más oscuro, desactivado gris
    base = parts.get("boton_normal")
    if base:
        b = Image.open(out / base["archivo"]).convert("RGBA")
        arr = np.asarray(b, np.float32)
        variants = {"boton_hover": 1.18, "boton_pulsado": 0.82, "boton_desactivado": None}
        for role, k in variants.items():
            if role in parts:
                continue
            v = arr.copy()
            if k is None:
                g = v[..., :3].mean(2, keepdims=True)
                v[..., :3] = v[..., :3] * 0.3 + g * 0.7
            else:
                v[..., :3] = np.clip(v[..., :3] * k, 0, 255)
            Image.fromarray(v.astype(np.uint8), "RGBA").save(out / f"{role}.png")
            parts[role] = {**base, "archivo": f"{role}.png"}
    if "panel" in parts and "panel_oscuro" not in parts:
        parts["panel_oscuro"] = parts["panel"]
    if "panel" in parts and "dialogo" not in parts:
        parts["dialogo"] = parts["panel"]
    if "casilla" in parts and "casilla_sel" not in parts:
        parts["casilla_sel"] = parts["casilla"]
    cols = np.asarray(Image.open(out / parts.get("panel", next(iter(parts.values())))["archivo"]).convert("RGBA"))
    opaque = cols[cols[..., 3] > 0][..., :3]
    fondo = tuple(int(v) for v in np.median(opaque, 0)) if len(opaque) else (40, 40, 50)
    lum = 0.2126 * fondo[0] + 0.7152 * fondo[1] + 0.0722 * fondo[2]
    texto = (240, 236, 226) if lum < 128 else (24, 22, 30)
    meta = {"estilo": "ia", "unidad": unit, "piezas": parts,
            "colores": {"fondo": "#%02x%02x%02x" % fondo, "texto": "#%02x%02x%02x" % texto,
                        "borde": "#000000", "luz": "#ffffff", "acento": "#ffffff"}}
    (out / "ui.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta
