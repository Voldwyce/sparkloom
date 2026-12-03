"""Motores de efectos visuales.

1. spritefx (MIT, github.com/HoangLong256/spritefx): skill + CLI que compone efectos por capas en una línea
   de tiempo (anticipación, destello, bola de fuego con ruido, onda, escombros, humo) con paleta fija. Es la
   mejor calidad en pixel art y Claude puede diseñar efectos nuevos escribiendo su JSON. Motor por defecto si
   está instalado ([vfx] spritefx = carpeta del repo, con su .venv).
2. IA en ComfyUI: imagen clave (pixel/concepto) -> Wan 2.2 imagen a vídeo (Apache 2.0) -> fotogramas ->
   fondo negro a transparente -> pixel art con la paleta. Para efectos "pintados" o muy concretos.
3. Procedural de Forja (vfx.py): sin instalar nada, rápido y coherente; el respaldo.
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

# Efecto de Forja -> ejemplo de spritefx más cercano (examples/<nombre>.json)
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
    """Hoja de spritefx (una fila + JSON tipo Aseprite) -> frames sueltos para sheet.build de Forja.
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
