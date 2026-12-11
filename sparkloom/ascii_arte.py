"""Arte ASCII de color: imagen, carpeta de fotogramas o vídeo -> rejilla de celdas (letra + color + fondo + brillo).

Cómo elige la letra: cada celda de la imagen se compara con el dibujo real de cada letra de la fuente (su forma a
resolución de celda), así sale a la vez la densidad y la dirección del borde (`/ \\ | _ -`). `metodo="rampa"` usa solo la
densidad (rampa clásica), como los conversores sencillos. Modos:
- `letras`: letras de color sobre oscuro (personajes, efectos), con brillo desenfocado debajo de lo más claro.
- `fondo`: color de fondo por celda + letra de textura encima (escenarios; legible y sólido).

Salida para el motor: dos hojas PNG de datos (glifos: RGB = color de la letra, A = índice en `charset`; fondo: RGB =
color de fondo, A = brillo) y un JSON con columnas, filas, fotogramas y fps. Más vistas previas para revisar."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

ASCII = "".join(chr(c) for c in range(32, 127))
BLOQUES = "░▒▓█▀▄▌▐"
RAMPA = " .:-=+*#%@"
# Pocas letras, como los buenos ejemplos: rampa de densidad + bordes + algo de textura. Se lee limpio, sin «muro de texto».
LIMPIO = r" .,:;-=+*#%@/\|_()<>^v~'itlfrjcxoLCG08"
JUEGOS = {"limpio": LIMPIO, "completo": ASCII, "rampa": RAMPA}
# Dentro del cuerpo (zonas planas) solo letras de rampa: así el relleno no es ruido y los bordes destacan.
CUERPO = " .:-=+*#%@"

# Perfiles con nombre = «Estilo gráfico» del juego (Limpio · Color · Detalle; decidido por el usuario el 2026-12-10). Todos ocupan el mismo ancho en pantalla (`ancho_px`): cambia el tamaño
# de letra (`vista`, px por celda), y con él las columnas; el encuadre, los fotogramas y los tiempos son los mismos.
BASE = {"vista": (10, 20), "charset": LIMPIO, "saturacion": 1.5, "gamma": 0.75, "vivo": 0.0, "umbral_brillo": 0.72,
        "piso": 0.45, "umbral_forma": 0.3, "estabilidad": 0.12, "realce": 0.6, "fuerza_paleta": 0.5, "brillo": 0.35}
PERFILES = {
    "limpio": {"vista": (7, 14), "charset": r" .:=#@/\|_", "piso": 0.3, "gamma": 0.6, "realce": 1.0,
             "umbral_forma": 0.45, "saturacion": 1.3, "brillo": 0.15, "umbral_brillo": 0.85, "vivo": 0.0,
             "estabilidad": 0.3, "fuerza_paleta": 0.2},
    "color": {"vista": (6, 12), "charset": " .:;itl1fLCG08@", "piso": 0.2, "umbral_forma": 0.3, "realce": 0.8,
              "saturacion": 2.4, "gamma": 0.7, "brillo": 0.45, "umbral_brillo": 0.72, "vivo": 0.1,
              "fuerza_paleta": 0.4},
    "detalle": {"vista": (5, 10), "charset": ASCII, "piso": 0.15, "gamma": 0.6, "umbral_forma": 0.0, "realce": 0.5,
             "saturacion": 1.8, "brillo": 0.45, "umbral_brillo": 0.7, "vivo": 0.04, "fuerza_paleta": 0.2},
}
ALIAS = {"bajo": "limpio", "medio": "color", "alto": "detalle"}   # nombres de antes
ANCHO_PX = 960


def opciones(perfil: str | None = None, ancho_px: int = ANCHO_PX, **cambios) -> dict:
    """Opciones de un perfil (o las de base) con `cambios` encima (los que no sean None). Incluye `cols`, `vista` y
    `brillo`; lo demás va tal cual a `convertir`."""
    perfil = ALIAS.get(perfil, perfil)
    if perfil and perfil not in PERFILES:
        raise ValueError(f"perfil: {', '.join(PERFILES)}")
    o = {**BASE, **(PERFILES[perfil] if perfil else {})}
    o.update({k: v for k, v in cambios.items() if v is not None})
    if "cols" not in o or o["cols"] is None:
        o["cols"] = max(8, int(ancho_px // o["vista"][0])) if perfil else 120
    return o
FONDO = (7, 7, 10)
FUENTES = ["C:/Windows/Fonts/CascadiaMono.ttf", "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/cour.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/System/Library/Fonts/Menlo.ttc"]
IMAGENES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEOS = {".mp4", ".webm", ".mov", ".mkv", ".avi", ".gif"}


# ---------- fuente y glifos ----------

def buscar_fuente(ruta: str | None = None) -> str | None:
    if ruta:
        if not Path(ruta).is_file():
            raise FileNotFoundError(f"No existe la fuente {ruta}")
        return ruta
    return next((f for f in FUENTES if Path(f).is_file()), None)


def mascaras(charset: str, cw: int, ch: int, fuente: str | None = None) -> np.ndarray:
    """(n, ch, cw) en [0, 1]: cuánto tapa cada letra cada píxel de la celda."""
    ruta = buscar_fuente(fuente)
    tam = max(4, int(min(ch * 0.92, cw / 0.6)))
    font = ImageFont.truetype(ruta, tam) if ruta else ImageFont.load_default(tam)
    out = np.zeros((len(charset), ch, cw), np.float32)
    for i, c in enumerate(charset):
        if c == " ":
            continue
        im = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(im).text((cw / 2, ch / 2), c, fill=255, font=font, anchor="mm")
        out[i] = np.asarray(im, np.float32) / 255.0
    return out


# ---------- entrada ----------

def cargar_fotogramas(entrada: Path, fps: float = 12, max_fotogramas: int = 0) -> tuple[list[Image.Image], float]:
    """Imagen, carpeta de imágenes (orden alfabético) o vídeo/GIF (con ffmpeg)."""
    entrada = Path(entrada)
    tmp = None
    try:
        if entrada.is_dir():
            rutas = sorted(p for p in entrada.iterdir() if p.suffix.lower() in IMAGENES)
        elif entrada.suffix.lower() in VIDEOS:
            if not shutil.which("ffmpeg"):
                raise RuntimeError("Hace falta ffmpeg para leer vídeos")
            tmp = Path(tempfile.mkdtemp(prefix="sparkloom_ascii_"))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(entrada), "-vf", f"fps={fps}",
                            str(tmp / "f_%05d.png")], check=True)
            rutas = sorted(tmp.glob("f_*.png"))
        elif entrada.suffix.lower() in IMAGENES:
            rutas = [entrada]
        else:
            raise ValueError(f"No sé leer {entrada}: usa una imagen, una carpeta de fotogramas o un vídeo")
        if not rutas:
            raise ValueError(f"No hay fotogramas en {entrada}")
        if max_fotogramas:
            rutas = rutas[:max_fotogramas]
        fotos = []
        for p in rutas:
            with Image.open(p) as im:
                fotos.append(im.convert("RGBA"))
        return fotos, fps
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def animaciones_en(carpeta: Path) -> dict[str, Path]:
    """Si la carpeta no tiene imágenes sueltas pero sí subcarpetas con fotogramas: {animación: carpeta}."""
    carpeta = Path(carpeta)
    if not carpeta.is_dir() or any(p.suffix.lower() in IMAGENES for p in carpeta.iterdir() if p.is_file()):
        return {}
    return {d.name: d for d in sorted(carpeta.iterdir())
            if d.is_dir() and any(p.suffix.lower() in IMAGENES for p in d.iterdir())}


def convertir_animaciones(anims: dict[str, list[Image.Image]], **kw) -> dict[str, dict]:
    """Varias animaciones de un personaje con el mismo recorte, rejilla y niveles (no cambia de tamaño ni de luz)."""
    nombres = list(anims)
    todos = [f for k in nombres for f in anims[k]]
    rej = convertir(todos, **kw)
    out, i = {}, 0
    for k in nombres:
        n = len(anims[k])
        out[k] = {**rej, **{c: rej[c][i:i + n] for c in ("idx", "fg", "bg", "brillo")}}
        i += n
    return out


def recortar(fotogramas: list[Image.Image], margen: float = 0.04) -> list[Image.Image]:
    """Recorta todos los fotogramas a la caja común de lo que no es transparente (la animación no baila)."""
    caja = None
    for f in fotogramas:
        b = f.getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox()
        if b:
            caja = b if caja is None else (min(caja[0], b[0]), min(caja[1], b[1]), max(caja[2], b[2]),
                                           max(caja[3], b[3]))
    if not caja:
        return fotogramas
    w, h = fotogramas[0].size
    m = int(max(caja[2] - caja[0], caja[3] - caja[1]) * margen)
    caja = (max(0, caja[0] - m), max(0, caja[1] - m), min(w, caja[2] + m), min(h, caja[3] + m))
    return [f.crop(caja) for f in fotogramas]


def _a_rejilla(im: Image.Image, cols: int, rows: int, mw: int, mh: int) -> tuple[np.ndarray, np.ndarray]:
    """RGB premultiplicado por alfa en [0,1] y alfa, a (rows*mh, cols*mw)."""
    im = im.convert("RGBA").resize((cols * mw, rows * mh), Image.LANCZOS)
    a = np.asarray(im, np.float32) / 255.0
    return a[..., :3] * a[..., 3:4], a[..., 3]


def filas_para(im: Image.Image, cols: int, aspecto_celda: float) -> int:
    """aspecto_celda = alto/ancho de la celda en pantalla (2 para 6x12)."""
    return max(1, round(cols * im.height / im.width / aspecto_celda))


# ---------- conversión ----------

def _niveles(lums: list[np.ndarray], alfas: list[np.ndarray]) -> tuple[float, float]:
    vals = np.concatenate([l[a > 0.5].ravel() for l, a in zip(lums, alfas)] or [np.zeros(1)])
    if vals.size < 16:
        vals = np.concatenate([l.ravel() for l in lums])
    lo, hi = np.percentile(vals, [1, 98])
    if hi - lo < 0.1:  # imagen casi plana: sin estirar niveles
        lo, hi = 0.0, max(float(hi), 0.1)
    return float(lo), float(max(hi, lo + 1e-3))


def _bloques(x: np.ndarray, rows: int, cols: int, mh: int, mw: int) -> np.ndarray:
    """(rows*mh, cols*mw, ...) -> (rows, cols, mh*mw, ...)."""
    s = x.reshape(rows, mh, cols, mw, *x.shape[2:]).swapaxes(1, 2)
    return s.reshape(rows, cols, mh * mw, *x.shape[2:])


def _color(rgb: np.ndarray, peso: np.ndarray, sat: float) -> np.ndarray:
    """Color medio de la celda ponderado por luz, con más saturación. rgb (r,c,k,3), peso (r,c,k)."""
    w = peso[..., None] + 1e-4
    c = (rgb * w).sum(2) / w.sum(2)
    gris = c.mean(-1, keepdims=True)
    c = np.clip(gris + (c - gris) * sat, 0, None)
    return c / np.maximum(c.max(-1, keepdims=True), 1e-4)  # solo el tono: la luz la pone el llamante


def convertir(fotogramas: list[Image.Image], cols: int = 120, modo: str = "letras", metodo: str = "forma",
              charset: str = LIMPIO, celda: tuple[int, int] = (8, 16), fuente: str | None = None,
              saturacion: float = 1.5, gamma: float = 0.75, umbral_brillo: float = 0.72, vivo: float = 0.0,
              tinte_fondo: float = 0.06, umbral_vacio: float = 0.0, piso: float = 0.45, semilla: int = 0,
              recorte: bool = True, peso_densidad: float = 4.0, peso_forma: float = 1.0,
              umbral_forma: float = 0.3, estabilidad: float = 0.12, realce: float = 0.6,
              paleta: list | None = None, fuerza_paleta: float = 0.5) -> dict:
    """Devuelve {'charset', 'cols', 'rows', 'idx' (n,r,c) uint8, 'fg' (n,r,c,3) uint8, 'bg' (n,r,c,3), 'brillo' (n,r,c)}.

    Contra el ruido: `umbral_forma` (por debajo de ese contraste la celda solo usa letras de rampa), `estabilidad`
    (entre fotogramas se mantiene la letra anterior si casi empata: menos parpadeo) y `realce` (contraste local antes
    de elegir: más volumen). `paleta`: lista de colores hex hacia la que se tiñe el color (paleta del mundo)."""
    if modo not in ("letras", "fondo"):
        raise ValueError("modo: letras | fondo")
    if metodo not in ("forma", "rampa"):
        raise ValueError("metodo: forma | rampa")
    if metodo == "rampa":
        charset = RAMPA
    if " " not in charset:
        charset = " " + charset
    if len(charset) > 255:
        raise ValueError("charset de 255 letras como mucho")
    mw, mh = celda
    if recorte:
        fotogramas = recortar(fotogramas)
    rows = filas_para(fotogramas[0], cols, mh / mw)
    G = mascaras(charset, mw, mh, fuente).reshape(len(charset), -1)
    cobertura = G.mean(1)
    densa = float(cobertura.max()) or 1.0
    datos = [_a_rejilla(f, cols, rows, mw, mh) for f in fotogramas]
    lums = [rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32) for rgb, _ in datos]
    lo, hi = _niveles(lums, [a for _, a in datos])
    rng = np.random.default_rng(semilla)
    Gc = G - cobertura[:, None]
    gcn = np.linalg.norm(Gc, axis=1)
    no_cuerpo = np.array([c not in CUERPO for c in charset])
    pal = None if not paleta else np.array([[int(h.lstrip("#")[k:k + 2], 16) / 255 for k in (0, 2, 4)]
                                            for h in paleta], np.float32)
    previo = None
    n = len(fotogramas)
    out = {"idx": np.zeros((n, rows, cols), np.uint8), "fg": np.zeros((n, rows, cols, 3), np.uint8),
           "bg": np.zeros((n, rows, cols, 3), np.uint8), "brillo": np.zeros((n, rows, cols), np.uint8)}
    for i, ((rgb, alfa), lum) in enumerate(zip(datos, lums)):
        L = np.clip((lum - lo) / (hi - lo), 0, 1) ** gamma
        Lb = _bloques(L, rows, cols, mh, mw)               # (r,c,k): la forma se compara sin realce
        if realce > 0:  # contraste local (como un enfoque grande): separa volúmenes; solo cambia densidad y luz
            Lr = np.clip(L + realce * (L - ndimage.gaussian_filter(L, max(mw, mh) * 1.5)), 0, 1)
            cel = _bloques(Lr, rows, cols, mh, mw).mean(-1)
        else:
            cel = Lb.mean(-1)
        vacio = (_bloques(alfa, rows, cols, mh, mw).mean(-1) < 0.15) | (cel < umbral_vacio)
        if not (alfa < 0.99).any():  # imagen sin transparencia: lo casi negro (antes de niveles) es fondo
            vacio = vacio | (_bloques(lum, rows, cols, mh, mw).mean(-1) < 0.04)
        if metodo == "rampa":
            idx = np.clip((cel * (len(RAMPA) - 1) + 0.5).astype(int), 0, len(RAMPA) - 1)
            segundo = idx
        else:
            if modo == "fondo":  # la letra solo dibuja la textura (el detalle alrededor de la media)
                P = np.clip(0.5 * densa + (Lb - cel[..., None]) * 2.5 * densa, 0, 1)
            else:  # dentro de la silueta nunca queda vacío: un suelo de densidad y la luz encima
                P = (piso + (1 - piso) * Lb) * densa
            P2 = P.reshape(-1, P.shape[-1])
            # forma: correlación entre el detalle de la celda y el dibujo de la letra (bordes y dirección)
            Pc = P2 - P2.mean(1, keepdims=True)
            pn = np.linalg.norm(Pc, axis=1, keepdims=True)
            corr = (Pc @ Gc.T) / (pn * gcn[None, :] + 1e-6)
            contraste = np.clip(pn / (densa * math.sqrt(P2.shape[1]) * 0.35), 0, 1)
            # densidad: cobertura de la letra frente a la luz de la celda; el realce solo cuenta en zonas planas
            # (en los bordes engordaría las líneas finas)
            d = P2.mean(1, keepdims=True)
            if modo == "letras" and realce > 0:
                d_r = ((piso + (1 - piso) * cel) * densa).reshape(-1, 1)
                d = np.where(contraste < max(umbral_forma, 0.3), d_r, d)
            c_dens = ((cobertura[None, :] - d) / densa) ** 2
            coste = peso_densidad * c_dens - peso_forma * contraste * corr
            if umbral_forma > 0 and no_cuerpo.any():   # zona plana: solo rampa
                plano = (contraste[:, 0] < umbral_forma)[:, None]
                coste = np.where(plano & no_cuerpo[None, :], coste + 10.0, coste)
            coste[:, 0] = np.where(vacio.ravel(), -np.inf, np.inf)
            if previo is not None and estabilidad > 0:  # menos parpadeo: si la letra de antes casi empata, se queda
                prev = previo.ravel()
                c_prev = coste[np.arange(coste.shape[0]), prev]
                with np.errstate(invalid="ignore"):
                    quedar = (c_prev - coste.min(1) < estabilidad) & ~vacio.ravel() & (prev != 0)
                coste[quedar, prev[quedar]] = -1e9
            mejores = np.argpartition(coste, 1, axis=1)[:, :2]
            orden = np.take_along_axis(coste, mejores, 1).argsort(1)
            mejores = np.take_along_axis(mejores, orden, 1)
            idx = mejores[:, 0].reshape(rows, cols)
            segundo = mejores[:, 1].reshape(rows, cols)
        previo = idx.copy()
        if vivo > 0:
            cambia = (rng.random((rows, cols)) < vivo) & (segundo != 0)
            idx = np.where(cambia, segundo, idx)
        tono = _color(_bloques(rgb, rows, cols, mh, mw), Lb, saturacion)
        if pal is not None:  # teñir hacia el color más cercano de la paleta del mundo
            cerca = pal[np.argmin(((tono[..., None, :] - pal) ** 2).sum(-1), -1)]
            cerca = cerca / np.maximum(cerca.max(-1, keepdims=True), 1e-4)
            tono = tono * (1 - fuerza_paleta) + cerca * fuerza_paleta
        if modo == "letras":
            fg = tono * (0.22 + 0.78 * cel ** 0.6)[..., None]
            bg = tono * (tinte_fondo * cel)[..., None] + np.array(FONDO) / 255.0
        else:
            fg = np.clip(tono * (0.25 + 0.95 * cel)[..., None] * 1.25, 0, 1)
            bg = tono * (0.08 + 0.62 * cel)[..., None]
            idx = np.where(idx == 0, charset.index(".") if "." in charset else 0, idx)
        brillo = np.clip((cel - (umbral_brillo - 0.15)) / 0.25, 0, 1)
        brillo = brillo * brillo * (3 - 2 * brillo)
        idx = np.where(vacio, 0, idx)
        fg = np.where(vacio[..., None], 0, fg)
        bg = np.where(vacio[..., None], np.array(FONDO) / 255.0, bg)
        brillo = np.where(vacio, 0, brillo)
        out["idx"][i] = idx
        out["fg"][i] = np.clip(fg * 255 + 0.5, 0, 255)
        out["bg"][i] = np.clip(bg * 255 + 0.5, 0, 255)
        out["brillo"][i] = np.clip(brillo * 255 + 0.5, 0, 255)
    out.update({"charset": charset, "cols": cols, "rows": rows, "modo": modo, "metodo": metodo})
    return out


# ---------- vista previa ----------

def pintar(rej: dict, i: int = 0, celda: tuple[int, int] = (10, 20), brillo: float = 0.35,
           fuente: str | None = None, _cache: dict | None = None) -> Image.Image:
    """Un fotograma como se vería en el juego: fondo, brillo desenfocado debajo y letras encima."""
    pw, ph = celda
    key = (rej["charset"], pw, ph, fuente)
    if _cache is not None and key in _cache:
        M = _cache[key]
    else:
        M = mascaras(rej["charset"], pw, ph, fuente)
        if _cache is not None:
            _cache[key] = M
    idx, fg = rej["idx"][i], rej["fg"][i].astype(np.float32) / 255
    bg = rej["bg"][i].astype(np.float32) / 255
    r, c = idx.shape
    mask = M[idx].transpose(0, 2, 1, 3).reshape(r * ph, c * pw)[..., None]
    up = lambda x: np.repeat(np.repeat(x, ph, 0), pw, 1)  # noqa: E731
    img = up(bg) * (1 - mask) + up(fg) * mask
    if brillo > 0:
        g = up(fg * (rej["brillo"][i].astype(np.float32) / 255)[..., None])
        sig = max(pw, ph) * 0.9
        g = np.stack([ndimage.gaussian_filter(g[..., k], sig) for k in range(3)], -1)
        img = img + g * brillo * 2.2
    return Image.fromarray(np.clip(img * 255 + 0.5, 0, 255).astype(np.uint8), "RGB")


def texto(rej: dict, i: int = 0) -> str:
    cs = rej["charset"]
    return "\n".join("".join(cs[k] for k in fila).rstrip() for fila in rej["idx"][i])


# ---------- guardar / leer ----------

def _hoja(arr: np.ndarray, por_fila: int) -> np.ndarray:
    n, r, c = arr.shape[:3]
    filas = math.ceil(n / por_fila)
    out = np.zeros((filas * r, por_fila * c, *arr.shape[3:]), arr.dtype)
    for k in range(n):
        y, x = divmod(k, por_fila)
        out[y * r:(y + 1) * r, x * c:(x + 1) * c] = arr[k]
    return out


def atlas(charset: str, celda: tuple[int, int], fuente: str | None = None) -> Image.Image:
    """Tira con el dibujo de cada letra (blanco sobre transparente) en el tamaño de celda del juego, para el shader."""
    M = mascaras(charset, celda[0], celda[1], fuente)
    tira = np.concatenate(list(M), axis=1)
    a = np.clip(tira * 255 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(np.dstack([np.full_like(a, 255)] * 3 + [a]), "RGBA")


def guardar(rej: dict, out: Path, nombre: str, fps: float = 12, vista: tuple[int, int] = (10, 20),
            brillo: float = 0.35, fuente: str | None = None, ffmpeg: bool = True, perfil: str | None = None) -> dict:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    n = rej["idx"].shape[0]
    por_fila = max(1, math.ceil(math.sqrt(n)))
    glifos = np.concatenate([rej["fg"], rej["idx"][..., None]], -1)
    fondo = np.concatenate([rej["bg"], rej["brillo"][..., None]], -1)
    Image.fromarray(_hoja(glifos, por_fila), "RGBA").save(out / f"{nombre}_glifos.png")
    Image.fromarray(_hoja(fondo, por_fila), "RGBA").save(out / f"{nombre}_fondo.png")
    atlas(rej["charset"], vista, fuente).save(out / f"{nombre}_atlas.png")
    meta = {"formato": "sparkloom-ascii/1", "charset": rej["charset"], "columnas": rej["cols"], "filas": rej["rows"],
            "fotogramas": n, "fps": fps, "por_fila": por_fila, "modo": rej["modo"], "metodo": rej["metodo"],
            "perfil": perfil, "celda_px": list(vista), "brillo": brillo, "atlas": f"{nombre}_atlas.png",
            "glifos": f"{nombre}_glifos.png", "fondo": f"{nombre}_fondo.png",
            "lectura": "glifos: RGB = color de la letra, A = índice en charset; fondo: RGB = color de fondo, "
                       "A = brillo (0-255). Fotograma k en la celda (k % por_fila, k // por_fila) de la hoja."}
    (out / f"{nombre}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / f"{nombre}.txt").write_text(texto(rej, 0) + "\n", encoding="utf-8")
    cache: dict = {}
    vistas = [pintar(rej, k, vista, brillo, fuente, cache) for k in range(n)]
    vistas[0].save(out / f"{nombre}_vista.png")
    res = {**meta, "carpeta": str(out), "vista": str(out / f"{nombre}_vista.png"), "texto": str(out / f"{nombre}.txt"),
           "json": str(out / f"{nombre}.json")}
    if n > 1:
        muestra = vistas[:: max(1, n // 12)][:12]
        w, h = muestra[0].size
        esc = min(1.0, 480 / w)
        tw, th = int(w * esc), int(h * esc)
        k = min(4, len(muestra))
        hoja = Image.new("RGB", (tw * k, th * math.ceil(len(muestra) / k)), FONDO)
        for j, v in enumerate(muestra):
            hoja.paste(v.resize((tw, th), Image.LANCZOS), ((j % k) * tw, (j // k) * th))
        hoja.save(out / "_contact.png")
        res["contact"] = str(out / "_contact.png")
        fotos = out / "_vista_fotogramas"
        fotos.mkdir(exist_ok=True)
        for j, v in enumerate(vistas):
            v.save(fotos / f"{j:04d}.png")
        if ffmpeg and shutil.which("ffmpeg"):
            mp4 = out / f"{nombre}_vista.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", str(fotos / "%04d.png"),
                            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-pix_fmt", "yuv420p", str(mp4)], check=True)
            res["video"] = str(mp4)
    return res


def leer(json_path: Path) -> dict:
    """Lee lo que escribió `guardar` (para el motor o para pruebas)."""
    json_path = Path(json_path)
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    g = np.asarray(Image.open(json_path.parent / meta["glifos"]).convert("RGBA"))
    f = np.asarray(Image.open(json_path.parent / meta["fondo"]).convert("RGBA"))
    r, c, p, n = meta["filas"], meta["columnas"], meta["por_fila"], meta["fotogramas"]
    cortar = lambda a, k: a[(k // p) * r:(k // p + 1) * r, (k % p) * c:(k % p + 1) * c]  # noqa: E731
    return {"charset": meta["charset"], "cols": c, "rows": r, "modo": meta["modo"], "metodo": meta["metodo"],
            "idx": np.stack([cortar(g, k)[..., 3] for k in range(n)]),
            "fg": np.stack([cortar(g, k)[..., :3] for k in range(n)]),
            "bg": np.stack([cortar(f, k)[..., :3] for k in range(n)]),
            "brillo": np.stack([cortar(f, k)[..., 3] for k in range(n)])}
