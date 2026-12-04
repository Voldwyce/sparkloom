"""SpriteCast (MIT, Sunghwan Baek) dibujado con el ComfyUI local de Sparkloom en vez de la API de OpenAI.

SpriteCast pone un maniquí 3D (o bloques, o un modelo) en la pose y la cámara del juego y pide a un modelo de
edición de imagen que dibuje el personaje encima. Todas sus peticiones pasan por manualdraw.draw(prompt, imgs,
out, size); Sparkloom añade ahí una desviación (SPRITECAST_BACKEND=sparkloom) que manda la petición a un workflow de
edición con varias referencias (Qwen-Image-Edit-2511 o FLUX.2 klein 4B, Apache 2.0).
"""
from __future__ import annotations

import os
import random
import re
import shutil
from pathlib import Path

from PIL import Image

from . import comfy

WF = "spritecast"
SLOT_RE = re.compile(r"^SPARKLOOM_IMAGE(?:_(\d+))?$")
PATCH_ANCHOR = '    """one picture, drawn by hand: blocks until it is dropped on the page or saved to Downloads. Returns 0 (dollars)."""\n'
PATCH_LINE = ("    if os.environ.get('SPRITECAST_BACKEND') == 'sparkloom':           # Sparkloom: ComfyUI local, sin clave ni coste\n"
              "        import sparkloomdraw; return sparkloomdraw.draw(prompt, imgs, out, size)\n")
ADAPTER = '''"""Sparkloom: las peticiones de dibujo de SpriteCast van al ComfyUI local (SPRITECAST_BACKEND=sparkloom). Generado por Sparkloom."""
import os, sys
sys.path.insert(0, os.environ["SPARKLOOM_ROOT"])
from sparkloom import spritecast as _fs  # noqa: E402


def draw(prompt, imgs, out, size):
    return _fs.draw(prompt, imgs, out, size)
'''


class SpriteCastError(RuntimeError):
    pass


# ------------------------------------------------------------------ instalación
def scripts_dir(root: Path) -> Path:
    return root / "skills" / "spritecast" / "scripts"


def apply_patch(root: Path) -> bool:
    """Engancha manualdraw.draw y deja sparkloomdraw.py junto a los scripts. Idempotente."""
    md = scripts_dir(root) / "manualdraw.py"
    src = md.read_text(encoding="utf-8")
    changed = False
    if PATCH_LINE not in src:
        if PATCH_ANCHOR not in src:
            raise SpriteCastError("manualdraw.draw ha cambiado en esta versión de SpriteCast: hay que revisar el enganche")
        src = src.replace(PATCH_ANCHOR, PATCH_ANCHOR + PATCH_LINE, 1)
        md.write_text(src, encoding="utf-8")
        changed = True
    ad = scripts_dir(root) / "sparkloomdraw.py"
    if not ad.exists() or ad.read_text(encoding="utf-8") != ADAPTER:
        ad.write_text(ADAPTER, encoding="utf-8")
        changed = True
    return changed


def env(sparkloom_root: Path, profile: str | None = None) -> dict:
    """Variables para lanzar los scripts de SpriteCast dibujando con Sparkloom (sin coste: modo 'manual' desviado)."""
    e = {"SPRITECAST_DRAW": "manual", "SPRITECAST_BACKEND": "sparkloom", "SPARKLOOM_ROOT": str(sparkloom_root)}
    if profile:
        e["SPARKLOOM_PROFILE"] = profile
    return e


# ------------------------------------------------------------------ dibujo
def image_slots(wf: dict) -> list[str]:
    """Nodos de imagen del workflow en orden: SPARKLOOM_IMAGE, SPARKLOOM_IMAGE_2, SPARKLOOM_IMAGE_3..."""
    found = {}
    for n in wf.values():
        t = comfy._title(n).split(" ")[0]
        m = SLOT_RE.match(t)
        if m:
            found[t] = int(m.group(1) or 1)
    return sorted(found, key=found.get)


def sheet(paths: list[Path], dest: Path, h: int = 768) -> Path:
    """Varias referencias en una sola imagen, lado a lado, si hay más que huecos en el workflow."""
    ims = [Image.open(p).convert("RGB") for p in paths]
    ims = [im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS) for im in ims]
    gap = 24
    cv = Image.new("RGB", (sum(i.width for i in ims) + gap * (len(ims) - 1), h), "white")
    x = 0
    for im in ims:
        cv.paste(im, (x, 0))
        x += im.width + gap
    cv.save(dest)
    return dest


def assign(imgs: list[Path], slots: list[str], tmp: Path) -> dict[str, Path]:
    """Reparte las imágenes de SpriteCast en los huecos. La 1 siempre es la guía (va en SPARKLOOM_IMAGE)."""
    if not slots:
        raise SpriteCastError("El workflow 'spritecast' no tiene ningún nodo SPARKLOOM_IMAGE")
    if not imgs:
        raise SpriteCastError("SpriteCast no ha mandado ninguna imagen")
    imgs = list(imgs)
    if len(imgs) > len(slots):  # las que sobran se juntan en el último hueco
        keep = len(slots) - 1
        imgs = imgs[:keep] + [sheet(imgs[keep:], tmp / "_refs_extra.png")]
    out = {s: imgs[i] if i < len(imgs) else imgs[0] for i, s in enumerate(slots)}
    return out


def fit(src: Path, out: Path, size: str) -> None:
    """Igual que manualdraw._take: al tamaño pedido, entera y con blanco alrededor."""
    w, h = map(int, size.split("x"))
    im = Image.open(src).convert("RGB")
    if im.size != (w, h):
        s = min(w / im.width, h / im.height)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        cv = Image.new("RGB", (w, h), "white")
        cv.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
        im = cv
    im.save(out)


def round16(v: int) -> int:
    return max(256, int(round(v / 16)) * 16)


def draw(prompt: str, imgs, out, size: str, cfg=None, client=None) -> float:
    from . import config  # noqa: PLC0415
    cfg = cfg or config.load(os.environ.get("SPARKLOOM_CONFIG"), profile=os.environ.get("SPARKLOOM_PROFILE"))
    if not cfg.has_workflow(WF):
        raise SpriteCastError("Falta workflows/spritecast_api.json (mira workflows/README.md, sección SpriteCast)")
    wf = comfy.load_workflow(cfg.workflow(WF))
    out = Path(out)
    tmp = out.parent / "_sparkloom"
    tmp.mkdir(parents=True, exist_ok=True)
    c = client or comfy.Comfy(cfg.get("comfy", "url"), cfg.get("comfy", "output_dir") or None,
                              int(cfg.get("comfy", "timeout_s")))
    slots = assign([Path(p) for p in imgs], image_slots(wf), tmp)
    ups = {s: c.upload_image(p) for s, p in slots.items()}
    w, h = map(int, size.split("x"))
    p = comfy.patch(wf, prompt=prompt, image=None, images=ups,
                    seed=random.randint(0, 2**31 - 1), width=round16(w), height=round16(h))
    print(f"  {out.name}: dibujando con ComfyUI ({len(slots)} referencias)", flush=True)
    res = c.run(p, tmp, (".png", ".jpg", ".webp"))
    if not res:
        raise SpriteCastError("ComfyUI no devolvió ninguna imagen")
    fit(res[0], out, size)
    for r in res:
        r.unlink(missing_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return 0.0
