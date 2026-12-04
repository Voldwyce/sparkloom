"""Efectos visuales procedurales: explosiones, humo, fuego, chispas, magia, curación, polvo, tajos,
rayos, portales y destellos, como animaciones de sprites (pixel art o suaves) y como partículas.

Son simulaciones de partículas deterministas (misma semilla = mismo efecto) dibujadas a alta resolución
y reducidas, así salen coherentes entre frames, en bucle cuando toca y con la paleta del juego.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from . import pixel

# Rampas de color (de vieja/fría a nueva/caliente)
RAMPS = {
    "fuego": ["1a0f0f", "5a1a10", "b8301a", "ef6a1c", "ffb52e", "fff2a8"],
    "humo": ["3a3842", "5a5763", "7e7b86", "a7a4ae", "cfcdd4"],
    "magia": ["1b1035", "3d1f7a", "6f3bd1", "a77bff", "e2d0ff", "ffffff"],
    "hielo": ["0c1a2a", "1c4a73", "2f86c4", "7cc8ef", "d4f3ff", "ffffff"],
    "veneno": ["0e1a0c", "1f4a17", "3f8a2a", "7fd045", "d6ff8a"],
    "curar": ["0f2a1a", "1f6b3c", "41b46a", "9be7a6", "f2fff2"],
    "electrico": ["0a0f2a", "2342a8", "4f8cff", "a6d1ff", "ffffff"],
    "sangre": ["1a0508", "4a0b12", "8a1420", "c42a2a"],
    "polvo": ["5a4a35", "8c7654", "bba98a", "e0d2b4"],
    "oro": ["2a1a05", "6b4a0f", "b8861f", "f2c94c", "fff3c4", "ffffff"],
}

PRESETS = {
    "explosion": {"ramp": "fuego", "frames": 12, "loop": False, "help": "explosión con bola de fuego y humo"},
    "humo": {"ramp": "humo", "frames": 12, "loop": False, "help": "nube de humo que se disipa"},
    "fuego": {"ramp": "fuego", "frames": 8, "loop": True, "help": "llama en bucle (antorcha, hoguera)"},
    "chispas": {"ramp": "oro", "frames": 8, "loop": False, "help": "impacto con chispas"},
    "impacto": {"ramp": "oro", "frames": 6, "loop": False, "help": "golpe seco: anillo y destello"},
    "magia": {"ramp": "magia", "frames": 10, "loop": False, "help": "estallido mágico con anillo y runas de luz"},
    "curar": {"ramp": "curar", "frames": 12, "loop": False, "help": "partículas que suben brillando"},
    "polvo": {"ramp": "polvo", "frames": 8, "loop": False, "help": "polvareda al caer o frenar"},
    "tajo": {"ramp": "hielo", "frames": 6, "loop": False, "help": "arco de espada"},
    "rayo": {"ramp": "electrico", "frames": 6, "loop": False, "help": "rayo que cae"},
    "portal": {"ramp": "magia", "frames": 12, "loop": True, "help": "remolino en bucle"},
    "destello": {"ramp": "oro", "frames": 8, "loop": True, "help": "brillo de objeto valioso (monedas, botín)"},
    "veneno": {"ramp": "veneno", "frames": 10, "loop": True, "help": "burbujas tóxicas en bucle"},
}


def hex_ramp(ramp: list[str] | str) -> np.ndarray:
    cols = RAMPS[ramp] if isinstance(ramp, str) else ramp
    return np.array([[int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in cols], np.float32)


def _splat(acc: np.ndarray, x: float, y: float, r: float, heat: float, alpha: float):
    """Dibuja una partícula blanda (gaussiana) acumulando calor y opacidad."""
    h, w = acc.shape[:2]
    r = max(r, 0.6)
    x0, x1 = int(max(0, x - 3 * r)), int(min(w, x + 3 * r + 1))
    y0, y1 = int(max(0, y - 3 * r)), int(min(h, y + 3 * r + 1))
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    g = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * r * r)) * alpha
    acc[y0:y1, x0:x1, 0] = np.maximum(acc[y0:y1, x0:x1, 0], g * heat)
    acc[y0:y1, x0:x1, 1] = 1 - (1 - acc[y0:y1, x0:x1, 1]) * (1 - g)


def _ring(acc, cx, cy, radius, width, heat, alpha):
    h, w = acc.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.abs(np.hypot(xx - cx, yy - cy) - radius)
    g = np.clip(1 - d / max(width, 0.5), 0, 1) * alpha
    acc[..., 0] = np.maximum(acc[..., 0], g * heat)
    acc[..., 1] = 1 - (1 - acc[..., 1]) * (1 - g)


def simulate(preset: str, frames: int, size: int, seed: int = 1) -> list[np.ndarray]:
    """Devuelve `frames` buffers (H, W, 2): canal 0 = calor (0-1, elige color), canal 1 = opacidad."""
    rnd = np.random.default_rng(seed)
    S = size * 4                                   # dibujado a 4x y luego reducido
    c = S / 2
    out = []
    loop = PRESETS[preset]["loop"]
    n = {"explosion": 70, "humo": 40, "fuego": 60, "chispas": 40, "impacto": 18, "magia": 50, "curar": 30,
         "polvo": 30, "tajo": 0, "rayo": 0, "portal": 60, "destello": 10, "veneno": 24}[preset]
    ang = rnd.uniform(0, 2 * math.pi, n)
    spd = rnd.uniform(0.3, 1.0, n)
    ph = rnd.uniform(0, 1, n)
    rad = rnd.uniform(0.6, 1.0, n)
    for f in range(frames):
        t = f / max(frames - 1, 1) if not loop else f / frames
        acc = np.zeros((S, S, 2), np.float32)
        if preset == "explosion":
            core = (1 - t) ** 2
            _splat(acc, c, c, S * (0.12 + 0.18 * t), 0.95 * core + 0.05, core)
            for i in range(n):
                d = S * 0.42 * spd[i] * (1 - (1 - t) ** 2)
                x, y = c + math.cos(ang[i]) * d, c + math.sin(ang[i]) * d - S * 0.08 * t
                heat = max(0.0, 1 - t * 1.4 - spd[i] * 0.2)
                _splat(acc, x, y, S * 0.07 * rad[i] * (0.6 + t) * (1 - 0.5 * t * t), heat, (1 - t) ** 1.6)
        elif preset == "humo":
            for i in range(n):
                d = S * 0.25 * spd[i] * t ** 0.6
                x, y = c + math.cos(ang[i]) * d, c + math.sin(ang[i]) * d * 0.6 - S * 0.2 * t
                _splat(acc, x, y, S * 0.08 * rad[i] * (0.6 + 1.2 * t), 0.7 * (1 - t), (1 - t) ** 1.2 * 0.9)
        elif preset == "fuego":
            for i in range(n):
                life = (t + ph[i]) % 1
                x = c + math.sin(ang[i] + life * 6) * S * 0.08 * life + (rad[i] - 0.8) * S * 0.25 * (1 - life)
                y = S * 0.85 - life * S * 0.65 * spd[i]
                _splat(acc, x, y, S * 0.09 * (1 - life) + 1, 1 - life, (1 - life) ** 0.5)
        elif preset in ("chispas", "impacto"):
            if preset == "impacto":
                _ring(acc, c, c, S * 0.08 + S * 0.35 * t, S * 0.04 * (1 - t) + 1, 1 - t * 0.6, 1 - t)
                _splat(acc, c, c, S * 0.12 * (1 - t), 1.0, (1 - t) ** 2)
            for i in range(n if preset == "chispas" else n // 2):
                d = S * 0.45 * spd[i] * t ** 0.7
                x, y = c + math.cos(ang[i]) * d, c + math.sin(ang[i]) * d + S * 0.15 * t * t
                for k in range(3):   # estela
                    dk = d * (1 - 0.08 * k)
                    _splat(acc, c + math.cos(ang[i]) * dk, c + math.sin(ang[i]) * dk + S * 0.15 * t * t,
                           S * 0.012 + 1, (1 - t) * (1 - 0.25 * k), (1 - t) * (1 - 0.3 * k))
                _ = (x, y)
        elif preset == "magia":
            _ring(acc, c, c, S * 0.4 * t ** 0.6, S * 0.02 + 1, 0.9, (1 - t) ** 0.8)
            _splat(acc, c, c, S * 0.1 * (1 - t), 1.0, (1 - t) ** 2)
            for i in range(n):
                d = S * 0.35 * spd[i] * t ** 0.5
                a = ang[i] + t * 3
                _splat(acc, c + math.cos(a) * d, c + math.sin(a) * d, S * 0.02 + 1, 1 - t * 0.5, 1 - t)
        elif preset == "curar":
            for i in range(n):
                life = min(1.0, max(0.0, t * 1.4 - ph[i] * 0.4))
                x = c + (rad[i] - 0.8) * S * 1.6 + math.sin(life * 8 + ang[i]) * S * 0.03
                y = S * 0.9 - life * S * 0.75
                tw = 0.5 + 0.5 * math.sin(life * 20 + ang[i])
                _splat(acc, x, y, S * 0.02 + 1, 0.6 + 0.4 * tw, math.sin(math.pi * life) * (0.6 + 0.4 * tw))
        elif preset == "polvo":
            for i in range(n):
                side = 1 if i % 2 else -1
                d = S * 0.35 * spd[i] * t ** 0.5
                x, y = c + side * d, S * 0.85 - S * 0.12 * math.sin(math.pi * min(1, t * 1.2)) * rad[i]
                _splat(acc, x, y, S * 0.06 * rad[i] * (0.5 + t), 0.7 * (1 - t), (1 - t) ** 1.3)
        elif preset == "tajo":
            a0, a1 = -2.4, 0.6
            head = a0 + (a1 - a0) * min(1, t * 1.6)
            tail = a0 + (a1 - a0) * max(0, t * 1.6 - 0.6)
            for k in range(60):
                a = tail + (head - tail) * k / 59
                fade = k / 59
                _splat(acc, c + math.cos(a) * S * 0.36, c + math.sin(a) * S * 0.36, S * 0.025 * (0.3 + fade) + 1,
                       0.5 + 0.5 * fade, fade * (1 - max(0, t - 0.7) / 0.3))
        elif preset == "rayo":
            if t < 0.85:
                pts = [(c + rnd.normal(0, S * 0.02), 0)]
                y = 0
                while y < S * 0.9:
                    y += S * 0.07
                    pts.append((pts[-1][0] + rnd.normal(0, S * 0.05), y))
                for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                    for k in range(8):
                        u = k / 8
                        _splat(acc, x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, S * 0.018 + 1, 1.0, 1 - t)
            _splat(acc, c, S * 0.9, S * 0.12 * (1 - t), 0.9, (1 - t) ** 1.5)
        elif preset == "portal":
            for i in range(n):
                life = (t + ph[i]) % 1
                r = S * 0.42 * (1 - life)
                a = ang[i] + life * 5
                _splat(acc, c + math.cos(a) * r, c + math.sin(a) * r * 0.8, S * 0.02 + 1, 0.4 + 0.6 * life,
                       math.sin(math.pi * life))
            _splat(acc, c, c, S * 0.1, 0.9, 0.6 + 0.2 * math.sin(t * 2 * math.pi))
        elif preset == "destello":
            for i in range(n):
                life = (t + ph[i]) % 1
                x, y = c + (rad[i] - 0.8) * S * 2.0, c + (spd[i] - 0.65) * S * 1.2
                k = math.sin(math.pi * life) ** 3
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):   # estrella de 4 puntas
                    for j in range(1, 5):
                        _splat(acc, x + dx * j * S * 0.015, y + dy * j * S * 0.015, S * 0.008 + 0.7, 1.0,
                               k * (1 - j / 5))
                _splat(acc, x, y, S * 0.012 + 1, 1.0, k)
        elif preset == "veneno":
            for i in range(n):
                life = (t + ph[i]) % 1
                x = c + (rad[i] - 0.8) * S * 1.6 + math.sin(life * 6 + ang[i]) * S * 0.02
                y = S * 0.85 - life * S * 0.55
                r = S * 0.03 * (0.5 + life)
                _ring(acc, x, y, r, 1.5, 0.8, math.sin(math.pi * life) * 0.9) if r > 2 else None
                _splat(acc, x, y, r * 0.6, 0.5, math.sin(math.pi * life) * 0.5)
        out.append(acc)
    return out


def render(buffers: list[np.ndarray], size: int, ramp: np.ndarray, pixel_art: bool = True,
           palette: np.ndarray | None = None, glow: bool = False) -> list[Image.Image]:
    frames = []
    for acc in buffers:
        heat = np.clip(acc[..., 0], 0, 1)
        alpha = np.clip(acc[..., 1], 0, 1)
        idx = heat * (len(ramp) - 1)
        lo = np.floor(idx).astype(int)
        hi = np.minimum(lo + 1, len(ramp) - 1)
        fr = (idx - lo)[..., None]
        rgb = ramp[lo] * (1 - fr) + ramp[hi] * fr
        rgba = np.dstack([rgb, alpha * 255]).astype(np.uint8)
        im = Image.fromarray(rgba, "RGBA")
        if glow and not pixel_art:
            blur = im.filter(ImageFilter.GaussianBlur(acc.shape[0] / 40))
            im = Image.alpha_composite(blur, im)
        if pixel_art:
            im = im.resize((size, size), Image.Resampling.BOX)
            a = np.array(im)
            a[..., 3] = np.where(a[..., 3] > 90, 255, 0)
            im = Image.fromarray(a, "RGBA")
            pal = palette if palette is not None else ramp.astype(np.uint8)
            im = pixel.map_to_palette(im, pal)
        else:
            im = im.resize((size, size), Image.Resampling.LANCZOS)
        frames.append(im)
    return frames


def make(preset: str, out_dir: Path, name: str, size: int = 48, frames: int | None = None, seed: int = 1,
         pixel_art: bool = True, ramp: str | list | None = None, palette: np.ndarray | None = None) -> dict:
    if preset not in PRESETS:
        raise SystemExit(f"Efecto desconocido: {preset}. Opciones: {', '.join(PRESETS)}")
    p = PRESETS[preset]
    n = frames or p["frames"]
    r = hex_ramp(ramp or p["ramp"])
    imgs = render(simulate(preset, n, size, seed), size, r, pixel_art, palette, glow=not pixel_art)
    fdir = out_dir / "frames" / preset
    fdir.mkdir(parents=True, exist_ok=True)
    for f in fdir.glob("*.png"):
        f.unlink()
    for i, im in enumerate(imgs):
        im.save(fdir / f"{i:03d}.png")
    # partícula suelta (para sistemas de partículas del motor)
    part = render([simulate("impacto", 3, 16, seed)[2]], 16, r, pixel_art, palette)[0] if preset != "humo" else imgs[0]
    part_path = out_dir / f"{name}_particula.png"
    part.save(part_path)
    return {"frames_dir": str(fdir.parent), "frames": n, "loop": p["loop"], "particula": str(part_path),
            "ramp": [("%02x%02x%02x" % tuple(int(v) for v in c)) for c in r]}


# ------------------------------------------------------------------ partículas nativas
PARTICLES = {  # (cantidad, vida, velocidad, gravedad, dispersión, escala)
    "explosion": (40, 0.7, 180, 60, 180, 1.4), "humo": (24, 1.6, 30, -40, 40, 2.0),
    "fuego": (30, 0.8, 40, -90, 15, 1.0), "chispas": (30, 0.5, 220, 300, 180, 0.5),
    "impacto": (16, 0.3, 160, 0, 180, 0.6), "magia": (36, 0.9, 90, -20, 180, 0.8),
    "curar": (20, 1.2, 25, -60, 30, 0.6), "polvo": (16, 0.6, 70, 40, 70, 1.2), "tajo": (12, 0.25, 120, 0, 40, 0.5),
    "rayo": (20, 0.3, 300, 0, 10, 0.4), "portal": (40, 1.0, 50, 0, 180, 0.6), "destello": (8, 0.8, 10, 0, 180, 0.6),
    "veneno": (16, 1.4, 20, -40, 25, 0.8),
}


def godot_particles(preset: str, tex_res: str, name: str) -> str:
    amount, life, vel, grav, spread, scale = PARTICLES[preset]
    one_shot = "false" if PRESETS[preset]["loop"] else "true"
    return f"""[gd_scene load_steps=3 format=3]

[ext_resource type="Texture2D" path="{tex_res}" id="1_tex"]

[sub_resource type="ParticleProcessMaterial" id="ParticleProcessMaterial_1"]
spread = {spread}.0
initial_velocity_min = {vel * 0.5}
initial_velocity_max = {vel}
gravity = Vector3(0, {grav}, 0)
scale_min = {scale * 0.6}
scale_max = {scale}
direction = Vector3(0, -1, 0)

[node name="{name}" type="GPUParticles2D"]
amount = {amount}
lifetime = {life}
one_shot = {one_shot}
explosiveness = {0.9 if one_shot == 'true' else 0.0}
texture = ExtResource("1_tex")
process_material = SubResource("ParticleProcessMaterial_1")
"""


def godot_particles_3d(preset: str, sheet_res: str, name: str, hframes: int, vframes: int = 1, fps: float = 12,
                       scale_m: float = 0.5) -> str:
    """Partículas 3D de Godot con la hoja del efecto como flipbook (billboard aditivo, cada partícula se anima).
    Las unidades de los presets 2D (píxeles) se pasan a metros (/100)."""
    amount, life, vel, grav, spread, scale = PARTICLES[preset]
    one_shot = "false" if PRESETS[preset]["loop"] else "true"
    frames = hframes * vframes
    # Godot: anim_speed 1 = una pasada por todos los frames durante la vida de la partícula
    anim_speed = 1.0 if one_shot == "true" else round(fps * life / max(frames, 1), 3)
    return f"""[gd_scene load_steps=5 format=3]

[ext_resource type="Texture2D" path="{sheet_res}" id="1_tex"]

[sub_resource type="StandardMaterial3D" id="StandardMaterial3D_1"]
transparency = 1
blend_mode = 1
shading_mode = 0
vertex_color_use_as_albedo = true
albedo_texture = ExtResource("1_tex")
billboard_mode = 3
billboard_keep_scale = true
particles_anim_h_frames = {hframes}
particles_anim_v_frames = {vframes}
particles_anim_loop = {"false" if one_shot == "true" else "true"}

[sub_resource type="QuadMesh" id="QuadMesh_1"]
material = SubResource("StandardMaterial3D_1")
size = Vector2({scale_m}, {scale_m})

[sub_resource type="ParticleProcessMaterial" id="ParticleProcessMaterial_1"]
direction = Vector3(0, 1, 0)
spread = {spread}.0
initial_velocity_min = {vel * 0.005}
initial_velocity_max = {vel * 0.01}
gravity = Vector3(0, {-grav * 0.01}, 0)
scale_min = {scale * 0.6}
scale_max = {scale}
anim_speed_min = {anim_speed}
anim_speed_max = {anim_speed}

[node name="{name}" type="GPUParticles3D"]
amount = {amount}
lifetime = {life}
one_shot = {one_shot}
explosiveness = {0.9 if one_shot == 'true' else 0.0}
process_material = SubResource("ParticleProcessMaterial_1")
draw_pass_1 = SubResource("QuadMesh_1")
"""


def phaser_emitter(preset: str, texture_key: str) -> dict:
    amount, life, vel, grav, spread, scale = PARTICLES[preset]
    return {"texture": texture_key, "config": {
        "lifespan": int(life * 1000), "speed": {"min": vel * 0.5, "max": vel}, "gravityY": grav,
        "angle": {"min": -90 - spread, "max": -90 + spread}, "scale": {"start": scale, "end": 0},
        "alpha": {"start": 1, "end": 0}, "quantity": amount if not PRESETS[preset]["loop"] else max(1, amount // 10),
        "frequency": -1 if not PRESETS[preset]["loop"] else 50, "blendMode": "ADD"}}
