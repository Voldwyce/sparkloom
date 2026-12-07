"""Limpieza de pixel art que viene de fuera (PixelLab, Retro Diffusion, la web, la biblioteca).

Pasos, todos opcionales:
1. alfa binario (sin semitransparencias) y fondo fuera si viene opaco;
2. una sola paleta para todos los fotogramas (o la del juego), así no aparecen tonos sueltos;
3. píxeles huérfanos fuera;
4. todas las animaciones recortadas con la MISMA caja y encajadas en un lienzo común con los
   pies abajo: se respeta el movimiento real (el bote al caminar) pero desaparece el "baile";
5. contorno de 1 px si se pide;
6. salida en frames/<animación>/N.png + hoja de sprites + JSON/SpriteFrames de Godot, y si se
   pide, normales de cada fotograma (para luces 2D) y .aseprite con etiquetas.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from PIL import Image

from . import normales, pixel, sheet


def recoger(entradas: list[Path]) -> dict[str, list[Path]]:
    """Carpeta con subcarpetas = una animación por subcarpeta; carpeta plana o archivos sueltos =
    se agrupan por nombre (camina_sur_00.png → 'camina_sur')."""
    anims: dict[str, list[Path]] = {}
    for e in entradas:
        e = Path(e)
        if e.is_dir():
            subs = [d for d in sorted(e.iterdir()) if d.is_dir() and any(d.glob("*.png"))]
            if subs:
                for d in subs:
                    anims.setdefault(d.name, []).extend(sorted(d.glob("*.png"), key=sheet._num))
                continue
            files = sorted(e.glob("*.png"), key=sheet._num)
        else:
            files = [e]
        for f in files:
            if f.stem.endswith(("_normal", "_rugosidad", "_profundidad")):
                continue
            clave = re.sub(r"[_-]?\d+$", "", f.stem) or (e.name if e.is_dir() else "default")
            anims.setdefault(clave, []).append(f)
    return anims


def limpiar(entradas: list[Path], salida: Path, *, colores: int = 24, paleta: str | None = None,
            lado: int | None = None, alto: int | None = None, contorno: bool = False,
            huerfanos: bool = True, fps: float = 8, normales_luz: bool = False, res_path: str | None = None,
            aseprite_exe: str | None = None) -> dict:
    anims = recoger(entradas)
    if not anims:
        raise SystemExit("No hay PNG que limpiar")
    imgs = {a: [pixel.binarize_alpha(pixel.remove_background(Image.open(f).convert("RGBA"))) for f in fs]
            for a, fs in anims.items()}
    todas = [i for fs in imgs.values() for i in fs]
    pal = pixel.load_palette(paleta) if paleta else pixel.shared_palette(todas, colores)
    for a in imgs:
        imgs[a] = [pixel.map_to_palette(i, pal) for i in imgs[a]]
        if huerfanos:
            imgs[a] = [pixel.remove_orphans(i, 2) for i in imgs[a]]

    # una caja común para todo (respeta el movimiento relativo entre fotogramas)
    cajas = [i.getchannel("A").getbbox() for i in todas]
    cajas = [c for c in cajas if c]
    x0, y0 = min(c[0] for c in cajas), min(c[1] for c in cajas)
    x1, y1 = max(c[2] for c in cajas), max(c[3] for c in cajas)
    w, h = x1 - x0, y1 - y0
    pad = 1 if contorno else 0
    W = lado or (w + 2 * pad)
    H = alto or lado or (h + 2 * pad)
    escala = min(1.0, (W - 2 * pad) / w, (H - 2 * pad) / h)

    if salida.exists():
        shutil.rmtree(salida)
    frames_dir = salida / "frames"
    norm_dir = salida / "normales" if normales_luz else None
    for a, fs in imgs.items():
        for n, im in enumerate(fs):
            c = im.crop((x0, y0, x1, y1))
            if escala < 1:
                c = c.resize((max(1, int(w * escala)), max(1, int(h * escala))), Image.NEAREST)
            lienzo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            lienzo.paste(c, ((W - c.width) // 2, H - pad - c.height), c)
            if contorno:
                lienzo = pixel.add_outline(lienzo, do_trim=False).crop((1, 1, W + 1, H + 1))
            d = frames_dir / a
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"{n}.png"
            lienzo.save(p)
            if norm_dir:
                nd = norm_dir / a
                m = normales.generar(p, nd)
                Path(m["normal"]).rename(nd / f"{n}.png")
                Path(m["rugosidad"]).unlink()
                Path(m["profundidad"]).unlink()
    res = sheet.build(frames_dir, salida / "hoja.png", fps=fps, res_path=res_path, normals_dir=norm_dir)
    # vistas previas animadas
    for a, fs in sheet.collect(frames_dir).items():
        fr = [pixel.upscale(Image.open(f), 4) for f in fs]
        fr[0].save(salida / f"{a}.gif", save_all=True, append_images=fr[1:], duration=int(1000 / fps),
                   loop=0, disposal=2, transparency=0)
    out = {"frames": str(frames_dir), "animaciones": {a: len(f) for a, f in imgs.items()},
           "lienzo": [W, H], "colores": int(len(pal)), **{k: v for k, v in res.items() if isinstance(v, (str, int, float))}}
    if aseprite_exe:
        from . import aseprite
        out.update(aseprite.pack(aseprite_exe, frames_dir, salida / "sprite.aseprite"))
    return out
