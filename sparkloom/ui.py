"""Kit de interfaz: paneles y botones escalables (9-slice), barras, casillas, ventanas de diálogo y cursor,
con la paleta y el estilo del juego, más fuentes bitmap y el tema para el motor.

Estilos: pixel (bordes duros, bisel de 1 px), redondeado (suave), scifi (esquinas cortadas), madera
(fantasía: marco con vetas), minimal (plano).
"""
from __future__ import annotations

import json
import string
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

STYLES = ("pixel", "redondeado", "scifi", "madera", "minimal")


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _shade(rgb, f: float):
    return tuple(int(max(0, min(255, v * f))) for v in rgb)


def theme_colors(palette: list[str] | None, base: str | None = None, accent: str | None = None) -> dict:
    """Elige fondo, borde, acento y texto de la paleta por luminosidad."""
    if base and accent:
        b, a = _hex(base), _hex(accent)
    elif palette and len(palette) >= 3:
        cols = sorted((_hex(c) for c in palette), key=lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])
        b = cols[max(1, len(cols) // 5)]
        sat = sorted(cols, key=lambda c: max(c) - min(c))
        a = sat[-1]
    else:
        b, a = (38, 36, 52), (224, 160, 48)
    lum = 0.2126 * b[0] + 0.7152 * b[1] + 0.0722 * b[2]
    text = (240, 236, 226) if lum < 128 else (24, 22, 30)
    return {"fondo": b, "borde": _shade(b, 0.45), "luz": _shade(b, 1.6), "acento": a, "texto": text}


def _panel(w: int, h: int, style: str, fill, border, light, inset=False, accent=None) -> Image.Image:
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if style == "redondeado":
        big = Image.new("RGBA", (w * 4, h * 4), (0, 0, 0, 0))
        bd = ImageDraw.Draw(big)
        bd.rounded_rectangle([0, 0, w * 4 - 1, h * 4 - 1], radius=24, fill=border)
        bd.rounded_rectangle([6, 6, w * 4 - 7, h * 4 - 7], radius=20, fill=fill)
        return big.resize((w, h), Image.Resampling.LANCZOS)
    if style == "scifi":
        c = 4
        pts = [(c, 0), (w - 1, 0), (w - 1, h - 1 - c), (w - 1 - c, h - 1), (0, h - 1), (0, c)]
        d.polygon(pts, fill=border)
        inner = [(c + 1, 1), (w - 2, 1), (w - 2, h - 2 - c), (w - 2 - c, h - 2), (1, h - 2), (1, c + 1)]
        d.polygon(inner, fill=fill)
        if accent:
            d.line([(c + 2, 2), (w // 2, 2)], fill=accent)
        return im
    d.rectangle([0, 0, w - 1, h - 1], fill=border)
    d.rectangle([1, 1, w - 2, h - 2], fill=fill)
    if style in ("pixel", "madera"):
        hi, lo = (light, _shade(fill, 0.7)) if not inset else (_shade(fill, 0.7), light)
        d.line([(2, 1), (w - 3, 1)], fill=hi)
        d.line([(1, 2), (1, h - 3)], fill=hi)
        d.line([(2, h - 2), (w - 3, h - 2)], fill=lo)
        d.line([(w - 2, 2), (w - 2, h - 3)], fill=lo)
        for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):   # esquinas redondeadas de 1 px
            im.putpixel((x, y), (0, 0, 0, 0))
    if style == "madera":
        rnd = np.random.default_rng(3)
        for y in range(3, h - 3, 3):
            x0 = int(rnd.integers(3, max(4, w // 3)))
            d.line([(x0, y), (min(w - 4, x0 + int(rnd.integers(4, max(5, w // 2)))), y)], fill=_shade(fill, 0.85))
    return im


def build(out: Path, style: str = "pixel", palette: list[str] | None = None, unit: int = 16,
          base: str | None = None, accent: str | None = None) -> dict:
    if style not in STYLES:
        raise SystemExit(f"Estilo desconocido: {style}. Opciones: {', '.join(STYLES)}")
    out.mkdir(parents=True, exist_ok=True)
    c = theme_colors(palette, base, accent)
    u = unit
    m = max(3, u // 4)            # margen del 9-slice
    parts: dict[str, dict] = {}

    def save(name, im, margin=m):
        p = out / f"{name}.png"
        im.save(p)
        parts[name] = {"archivo": p.name, "margen": margin, "tam": list(im.size)}

    f, b, li, a = c["fondo"], c["borde"], c["luz"], c["acento"]
    save("panel", _panel(u * 3, u * 3, style, f + (240,), b + (255,), li + (255,), accent=a))
    save("panel_oscuro", _panel(u * 3, u * 3, style, _shade(f, 0.6) + (235,), b + (255,), _shade(li, 0.7) + (255,)))
    save("dialogo", _panel(u * 4, u * 3, style, _shade(f, 0.9) + (245,), a + (255,), li + (255,), accent=a))
    btn = {"normal": (_shade(f, 1.25), False), "hover": (_shade(f, 1.5), False), "pulsado": (_shade(f, 0.9), True),
           "desactivado": (_shade(f, 0.8), False)}
    for state, (fill, inset) in btn.items():
        im = _panel(u * 3, u * 2, style, fill + (255,), (a if state == "hover" else b) + (255,), li + (255,),
                    inset=inset)
        if state == "desactivado":
            arr = np.array(im)
            g = arr[..., :3].mean(2, keepdims=True)
            arr[..., :3] = (arr[..., :3] * 0.3 + g * 0.7).astype(np.uint8)
            im = Image.fromarray(arr, "RGBA")
        save(f"boton_{state}", im)
    save("barra_fondo", _panel(u * 3, max(6, u // 2), style, _shade(f, 0.5) + (255,), b + (255,), _shade(f, 0.7) + (255,)),
         margin=max(2, m // 2))
    save("barra_relleno", _panel(u * 3, max(6, u // 2), "minimal" if style == "redondeado" else style, a + (255,),
                                 _shade(a, 0.6) + (255,), _shade(a, 1.3) + (255,)), margin=max(2, m // 2))
    save("casilla", _panel(u * 2, u * 2, style, _shade(f, 0.75) + (255,), b + (255,), _shade(f, 0.6) + (255,),
                           inset=True))
    save("casilla_sel", _panel(u * 2, u * 2, style, _shade(f, 0.85) + (255,), a + (255,), li + (255,), inset=True))
    # cursor (flecha) y marcador de selección
    cur = Image.new("RGBA", (u, u), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cur)
    pts = [(1, 1), (1, u - 3), (u // 3, u - u // 3), (u // 2, u - 2), (u // 2 + 2, u - 3), (u // 3 + 2, u // 2 + 2),
           (u - 3, u // 2 + 2)]
    cd.polygon(pts, fill=c["texto"] + (255,), outline=b + (255,))
    cur.save(out / "cursor.png")
    parts["cursor"] = {"archivo": "cursor.png", "margen": 0, "tam": [u, u]}
    meta = {"estilo": style, "unidad": u, "colores": {k: "#%02x%02x%02x" % v for k, v in c.items()}, "piezas": parts}
    (out / "ui.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def contrast(c1, c2) -> float:
    """Contraste WCAG entre dos colores."""
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    l1 = 0.2126 * lin(c1[0]) + 0.7152 * lin(c1[1]) + 0.0722 * lin(c1[2])
    l2 = 0.2126 * lin(c2[0]) + 0.7152 * lin(c2[1]) + 0.0722 * lin(c2[2])
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def preview(out: Path, meta: dict, font: Path | None = None, scale: int = 3) -> Path:
    u = meta["unidad"]
    W, H = u * 18, u * 13
    im = Image.new("RGBA", (W, H), (60, 70, 80, 255))
    P = lambda n: Image.open(out / meta["piezas"][n]["archivo"])  # noqa: E731
    panel = nine(P("panel"), meta["piezas"]["panel"]["margen"], u * 9, u * 8)
    im.alpha_composite(panel, (u // 2, u // 2))
    for i, st in enumerate(("normal", "hover", "pulsado", "desactivado")):
        im.alpha_composite(nine(P(f"boton_{st}"), meta["piezas"][f"boton_{st}"]["margen"], u * 5, u * 2),
                           (u, u + i * (u * 2 + 2)))
    bar_bg = nine(P("barra_fondo"), meta["piezas"]["barra_fondo"]["margen"], u * 7, P("barra_fondo").height)
    bar = nine(P("barra_relleno"), meta["piezas"]["barra_relleno"]["margen"], u * 4, P("barra_relleno").height)
    im.alpha_composite(bar_bg, (u * 10, u))
    im.alpha_composite(bar, (u * 10, u))
    for i in range(3):
        im.alpha_composite(P("casilla_sel" if i == 1 else "casilla"), (u * 10 + i * (u * 2 + 2), u * 3))
    im.alpha_composite(nine(P("dialogo"), meta["piezas"]["dialogo"]["margen"], u * 13, u * 3), (u * 2, u * 9 + u // 2))
    im.alpha_composite(P("cursor"), (u * 6, u * 2))
    if font and font.with_suffix(".png").is_file():
        draw_bitmap_text(im, font, "¡Hola! Pulsa A", (u * 2 + u // 2, u * 10 + 2), meta)
    path = out / "_preview.png"
    im.resize((W * scale, H * scale), Image.Resampling.NEAREST).save(path)
    return path


def nine(src: Image.Image, m: int, w: int, h: int) -> Image.Image:
    """Escala una pieza 9-slice a w x h (para la vista previa y motores sin 9-slice)."""
    sw, sh = src.size
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    xs = [(0, m, 0, m), (m, sw - m, m, w - m), (sw - m, sw, w - m, w)]
    ys = [(0, m, 0, m), (m, sh - m, m, h - m), (sh - m, sh, h - m, h)]
    for sx0, sx1, dx0, dx1 in xs:
        for sy0, sy1, dy0, dy1 in ys:
            if dx1 > dx0 and dy1 > dy0 and sx1 > sx0 and sy1 > sy0:
                out.paste(src.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0), Image.Resampling.NEAREST),
                          (dx0, dy0))
    return out


# ------------------------------------------------------------------ fuentes bitmap (BMFont)
CHARS = string.printable[:95] + "áéíóúüñÁÉÍÓÚÜÑ¿¡ºª€çÇàèìòùÀÈÌÒÙ·"


def find_font(name: str | None) -> Path:
    if name and Path(name).is_file():
        return Path(name)
    cands = [name] if name else []
    cands += ["DejaVuSans.ttf", "arial.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"]
    for c in cands:
        try:
            f = ImageFont.truetype(c, 12)
            return Path(f.path)
        except OSError:
            continue
    raise SystemExit("No encuentro la fuente: pasa la ruta de un .ttf (p. ej. una pixel font OFL de Google Fonts)")


def bitmap_font(ttf: Path, size: int, out_png: Path, color=(255, 255, 255), outline: tuple | None = (0, 0, 0),
                pixel: bool = True, name: str | None = None) -> dict:
    """Rasteriza una TTF a un atlas BMFont (.fnt de texto + .xml) que leen Godot, Phaser, PixiJS, LÖVE y MonoGame."""
    font = ImageFont.truetype(str(ttf), size)
    pad = 1 if outline else 0
    glyphs = []
    asc, desc = font.getmetrics()
    line_h = asc + desc + 2 * pad
    for ch in CHARS:
        bbox = font.getbbox(ch)
        w = max(1, bbox[2] - bbox[0]) + 2 * pad
        h = line_h
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).text((pad - bbox[0], pad), ch, font=font, fill=255)
        if pixel:
            mask = mask.point(lambda v: 255 if v > 110 else 0)
        if outline:
            m = np.array(mask) > 0
            grown = m.copy()
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                grown |= np.roll(np.roll(m, dy, 0), dx, 1)
            img.paste(outline + (255,), (0, 0), Image.fromarray((grown * 255).astype(np.uint8)))
        img.paste(color + (255,), (0, 0), mask)
        adv = int(font.getlength(ch)) + 2 * pad if ch != " " else max(2, size // 3)
        glyphs.append((ch, img, adv))
    cols = 16
    cw = max(g[1].width for g in glyphs) + 1
    rows = (len(glyphs) + cols - 1) // cols
    W, H = cw * cols, (line_h + 1) * rows
    atlas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lines = []
    for i, (ch, img, adv) in enumerate(glyphs):
        x, y = (i % cols) * cw, (i // cols) * (line_h + 1)
        atlas.alpha_composite(img, (x, y))
        lines.append((ord(ch), x, y, img.width, img.height, adv))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    atlas.save(out_png)
    face = name or ttf.stem
    head = (f'info face="{face}" size={size} bold=0 italic=0 charset="" unicode=1 stretchH=100 smooth={0 if pixel else 1} '
            f'aa=1 padding=0,0,0,0 spacing=1,1\ncommon lineHeight={line_h} base={asc + pad} scaleW={W} scaleH={H} pages=1 '
            f'packed=0\npage id=0 file="{out_png.name}"\nchars count={len(lines)}\n')
    body = "".join(f"char id={cid} x={x} y={y} width={w} height={h} xoffset=0 yoffset=0 xadvance={adv} page=0 chnl=15\n"
                   for cid, x, y, w, h, adv in lines)
    fnt = out_png.with_suffix(".fnt")
    fnt.write_text(head + body, encoding="utf-8")
    xml = ['<?xml version="1.0"?>', "<font>", f'<info face="{face}" size="{size}"/>',
           f'<common lineHeight="{line_h}" base="{asc + pad}" scaleW="{W}" scaleH="{H}" pages="1"/>',
           f'<pages><page id="0" file="{out_png.name}"/></pages>', f'<chars count="{len(lines)}">']
    xml += [f'<char id="{cid}" x="{x}" y="{y}" width="{w}" height="{h}" xoffset="0" yoffset="0" xadvance="{adv}" '
            f'page="0" chnl="15"/>' for cid, x, y, w, h, adv in lines]
    xml += ["</chars>", "</font>"]
    out_png.with_suffix(".xml").write_text("\n".join(xml), encoding="utf-8")
    return {"png": str(out_png), "fnt": str(fnt), "xml": str(out_png.with_suffix(".xml")), "glifos": len(lines),
            "alto_linea": line_h}


def draw_bitmap_text(im: Image.Image, fnt: Path, text: str, pos: tuple[int, int], meta: dict | None = None):
    atlas = Image.open(fnt.with_suffix(".png"))
    chars = {}
    for line in fnt.read_text(encoding="utf-8").splitlines():
        if line.startswith("char "):
            kv = dict(p.split("=") for p in line.split()[1:])
            chars[int(kv["id"])] = tuple(int(kv[k]) for k in ("x", "y", "width", "height", "xadvance"))
    x, y = pos
    for ch in text:
        g = chars.get(ord(ch))
        if not g:
            continue
        gx, gy, w, h, adv = g
        im.alpha_composite(atlas.crop((gx, gy, gx + w, gy + h)), (x, y))
        x += adv


# ------------------------------------------------------------------ temas por motor
def godot_theme(meta: dict, base_res: str, font_res: str | None = None) -> str:
    P = meta["piezas"]
    ext, subs, props = [], [], []
    n = 0

    def tex(name):
        nonlocal n
        n += 1
        ext.append(f'[ext_resource type="Texture2D" path="{base_res}/{P[name]["archivo"]}" id="{n}_t"]')
        return f'{n}_t'

    def box(name, tid):
        m = P[name]["margen"]
        sid = f"StyleBoxTexture_{name}"
        subs.append(f'[sub_resource type="StyleBoxTexture" id="{sid}"]\ntexture = ExtResource("{tid}")\n'
                    f"texture_margin_left = {m}\ntexture_margin_top = {m}\ntexture_margin_right = {m}\n"
                    f"texture_margin_bottom = {m}\ncontent_margin_left = {m + 2}\ncontent_margin_top = {m}\n"
                    f"content_margin_right = {m + 2}\ncontent_margin_bottom = {m}\naxis_stretch_horizontal = 1\n"
                    f"axis_stretch_vertical = 1\n")
        return sid

    mapping = {"Button/styles/normal": "boton_normal", "Button/styles/hover": "boton_hover",
               "Button/styles/pressed": "boton_pulsado", "Button/styles/disabled": "boton_desactivado",
               "Button/styles/focus": "boton_hover", "Panel/styles/panel": "panel",
               "PanelContainer/styles/panel": "panel", "PopupPanel/styles/panel": "panel_oscuro",
               "ProgressBar/styles/background": "barra_fondo", "ProgressBar/styles/fill": "barra_relleno",
               "TooltipPanel/styles/panel": "panel_oscuro", "LineEdit/styles/normal": "casilla",
               "LineEdit/styles/focus": "casilla_sel"}
    made = {}
    for prop, name in mapping.items():
        if name not in made:
            made[name] = box(name, tex(name))
        props.append(f'{prop} = SubResource("{made[name]}")')
    col = meta["colores"]["texto"].lstrip("#")
    r, g, b = (int(col[i:i + 2], 16) / 255 for i in (0, 2, 4))
    for k in ("Button/colors/font_color", "Label/colors/font_color", "LineEdit/colors/font_color"):
        props.append(f"{k} = Color({r:.3f}, {g:.3f}, {b:.3f}, 1)")
    if font_res:
        ext.append(f'[ext_resource type="FontFile" path="{font_res}" id="f_font"]')
        props.append('default_font = ExtResource("f_font")')
    head = f"[gd_resource type=\"Theme\" load_steps={len(ext) + len(subs) + 1} format=3]\n\n"
    return head + "\n".join(ext) + "\n\n" + "\n".join(subs) + "\n[resource]\n" + "\n".join(props) + "\n"


def css_theme(meta: dict, base_url: str, font_family: str | None = None) -> str:
    P = meta["piezas"]
    c = meta["colores"]

    def bi(name):
        m = P[name]["margen"]
        return (f"border-style: solid; border-width: {m}px; border-image: url('{base_url}/{P[name]['archivo']}') "
                f"{m} fill / {m}px stretch; image-rendering: pixelated;")
    font = f"font-family: '{font_family}', monospace;" if font_family else ""
    return f"""/* Sparkloom · tema de interfaz ({meta['estilo']}). Clases: .sparkloom-panel, .sparkloom-boton, .sparkloom-barra, .sparkloom-dialogo */
.sparkloom-panel {{ {bi('panel')} color: {c['texto']}; {font} }}
.sparkloom-dialogo {{ {bi('dialogo')} color: {c['texto']}; {font} }}
.sparkloom-boton {{ {bi('boton_normal')} color: {c['texto']}; background: none; cursor: pointer; {font} }}
.sparkloom-boton:hover, .sparkloom-boton:focus {{ {bi('boton_hover')} }}
.sparkloom-boton:active {{ {bi('boton_pulsado')} }}
.sparkloom-boton:disabled {{ {bi('boton_desactivado')} cursor: default; }}
.sparkloom-barra {{ {bi('barra_fondo')} }}
.sparkloom-barra > span {{ display: block; height: 100%; {bi('barra_relleno')} }}
"""
