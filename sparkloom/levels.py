"""Niveles generados: mazmorras (salas y pasillos), cuevas, islas/mundo y plataformas, con comprobación de
que se pueden completar (camino del inicio a la salida), entidades colocadas y exportación a Tiled (.tmj
con el tileset de Sparkloom y autotile ya resuelto), JSON para cualquier motor y cargadores para Godot y web.

Rejilla: 1 = terreno A (suelo/hierba/roca según el tipo), 0 = terreno B (vacío/pared/agua).
"""
from __future__ import annotations

import json
import random
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

from . import tileset as ts

KINDS = {"mazmorra": "salas unidas por pasillos (vista cenital)", "cueva": "cueva orgánica (autómata celular)",
         "islas": "islas o regiones sobre agua (ruido)", "plataformas": "nivel lateral con saltos alcanzables"}


# ------------------------------------------------------------------ generadores
def dungeon(w: int, h: int, rnd: random.Random, rooms: int = 10) -> tuple[np.ndarray, list]:
    g = np.zeros((h, w), np.uint8)
    placed = []
    for _ in range(rooms * 20):
        if len(placed) >= rooms:
            break
        rw, rh = rnd.randint(4, max(5, w // 5)), rnd.randint(4, max(5, h // 5))
        x, y = rnd.randint(1, w - rw - 2), rnd.randint(1, h - rh - 2)
        if any(x < px + pw + 1 and px < x + rw + 1 and y < py + ph + 1 and py < y + rh + 1 for px, py, pw, ph in placed):
            continue
        g[y:y + rh, x:x + rw] = 1
        placed.append((x, y, rw, rh))
    centers = [(x + rw // 2, y + rh // 2) for x, y, rw, rh in placed]
    order = sorted(range(len(centers)), key=lambda i: centers[i][0])
    for a, b in zip(order, order[1:]):        # pasillos en L entre salas consecutivas
        (x1, y1), (x2, y2) = centers[a], centers[b]
        if rnd.random() < 0.5:
            g[y1, min(x1, x2):max(x1, x2) + 1] = 1
            g[min(y1, y2):max(y1, y2) + 1, x2] = 1
        else:
            g[min(y1, y2):max(y1, y2) + 1, x1] = 1
            g[y2, min(x1, x2):max(x1, x2) + 1] = 1
    return g, placed


def cave(w: int, h: int, rnd: random.Random, fill: float = 0.47, steps: int = 5) -> np.ndarray:
    nrnd = np.random.default_rng(rnd.randint(0, 2 ** 31))
    g = (nrnd.random((h, w)) > fill).astype(np.uint8)
    g[0, :] = g[-1, :] = g[:, 0] = g[:, -1] = 0
    for _ in range(steps):
        p = np.pad(g, 1)
        n = sum(p[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)) - g
        g = ((n >= 5) | ((g == 1) & (n >= 4))).astype(np.uint8)
        g[0, :] = g[-1, :] = g[:, 0] = g[:, -1] = 0
    return keep_largest(g)


def islands(w: int, h: int, rnd: random.Random, level: float = 0.55) -> np.ndarray:
    nrnd = np.random.default_rng(rnd.randint(0, 2 ** 31))
    acc = np.zeros((h, w))
    for octave, amp in ((4, 1.0), (8, 0.5), (16, 0.25)):
        small = nrnd.random((octave + 1, octave + 1))
        img = Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.Resampling.BICUBIC)
        acc += np.asarray(img, np.float32) / 255 * amp
    acc /= 1.75
    yy, xx = np.mgrid[0:h, 0:w]
    falloff = 1 - np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) ** 2 * 0.6
    return (acc * falloff > level * 0.75).astype(np.uint8)


def platformer(w: int, h: int, rnd: random.Random, max_gap: int = 3, max_rise: int = 2) -> np.ndarray:
    """Suelo con huecos y plataformas que se pueden saltar (huecos <= max_gap, subidas <= max_rise)."""
    g = np.zeros((h, w), np.uint8)
    ground = h - 3
    x = 0
    while x < w:
        seg = rnd.randint(4, 9)
        g[ground:, x:x + seg] = 1
        if rnd.random() < 0.5 and x + seg < w - 6:       # plataforma flotante
            px, py = x + rnd.randint(1, max(1, seg - 2)), ground - rnd.randint(2, max_rise + 1)
            g[py, px:px + rnd.randint(2, 4)] = 1
        x += seg
        if x < w - 6:
            x += rnd.randint(1, max_gap)
            ground = int(np.clip(ground + rnd.randint(-max_rise, max_rise), h // 2, h - 2))
    g[ground:, -6:] = 1
    return g


def keep_largest(g: np.ndarray) -> np.ndarray:
    seen = np.zeros_like(g, bool)
    best: list = []
    h, w = g.shape
    for y in range(h):
        for x in range(w):
            if g[y, x] and not seen[y, x]:
                comp, q = [], deque([(y, x)])
                seen[y, x] = True
                while q:
                    cy, cx = q.popleft()
                    comp.append((cy, cx))
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and g[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            q.append((ny, nx))
                if len(comp) > len(best):
                    best = comp
    out = np.zeros_like(g)
    for y, x in best:
        out[y, x] = 1
    return out


# ------------------------------------------------------------------ comprobación de recorrido
def reachable_topdown(g: np.ndarray, start) -> np.ndarray:
    h, w = g.shape
    seen = np.zeros_like(g, bool)
    q = deque([start])
    seen[start[1], start[0]] = True
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and g[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True
                q.append((nx, ny))
    return seen


def standable(g: np.ndarray) -> list[tuple[int, int]]:
    h, w = g.shape
    return [(x, y) for y in range(h - 1) for x in range(w) if not g[y, x] and g[y + 1, x]]


def reachable_platformer(g: np.ndarray, start, jump_h: int = 3, jump_w: int = 4) -> set:
    """Saltos aproximados: desde una celda de pie llega a otra subiendo <= jump_h y avanzando <= jump_w,
    o cayendo; el espacio por encima del salto tiene que estar libre."""
    st = set(standable(g))
    seen, q = {start}, deque([start])
    while q:
        x, y = q.popleft()
        for nx, ny in st:
            if (nx, ny) in seen or abs(nx - x) > jump_w + (y < ny) * 2 or y - ny > jump_h:
                continue
            top = min(y, ny) - 1
            lo, hi = sorted((x, nx))
            if top >= 0 and g[max(0, top):max(y, ny) + 1, lo:hi + 1][:-1].any() and ny < y:
                continue
            seen.add((nx, ny))
            q.append((nx, ny))
    return seen


# ------------------------------------------------------------------ entidades
def place_entities(g: np.ndarray, kind: str, rnd: random.Random, enemies: int, items: int, rooms=None) -> dict:
    if kind == "plataformas":
        spots = standable(g)
        start = min(spots, key=lambda p: (p[0], -p[1]))
        exit_ = max(spots, key=lambda p: (p[0], -p[1]))
        free = [p for p in spots if abs(p[0] - start[0]) > 5 and p != exit_]
    else:
        cells = [(x, y) for y, x in zip(*np.nonzero(g))]
        if rooms:
            r0, r1 = rooms[0], max(rooms, key=lambda r: abs(r[0] - rooms[0][0]) + abs(r[1] - rooms[0][1]))
            start = (r0[0] + r0[2] // 2, r0[1] + r0[3] // 2)
            exit_ = (r1[0] + r1[2] // 2, r1[1] + r1[3] // 2)
        else:
            start = cells[0]
            seen = reachable_topdown(g, start)
            dist = {}
            q = deque([start])
            dist[start] = 0
            while q:
                x, y = q.popleft()
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    n = (x + dx, y + dy)
                    if n not in dist and 0 <= n[0] < g.shape[1] and 0 <= n[1] < g.shape[0] and g[n[1], n[0]]:
                        dist[n] = dist[(x, y)] + 1
                        q.append(n)
            exit_ = max(dist, key=dist.get)
            _ = seen
        free = [c for c in cells if abs(c[0] - start[0]) + abs(c[1] - start[1]) > 6 and c != exit_]
    rnd.shuffle(free)
    start, exit_ = (int(start[0]), int(start[1])), (int(exit_[0]), int(exit_[1]))
    ents = [{"tipo": "inicio", "x": start[0], "y": start[1]}, {"tipo": "salida", "x": exit_[0], "y": exit_[1]}]
    ents += [{"tipo": "enemigo", "x": int(x), "y": int(y)} for x, y in free[:enemies]]
    ents += [{"tipo": "objeto", "x": int(x), "y": int(y)} for x, y in free[enemies:enemies + items]]
    return {"entidades": ents, "inicio": start, "salida": exit_}


def generate(kind: str, w: int, h: int, seed: int, enemies: int = 6, items: int = 6, tries: int = 20) -> dict:
    if kind not in KINDS:
        raise SystemExit(f"Tipo de nivel desconocido: {kind}. Opciones: {', '.join(KINDS)}")
    for attempt in range(tries):
        rnd = random.Random(seed + attempt)
        rooms = None
        if kind == "mazmorra":
            g, rooms = dungeon(w, h, rnd)
        elif kind == "cueva":
            g = cave(w, h, rnd)
        elif kind == "islas":
            g = keep_largest(islands(w, h, rnd))
        else:
            g = platformer(w, h, rnd)
        if g.sum() < 20:
            continue
        ent = place_entities(g, kind, rnd, enemies, items, rooms)
        if kind == "plataformas":
            ok = tuple(ent["salida"]) in reachable_platformer(g, tuple(ent["inicio"]))
        else:
            ok = bool(reachable_topdown(g, tuple(ent["inicio"]))[ent["salida"][1], ent["salida"][0]])
        if ok:
            return {"tipo": kind, "ancho": w, "alto": h, "semilla": seed + attempt, "rejilla": g.tolist(),
                    "entidades": ent["entidades"], "completable": True, "intentos": attempt + 1}
    raise SystemExit(f"No salió un nivel completable en {tries} intentos: prueba otro tamaño o semilla")


# ------------------------------------------------------------------ autotile y exportación
def masks(g: np.ndarray) -> np.ndarray:
    """Máscara de vecinos (bits de tileset.py) para cada celda de terreno A."""
    h, w = g.shape
    p = np.pad(g, 1)
    out = np.zeros((h, w), np.int32)
    dirs = {ts.N: (-1, 0), ts.NE: (-1, 1), ts.E: (0, 1), ts.SE: (1, 1), ts.S: (1, 0), ts.SW: (1, -1),
            ts.W: (0, -1), ts.NW: (-1, -1)}
    for bit, (dy, dx) in dirs.items():
        out |= np.where(p[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx] == 1, bit, 0)
    vec = np.vectorize(ts.normalize)
    return np.where(g == 1, vec(out), -1)


def tile_ids(g: np.ndarray, tileset_meta: dict) -> np.ndarray:
    """Índice de pieza (0 = primera del atlas) para cada celda según el tileset de Sparkloom."""
    cols = tileset_meta["cols"]
    by_mask = {t["mask"]: t["y"] * cols + t["x"] for t in tileset_meta["tiles"] if not t.get("fill_b")}
    fill = next(t["y"] * cols + t["x"] for t in tileset_meta["tiles"] if t.get("fill_b"))
    mk = masks(g)
    out = np.full(g.shape, fill, np.int32)
    for (y, x), m in np.ndenumerate(mk):
        if m >= 0:
            out[y, x] = by_mask.get(int(m), by_mask.get(255, fill))
    return out


def tiled_map(level: dict, tileset_png: Path, tileset_meta: dict, name: str) -> dict:
    """Mapa de Tiled en JSON (.tmj) con el tileset incrustado (Phaser lo exige así) y capa de objetos."""
    g = np.array(level["rejilla"], np.uint8)
    t = tileset_meta["tile"]
    w_img, h_img = Image.open(tileset_png).size
    ids = tile_ids(g, tileset_meta) + 1        # gid 0 = vacío en Tiled
    objs = [{"id": i + 1, "name": e["tipo"], "type": e["tipo"], "x": e["x"] * t + t / 2, "y": e["y"] * t + t / 2,
             "width": 0, "height": 0, "point": True, "rotation": 0, "visible": True}
            for i, e in enumerate(level["entidades"])]
    return {"type": "map", "version": "1.10", "tiledversion": "1.11.0", "orientation": "orthogonal",
            "renderorder": "right-down", "width": level["ancho"], "height": level["alto"], "tilewidth": t,
            "tileheight": t, "infinite": False, "nextlayerid": 3, "nextobjectid": len(objs) + 1,
            "layers": [{"id": 1, "name": "terreno", "type": "tilelayer", "width": level["ancho"],
                        "height": level["alto"], "x": 0, "y": 0, "opacity": 1, "visible": True,
                        "data": [int(v) for v in ids.reshape(-1)]},
                       {"id": 2, "name": "entidades", "type": "objectgroup", "objects": objs, "x": 0, "y": 0,
                        "opacity": 1, "visible": True, "draworder": "topdown"}],
            "tilesets": [{"firstgid": 1, "name": name, "image": tileset_png.name, "imagewidth": w_img,
                          "imageheight": h_img, "tilewidth": t, "tileheight": t, "columns": w_img // t,
                          "tilecount": (w_img // t) * (h_img // t), "margin": 0, "spacing": 0}]}


COLORS = {"inicio": (80, 220, 120), "salida": (250, 220, 60), "enemigo": (230, 70, 70), "objeto": (90, 170, 250)}


def preview(level: dict, out: Path, tileset_png: Path | None = None, tileset_meta: dict | None = None,
            cell: int = 8) -> Path:
    g = np.array(level["rejilla"], np.uint8)
    h, w = g.shape
    if tileset_png and tileset_meta:
        t = tileset_meta["tile"]
        sheet = Image.open(tileset_png).convert("RGBA")
        cols = sheet.width // t
        ids = tile_ids(g, tileset_meta)
        im = Image.new("RGBA", (w * t, h * t))
        for (y, x), tid in np.ndenumerate(ids):
            im.paste(sheet.crop(((tid % cols) * t, (tid // cols) * t, (tid % cols + 1) * t, (tid // cols + 1) * t)),
                     (x * t, y * t))
        cell = t
    else:
        rgb = np.where(g[..., None] == 1, np.array([110, 150, 90], np.uint8), np.array([30, 32, 40], np.uint8))
        im = Image.fromarray(np.kron(rgb, np.ones((cell, cell, 1), np.uint8)).astype(np.uint8)).convert("RGBA")
    px = im.load()
    for e in level["entidades"]:
        cx, cy = e["x"] * cell + cell // 2, e["y"] * cell + cell // 2
        r = max(1, cell // 3)
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if 0 <= cx + dx < im.width and 0 <= cy + dy < im.height and dx * dx + dy * dy <= r * r:
                    px[cx + dx, cy + dy] = COLORS[e["tipo"]] + (255,)
    scale = max(1, 960 // im.width)
    im.resize((im.width * scale, im.height * scale), Image.Resampling.NEAREST).save(out)
    return out


def save(level: dict, out_dir: Path, name: str, tileset_png: Path | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    res = {}
    jf = out_dir / f"{name}.json"
    jf.write_text(json.dumps(level), encoding="utf-8")
    res["json"] = str(jf)
    meta = None
    if tileset_png:
        meta = json.loads(tileset_png.with_suffix(".json").read_text(encoding="utf-8"))
        tmj = out_dir / f"{name}.tmj"
        if tileset_png.parent != out_dir:
            import shutil
            shutil.copy2(tileset_png, out_dir / tileset_png.name)
        tmj.write_text(json.dumps(tiled_map(level, tileset_png, meta, name)), encoding="utf-8")
        res["tiled"] = str(tmj)
    res["preview"] = str(preview(level, out_dir / f"{name}_preview.png", tileset_png, meta))
    return res
