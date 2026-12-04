"""Motores de efectos visuales.

1. spritefx (MIT, github.com/HoangLong256/spritefx): skill + CLI que compone efectos por capas en una línea
   de tiempo (anticipación, destello, bola de fuego con ruido, onda, escombros, humo) con paleta fija. Es la
   mejor calidad en pixel art y Claude puede diseñar efectos nuevos escribiendo su JSON. Motor por defecto si
   está instalado ([vfx] spritefx = carpeta del repo, con su .venv).
2. IA en ComfyUI: imagen clave (pixel/concepto) -> Wan 2.2 imagen a vídeo (Apache 2.0) -> fotogramas ->
   fondo negro a transparente -> pixel art con la paleta. Para efectos "pintados" o muy concretos.
3. Procedural de Sparkloom (vfx.py): sin instalar nada, rápido y coherente; el respaldo.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from . import pixel

# Efecto de Sparkloom -> ejemplo de spritefx más cercano (examples/<nombre>.json)
SPRITEFX_MAP = {"explosion": "explosion", "humo": "smoke_puff", "fuego": "campfire", "chispas": "hit_spark",
                "impacto": "hit_spark", "magia": "summon", "curar": "heal_potion", "polvo": "ground_slam",
                "tajo": "slash", "rayo": "lightning_strike", "portal": "portal", "veneno": "slime_splat",
                "hielo": "frost_nova", "agua": "water_splash", "meteoro": "meteor_strike", "laser": "laser_beam",
                "escudo": "hex_barrier_hit", "fuegos": "firework", "agujero_negro": "black_hole"}


def spritefx_home(cfg_value: str | None) -> Path | None:
    for c in (cfg_value, os.environ.get("SPRITEFX_HOME")):
        if c and (Path(c) / "fx" / "__main__.py").is_file():
            return Path(c)
    return None


def spritefx_python(home: Path) -> str:
    for p in (home / ".venv" / "Scripts" / "python.exe", home / ".venv" / "bin" / "python"):
        if p.is_file():
            return str(p)
    return shutil.which("python3") or "python"


def spritefx_spec(home: Path, preset_or_path: str) -> Path:
    p = Path(preset_or_path)
    if p.suffix == ".json" and p.is_file():
        return p
    name = SPRITEFX_MAP.get(preset_or_path, preset_or_path)
    spec = home / "examples" / f"{name}.json"
    if not spec.is_file():
        opts = sorted(f.stem for f in (home / "examples").glob("*.json"))
        raise SystemExit(f"spritefx no tiene '{name}'. Ejemplos: {', '.join(opts)} (o pasa tu propio JSON)")
    return spec


def run_spritefx(home: Path, spec: Path, out: Path, supersample: int = 4) -> Path:
    """`python -m fx build <spec> --out <out>`; devuelve el JSON de la hoja (sheets/<nombre>.json)."""
    out.mkdir(parents=True, exist_ok=True)
    p = subprocess.run([spritefx_python(home), "-m", "fx", "build", str(spec.resolve()), "--out", str(out.resolve()),
                        "--supersample", str(supersample)], cwd=home, capture_output=True, text=True,
                       errors="replace")
    if p.returncode != 0:
        raise SystemExit("spritefx no pudo construir el efecto (su auditoría lo para si algo está mal):\n"
                         + (p.stdout + p.stderr)[-1500:])
    sheets = sorted(out.rglob("sheets/*.json"), key=lambda f: f.stat().st_mtime)
    if not sheets:
        raise SystemExit("spritefx terminó pero no encuentro sheets/*.json")
    return sheets[-1]


def spritefx_to_frames(sheet_json: Path, frames_dir: Path, anim: str | None = None) -> dict:
    """Hoja de spritefx (una fila + JSON tipo Aseprite) -> frames sueltos para sheet.build de Sparkloom.
    Respeta la duración de cada frame repitiéndolo (ticks) y crea una animación por etiqueta."""
    meta = json.loads(sheet_json.read_text(encoding="utf-8"))
    img = Image.open(sheet_json.parent / meta["image"]).convert("RGBA")
    frames = [img.crop((f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"])) for f in meta["frames"]]
    ticks = [max(1, int(f.get("ticks", 1))) for f in meta["frames"]]
    name = anim or sheet_json.stem
    groups = {name: list(range(len(frames)))}
    for tag in meta.get("frameTags", []):
        if tag["name"] == "loop":
            groups[f"{name}_bucle"] = list(range(tag["from"], tag["to"] + 1))
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    for g, idx in groups.items():
        d = frames_dir / g
        d.mkdir(parents=True)
        k = 0
        for i in idx:
            for _ in range(ticks[i]):
                frames[i].save(d / f"{k:03d}.png")
                k += 1
    extras = {k: str(sheet_json.parent / v) for k, v in meta.get("images", {}).items() if k != "base"}
    return {"fps": meta.get("fps", 12) * 1.0, "loop": bool(meta.get("loop")), "anchor": meta.get("anchor"),
            "eventos": meta.get("events", []), "capas": extras, "paleta": meta.get("palette", []),
            "animaciones": {g: sum(ticks[k] for k in i) for g, i in groups.items()}}


# ------------------------------------------------------------------ IA (vídeo)
def black_to_alpha(img: Image.Image, floor: int = 18, soft: int = 60) -> Image.Image:
    """Efectos sobre fondo negro: la luminancia se vuelve opacidad (como un efecto aditivo)."""
    a = np.asarray(img.convert("RGB"), np.float32)
    lum = a.max(2)
    alpha = np.clip((lum - floor) / soft, 0, 1)
    rgb = np.where(alpha[..., None] > 0, a / np.maximum(alpha[..., None], 1e-3), 0)
    rgb = np.clip(rgb, 0, 255)
    return Image.fromarray(np.dstack([rgb, alpha * 255]).astype(np.uint8), "RGBA")


def video_frames(video: Path, out: Path, n: int, size: int, palette: np.ndarray | None = None,
                 pixel_art: bool = True) -> list[Path]:
    """Saca n fotogramas repartidos del vídeo, quita el fondo negro y los pasa a pixel art."""
    from . import audio
    tmp = out / "_crudos"
    tmp.mkdir(parents=True, exist_ok=True)
    for f in tmp.glob("*.png"):
        f.unlink()
    from .trailer import probe_duration
    dur = probe_duration(video) or 1
    subprocess.run([audio.ffmpeg(), "-v", "error", "-y", "-i", str(video), "-vf", f"fps={n / dur:.4f}",
                    str(tmp / "%03d.png")], check=True)
    raw = sorted(tmp.glob("*.png"))[:n]
    imgs = [black_to_alpha(Image.open(p)) for p in raw]
    pal = palette
    if pixel_art and pal is None:
        pal = pixel.shared_palette([i.resize((64, 64)) for i in imgs], 12)
    out_paths = []
    for i, im in enumerate(imgs):
        bbox = None
        im = im.resize((size, size), Image.Resampling.BOX if pixel_art else Image.Resampling.LANCZOS)
        if pixel_art:
            im = pixel.binarize_alpha(im, 100)
            im = pixel.map_to_palette(im, pal)
        _ = bbox
        p = out / f"{i:03d}.png"
        im.save(p)
        out_paths.append(p)
    return out_paths


VFX_PROMPT = ("{desc}, single game visual effect, centered, isolated on pure black background, glowing, "
              "vibrant, 2D game effect, {style}")
VFX_VIDEO_PROMPT = ("{desc} animation: the effect starts small, bursts and fades out to black, "
                    "static camera, pure black background, no camera movement")


def import_frames(src: Path, out: Path, size: int, grid: str | None = None, n: int | None = None,
                  pixel_art: bool = False, palette: np.ndarray | None = None) -> list[Path]:
    """Frames hechos fuera (EmberGen, Houdini, After Effects, JangaFX...): carpeta de PNG, hoja con rejilla
    (`grid` "8x8", orden de lectura) o vídeo. Fondo negro -> transparente si no trae alfa."""
    src = Path(src)
    out.mkdir(parents=True, exist_ok=True)
    if src.is_file() and src.suffix.lower() in (".mp4", ".webm", ".mov", ".gif", ".avi"):
        return video_frames(src, out, n or 16, size, palette, pixel_art)
    if src.is_dir():
        imgs = [Image.open(p) for p in sorted(src.glob("*.png"))]
    else:
        if not grid:
            raise SystemExit("Para una hoja de frames indica la rejilla: --grid 8x8 (columnas x filas)")
        cols, rows = (int(x) for x in grid.lower().split("x"))
        sheet = Image.open(src)
        fw, fh = sheet.width // cols, sheet.height // rows
        imgs = [sheet.crop((c * fw, r * fh, (c + 1) * fw, (r + 1) * fh)) for r in range(rows) for c in range(cols)]
        def empty(im):
            ch = im.getchannel("A") if "A" in im.getbands() else im.convert("L")
            return ch.point(lambda v: 255 if v > 8 else 0).getbbox() is None
        imgs = [im for im in imgs if not empty(im)]  # celdas vacías del final
    if not imgs:
        raise SystemExit(f"No hay frames en {src}")
    if n and len(imgs) > n:
        idx = np.linspace(0, len(imgs) - 1, n).round().astype(int)
        imgs = [imgs[i] for i in idx]
    paths = []
    for i, im in enumerate(imgs):
        rgba = im.convert("RGBA")
        if np.asarray(rgba)[..., 3].min() == 255:  # sin alfa: el negro es el fondo (render aditivo)
            rgba = black_to_alpha(rgba.convert("RGB"))
        rgba = rgba.resize((size, size), Image.Resampling.BOX if pixel_art else Image.Resampling.LANCZOS)
        if pixel_art:
            rgba = pixel.binarize_alpha(rgba, 100)
            if palette is not None:
                rgba = pixel.map_to_palette(rgba, palette)
        p = out / f"{i:03d}.png"
        rgba.save(p)
        paths.append(p)
    return paths


# ------------------------------------------------------------------ Blender (Mantaflow o volúmenes de ruido)
# preset de Sparkloom -> (modo, tipo) de blender_scripts/vfx_blender.py
BLENDER_MAP = {
    "explosion": ("sim", "explosion"), "humo": ("sim", "humo"), "polvo": ("sim", "polvo"),
    "fuego": ("ruido", "fuego"), "portal": ("ruido", "aura"), "magia": ("ruido", "aura"),
    "curar": ("ruido", "aura"), "veneno": ("ruido", "aura"),
}
BLENDER_TYPES = {"explosion": "sim", "humo": "sim", "polvo": "sim", "fuego_sim": "sim",
                 "fuego": "ruido", "aura": "ruido", "niebla": "ruido", "humo_bucle": "ruido"}


def blender_plan(preset: str, tipo: str | None = None) -> tuple[str, str]:
    """Qué hace Blender para un preset: simulación (un disparo) o ruido (bucle)."""
    if tipo:
        if tipo not in BLENDER_TYPES:
            raise SystemExit(f"--tipo {tipo}: elige entre {', '.join(BLENDER_TYPES)}")
        return BLENDER_TYPES[tipo], tipo
    if preset not in BLENDER_MAP:
        raise SystemExit(f"El motor blender no tiene '{preset}': usa {', '.join(BLENDER_MAP)} o --tipo "
                         f"({', '.join(BLENDER_TYPES)})")
    return BLENDER_MAP[preset]
