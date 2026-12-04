"""Sprite stacking: render de una tira de capas a cualquier ángulo, horneado en N direcciones y vista previa.

Sigue las reglas de la skill sprite-stacking (danielwh2, MIT): capas de abajo arriba, giradas sobre su
centro simétrico, aplastadas por la inclinación de la cámara (squash), levantadas `spacing` px por capa,
muestreo del vecino más cercano y contorno de 1 px una sola vez, sobre el resultado.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image


def load_strip(path: Path, count: int | None = None, slice_w: int | None = None) -> list[Image.Image]:
    im = Image.open(path).convert("RGBA")
    if count is None:
        count = im.width // (slice_w or im.height)
    if im.width % count:
        raise ValueError(f"La tira mide {im.width} px y no se divide en {count} capas iguales")
    w = im.width // count
    return [im.crop((i * w, 0, (i + 1) * w, im.height)) for i in range(count)]


def _rotate(a: np.ndarray, ang: float, size: int) -> np.ndarray:
    """Gira una capa sobre su centro simétrico ((w-1)/2, (h-1)/2) con vecino más cercano, en un lienzo size×size."""
    h, w = a.shape[:2]
    cy, cx = (size - 1) / 2, (size - 1) / 2
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    ca, sa = math.cos(-ang), math.sin(-ang)
    dx, dy = xx - cx, yy - cy
    sx = np.round(ca * dx - sa * dy + (w - 1) / 2).astype(int)
    sy = np.round(sa * dx + ca * dy + (h - 1) / 2).astype(int)
    ok = (sx >= 0) & (sx < w) & (sy >= 0) & (sy < h)
    out = np.zeros((size, size, 4), np.uint8)
    out[ok] = a[sy[ok], sx[ok]]
    return out


def render(slices: list[Image.Image], angle_deg: float, squash: float = 0.75, spacing: float = 1.0,
           outline: tuple | None = (20, 16, 24, 255)) -> Image.Image:
    arrs = [np.asarray(s) for s in slices]
    h, w = arrs[0].shape[:2]
    size = int(math.ceil(math.hypot(w, h))) + 2
    sh = max(1, round(size * squash))
    lift = int(math.ceil((len(arrs) - 1) * spacing))
    canvas = np.zeros((sh + lift + 2, size + 2, 4), np.uint8)
    ang = math.radians(angle_deg)
    for z, a in enumerate(arrs):
        r = _rotate(a, ang, size)
        if squash != 1.0:  # aplastado vertical, vecino más cercano
            rows = np.clip(np.round((np.arange(sh) + 0.5) / squash - 0.5).astype(int), 0, size - 1)
            r = r[rows]
        y0 = 1 + lift - round(z * spacing)
        m = r[..., 3] > 0
        sub = canvas[y0:y0 + sh, 1:1 + size]
        sub[m] = r[m]
    if outline is not None:  # contorno de 1 px alrededor de todo el montón
        al = canvas[..., 3] > 0
        ring = np.zeros_like(al)
        ring[1:] |= al[:-1]
        ring[:-1] |= al[1:]
        ring[:, 1:] |= al[:, :-1]
        ring[:, :-1] |= al[:, 1:]
        ring &= ~al
        canvas[ring] = outline
    return Image.fromarray(canvas)


def bake(slices, directions: int = 16, **kw) -> tuple[Image.Image, list[Image.Image]]:
    """Hoja horneada: una fila con `directions` ángulos (0 = frente hacia abajo, sentido horario)."""
    frames = [render(slices, 360 * i / directions, **kw) for i in range(directions)]
    fw = max(f.width for f in frames)
    fh = max(f.height for f in frames)
    sheet = Image.new("RGBA", (fw * directions, fh))
    for i, f in enumerate(frames):
        sheet.paste(f, (i * fw + (fw - f.width) // 2, fh - f.height))
    return sheet, frames


def shade(slices: list[Image.Image], amount: float = 0.2) -> list[Image.Image]:
    """Oscurece las capas bajas (la de arriba intacta): da volumen sin luz. 0 = sin sombreado."""
    if amount <= 0 or len(slices) < 2:
        return slices
    out = []
    for k, s in enumerate(slices):
        a = np.asarray(s).astype(np.float32)
        f = 1 - amount * (1 - k / (len(slices) - 1))
        a[..., :3] *= f
        out.append(Image.fromarray(a.clip(0, 255).astype(np.uint8)))
    return out


def quantize_strip(path: Path, colours: int) -> None:
    im = Image.open(path).convert("RGBA")
    alpha = im.getchannel("A")
    q = im.convert("RGB").quantize(colours, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert("RGBA")
    q.putalpha(alpha.point(lambda v: 255 if v > 127 else 0))
    q.save(path)


def preview_gif(frames: list[Image.Image], out: Path, scale: int = 4, ms: int = 70) -> Path:
    fw = max(f.width for f in frames)
    fh = max(f.height for f in frames)
    seq = []
    for f in frames:
        c = Image.new("RGBA", (fw, fh), (40, 44, 52, 255))
        c.alpha_composite(f, ((fw - f.width) // 2, fh - f.height))
        seq.append(c.convert("RGB").resize((fw * scale, fh * scale), Image.NEAREST))
    seq[0].save(out, save_all=True, append_images=seq[1:], duration=ms, loop=0)
    return out
