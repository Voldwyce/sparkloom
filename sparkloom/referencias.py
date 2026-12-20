"""`sparkloom estilo referencias|comparar`: el estilo de un juego sacado de las referencias del usuario, no de un preset.

`referencias` mira las imágenes que el usuario ha elegido (capturas de juegos, arte, fotos) y saca lo que se puede
medir: la paleta común, la saturación, el brillo, el contraste y cuánto detalle tienen. Monta la lámina y deja un
`design/estilo.md` con esos datos y huecos para lo que solo decide el usuario: qué se coge de cada referencia, qué no
y qué hay que evitar. `comparar` mide un asset generado contra esas referencias para ver si se ha ido del estilo.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
LADO = 256                      # se mide sobre una copia pequeña: rápido y sin depender del tamaño original
INICIO, FIN = "<!-- sparkloom:medidas -->", "<!-- /sparkloom:medidas -->"
MEDIDAS = ("saturacion", "brillo", "contraste", "detalle")
NOMBRES = {"saturacion": "Saturación", "brillo": "Brillo", "contraste": "Contraste", "detalle": "Detalle (bordes)"}
# Puntos de partida para «Evitar»: lo que delata una imagen hecha con IA. El usuario quita, cambia o añade.
EVITAR = [
    "brillo de plástico y reflejos de estudio en todo",
    "el mismo nivel de detalle en todas partes (nada descansa la vista)",
    "fondos con bokeh o niebla genérica para tapar",
    "simetría perfecta y poses de catálogo",
    "texto, símbolos o manos deformes",
    "colores saturados al máximo sin una paleta que los ate",
]


def imagenes(carpeta: Path, sin: Path | None = None) -> list[Path]:
    if not carpeta.is_dir():
        return []
    return sorted(f for f in carpeta.iterdir()
                  if f.suffix.lower() in EXTS and (sin is None or f.resolve() != sin.resolve()))


def _rgb(f: Path) -> Image.Image:
    im = Image.open(f)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        fondo = Image.new("RGBA", im.size, (128, 128, 128, 255))
        im = Image.alpha_composite(fondo, im)
    im = im.convert("RGB")
    im.thumbnail((LADO, LADO))
    return im


def _opacos(f: Path) -> np.ndarray:
    """Píxeles visibles (sin los transparentes de un sprite), en pequeño: matriz N×3."""
    im = Image.open(f).convert("RGBA")
    im.thumbnail((LADO, LADO))
    a = np.asarray(im).reshape(-1, 4)
    return a[a[:, 3] > 127, :3].astype(float)


def medir(f: Path) -> dict:
    im = _rgb(f)
    rgb = np.asarray(im, dtype=float).reshape(-1, 3) / 255
    mx, mn = rgb.max(axis=1), rgb.min(axis=1)
    sat = np.where(mx > 0, (mx - mn) / np.where(mx > 0, mx, 1), 0)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722]) * 255
    contraste = float(lum.std()) / 128   # 0 plano .. ~1 muy contrastado
    bordes = np.asarray(im.convert("L").filter(ImageFilter.FIND_EDGES))
    return {"saturacion": round(float(sat.mean()), 3), "brillo": round(float(mx.mean()), 3),
            "contraste": round(min(contraste, 1.0), 3), "detalle": round(float((bordes > 40).mean()), 3)}


def paleta(fotos: list[Path], colores: int = 12) -> list[dict]:
    """Colores comunes a todas las referencias, con el peso de cada uno; de oscuro a claro."""
    tiras = [_rgb(f) for f in fotos]
    alto = max(t.height for t in tiras)
    junta = Image.new("RGB", (sum(t.width for t in tiras), alto), (0, 0, 0))
    x = 0
    usado = 0
    for t in tiras:
        junta.paste(t, (x, 0))
        x += t.width
        usado += t.width * t.height
    q = junta.quantize(colors=colores, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    cuenta = np.zeros(256, dtype=np.int64)
    x = 0
    for t in tiras:   # solo la parte con imagen (no el relleno negro de la tira)
        cuenta += np.bincount(np.asarray(q.crop((x, 0, x + t.width, t.height))).ravel(), minlength=256)
        x += t.width
    out = []
    for i in np.nonzero(cuenta)[0]:
        c = int(cuenta[i])
        r, g, b = pal[3 * i: 3 * i + 3]
        out.append({"hex": f"#{r:02x}{g:02x}{b:02x}", "peso": round(c / usado, 3), "_lum": 0.2126 * r + 0.7152 * g + 0.0722 * b})
    out.sort(key=lambda c: c.pop("_lum"))
    return [c for c in out if c["peso"] >= 0.005]


def analizar(fotos: list[Path], colores: int = 12) -> dict:
    medidas = {f.name: medir(f) for f in fotos}
    rango = {k: [min(m[k] for m in medidas.values()), max(m[k] for m in medidas.values())] for k in MEDIDAS}
    return {"referencias": medidas, "rango": rango, "paleta": paleta(fotos, colores)}


def _bloque_medidas(datos: dict, lamina: str | None) -> str:
    lineas = [INICIO, "", "## Lo que se mide de las referencias", "",
              "Lo escribe `sparkloom estilo referencias`; si cambias las imágenes, vuelve a lanzarlo (solo reescribe este bloque).", ""]
    if lamina:
        lineas += [f"Lámina: `{lamina}`", ""]
    lineas += ["**Paleta común** (de oscuro a claro, con su peso):", "",
               " ".join(f"`{c['hex']}` {round(c['peso'] * 100)}%" for c in datos["paleta"]), "",
               "| Medida | Rango en las referencias |", "|---|---|"]
    lineas += [f"| {NOMBRES[k]} | {datos['rango'][k][0]} – {datos['rango'][k][1]} |" for k in MEDIDAS]
    lineas += ["", FIN]
    return "\n".join(lineas)


def plantilla_estilo(fotos: list[Path], datos: dict, lamina: str | None) -> str:
    refs = "\n".join(f"- **{f.name}**: se coge … / no se coge …" for f in fotos)
    evitar = "\n".join(f"- {e}" for e in EVITAR)
    return f"""# Estilo del juego

Sale de las referencias que ha elegido el usuario, no de un preset. Lo que pone aquí manda sobre los valores por
defecto de Sparkloom y de sus skills. Lo de «se coge / no se coge» y «Evitar» lo decide el usuario: Claude pregunta
y apunta sus palabras.

## En una frase

…

## Referencias

{refs}

## Evitar

Puntos de partida (lo que suele delatar a la IA). El usuario quita, cambia o añade:

{evitar}

## Para los prompts

- concept (3D e ilustración, en inglés): …
- pixel: …
- audio: …
- music: …

{_bloque_medidas(datos, lamina)}
"""


def escribir(md: Path, fotos: list[Path], datos: dict, lamina: str | None) -> str:
    """Crea design/estilo.md, o si ya existe solo rehace el bloque de medidas (lo del usuario no se toca)."""
    md.parent.mkdir(parents=True, exist_ok=True)
    if not md.is_file():
        md.write_text(plantilla_estilo(fotos, datos, lamina), encoding="utf-8")
        return "creado"
    texto = md.read_text(encoding="utf-8")
    bloque = _bloque_medidas(datos, lamina)
    if INICIO in texto and FIN in texto:
        antes, resto = texto.split(INICIO, 1)
        texto = antes + bloque + resto.split(FIN, 1)[1]
    else:
        texto = texto.rstrip("\n") + "\n\n" + bloque + "\n"
    md.write_text(texto, encoding="utf-8")
    return "medidas actualizadas"


def comparar(asset: Path, datos: dict, umbral: float = 48.0) -> dict:
    """Cuánto del asset cae cerca de la paleta de las referencias y qué medidas se salen de su rango."""
    pal = np.array([[int(c["hex"][i:i + 2], 16) for i in (1, 3, 5)] for c in datos["paleta"]], dtype=float)
    px = _opacos(asset)
    if not len(px) or not len(pal):
        raise SystemExit(f"{asset}: no tiene píxeles visibles o no hay paleta de referencia")
    cerca = np.sqrt(((px[:, None, :] - pal[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
    dentro = float((cerca <= umbral).mean())
    m = medir(asset)
    margen = 0.1   # algo de holgura: las referencias no cubren todos los casos
    fuera = {}
    for k in MEDIDAS:
        lo, hi = datos["rango"][k]
        if m[k] < lo - margen:
            fuera[k] = f"{m[k]} (por debajo de {lo})"
        elif m[k] > hi + margen:
            fuera[k] = f"{m[k]} (por encima de {hi})"
    en_paleta = round(dentro, 3)
    return {"asset": str(asset), "en_paleta": en_paleta, "medidas": m, "fuera_de_rango": fuera,
            "encaja": en_paleta >= 0.6 and not fuera}


def guardar(datos: dict, f: Path) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def cargar(f: Path) -> dict:
    if not f.is_file():
        raise SystemExit(f"No encuentro {f}: lanza antes `sparkloom estilo referencias <carpeta>`")
    return json.loads(f.read_text(encoding="utf-8"))
