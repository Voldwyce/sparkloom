"""LoRA de estilo (o de personaje) por juego, entrenado en local con ai-toolkit (ostris).

Sparkloom prepara el dataset (imágenes + .txt con la descripción) a partir de los assets
aprobados y genera la configuración partiendo del ejemplo que trae tu ai-toolkit para el
modelo base, así no se inventa claves: solo cambia nombre, carpeta, palabra clave y pasos.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import yaml
from PIL import Image

MIN_IMAGES = 12


def collect_from_review(out_dir: Path, review: dict) -> list[tuple[Path, str]]:
    """Imágenes aprobadas en la revisión + su descripción (del sparkloom_log del asset)."""
    items = []
    for name, rec in review.items():
        if rec.get("estado") != "aprobado":
            continue
        img = rec.get("imagen")
        if not img or not Path(img).is_file():
            continue
        items.append((Path(img), describe(out_dir / name) or name.replace("-", " ")))
    return items


def describe(asset_dir: Path) -> str:
    log = asset_dir / "sparkloom_log.jsonl"
    if not log.is_file():
        return ""
    for line in reversed(log.read_text(encoding="utf-8").splitlines()):
        rec = json.loads(line)
        if rec.get("prompt"):
            return rec["prompt"].split(",")[0]
    return ""


def build_dataset(items: list[tuple[Path, str]], dest: Path, trigger: str, size: int = 1024) -> dict:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for i, (img, caption) in enumerate(items):
        im = Image.open(img).convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg.convert("RGB")
        if max(im.size) < 512:   # pixel art pequeño: se amplía sin suavizar
            f = max(1, size // max(im.size))
            im = im.resize((im.width * f, im.height * f), Image.NEAREST)
        im.save(dest / f"{i:03d}.png")
        (dest / f"{i:03d}.txt").write_text(f"{trigger}, {caption}", encoding="utf-8")
    return {"dataset": str(dest), "images": len(items), "ok": len(items) >= MIN_IMAGES}


def find_example(ai_toolkit: Path, base_hint: str) -> Path:
    ex = ai_toolkit / "config" / "examples"
    if not ex.is_dir():
        raise SystemExit(f"No encuentro {ex}. ¿Es la carpeta de ai-toolkit? (github.com/ostris/ai-toolkit)")
    keys = [k for k in ("z_image", "zimage", "z-image") if k in base_hint.lower().replace(" ", "_")] or \
        [base_hint.lower().split("/")[-1].split("-")[0]]
    cands = [p for p in sorted(ex.glob("*.yaml")) if any(k in p.name.lower() for k in keys + ["z_image", "zimage"])
             and "lora" in p.name.lower()]
    if not cands:
        raise SystemExit(f"No hay un ejemplo de LoRA para '{base_hint}' en {ex}. Actualiza ai-toolkit "
                         "o indica [training] example = ruta/al/ejemplo.yaml")
    return cands[0]


def make_config(example: Path, out: Path, name: str, dataset: Path, trigger: str, steps: int,
                rank: int, training_folder: Path) -> Path:
    cfg = yaml.safe_load(example.read_text(encoding="utf-8"))
    cfg.setdefault("config", {})["name"] = name
    procs = cfg["config"].get("process") or []
    if not procs:
        raise SystemExit(f"El ejemplo {example} no tiene config.process: revisa la versión de ai-toolkit")
    p = procs[0]
    p["training_folder"] = str(training_folder)
    p["trigger_word"] = trigger
    net = p.setdefault("network", {})
    net["linear"] = rank
    net["linear_alpha"] = rank
    if p.get("datasets"):
        p["datasets"][0]["folder_path"] = str(dataset)
        p["datasets"][0]["caption_ext"] = "txt"
    else:
        p["datasets"] = [{"folder_path": str(dataset), "caption_ext": "txt"}]
    p.setdefault("train", {})["steps"] = steps
    if "sample" in p and isinstance(p["sample"].get("prompts"), list):
        p["sample"]["prompts"] = [f"{trigger}, {s}" for s in
                                  ("a wooden chair", "a rusty lantern", "a small house", "a character standing")]
    out.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return out


def run(ai_toolkit: Path, config: Path) -> int:
    py = ai_toolkit / "venv" / "Scripts" / "python.exe"
    if not py.is_file():
        py = ai_toolkit / "venv" / "bin" / "python"
    cmd = [str(py) if py.is_file() else "python", "run.py", str(config)]
    return subprocess.call(cmd, cwd=ai_toolkit)


def latest_lora(training_folder: Path, name: str) -> Path | None:
    files = sorted((training_folder / name).glob("*.safetensors"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None
