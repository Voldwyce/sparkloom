"""Música adaptativa: capas de intensidad que suenan sincronizadas y el juego mezcla en tiempo real.

1. Separa la pista en partes: Demucs (MIT) si está instalado (batería, bajo, voces, resto); si no, por bandas
   de frecuencia (graves, medios, agudos y percusión aproximada).
2. Recorta todo a compases completos (según el tempo detectado) para que el bucle cuadre.
3. Monta capas acumulativas: calma (base), tensión (+bajo), combate (+batería y todo).
Godot: AudioStreamSynchronized (4.3+) con todas las capas; web: ayudante con Web Audio (setIntensity).
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from . import audio

LAYERS = ("calma", "tension", "combate")


def bars_trim(x: np.ndarray, bpm: float | None, sr: int = audio.SR, beats_per_bar: int = 4) -> np.ndarray:
    """Corta a un número entero de compases (el bucle encaja con el ritmo)."""
    if not bpm or bpm <= 0:
        return x
    bar = int(round(sr * 60 / bpm * beats_per_bar))
    n = len(x) // bar
    return x[: n * bar] if n >= 1 else x


def demucs_split(src: Path, work: Path) -> dict[str, np.ndarray] | None:
    exe = shutil.which("demucs")
    cmd = [exe] if exe else None
    if cmd is None:
        import importlib.util
        import sys
        if importlib.util.find_spec("demucs") is None:
            return None
        cmd = [sys.executable, "-m", "demucs"]
    p = subprocess.run([*cmd, "-n", "htdemucs", "-o", str(work), str(src)], capture_output=True, text=True)
    if p.returncode != 0:
        return None
    stems = {f.stem: audio.read(f) for f in work.rglob("*.wav")}
    return stems if {"drums", "bass", "other"} <= set(stems) else None


def band_split(x: np.ndarray, sr: int = audio.SR) -> dict[str, np.ndarray]:
    """Plan B sin Demucs: graves (<200 Hz), medios y agudos, y una capa de golpes (transitorios)."""
    n = len(x)
    spec = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(n, 1 / sr)[:, None]

    def band(lo, hi):
        m = ((f >= lo) & (f < hi)).astype(np.float32)
        return np.fft.irfft(spec * m, n=n, axis=0).astype(np.float32)
    low, mid, high = band(0, 200), band(200, 4000), band(4000, sr / 2 + 1)
    env = np.abs(x).mean(1)
    k = max(1, sr // 200)
    smooth = np.convolve(env, np.ones(k) / k, "same")
    trans = np.clip((env - smooth * 1.4) / (smooth + 1e-4), 0, 1)
    hits = (high + low * 0.5) * trans[:, None]
    return {"bass": low, "other": mid, "drums": hits + high * 0.5, "vocals": np.zeros_like(mid)}


def build(src: Path, out: Path, name: str, use_demucs: bool = True) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    x = audio.read(src)
    bpm = audio.tempo(audio.onsets(x))
    x = bars_trim(x, bpm)
    stems, method = None, "bandas"
    if use_demucs:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td) / "in.wav"
            audio.write(tmp, x)
            stems = demucs_split(tmp, Path(td) / "sep")
            if stems:
                method = "demucs"
    if not stems:
        stems = band_split(x)
    L = min(len(v) for v in stems.values())
    stems = {k: v[:L] for k, v in stems.items()}
    base = stems["other"] + stems.get("vocals", 0) * 0.0
    layers = {"calma": base, "tension": stems["bass"], "combate": stems["drums"]}
    files, info = [], {}
    peak = max(float(np.abs(sum(layers.values())).max()), 1e-6)
    for i, lname in enumerate(LAYERS):
        y = layers[lname] / peak * 0.89          # mismo factor en todas: sumadas no saturan
        y = audio.make_loop(y, crossfade_s=0.05)
        f = out / f"{name}_{i + 1}_{lname}.ogg"
        audio.write(f, y)
        files.append(f)
        info[lname] = {"archivo": str(f), "rms_db": round(audio.db(audio.rms(y)), 1)}
    return {"capas": info, "metodo": method, "bpm": bpm, "segundos": round(L / audio.SR, 2),
            "archivos": [str(f) for f in files]}


def godot_synchronized(stream_res: list[str]) -> str:
    """AudioStreamSynchronized: todas las capas a la vez; el juego cambia el volumen de cada una."""
    ext = [f'[ext_resource type="AudioStream" path="{r}" id="{i}_a"]' for i, r in enumerate(stream_res, 1)]
    body = [f"stream_count = {len(stream_res)}"]
    for i in range(len(stream_res)):
        body += [f'stream_{i}/stream = ExtResource("{i + 1}_a")', f"stream_{i}/volume = {0.0 if i == 0 else -60.0}"]
    return (f'[gd_resource type="AudioStreamSynchronized" load_steps={len(ext) + 1} format=3]\n\n'
            + "\n".join(ext) + "\n\n[resource]\n" + "\n".join(body) + "\n")
