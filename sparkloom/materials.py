"""Materiales PBR repetibles para escenarios 3D (suelos, paredes, madera, metal...).

De una imagen generada saca: albedo repetible, normal map (convención OpenGL, la de
Godot), rugosidad y altura, más un StandardMaterial3D .tres listo para Godot.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from . import pixel


def _lum(a: np.ndarray) -> np.ndarray:
    return (0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]) / 255.0


def _wrap_blur(x: np.ndarray, sigma: float) -> np.ndarray:
    return ndimage.gaussian_filter(x, sigma, mode="wrap")


def height_from_albedo(albedo: np.ndarray, detail: float = 1.0) -> np.ndarray:
    """Altura aproximada: lo claro sobresale, lo oscuro (grietas, juntas) se hunde."""
    lum = _lum(albedo.astype(np.float64))
    broad = _wrap_blur(lum, max(1.0, lum.shape[0] / 64))
    fine = lum - _wrap_blur(lum, max(1.0, lum.shape[0] / 256))
    h = broad + fine * detail
    h = (h - h.min()) / (np.ptp(h) or 1.0)
    return h


def normal_from_height(h: np.ndarray, strength: float = 4.0) -> np.ndarray:
    """Normal map OpenGL (Y arriba), repetible (gradientes con wrap)."""
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * strength
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * strength
    n = np.dstack([-dx, dy, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return ((n * 0.5 + 0.5) * 255).astype(np.uint8)


def roughness_from(albedo: np.ndarray, h: np.ndarray, base: float = 0.8) -> np.ndarray:
    """Rugosidad: más lisa en las zonas claras y uniformes, más rugosa en grietas y suciedad."""
    lum = _lum(albedo.astype(np.float64))
    var = np.sqrt(np.maximum(_wrap_blur(lum ** 2, 2) - _wrap_blur(lum, 2) ** 2, 0))
    r = base + 0.25 * (var / (var.max() or 1)) - 0.15 * (h - 0.5)
    return (np.clip(r, 0.05, 1.0) * 255).astype(np.uint8)


def build(img: Image.Image, out_dir: Path, name: str, size: int = 1024, psx_size: int = 0,
          normal_strength: float = 4.0, roughness: float = 0.8, metallic: float = 0.0,
          res_base: str | None = None, uv_scale: float = 1.0, relieve: float = 0.0) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    seamless = pixel.make_seamless(img).convert("RGB").resize((size, size), Image.LANCZOS)
    albedo = np.array(seamless)
    h = height_from_albedo(albedo)
    normal = normal_from_height(h, normal_strength)
    rough = roughness_from(albedo, h, roughness)
    files = {}
    final = size
    if psx_size:
        final = psx_size
        albedo = np.array(seamless.resize((psx_size, psx_size), Image.NEAREST))
        normal = np.array(Image.fromarray(normal).resize((psx_size, psx_size), Image.NEAREST))
        rough = np.array(Image.fromarray(rough).resize((psx_size, psx_size), Image.NEAREST))
        h = np.array(Image.fromarray((h * 255).astype(np.uint8)).resize((psx_size, psx_size), Image.NEAREST)) / 255
    for key, arr, mode in (("albedo", albedo, "RGB"), ("normal", normal, "RGB"),
                           ("roughness", rough, "L"), ("height", (h * 255).astype(np.uint8), "L")):
        p = out_dir / f"{name}_{key}.png"
        Image.fromarray(arr, mode).save(p)
        files[key] = str(p)
    tiles = Image.new("RGB", (final * 2, final * 2))
    alb = Image.open(files["albedo"])
    for y in (0, final):
        for x in (0, final):
            tiles.paste(alb, (x, y))
    prev = out_dir / f"{name}_preview.png"
    (pixel.upscale(tiles.convert("RGBA"), max(1, 512 // final)) if psx_size else tiles).save(prev)
    files["preview"] = str(prev)
    base = res_base.rstrip("/") if res_base else "res:/"   # "res:/" + "/" + archivo = res://archivo
    tres = out_dir / f"{name}.tres"
    if psx_size:   # el look PSX quiere texturas planas
        relieve = 0.0
    tres.write_text(godot_material(base, name, bool(psx_size), metallic, uv_scale, relieve), encoding="utf-8")
    files["material"] = str(tres)
    files["relieve"] = relieve
    return files


def godot_material(base: str, name: str, nearest: bool, metallic: float, uv_scale: float,
                   relieve: float = 0.0) -> str:
    """StandardMaterial3D de Godot. Con `relieve` > 0 (profundidad, la escala de altura de Godot) activa el relieve
    falso por paralaje (parallax occlusion) con `<name>_height.png` (blanco = alto): ladrillo, adoquín o tablas
    parecen tener fondo sin gastar polígonos. Godot no lo admite con proyección triplanar, así que ese material usa
    las UV de la malla."""
    filt = 0 if nearest else 3   # BaseMaterial3D.texture_filter: 0 nearest, 3 linear con mipmaps
    alto = relieve > 0
    return (
        f'[gd_resource type="StandardMaterial3D" load_steps={5 if alto else 4} format=3]\n\n'
        f'[ext_resource type="Texture2D" path="{base}/{name}_albedo.png" id="1_alb"]\n'
        f'[ext_resource type="Texture2D" path="{base}/{name}_normal.png" id="2_nrm"]\n'
        f'[ext_resource type="Texture2D" path="{base}/{name}_roughness.png" id="3_rgh"]\n'
        + (f'[ext_resource type="Texture2D" path="{base}/{name}_height.png" id="4_alt"]\n' if alto else "")
        + "\n[resource]\n"
        'albedo_texture = ExtResource("1_alb")\n'
        f"metallic = {metallic}\n"
        'roughness_texture = ExtResource("3_rgh")\n'
        "normal_enabled = true\n"
        'normal_texture = ExtResource("2_nrm")\n'
        + ("heightmap_enabled = true\n"
           f"heightmap_scale = {float(relieve)}\n"
           "heightmap_deep_parallax = true\n"
           "heightmap_min_layers = 8\n"
           "heightmap_max_layers = 32\n"
           'heightmap_texture = ExtResource("4_alt")\n' if alto else "")
        + f"uv1_scale = Vector3({uv_scale}, {uv_scale}, {uv_scale})\n"
        + ("" if alto else "uv1_triplanar = true\n")
        + f"texture_filter = {filt}\n"
    )


def direccion_veta(img: Image.Image, umbral: float = 1.3) -> str | None:
    """Hacia dónde corren las vetas (madera, cepillado, fibras) en la textura: "x" (horizontales), "y" (verticales)
    o None si no tiene dirección (piedra, baldosa). Una veta horizontal cambia poco a lo largo de x y mucho en y."""
    a = _lum(np.asarray(img.convert("RGB").resize((512, 512)), dtype=np.float32) / 255.0)
    gx = float(np.abs(np.diff(a, axis=1)).mean())
    gy = float(np.abs(np.diff(a, axis=0)).mean())
    if gy > gx * umbral:
        return "x"
    if gx > gy * umbral:
        return "y"
    return None
