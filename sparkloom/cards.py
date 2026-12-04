"""Compone barajas en pixel art: marco, número, palos y figuras.

Baraja española: oros, copas, espadas y bastos; 1-7 y sota (10), caballo (11), rey (12)
(con --con-8-9 también 8 y 9). Póker: corazones, diamantes, picas y tréboles; A-10, J, Q, K.

Arte necesario en art_dir:  <palo>.png (icono del palo)  y  <palo>_<rango>.png (figuras).
Lo que falte se dibuja como marcador, y `sparkloom cards --generate` lo genera con IA.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import pixel

DECKS = {
    "spanish": {
        "suits": {"oros": (214, 162, 38), "copas": (186, 48, 48), "espadas": (52, 86, 168), "bastos": (58, 128, 58)},
        "ranks": [1, 2, 3, 4, 5, 6, 7, 10, 11, 12],
        "extra": [8, 9],
        "figures": {10: "sota", 11: "caballo", 12: "rey"},
        "label": {},
        "suit_prompts": {"oros": "a single gold coin with an engraved sun", "copas": "a single golden chalice cup",
                         "espadas": "a single medieval sword pointing up", "bastos": "a single knotty wooden club"},
        "figure_prompts": {"sota": "young medieval page standing holding a {item}",
                           "caballo": "medieval knight riding a horse holding a {item}",
                           "rey": "bearded medieval king with crown holding a {item}"},
        "items": {"oros": "gold coin", "copas": "golden cup", "espadas": "sword", "bastos": "wooden club"},
    },
    "poker": {
        "suits": {"corazones": (196, 40, 52), "diamantes": (196, 40, 52), "picas": (30, 30, 40), "treboles": (30, 30, 40)},
        "ranks": list(range(1, 14)),
        "extra": [],
        "figures": {11: "jota", 12: "reina", 13: "rey"},
        "label": {1: "A", 11: "J", 12: "Q", 13: "K"},
        "suit_prompts": {"corazones": "a single red heart symbol", "diamantes": "a single red diamond symbol",
                         "picas": "a single black spade symbol", "treboles": "a single black club symbol"},
        "figure_prompts": {"jota": "young royal jack portrait holding a {item}", "reina": "royal queen portrait holding a {item}",
                           "rey": "royal king portrait holding a {item}"},
        "items": {"corazones": "rose", "diamantes": "jewel", "picas": "sword", "treboles": "scepter"},
    },
}

# Fuente 3x5 para números y letras de figura
FONT = {
    "0": ["111", "101", "101", "101", "111"], "1": ["010", "110", "010", "010", "111"],
    "2": ["111", "001", "111", "100", "111"], "3": ["111", "001", "111", "001", "111"],
    "4": ["101", "101", "111", "001", "001"], "5": ["111", "100", "111", "001", "111"],
    "6": ["111", "100", "111", "101", "111"], "7": ["111", "001", "010", "010", "010"],
    "8": ["111", "101", "111", "101", "111"], "9": ["111", "101", "111", "001", "111"],
    "A": ["010", "101", "111", "101", "101"], "J": ["001", "001", "001", "101", "111"],
    "Q": ["111", "101", "101", "111", "001"], "K": ["101", "110", "100", "110", "101"],
}

LAYOUT = {
    2: [(.5, .22), (.5, .78)], 3: [(.5, .18), (.5, .5), (.5, .82)],
    4: [(.3, .22), (.7, .22), (.3, .78), (.7, .78)],
    5: [(.3, .2), (.7, .2), (.5, .5), (.3, .8), (.7, .8)],
    6: [(.3, .18), (.7, .18), (.3, .5), (.7, .5), (.3, .82), (.7, .82)],
    7: [(.3, .16), (.7, .16), (.5, .33), (.3, .5), (.7, .5), (.3, .84), (.7, .84)],
    8: [(.3, .16), (.7, .16), (.5, .33), (.3, .5), (.7, .5), (.5, .67), (.3, .84), (.7, .84)],
    9: [(x, y) for y in (.18, .5, .82) for x in (.25, .5, .75)],
    10: [(.3, .14), (.7, .14), (.5, .27), (.3, .4), (.7, .4), (.3, .6), (.7, .6), (.5, .73), (.3, .86), (.7, .86)],
}

PAPER = (238, 228, 204)
INK = (34, 28, 30)


def draw_text(img: Image.Image, text: str, x: int, y: int, color):
    d = ImageDraw.Draw(img)
    for ch in text:
        g = FONT.get(ch)
        if not g:
            continue
        for r, row in enumerate(g):
            for c, bit in enumerate(row):
                if bit == "1":
                    d.point((x + c, y + r), fill=(*color, 255))
        x += 4


def fit(img: Image.Image, w: int, h: int) -> Image.Image:
    img = pixel.trim(img.convert("RGBA"))
    s = min(w / img.width, h / img.height)
    if s >= 2:
        f = int(s)
        return img.resize((img.width * f, img.height * f), Image.NEAREST)
    if s < 1:
        return img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.NEAREST)
    return img


def placeholder(letter: str, size: int, color) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([1, 1, size - 2, size - 2], fill=(*color, 255), outline=(*INK, 255))
    draw_text(im, letter, size // 2 - 1, size // 2 - 2, PAPER)
    return im


def frame(w: int, h: int, color) -> Image.Image:
    card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=max(2, w // 16), fill=(*PAPER, 255), outline=(*INK, 255))
    d.rectangle([2, 2, w - 3, h - 3], outline=(*color, 255))
    return card


def compose(deck: str, suit: str, rank: int, art_dir: Path | None, w: int, h: int) -> Image.Image:
    spec = DECKS[deck]
    color = spec["suits"][suit]
    card = frame(w, h, color)
    label = spec["label"].get(rank, str(rank))
    draw_text(card, label, 4, 4, color)
    corner = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw_text(corner, label, 4, 4, color)
    card.alpha_composite(corner.rotate(180))
    icon_path = art_dir / f"{suit}.png" if art_dir else None
    icon = Image.open(icon_path).convert("RGBA") if icon_path and icon_path.is_file() else placeholder(suit[0].upper(), 12, color)
    box_w, box_h = w - 12, h - 18
    ox, oy = 6, 9
    fig = spec["figures"].get(rank)
    if fig:
        art_path = art_dir / f"{suit}_{fig}.png" if art_dir else None
        art = (Image.open(art_path).convert("RGBA") if art_path and art_path.is_file()
               else placeholder(fig[0].upper(), 20, color))
        art = fit(art, box_w, box_h)
        card.alpha_composite(art, (ox + (box_w - art.width) // 2, oy + (box_h - art.height) // 2))
        small = fit(icon, max(6, w // 8), max(6, w // 8))
        card.alpha_composite(small, (w - small.width - 4, 4))
    elif rank == 1:
        big = fit(icon, int(box_w * 0.8), int(box_h * 0.6))
        card.alpha_composite(big, (ox + (box_w - big.width) // 2, oy + (box_h - big.height) // 2))
    else:
        pts = LAYOUT.get(rank) or LAYOUT[10]
        cell = max(6, int(min(box_w / 2.4, box_h / (4 if rank > 6 else 3.2))))
        sym = fit(icon, cell, cell)
        for px, py in pts:
            cx, cy = ox + int(px * box_w) - sym.width // 2, oy + int(py * box_h) - sym.height // 2
            card.alpha_composite(sym, (max(0, cx), max(0, cy)))
    return card


def back(deck: str, w: int, h: int) -> Image.Image:
    cols = list(DECKS[deck]["suits"].values())
    card = frame(w, h, cols[0])
    a = np.array(card)
    for y in range(4, h - 4):
        for x in range(4, w - 4):
            if a[y, x, 3]:
                c = cols[((x // 4) + (y // 4)) % 2 * 2 + ((x + y) // 8) % 2]
                a[y, x, :3] = c if (x + y) % 4 else INK
    return Image.fromarray(a, "RGBA")


def build(deck: str, art_dir: Path | None, out_dir: Path, w: int = 64, h: int = 96,
          with_8_9: bool = False) -> dict:
    spec = DECKS[deck]
    ranks = sorted(spec["ranks"] + (spec["extra"] if with_8_9 else []))
    out_dir.mkdir(parents=True, exist_ok=True)
    suits = list(spec["suits"])
    sheet = Image.new("RGBA", (w * len(ranks), h * (len(suits) + 1)), (0, 0, 0, 0))
    meta = {"deck": deck, "card": [w, h], "cards": {}}
    for r_i, suit in enumerate(suits):
        for c_i, rank in enumerate(ranks):
            card = compose(deck, suit, rank, art_dir, w, h)
            name = f"{suit}_{rank:02d}"
            card.save(out_dir / f"{name}.png")
            sheet.alpha_composite(card, (c_i * w, r_i * h))
            meta["cards"][name] = [c_i * w, r_i * h, w, h]
    bk = back(deck, w, h)
    bk.save(out_dir / "reverso.png")
    sheet.alpha_composite(bk, (0, len(suits) * h))
    meta["cards"]["reverso"] = [0, len(suits) * h, w, h]
    sheet_path = out_dir / "baraja_sheet.png"
    sheet.save(sheet_path)
    (out_dir / "baraja_sheet.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    prev = out_dir / "baraja_preview.png"
    pixel.upscale(sheet, 2).save(prev)
    return {"cards": len(meta["cards"]), "sheet": str(sheet_path), "json": str(out_dir / "baraja_sheet.json"),
            "preview": str(prev)}


def missing_art(deck: str, art_dir: Path) -> dict[str, str]:
    """Qué arte falta y con qué prompt generarlo: {archivo: prompt}."""
    spec = DECKS[deck]
    need = {}
    for suit in spec["suits"]:
        if not (art_dir / f"{suit}.png").is_file():
            need[f"{suit}.png"] = spec["suit_prompts"][suit]
        for fig in spec["figures"].values():
            if not (art_dir / f"{suit}_{fig}.png").is_file():
                need[f"{suit}_{fig}.png"] = spec["figure_prompts"][fig].format(item=spec["items"][suit])
    return need
