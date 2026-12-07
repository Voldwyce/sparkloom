"""Mapas de material para pixel art y texturas: normales, rugosidad y profundidad (altura).

Dos fuentes de relieve que se mezclan:
- "forma": cúpula desde el borde del sprite (transformada de distancia sobre el alfa), para que
  un personaje o un objeto reaccione a la luz como un volumen.
- "brillo": el sombreado ya dibujado (luminancia), para ranuras, vetas, ladrillos o pliegues.
Para tiles (`repetible=True`) los filtros envuelven por los bordes y no aparecen costuras.

También escribe recursos de Godot: CanvasTexture (2D con luces) y StandardMaterial3D con filtro
de vecino más cercano (3D estilo pixel).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def _lum(rgb: np.ndarray) -> np.ndarray:
    return (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]) / 255.0


def altura(img: Image.Image, *, forma: float | None = None, brillo: float = 0.35, suavizado: float = 0.5,
           repetible: bool = False, invertir_brillo: bool = False) -> np.ndarray:
    a = np.asarray(img.convert("RGBA")).astype(np.float32)
    rgb, alpha = a[..., :3], a[..., 3] / 255.0
    opaco = alpha > 0.5
    tiene_alfa = not opaco.all()
    if forma is None:
        forma = 0.65 if tiene_alfa and not repetible else 0.0
    modo = "wrap" if repetible else "nearest"
    lum = _lum(rgb)
    if invertir_brillo:
        lum = 1 - lum
    # detalle de brillo relativo a la media local: las zonas oscuras se hunden, las claras salen
    detalle = lum - ndimage.gaussian_filter(lum, 3, mode=modo)
    h = brillo * detalle / (np.abs(detalle).max() + 1e-6)
    if forma > 0 and tiene_alfa:
        d = ndimage.distance_transform_edt(opaco)
        if d.max() > 0:
            cup = np.sqrt(np.clip(d / max(2.0, np.percentile(d[opaco], 90)), 0, 1))
            h = h + forma * cup
    if suavizado:
        h = ndimage.gaussian_filter(h, suavizado, mode=modo)
    h = h - h[opaco].min() if opaco.any() else h - h.min()
    h = h / (h.max() + 1e-6)
    h[~opaco] = 0
    return h.astype(np.float32)


def normal_desde_altura(h: np.ndarray, fuerza: float = 2.0, repetible: bool = False, opengl: bool = True) -> np.ndarray:
    modo = "wrap" if repetible else "nearest"
    gx = ndimage.sobel(h, 1, mode=modo) / 8.0
    gy = ndimage.sobel(h, 0, mode=modo) / 8.0
    ny = gy if opengl else -gy          # Godot y Blender usan convención OpenGL (Y+ arriba)
    n = np.dstack([-gx * fuerza, ny * fuerza, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n


def generar(entrada: Path, salida: Path | None = None, *, fuerza: float = 2.0, forma: float | None = None,
            brillo: float = 0.35, repetible: bool = False, rugosidad_base: float = 0.7,
            invertir_brillo: bool = False) -> dict:
    img = Image.open(entrada).convert("RGBA")
    salida = salida or entrada.parent
    salida.mkdir(parents=True, exist_ok=True)
    base = entrada.stem
    h = altura(img, forma=forma, brillo=brillo, repetible=repetible, invertir_brillo=invertir_brillo)
    n = normal_desde_altura(h, fuerza, repetible)
    alpha = np.asarray(img)[..., 3]
    n8 = ((n * 0.5 + 0.5) * 255).round().astype(np.uint8)
    n8[alpha == 0] = (128, 128, 255)
    lum = _lum(np.asarray(img)[..., :3].astype(np.float32))
    # brillo alto = superficie más pulida; ranuras y zonas hundidas más ásperas
    rug = np.clip(rugosidad_base + 0.25 * (0.5 - lum) + 0.15 * (0.5 - h), 0.05, 1.0)
    rutas = {
        "normal": salida / f"{base}_normal.png",
        "rugosidad": salida / f"{base}_rugosidad.png",
        "profundidad": salida / f"{base}_profundidad.png",
    }
    Image.fromarray(n8, "RGB").save(rutas["normal"])
    Image.fromarray((rug * 255).astype(np.uint8), "L").save(rutas["rugosidad"])
    Image.fromarray((h * 255).astype(np.uint8), "L").save(rutas["profundidad"])
    return {k: str(v) for k, v in rutas.items()}


def godot_recursos(entrada: Path, mapas: dict, res_dir: str, salida: Path) -> dict:
    """res_dir: carpeta res:// donde estarán las imágenes en el proyecto (p. ej. res://assets/tiles)."""
    res_dir = res_dir.rstrip("/")
    nombre = entrada.stem

    def r(p):
        return f"{res_dir}/{Path(p).name}"
    canvas = salida / f"{nombre}_canvas.tres"
    canvas.write_text(
        '[gd_resource type="CanvasTexture" load_steps=3 format=3]\n\n'
        f'[ext_resource type="Texture2D" path="{r(entrada)}" id="1"]\n'
        f'[ext_resource type="Texture2D" path="{r(mapas["normal"])}" id="2"]\n\n'
        '[resource]\ndiffuse_texture = ExtResource("1")\nnormal_texture = ExtResource("2")\n'
        'texture_filter = 1\n', encoding="utf-8")
    mat = salida / f"{nombre}_material.tres"
    mat.write_text(
        '[gd_resource type="StandardMaterial3D" load_steps=4 format=3]\n\n'
        f'[ext_resource type="Texture2D" path="{r(entrada)}" id="1"]\n'
        f'[ext_resource type="Texture2D" path="{r(mapas["normal"])}" id="2"]\n'
        f'[ext_resource type="Texture2D" path="{r(mapas["rugosidad"])}" id="3"]\n\n'
        '[resource]\nalbedo_texture = ExtResource("1")\nnormal_enabled = true\n'
        'normal_texture = ExtResource("2")\nroughness_texture = ExtResource("3")\n'
        'texture_filter = 0\n', encoding="utf-8")
    return {"canvas_texture": str(canvas), "material_3d": str(mat)}
