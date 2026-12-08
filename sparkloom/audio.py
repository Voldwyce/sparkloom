"""Audio: limpieza, volumen, bucles sin corte, ritmo y vistas de onda (sin dependencias: ffmpeg + numpy).

Claude no puede escuchar: por eso cada audio se mide (duración, silencio, saturación, volumen,
brillo) y se dibuja su forma de onda, y la decisión final la toma el usuario en `review`.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SR = 44100

# Volumen objetivo (RMS en dBFS) por tipo: los efectos más presentes que la música de fondo
TARGET_RMS = {"sfx": -18.0, "ui": -20.0, "voice": -19.0, "music": -20.0, "ambience": -24.0}


class AudioError(RuntimeError):
    pass


def ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise AudioError("Falta ffmpeg (winget install Gyan.FFmpeg) y que esté en el PATH")
    return exe


def read(path: Path, sr: int = SR) -> np.ndarray:
    """Cualquier formato -> float32 (n, 2) a sr Hz."""
    cmd = [ffmpeg(), "-v", "error", "-i", str(path), "-f", "f32le", "-acodec", "pcm_f32le",
           "-ac", "2", "-ar", str(sr), "-"]
    out = subprocess.run(cmd, capture_output=True)
    if out.returncode != 0:
        raise AudioError(f"ffmpeg no pudo leer {path}: {out.stderr.decode(errors='replace')[:300]}")
    return np.frombuffer(out.stdout, np.float32).reshape(-1, 2).copy()


def write(path: Path, x: np.ndarray, sr: int = SR, quality: int = 6) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    x = np.clip(np.asarray(x, np.float32), -1, 1)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    codec = {".ogg": ["-c:a", "libvorbis", "-q:a", str(quality)], ".wav": ["-c:a", "pcm_s16le"],
             ".mp3": ["-c:a", "libmp3lame", "-q:a", "2"], ".flac": ["-c:a", "flac"],
             ".m4a": ["-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"]}.get(path.suffix.lower())
    if codec is None:
        raise AudioError(f"Formato no soportado: {path.suffix}")
    cmd = [ffmpeg(), "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-", *codec, str(path)]
    out = subprocess.run(cmd, input=x.tobytes(), capture_output=True)
    if out.returncode != 0:
        raise AudioError(f"ffmpeg no pudo escribir {path}: {out.stderr.decode(errors='replace')[:300]}")
    return path


def db(v: float) -> float:
    return float(20 * np.log10(max(v, 1e-9)))


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0


def trim_silence(x: np.ndarray, sr: int = SR, thr_db: float = -50, pad_ms: float = 15) -> np.ndarray:
    env = np.abs(x).max(1)
    loud = np.nonzero(env > 10 ** (thr_db / 20))[0]
    if not len(loud):
        return x[:0]
    pad = int(sr * pad_ms / 1000)
    return x[max(0, loud[0] - pad): min(len(x), loud[-1] + pad)]


def is_silent(x: np.ndarray, thr_db: float = -50) -> bool:
    return not len(x) or float(np.abs(x).max()) <= 10 ** (thr_db / 20)


def fade(x: np.ndarray, sr: int = SR, in_ms: float = 4, out_ms: float = 30) -> np.ndarray:
    x = x.copy()
    a, b = min(len(x), int(sr * in_ms / 1000)), min(len(x), int(sr * out_ms / 1000))
    if a:
        x[:a] *= np.linspace(0, 1, a)[:, None]
    if b:
        x[-b:] *= np.linspace(1, 0, b)[:, None]
    return x


def normalize(x: np.ndarray, target_rms_db: float, ceiling_db: float = -1.0) -> np.ndarray:
    """Lleva el volumen medio al objetivo sin pasar del techo (limitador suave)."""
    r = rms(x)
    if r < 1e-6:
        return x
    y = x * (10 ** (target_rms_db / 20) / r)
    ceil = 10 ** (ceiling_db / 20)
    peak = np.abs(y).max()
    if peak > ceil:  # compresión suave de picos: tanh por encima del 70 % del techo
        knee = 0.7 * ceil
        over = np.abs(y) > knee
        y[over] = np.sign(y[over]) * (knee + (ceil - knee) * np.tanh((np.abs(y[over]) - knee) / (ceil - knee)))
    return y.astype(np.float32)


def make_loop(x: np.ndarray, sr: int = SR, crossfade_s: float = 1.5) -> np.ndarray:
    """Bucle sin corte: el final se funde con el principio (potencia constante)."""
    cf = int(min(crossfade_s * sr, len(x) // 3))
    if cf < 16:
        return x
    t = np.linspace(0, np.pi / 2, cf)[:, None]
    y = x[: len(x) - cf].copy()
    y[:cf] = x[:cf] * np.sin(t) + x[len(x) - cf:] * np.cos(t)
    return y


def loop_seam(x: np.ndarray, sr: int = SR) -> float:
    """Salto al repetir comparado con los saltos normales entre muestras vecinas (<1 = inaudible)."""
    if len(x) < 64:
        return 99.0
    jump = float(np.abs(x[-1] - x[0]).max())
    typical = float(np.percentile(np.abs(np.diff(x, axis=0)).max(1), 95)) + 1e-6
    return round(jump / typical, 3)


def onsets(x: np.ndarray, sr: int = SR, hop: int = 512) -> np.ndarray:
    """Golpes/beats aproximados (segundos) por aumento de energía espectral."""
    mono = x.mean(1)
    n = len(mono) // hop
    if n < 4:
        return np.array([])
    frames = mono[: n * hop].reshape(n, hop) * np.hanning(hop)
    spec = np.abs(np.fft.rfft(frames, axis=1))
    flux = np.maximum(np.diff(np.log1p(spec), axis=0), 0).sum(1)
    flux = (flux - flux.mean()) / (flux.std() + 1e-9)
    k = 8
    peaks = [i for i in range(k, len(flux) - k) if flux[i] == flux[i - k:i + k].max() and flux[i] > 1.0]
    return np.array(peaks) * hop / sr


def tempo(beats: np.ndarray) -> float | None:
    if len(beats) < 4:
        return None
    iv = np.diff(beats)
    iv = iv[(iv > 0.25) & (iv < 1.5)]
    if not len(iv):
        return None
    return round(float(60 / np.median(iv)), 1)


def analyze(x: np.ndarray, sr: int = SR) -> dict:
    mono = x.mean(1) if x.ndim == 2 else x
    env = np.abs(mono)
    silent = float((env < 10 ** (-50 / 20)).mean()) if len(env) else 1.0
    clip = float((np.abs(x) >= 0.999).mean()) if len(x) else 0.0
    if len(mono) > 2048:
        sp = np.abs(np.fft.rfft(mono[: sr * 10] * np.hanning(min(len(mono), sr * 10))))
        f = np.fft.rfftfreq(min(len(mono), sr * 10), 1 / sr)
        centroid = float((sp * f).sum() / (sp.sum() + 1e-9))
    else:
        centroid = 0.0
    return {"segundos": round(len(x) / sr, 2), "rms_db": round(db(rms(x)), 1),
            "pico_db": round(db(float(np.abs(x).max()) if len(x) else 0), 1),
            "silencio": round(silent, 3), "saturado": round(clip, 5), "brillo_hz": round(centroid)}


def problems(info: dict, kind: str) -> list[str]:
    out = []
    if info["segundos"] < 0.05:
        out.append("vacío o casi vacío")
    if info["silencio"] > 0.6 and kind not in ("ambience",):
        out.append("mucho silencio")
    if info["saturado"] > 0.001:
        out.append("saturado (distorsión)")
    if info["rms_db"] < -45:
        out.append("demasiado bajo")
    return out


def waveform_png(x: np.ndarray, path: Path, w: int = 640, h: int = 140, title: str = "") -> Path:
    mono = x.mean(1) if x.ndim == 2 and len(x) else np.zeros(1)
    img = Image.new("RGB", (w, h), (24, 23, 30))
    d = ImageDraw.Draw(img)
    if len(mono) > w:
        chunks = np.array_split(np.abs(mono), w)
        peaks = np.array([c.max() for c in chunks])
        rmss = np.array([np.sqrt(np.mean(c ** 2)) for c in chunks])
        mid = h // 2
        for i in range(w):
            d.line([(i, mid - peaks[i] * mid), (i, mid + peaks[i] * mid)], fill=(90, 160, 220))
            d.line([(i, mid - rmss[i] * mid), (i, mid + rmss[i] * mid)], fill=(170, 220, 255))
    d.text((6, 4), title[:80], fill=(230, 230, 230))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def process(src: Path, dest: Path, kind: str, loop: bool = False, max_s: float | None = None,
            crossfade_s: float = 1.5) -> dict:
    """Limpia y deja listo para el juego: recorte, fundidos, volumen y (opcional) bucle."""
    x = read(src)
    if is_silent(x):
        raise AudioError(f"{src.name} está en silencio: el modelo no generó sonido; vuelve a generarlo")
    if kind in ("sfx", "ui", "voice"):
        x = trim_silence(x, pad_ms=10 if kind != "voice" else 60)
    if max_s and len(x) > max_s * SR:
        x = x[: int(max_s * SR)]
    if loop:
        x = make_loop(x, crossfade_s=crossfade_s)
    else:
        x = fade(x, in_ms=2 if kind in ("sfx", "ui") else 10, out_ms=30 if kind != "music" else 1500)
    x = normalize(x, TARGET_RMS.get(kind, -20.0))
    write(dest, x)
    info = analyze(x)
    if loop:
        info["costura_bucle"] = loop_seam(x)
    if kind == "music":
        info["bpm_aprox"] = tempo(onsets(x))
    info["avisos"] = problems(info, kind)
    return info
