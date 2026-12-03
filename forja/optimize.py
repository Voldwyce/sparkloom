"""Optimización y presupuesto de tamaño.

- Texturas: avisa de las demasiado grandes y las reduce (opcional), y recomprime PNG sin perder calidad.
- Modelos GLB (web sobre todo): gltf-transform (npx) con meshopt y texturas WebP si está Node.
- Audio: recomprime música y ambientes pesados.
- Informe: tamaño por tipo, los archivos más grandes y comparación con el presupuesto de la plataforma.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from PIL import Image

# Presupuestos orientativos (MB): cámbialos en el perfil con [optimize] presupuesto_mb = ...
BUDGETS = {"web": 60, "movil": 150, "escritorio": 2000}
TYPES = {"texturas": (".png", ".jpg", ".jpeg", ".webp", ".ktx2"), "modelos": (".glb", ".gltf", ".fbx", ".bin"),
         "audio": (".ogg", ".wav", ".m4a", ".mp3", ".flac"), "video": (".mp4", ".webm", ".ogv"),
         "codigo": (".js", ".gd", ".cs", ".wasm", ".pck", ".lua", ".py")}


def kind_of(p: Path) -> str:
    return next((k for k, exts in TYPES.items() if p.suffix.lower() in exts), "otros")


def report(folder: Path, budget_mb: float | None = None, top: int = 15) -> dict:
    files = [p for p in folder.rglob("*") if p.is_file() and ".git" not in p.parts and "node_modules" not in p.parts
             and ".godot" not in p.parts]
    by: dict[str, int] = {}
    for p in files:
        by[kind_of(p)] = by.get(kind_of(p), 0) + p.stat().st_size
    total = sum(by.values())
    big = sorted(files, key=lambda p: -p.stat().st_size)[:top]
    res = {"carpeta": str(folder), "total_mb": round(total / 1048576, 2),
           "por_tipo_mb": {k: round(v / 1048576, 2) for k, v in sorted(by.items(), key=lambda t: -t[1])},
           "mas_grandes": [{"archivo": p.relative_to(folder).as_posix(), "mb": round(p.stat().st_size / 1048576, 2)}
                           for p in big]}
    if budget_mb:
        res["presupuesto_mb"] = budget_mb
        res["dentro"] = total / 1048576 <= budget_mb
    return res


def textures(folder: Path, max_px: int = 2048, pixel_max: int = 1024, apply: bool = False) -> dict:
    """Texturas mayores que el límite; con apply, las reduce y recomprime los PNG (sin pérdida)."""
    found, saved = [], 0
    for p in folder.rglob("*.png"):
        if any(part in ("node_modules", ".godot", ".git") for part in p.parts):
            continue
        try:
            im = Image.open(p)
            w, h = im.size
        except Exception:  # noqa: BLE001
            continue
        colors = im.convert("RGBA").getcolors(4096)
        pixel_art = colors is not None and len(colors) <= 256
        lim = pixel_max if pixel_art else max_px
        before = p.stat().st_size
        if max(w, h) > lim:
            found.append({"archivo": p.relative_to(folder).as_posix(), "tam": [w, h], "limite": lim})
            if apply:
                s = lim / max(w, h)
                im = im.resize((max(1, int(w * s)), max(1, int(h * s))),
                               Image.Resampling.NEAREST if pixel_art else Image.Resampling.LANCZOS)
        if apply:
            im.save(p, optimize=True)
            saved += before - p.stat().st_size
    return {"demasiado_grandes": found, "ahorro_kb": round(saved / 1024, 1) if apply else None}


def gltf_transform(src: Path, dest: Path, web: bool = True) -> dict:
    npx = shutil.which("npx")
    if not npx:
        return {"ok": False, "motivo": "sin Node/npx: instala Node.js para optimizar modelos"}
    cmd = [npx, "-y", "@gltf-transform/cli", "optimize", str(src), str(dest), "--compress", "meshopt"]
    cmd += ["--texture-compress", "webp"] if web else ["--texture-compress", "false"]
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=600)
    if p.returncode != 0 or not dest.is_file():
        return {"ok": False, "motivo": (p.stderr or p.stdout)[-400:]}
    return {"ok": True, "antes_kb": round(src.stat().st_size / 1024, 1), "despues_kb": round(dest.stat().st_size / 1024, 1)}


def models(folder: Path, web: bool, apply: bool = False) -> dict:
    out = []
    for p in folder.rglob("*.glb"):
        if any(part in ("node_modules", ".godot", ".git") for part in p.parts) or p.stem.endswith("_opt"):
            continue
        if not apply:
            out.append({"archivo": p.relative_to(folder).as_posix(), "kb": round(p.stat().st_size / 1024, 1)})
            continue
        tmp = p.with_name(p.stem + "_opt.glb")
        r = gltf_transform(p, tmp, web)
        if r.get("ok") and tmp.stat().st_size < p.stat().st_size:
            tmp.replace(p)
        elif tmp.exists():
            tmp.unlink()
        out.append({"archivo": p.relative_to(folder).as_posix(), **r})
    return {"modelos": out}


def audio_files(folder: Path, music_q: int = 4, max_mb: float = 3.0, apply: bool = False) -> dict:
    from . import audio
    heavy = []
    for p in list(folder.rglob("*.ogg")) + list(folder.rglob("*.wav")):
        if any(part in ("node_modules", ".godot", ".git") for part in p.parts):
            continue
        mb = p.stat().st_size / 1048576
        if mb > max_mb:
            item = {"archivo": p.relative_to(folder).as_posix(), "mb": round(mb, 2)}
            if apply and p.suffix == ".ogg":
                tmp = p.with_name(p.stem + "_q.ogg")
                audio.write(tmp, audio.read(p), quality=music_q)
                if tmp.stat().st_size < p.stat().st_size:
                    tmp.replace(p)
                    item["despues_mb"] = round(p.stat().st_size / 1048576, 2)
                else:
                    tmp.unlink()
            heavy.append(item)
    return {"audio_pesado": heavy}
