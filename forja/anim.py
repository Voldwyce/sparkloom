"""Animación procedural para lo que no es humanoide.

2D (desde un solo sprite): respirar, flotar, saltitos al andar, golpe (destello y retroceso), muerte
(se aplasta y se deshace), girar, latir y temblar. Salen frames listos para la hoja de sprites.
3D (Blender, blender_scripts/procedural_anim.py): respirar, flotar, girar, balancearse y latir como acciones
del GLB, para criaturas simples, objetos y enemigos flotantes.

Modelos de texto a movimiento para humanoides (no integrados): Kimodo de NVIDIA (código Apache-2.0;
pesos con licencia de modelo de NVIDIA) y HY-Motion de Tencent (licencia comunitaria propia: revísala
antes de usarla, como con Hunyuan3D).
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image

ANIMS_2D = {
    "respirar": "idle: se estira y encoge un poco", "flotar": "sube y baja suave (fantasmas, voladores)",
    "saltitos": "andar a saltos con aplastar y estirar (slimes, criaturas sin piernas)",
    "golpe": "recibe daño: destello blanco y retroceso", "muerte": "se aplasta, parpadea y desaparece",
    "girar": "gira como una moneda", "latir": "late/pulsa (objetos mágicos, corazones)",
    "temblar": "tiembla (asustado, a punto de explotar)",
}
ANIMS_3D = ("respirar", "flotar", "girar", "balanceo", "latir")


def _place(src: Image.Image, canvas: tuple[int, int], sx: float = 1, sy: float = 1, dx: float = 0, dy: float = 0,
           angle: float = 0, alpha: float = 1, white: float = 0) -> Image.Image:
    w, h = src.size
    im = src.resize((max(1, round(w * sx)), max(1, round(h * sy))), Image.Resampling.NEAREST)
    if angle:
        im = im.rotate(angle, resample=Image.Resampling.NEAREST, expand=True)
    a = np.array(im.convert("RGBA"), np.float32)
    if white:
        a[..., :3] = a[..., :3] * (1 - white) + 255 * white
    a[..., 3] *= alpha
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")
    out = Image.new("RGBA", canvas, (0, 0, 0, 0))
    cx, base = canvas[0] / 2, canvas[1] - (canvas[1] - h) / 2      # pies anclados abajo
    out.alpha_composite(im, (round(cx - im.width / 2 + dx), round(base - im.height + dy)))
    return out


def frames_2d(src: Image.Image, anim: str, n: int = 8) -> list[Image.Image]:
    if anim not in ANIMS_2D:
        raise SystemExit(f"Animación desconocida: {anim}. Opciones: {', '.join(ANIMS_2D)}")
    src = src.convert("RGBA")
    bbox = src.getbbox() or (0, 0, *src.size)
    src = src.crop(bbox)
    pad = max(4, src.height // 3)
    canvas = (src.width + pad * 2, src.height + pad * 2)
    out = []
    for i in range(n):
        t = i / n
        s = math.sin(2 * math.pi * t)
        if anim == "respirar":
            out.append(_place(src, canvas, 1 - 0.03 * s, 1 + 0.04 * s))
        elif anim == "flotar":
            out.append(_place(src, canvas, dy=-pad * 0.5 * (0.5 + 0.5 * s)))
        elif anim == "saltitos":
            hop = max(0.0, math.sin(math.pi * ((t * 2) % 1)))
            squash = 1 - hop
            out.append(_place(src, canvas, 1 + 0.18 * squash * (t % 0.5 < 0.15) - 0.06 * hop,
                              1 - 0.18 * squash * (t % 0.5 < 0.15) + 0.1 * hop, dy=-pad * 0.8 * hop))
        elif anim == "golpe":
            k = 1 - t
            out.append(_place(src, canvas, dx=pad * 0.5 * k * (1 if i % 2 == 0 else 0.6), white=0.9 if i < 2 else 0))
        elif anim == "muerte":
            out.append(_place(src, canvas, 1 + 0.4 * t, max(0.05, 1 - t), alpha=0 if (i % 2 and t > 0.5) else 1 - t * 0.6))
        elif anim == "girar":
            out.append(_place(src, canvas, max(0.06, abs(math.cos(math.pi * t))), 1,
                              white=0.35 if math.cos(math.pi * t) < 0 else 0))
        elif anim == "latir":
            k = 1 + 0.08 * max(0.0, math.sin(2 * math.pi * t * 2)) ** 3
            out.append(_place(src, canvas, k, k))
        elif anim == "temblar":
            rng = np.random.default_rng(i)
            out.append(_place(src, canvas, dx=float(rng.integers(-1, 2)), dy=float(rng.integers(-1, 1))))
    return out


def save_frames(frames: list[Image.Image], out_dir: Path, anim: str) -> Path:
    d = out_dir / anim
    d.mkdir(parents=True, exist_ok=True)
    for f in d.glob("*.png"):
        f.unlink()
    for i, im in enumerate(frames):
        im.save(d / f"{i:03d}.png")
    return d
