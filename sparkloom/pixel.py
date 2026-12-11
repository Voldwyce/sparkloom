"""Postprocesado de pixel art: de una imagen "estilo pixel" de IA a pixel art real.

Pasos: quitar fondo -> detectar/forzar la cuadrícula -> reducir a píxel real ->
paleta (k-means en OKLab o paleta fija) -> limpiar píxeles sueltos -> contorno ->
encajar en lienzo.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

PALETTES_DIR = Path(__file__).resolve().parent.parent / "palettes"


# ------------------------------------------------------------------- color
def _srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_oklab(rgb: np.ndarray) -> np.ndarray:
    """rgb uint8 (...,3) -> OKLab float (...,3)."""
    c = _srgb_to_linear(rgb.astype(np.float64) / 255.0)
    m1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                   [0.2119034982, 0.6806995451, 0.1073969566],
                   [0.0883024619, 0.2817188376, 0.6299787005]])
    m2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                   [1.9779984951, -2.4285922050, 0.4505937099],
                   [0.0259040371, 0.7827717662, -0.8086757660]])
    lms = np.cbrt(c @ m1.T)
    return lms @ m2.T


def from_oklab(lab: np.ndarray) -> np.ndarray:
    """OKLab float (...,3) -> rgb float 0-255 (...,3)."""
    m2i = np.array([[1.0, 0.3963377774, 0.2158037573], [1.0, -0.1055613458, -0.0638541728],
                    [1.0, -0.0894841775, -1.2914855480]])
    m1i = np.array([[4.0767416621, -3.3077115913, 0.2309699292], [-1.2684380046, 2.6097574011, -0.3413193965],
                    [-0.0041960863, -0.7034186147, 1.7076147010]])
    lin = (lab @ m2i.T) ** 3 @ m1i.T
    lin = np.clip(lin, 0, 1)
    srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)
    return srgb * 255


def load_palette(spec: str) -> np.ndarray:
    """Nombre (palettes/<nombre>.hex), ruta a .hex/.gpl, o lista 'ff0000,00ff00'."""
    p = Path(spec)
    if not p.is_file():
        p = PALETTES_DIR / f"{spec}.hex"
    if p.is_file():
        lines = p.read_text(encoding="utf-8").splitlines()
        cols = []
        for ln in lines:
            ln = ln.strip()
            if p.suffix == ".gpl":
                parts = ln.split()
                if len(parts) >= 3 and all(x.isdigit() for x in parts[:3]):
                    cols.append([int(x) for x in parts[:3]])
            elif ln and not ln.startswith(("#", ";")) or (ln.startswith("#") and len(ln) == 7):
                h = ln.lstrip("#")[:6]
                if len(h) == 6:
                    cols.append([int(h[i:i + 2], 16) for i in (0, 2, 4)])
    else:
        cols = [[int(h.strip().lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
                for h in spec.split(",") if h.strip()]
    if not cols:
        raise ValueError(f"Paleta vacía o no encontrada: {spec}")
    return np.array(cols, dtype=np.uint8)


def kmeans_palette(rgb: np.ndarray, k: int, iters: int = 30, seed: int = 0,
                   merge: float = 0.04) -> np.ndarray:
    """k-means++ en OKLab sobre píxeles (N,3) uint8. Devuelve (k,3) uint8."""
    if k < 1:
        raise ValueError("kmeans_palette: k tiene que ser 1 o más (para no reducir colores, no pidas paleta)")
    uniq, counts = np.unique(rgb.reshape(-1, 3), axis=0, return_counts=True)
    if len(uniq) <= k:
        return uniq.astype(np.uint8)
    lab = to_oklab(uniq)
    w = counts.astype(np.float64)
    rng = np.random.default_rng(seed)
    centers = [lab[rng.choice(len(lab), p=w / w.sum())]]
    for _ in range(1, k):
        d = np.min(((lab[:, None] - np.array(centers)[None]) ** 2).sum(-1), axis=1)
        prob = d * w
        centers.append(lab[rng.choice(len(lab), p=prob / prob.sum())])
    C = np.array(centers)
    for _ in range(iters):
        lbl = np.argmin(((lab[:, None] - C[None]) ** 2).sum(-1), axis=1)
        newC = np.array([np.average(lab[lbl == j], axis=0, weights=w[lbl == j])
                         if np.any(lbl == j) else C[j] for j in range(k)])
        if np.allclose(newC, C, atol=1e-6):
            break
        C = newC
    lbl = np.argmin(((lab[:, None] - C[None]) ** 2).sum(-1), axis=1)
    # Devuelve el color REAL más representativo de cada grupo (evita colores "barro")
    out = []
    for j in range(k):
        m = lbl == j
        if m.any():
            idx = np.argmin(((lab[m] - C[j]) ** 2).sum(-1))
            out.append((uniq[m][idx], w[m].sum()))
    # Fusiona colores casi idénticos (k mayor que los colores reales de la imagen)
    out.sort(key=lambda t: -t[1])
    keep: list = []
    for col, _ in out:
        lab_c = to_oklab(col[None])[0]
        if all(np.linalg.norm(lab_c - to_oklab(k[None])[0]) > merge for k in keep):
            keep.append(col)
    return np.array(keep, dtype=np.uint8)


def map_to_palette(img: Image.Image, pal: np.ndarray) -> Image.Image:
    a = np.array(img.convert("RGBA"))
    rgb = a[..., :3].reshape(-1, 3)
    d = ((to_oklab(rgb)[:, None] - to_oklab(pal)[None]) ** 2).sum(-1)
    a[..., :3] = pal[np.argmin(d, axis=1)].reshape(a.shape[:2] + (3,))
    a[a[..., 3] == 0] = 0
    return Image.fromarray(a, "RGBA")


# -------------------------------------------------------------- background
def has_alpha(img: Image.Image) -> bool:
    a = np.array(img.convert("RGBA"))[..., 3]
    return (a < 250).mean() > 0.01


def remove_background(img: Image.Image, tol: float = 0.06) -> Image.Image:
    """Si no trae transparencia: quita la región del color de fondo conectada al borde."""
    img = img.convert("RGBA")
    if has_alpha(img):
        return img
    a = np.array(img)
    border = np.concatenate([a[0, :, :3], a[-1, :, :3], a[:, 0, :3], a[:, -1, :3]])
    bg = np.median(border, axis=0)
    dist = np.sqrt(((to_oklab(a[..., :3]) - to_oklab(bg.astype(np.uint8)[None, None])) ** 2).sum(-1))
    cand = dist < tol
    lbl, _ = ndimage.label(cand)
    edge_labels = np.unique(np.concatenate([lbl[0], lbl[-1], lbl[:, 0], lbl[:, -1]]))
    mask = np.isin(lbl, edge_labels[edge_labels > 0])
    a[mask, 3] = 0
    return Image.fromarray(a, "RGBA")


# -------------------------------------------------------------------- grid
def detect_cell(img: Image.Image, lo: int = 3, hi: int = 64) -> tuple[int, int, int]:
    """Estima el tamaño de "píxel falso" y su desfase (cell, off_x, off_y).

    Para cada periodo c mide qué fracción de la energía de bordes cae cerca de una
    rejilla de paso c. El periodo real concentra casi toda la energía; sus múltiplos
    solo una parte. Se elige el periodo más grande que concentra >= 75 %.
    """
    g = np.array(img.convert("RGBA")).astype(np.float64)
    g = g[..., :3] * (g[..., 3:4] / 255.0)
    g = ndimage.median_filter(g, size=(3, 3, 1))  # quita ruido/grano de la IA
    dx = np.abs(np.diff(g, axis=1)).sum(axis=2)
    dy = np.abs(np.diff(g, axis=0)).sum(axis=2)
    thr = 40.0  # solo bordes claros entre colores
    ex = np.where(dx > thr, dx, 0).sum(axis=0)
    ey = np.where(dy > thr, dy, 0).sum(axis=1)

    def lattice(prof, c):
        n = len(prof) // c * c
        folded = prof[:n].reshape(-1, c).sum(0)
        w = max(1, c // 8)
        win = sum(np.roll(folded, -j) for j in range(-w, w + 1))
        k = int(np.argmax(win))
        return win[k] / (folded.sum() + 1e-9), (k + 1) % c, (2 * w + 1) / c

    best = None
    for c in range(lo, min(hi, len(ex) // 4, len(ey) // 4) + 1):
        fx, px, bx = lattice(ex, c)
        fy, py, by = lattice(ey, c)
        frac, base = (fx + fy) / 2, (bx + by) / 2
        if frac >= 0.75 and frac - base >= 0.3:
            best = (c, px, py)
    return best or (1, 0, 0)


def downscale_cells(img: Image.Image, cell: int, ox: int = 0, oy: int = 0) -> Image.Image:
    """Un píxel por celda: mediana del centro de la celda (ignora bordes difusos)."""
    a = np.array(img.convert("RGBA"))
    h, w = a.shape[:2]
    nx, ny = (w - ox) // cell, (h - oy) // cell
    out = np.zeros((ny, nx, 4), np.uint8)
    m = max(0, cell // 4)
    for j in range(ny):
        for i in range(nx):
            y0, x0 = oy + j * cell, ox + i * cell
            blk = a[y0 + m:y0 + cell - m, x0 + m:x0 + cell - m].reshape(-1, 4)
            opaque = blk[blk[:, 3] >= 128]
            if len(opaque) * 2 >= len(blk):
                out[j, i, :3] = np.median(opaque[:, :3], axis=0)
                out[j, i, 3] = 255
    return Image.fromarray(out, "RGBA")


def resize_to(img: Image.Image, size: int) -> Image.Image:
    """Reduce el lado mayor a `size` píxeles usando celdas (para imágenes sin cuadrícula clara)."""
    w, h = img.size
    cell = max(w, h) / size
    a = np.array(img.convert("RGBA"))
    nx, ny = max(1, round(w / cell)), max(1, round(h / cell))
    out = np.zeros((ny, nx, 4), np.uint8)
    for j in range(ny):
        for i in range(nx):
            y0, y1 = int(j * cell), max(int(j * cell) + 1, int((j + 1) * cell))
            x0, x1 = int(i * cell), max(int(i * cell) + 1, int((i + 1) * cell))
            m = int((y1 - y0) * 0.2)
            blk = a[y0 + m:y1 - m or None, x0 + m:x1 - m or None].reshape(-1, 4)
            if blk.size == 0:
                blk = a[y0:y1, x0:x1].reshape(-1, 4)
            opaque = blk[blk[:, 3] >= 128]
            if len(opaque) * 2 >= len(blk):
                out[j, i, :3] = np.median(opaque[:, :3], axis=0)
                out[j, i, 3] = 255
    return Image.fromarray(out, "RGBA")


# ----------------------------------------------------------------- cleanup
def binarize_alpha(img: Image.Image, thr: int = 128) -> Image.Image:
    a = np.array(img.convert("RGBA"))
    a[..., 3] = np.where(a[..., 3] >= thr, 255, 0)
    return Image.fromarray(a, "RGBA")


def remove_orphans(img: Image.Image, passes: int = 1) -> Image.Image:
    """Sustituye píxeles aislados (sin vecino 4-conexo del mismo color) por el color mayoritario."""
    a = np.array(img.convert("RGBA"))
    h, w = a.shape[:2]
    for _ in range(passes):
        key = (a[..., 0].astype(np.int64) << 24 | a[..., 1].astype(np.int64) << 16
               | a[..., 2].astype(np.int64) << 8 | a[..., 3])
        pad = np.pad(key, 1, constant_values=-1)
        nbrs = np.stack([pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:]])
        lonely = (a[..., 3] == 255) & ~(nbrs == key[None]).any(0)
        ys, xs = np.nonzero(lonely)
        changed = False
        for y, x in zip(ys, xs):
            vals = [v for v in nbrs[:, y, x] if v >= 0 and (v & 0xFF) == 255]
            if len(vals) < 3:
                continue  # punta o detalle legítimo en el borde: se respeta
            u, c = np.unique(vals, return_counts=True)
            if c.max() >= 2:
                v = int(u[np.argmax(c)])
                a[y, x] = [(v >> 24) & 255, (v >> 16) & 255, (v >> 8) & 255, 255]
                changed = True
        if not changed:
            break
    return Image.fromarray(a, "RGBA")


def trim(img: Image.Image) -> Image.Image:
    bbox = img.getchannel("A").getbbox()
    return img.crop(bbox) if bbox else img


def add_outline(img: Image.Image, color=(20, 16, 24), diagonal: bool = False,
                do_trim: bool = True) -> Image.Image:
    if do_trim:
        img = trim(img)
    a = np.array(img.convert("RGBA"))
    a = np.pad(a, ((1, 1), (1, 1), (0, 0)))
    solid = a[..., 3] == 255
    st = np.ones((3, 3), bool) if diagonal else ndimage.generate_binary_structure(2, 1)
    ring = ndimage.binary_dilation(solid, st) & ~solid
    a[ring] = [*color, 255]
    return Image.fromarray(a, "RGBA")


def fit_canvas(img: Image.Image, w: int, h: int | None = None, anchor: str = "bottom") -> Image.Image:
    h = h or w
    img = trim(img)
    if img.width > w or img.height > h:
        s = min(w / img.width, h / img.height)
        img = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.NEAREST)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x = (w - img.width) // 2
    y = h - img.height if anchor == "bottom" else (h - img.height) // 2
    canvas.paste(img, (x, y), img)
    return canvas


def upscale(img: Image.Image, factor: int) -> Image.Image:
    return img.resize((img.width * factor, img.height * factor), Image.NEAREST)


# --------------------------------------------------------------- pipeline
def pixelize(img: Image.Image, *, size: int | None = None, cell: int | str = "auto",
             colors: int = 16, palette: np.ndarray | None = None,
             outline: tuple | None = (20, 16, 24), canvas: int | None = None,
             orphans: bool = True, bg_tol: float = 0.06) -> tuple[Image.Image, dict]:
    info: dict = {}
    img = remove_background(img, bg_tol)
    if cell == "auto":
        c, ox, oy = detect_cell(img)
        info["cell_detected"] = c
    else:
        c, ox, oy = int(cell), 0, 0
    if c > 1:
        small = trim(binarize_alpha(downscale_cells(img, c, ox, oy)))
        if size and max(small.size) > size:
            info["resized_from"] = small.size
            small = resize_to(small, size)
    elif size:
        small = resize_to(trim(img), size)
    else:
        small = img
    small = binarize_alpha(small)
    a = np.array(small)
    opaque = a[a[..., 3] == 255][:, :3]
    if len(opaque):
        pal = palette if palette is not None else kmeans_palette(opaque, colors)
        small = map_to_palette(small, pal)
        info["palette"] = ["%02x%02x%02x" % tuple(c) for c in pal]
    if orphans:
        small = remove_orphans(small)
    if outline:
        small = add_outline(small, outline)
    else:
        small = trim(small)
    if canvas:
        small = fit_canvas(small, canvas)
    info["size"] = small.size
    return small, info


def shared_palette(images: list[Image.Image], colors: int) -> np.ndarray:
    """Paleta común para varios frames (coherencia en animaciones)."""
    px = [np.array(binarize_alpha(i)).reshape(-1, 4) for i in images]
    px = np.concatenate([p[p[:, 3] == 255][:, :3] for p in px])
    return kmeans_palette(px, colors)


def paleta_sprites(images: list[Image.Image], palette_spec: str = "", colors: int = 16) -> np.ndarray | None:
    """Paleta de una animación: la indicada (`palette_spec`), una común de `colors` colores, o None si colors <= 0
    (sin reducir: los frames se quedan con sus colores)."""
    if palette_spec:
        return load_palette(palette_spec)
    if colors <= 0:
        return None
    return shared_palette(images, colors)


# ----------------------------------------------------------- contact sheet
def contact_sheet(paths: list[Path], out: Path, cols: int = 4, cell: int = 256,
                  checker: bool = True) -> Path:
    """Hoja de contactos numerada para revisar resultados de un vistazo."""
    n = len(paths)
    cols = min(cols, n) or 1
    rows = (n + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * cell, rows * (cell + 18)), (40, 40, 46, 255))
    d = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    for k, p in enumerate(paths):
        im = Image.open(p).convert("RGBA")
        s = min(cell / im.width, cell / im.height)
        fac = max(1, int(s)) if s >= 1 else s
        im = (im.resize((im.width * fac, im.height * fac), Image.NEAREST) if s >= 1
              else im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS))
        x, y = (k % cols) * cell, (k // cols) * (cell + 18)
        if checker:
            for cy in range(0, cell, 16):
                for cx in range(0, cell, 16):
                    if (cx // 16 + cy // 16) % 2:
                        d.rectangle([x + cx, y + cy, x + cx + 15, y + cy + 15], fill=(55, 55, 62, 255))
        sheet.paste(im, (x + (cell - im.width) // 2, y + (cell - im.height) // 2), im)
        d.text((x + 4, y + cell + 3), f"{k}: {Path(p).name}"[:40], fill=(230, 230, 230, 255), font=font)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out


# ------------------------------------------------------------- autoelección
def asset_score(img: Image.Image) -> dict:
    """Puntúa si una imagen sirve como asset: un solo objeto, entero, centrado, fondo limpio.
    1.0 = perfecto. Sirve para elegir sola entre variantes (lotes nocturnos)."""
    src = img.convert("RGBA")
    a = np.array(remove_background(src))
    mask = a[..., 3] >= 128
    h, w = mask.shape
    fg = mask.mean()
    border = np.concatenate([mask[0], mask[-1], mask[:, 0], mask[:, -1]]).mean()
    lbl, n = ndimage.label(mask)
    if n:
        sizes = np.bincount(lbl.ravel())[1:]
        main = sizes.max() / max(1, mask.sum())
    else:
        main = 0.0
    if not has_alpha(src):
        rgb = np.array(src)[..., :3].astype(float)
        edge = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        bg_noise = float(edge.std(axis=0).mean() / 64)
    else:
        bg_noise = 0.0
    score = 1.0
    score -= min(0.6, border * 6)                     # cortado por el borde
    score -= 0.4 * (1 - main)                         # varios objetos sueltos
    if fg < 0.06:
        score -= (0.06 - fg) * 6                      # demasiado pequeño / vacío
    if fg > 0.75:
        score -= (fg - 0.75) * 2                      # no se ha recortado el fondo
    score -= min(0.3, bg_noise)                       # fondo sucio
    ys, xs = np.nonzero(mask)
    if len(xs):
        off = abs(xs.mean() / w - 0.5) + abs(ys.mean() / h - 0.5)
        score -= min(0.2, off * 0.5)                  # descentrado
    return {"score": round(max(0.0, score), 3), "fg": round(float(fg), 3), "border": round(float(border), 3),
            "main_component": round(float(main), 3), "bg_noise": round(bg_noise, 3)}


def rank(paths) -> list[tuple[Path, dict]]:
    scored = [(Path(p), asset_score(Image.open(p))) for p in paths]
    return sorted(scored, key=lambda t: -t[1]["score"])


# -------------------------------------------------------------- iconos
def icon_plate(img: Image.Image, size: int, pal: np.ndarray | None = None, style: str = "plate") -> Image.Image:
    """Icono con marco: fondo redondeado + borde, con el objeto encajado y centrado."""
    sprite = trim(img.convert("RGBA"))
    if style == "none":
        return fit_canvas(sprite, size, anchor="center")
    if pal is not None and len(pal):
        lum = (to_oklab(pal)[:, 0])
        dark, light = tuple(pal[np.argmin(lum)]), tuple(pal[np.argsort(lum)[len(pal) // 3]])
    else:
        dark, light = (26, 22, 32), (58, 54, 72)
    can = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(can)
    r = max(2, size // 8)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=r, fill=(*light, 255), outline=(*dark, 255))
    inner = size - 6
    s = min(inner / sprite.width, inner / sprite.height)
    if s < 1:
        sprite = sprite.resize((max(1, int(sprite.width * s)), max(1, int(sprite.height * s))), Image.NEAREST)
    can.paste(sprite, ((size - sprite.width) // 2, (size - sprite.height) // 2), sprite)
    return can


# ------------------------------------------------------------ texturas
def seam_ratio(img: Image.Image) -> float:
    """Cuánto más se nota el corte al repetir que un salto normal entre píxeles vecinos (≈1 = ya repetible)."""
    a = np.array(img.convert("RGB")).astype(np.float64)
    seam = (np.abs(a[0] - a[-1]).mean() + np.abs(a[:, 0] - a[:, -1]).mean()) / 2
    inner = (np.abs(np.diff(a, axis=0)).mean() + np.abs(np.diff(a, axis=1)).mean()) / 2
    return float(seam / (inner + 1e-6))


def make_seamless(img: Image.Image, force: bool = False) -> Image.Image:
    """Hace una textura repetible: mezcla con su versión desplazada media imagen,
    usando la copia desplazada cerca de los bordes (que así encajan).
    Si la imagen ya es repetible, se deja tal cual (la mezcla crea "fantasmas")."""
    if not force and seam_ratio(img) < 1.6:
        return img.convert("RGBA")
    a = np.array(img.convert("RGB")).astype(np.float64)
    h, w = a.shape[:2]
    rolled = np.roll(np.roll(a, h // 2, axis=0), w // 2, axis=1)
    yy = 1 - np.abs(np.linspace(-1, 1, h))[:, None]
    xx = 1 - np.abs(np.linspace(-1, 1, w))[None, :]
    wgt = np.clip(np.minimum(yy, xx) * 2.5, 0, 1)[..., None]
    out = a * wgt + rolled * (1 - wgt)
    return Image.fromarray(out.astype(np.uint8), "RGB").convert("RGBA")


# ------------------------------------------------- similitud render / concepto
def _norm_mask_and_colors(img: Image.Image, n: int = 64):
    a = np.array(remove_background(img.convert("RGBA"), tol=0.08))
    mask = a[..., 3] >= 128
    if not mask.any():
        return np.zeros((n, n), bool), np.zeros((0, 3))
    ys, xs = np.nonzero(mask)
    crop = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = crop.shape[:2]
    s = n / max(h, w)
    im = Image.fromarray(crop, "RGBA").resize((max(1, int(w * s)), max(1, int(h * s))), Image.NEAREST)
    can = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    can.paste(im, ((n - im.width) // 2, (n - im.height) // 2))
    c = np.array(can)
    m = c[..., 3] >= 128
    return m, to_oklab(c[m][:, :3])


def similarity(render: Image.Image, concept: Image.Image) -> dict:
    """Parecido entre un render del modelo y su concepto: silueta (IoU) + color (OKLab)."""
    m1, c1 = _norm_mask_and_colors(render)
    m2, c2 = _norm_mask_and_colors(concept)
    union = (m1 | m2).sum()
    iou = float((m1 & m2).sum() / union) if union else 0.0
    if len(c1) and len(c2):
        d = np.abs(c1.mean(0) - c2.mean(0)).sum() + 0.5 * np.abs(c1.std(0) - c2.std(0)).sum()
        col = float(np.exp(-d * 6))
    else:
        col = 0.0
    return {"score": round(0.65 * iou + 0.35 * col, 3), "silueta": round(iou, 3), "color": round(col, 3)}


def best_match(renders: list[Path], concept: Path) -> dict:
    con = Image.open(concept)
    per = {str(r): similarity(Image.open(r), con) for r in renders if Path(r).is_file()}
    best = max(per.items(), key=lambda kv: kv[1]["score"]) if per else (None, {"score": 0.0})
    return {"score": best[1]["score"], "vista": best[0], "detalle": per}


# --------------------------------------------------------- relleno de zonas
def inpaint_diffuse(img: Image.Image, mask: np.ndarray, iters: int = 400, noise: float = 0.0) -> Image.Image:
    """Rellena la zona de la máscara difundiendo los colores del borde (sin IA).
    Sirve para manchas, costuras y zonas estiradas pequeñas; para zonas grandes, usa el
    workflow de inpainting de ComfyUI."""
    a = np.array(img.convert("RGBA")).astype(np.float64)
    m = mask.astype(bool)
    known = ~m
    out = a.copy()
    out[m, :3] = 0
    w = known.astype(np.float64)
    acc = out[..., :3] * w[..., None]
    k = np.array([[0.5, 1, 0.5], [1, 0, 1], [0.5, 1, 0.5]])
    for _ in range(iters):
        num = np.stack([ndimage.convolve(acc[..., c], k, mode="wrap") for c in range(3)], -1)
        den = ndimage.convolve(w, k, mode="wrap")
        fill = m & (den > 0)
        new = num[fill] / den[fill][:, None]
        acc[fill] = new
        w = np.where(fill, 1.0, w)
        out[fill, :3] = new
        if fill.sum() == m.sum() and _ > 50:
            break
    if noise:
        rng = np.random.default_rng(0)
        out[m, :3] += rng.normal(0, noise, (int(m.sum()), 3))
    out = np.clip(out, 0, 255).astype(np.uint8)
    out[..., 3] = a[..., 3].astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def composite_masked(base: Image.Image, patch: Image.Image, mask: np.ndarray, feather: float = 1.5) -> Image.Image:
    """Pega el parche solo dentro de la máscara, con un borde suave."""
    b = np.array(base.convert("RGBA")).astype(np.float64)
    p = np.array(patch.convert("RGBA").resize(base.size, Image.LANCZOS)).astype(np.float64)
    w = ndimage.gaussian_filter(mask.astype(np.float64), feather) if feather else mask.astype(np.float64)
    w = np.clip(np.maximum(w, mask), 0, 1)[..., None]
    out = b * (1 - w) + p * w
    out[..., 3] = b[..., 3]
    return Image.fromarray(out.astype(np.uint8), "RGBA")
