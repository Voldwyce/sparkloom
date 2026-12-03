"""Tilesets de pixel art con encaje automático (47 piezas, "blob") + TileSet de Godot 4.

Terreno A (p. ej. hierba) sobre fondo B (p. ej. tierra). Cada pieza sabe con qué
vecinos encaja, así que en Godot pintas con la herramienta Terrains y elige sola.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np
from PIL import Image

from . import pixel

# Bits de vecinos (sentido horario empezando arriba)
N, NE, E, SE, S, SW, W, NW = (1 << i for i in range(8))
GODOT_BITS = {E: "right_side", SE: "bottom_right_corner", S: "bottom_side", SW: "bottom_left_corner",
              W: "left_side", NW: "top_left_corner", N: "top_side", NE: "top_right_corner"}


def normalize(mask: int) -> int:
    """Una esquina solo cuenta si sus dos lados también están."""
    for corner, a, b in ((NE, N, E), (SE, S, E), (SW, S, W), (NW, N, W)):
        if mask & corner and not (mask & a and mask & b):
            mask &= ~corner
    return mask


def blob_masks() -> list[int]:
    return sorted({normalize(m) for m in range(256)})  # 47 combinaciones


def tile_mask(mask: int, s: int) -> np.ndarray:
    """Máscara booleana s x s del terreno A para una combinación de vecinos."""
    m = max(2, s // 4)
    yy, xx = np.mgrid[0:s, 0:s]
    a = np.ones((s, s), bool)
    if not mask & N:
        a &= yy >= m
    if not mask & S:
        a &= yy < s - m
    if not mask & W:
        a &= xx >= m
    if not mask & E:
        a &= xx < s - m
    # esquinas interiores: los dos lados conectados pero la diagonal no
    for corner, a1, a2, cy, cx in ((NE, N, E, yy < m, xx >= s - m), (SE, S, E, yy >= s - m, xx >= s - m),
                                   (SW, S, W, yy >= s - m, xx < m), (NW, N, W, yy < m, xx < m)):
        if mask & a1 and mask & a2 and not mask & corner:
            a &= ~(cy & cx)
    # redondea un píxel las esquinas exteriores
    for a1, a2, y0, x0 in ((N, W, m, m), (N, E, m, s - m - 1), (S, W, s - m - 1, m), (S, E, s - m - 1, s - m - 1)):
        if not mask & a1 and not mask & a2:
            a[y0, x0] = False
    return a


def _shade(rgb, f):
    return np.clip(rgb.astype(float) * f, 0, 255).astype(np.uint8)


def render_tile(mask: int, s: int, tex_a: np.ndarray, tex_b: np.ndarray, ox: int, oy: int) -> np.ndarray:
    def sample(tex):
        th, tw = tex.shape[:2]
        ys = (np.arange(s) + oy) % th
        xs = (np.arange(s) + ox) % tw
        return tex[ys][:, xs]

    a, b = sample(tex_a), sample(tex_b)
    m = tile_mask(mask, s)
    out = np.where(m[..., None], a, b)
    # borde interior del terreno A más oscuro y sombra sobre B
    pad = np.pad(m, 1, mode="edge")
    edge_a = m & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
    shadow_b = ~m & (pad[:-2, 1:-1] | pad[1:-1, :-2])  # sombra abajo-derecha del borde
    out[edge_a] = _shade(out[edge_a], 0.6)
    out[shadow_b] = _shade(out[shadow_b], 0.75)
    return out


def build(tex_a: Image.Image, tex_b: Image.Image, tile: int, out_png: Path, name: str = "terreno",
          res_path: str | None = None, cols: int = 8) -> dict:
    ta = np.array(tex_a.convert("RGB"))
    tb = np.array(tex_b.convert("RGB"))
    masks = blob_masks()
    rows = (len(masks) + 1 + cols - 1) // cols
    sheet = np.zeros((rows * tile, cols * tile, 4), np.uint8)
    coords = {}
    for i, mk in enumerate(masks):
        cx, cy = i % cols, i // cols
        t = render_tile(mk, tile, ta, tb, cx * tile, cy * tile)
        sheet[cy * tile:(cy + 1) * tile, cx * tile:(cx + 1) * tile, :3] = t
        sheet[cy * tile:(cy + 1) * tile, cx * tile:(cx + 1) * tile, 3] = 255
        coords[mk] = (cx, cy)
    # pieza 48: solo fondo B (para rellenar)
    i = len(masks)
    cx, cy = i % cols, i // cols
    th, tw = tb.shape[:2]
    tb_tile = tb[np.arange(tile) % th][:, np.arange(tile) % tw]  # fondo liso, sin bordes
    sheet[cy * tile:(cy + 1) * tile, cx * tile:(cx + 1) * tile, :3] = tb_tile
    sheet[cy * tile:(cy + 1) * tile, cx * tile:(cx + 1) * tile, 3] = 255
    out_png.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(sheet, "RGBA").save(out_png)
    tres = out_png.with_suffix(".tres")
    color = ta.reshape(-1, 3).mean(0) / 255
    tres.write_text(godot_tileset(coords, tile, res_path or f"res://{out_png.name}", name, color),
                    encoding="utf-8")
    tiles = [{"x": x, "y": y, "mask": mk} for mk, (x, y) in coords.items()]
    tiles.append({"x": len(masks) % cols, "y": len(masks) // cols, "mask": 0, "fill_b": True})
    # descripción neutra para otros motores (Tiled .tsx, etc.)
    out_png.with_suffix(".json").write_text(json.dumps(
        {"tileset": True, "name": name, "tile": tile, "cols": cols, "tiles": tiles}, indent=1), encoding="utf-8")
    prev = out_png.with_name(out_png.stem + "_preview.png")
    preview(coords, Image.fromarray(sheet, "RGBA"), tile, (len(masks) % cols, len(masks) // cols)).save(prev)
    return {"png": str(out_png), "tres": str(tres), "preview": str(prev), "tiles": len(masks) + 1,
            "tile_size": tile}


def godot_tileset(coords: dict, tile: int, texture_res: str, name: str, color) -> str:
    lines = ['[gd_resource type="TileSet" load_steps=3 format=3]', "",
             f'[ext_resource type="Texture2D" path="{texture_res}" id="1_tex"]', "",
             '[sub_resource type="TileSetAtlasSource" id="TileSetAtlasSource_1"]',
             'texture = ExtResource("1_tex")', f"texture_region_size = Vector2i({tile}, {tile})"]
    for mk, (x, y) in sorted(coords.items(), key=lambda t: (t[1][1], t[1][0])):
        lines += [f"{x}:{y}/0 = 0", f"{x}:{y}/0/terrain_set = 0", f"{x}:{y}/0/terrain = 0"]
        for bit, gname in GODOT_BITS.items():
            if mk & bit:
                lines.append(f"{x}:{y}/0/terrains_peering_bit/{gname} = 0")
    r, g, b = (round(float(c), 3) for c in color)
    lines += ["", "[resource]", f"tile_size = Vector2i({tile}, {tile})",
              "terrain_set_0/mode = 0", f'terrain_set_0/terrain_0/name = "{name}"',
              f"terrain_set_0/terrain_0/color = Color({r}, {g}, {b}, 1)",
              'sources/0 = SubResource("TileSetAtlasSource_1")', ""]
    return "\n".join(lines)


def preview(coords: dict, sheet: Image.Image, tile: int, fill_xy, w: int = 20, h: int = 14,
            seed: int = 7) -> Image.Image:
    """Mapa aleatorio montado con el autotile, para comprobar que encaja."""
    rng = random.Random(seed)
    grid = [[rng.random() < 0.5 for _ in range(w)] for _ in range(h)]
    for _ in range(3):  # suaviza para que salgan manchas
        grid = [[sum(grid[(y + dy) % h][(x + dx) % w] for dy in (-1, 0, 1) for dx in (-1, 0, 1)) >= 5
                 for x in range(w)] for y in range(h)]
    img = Image.new("RGBA", (w * tile, h * tile))
    dirs = {N: (0, -1), NE: (1, -1), E: (1, 0), SE: (1, 1), S: (0, 1), SW: (-1, 1), W: (-1, 0), NW: (-1, -1)}
    for y in range(h):
        for x in range(w):
            if grid[y][x]:
                mk = 0
                for bit, (dx, dy) in dirs.items():
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and grid[ny][nx]:
                        mk |= bit
                cx, cy = coords[normalize(mk)]
            else:
                cx, cy = fill_xy
            img.paste(sheet.crop((cx * tile, cy * tile, (cx + 1) * tile, (cy + 1) * tile)), (x * tile, y * tile))
    return pixel.upscale(img, max(1, 256 // tile))


def texture_from_image(img: Image.Image, tile: int, colors: int = 8, palette=None) -> Image.Image:
    """Imagen generada -> textura repetible de 2x2 tiles en pixel art real."""
    seamless = pixel.make_seamless(img)
    small = pixel.resize_to(seamless, tile * 2)
    small = pixel.binarize_alpha(small)
    a = np.array(small)
    a[..., 3] = 255
    small = Image.fromarray(a, "RGBA")
    pal = palette if palette is not None else pixel.kmeans_palette(a[..., :3].reshape(-1, 3), colors)
    return pixel.map_to_palette(small, pal)
