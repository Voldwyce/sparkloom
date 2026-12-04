"""Tráilers y vídeos cortos: cortes al ritmo de la música, los momentos con más acción y rótulos.

Entrada: clips (grabaciones del playtest u otros vídeos), una pista de música y textos.
Salida: MP4 en 16:9 (Steam, YouTube) y/o 9:16 (TikTok, Reels, Shorts) + hoja de fotogramas.
Solo ffmpeg + numpy + Pillow.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import audio

FORMATS = {"16x9": (1920, 1080), "9x16": (1080, 1920), "1x1": (1080, 1080)}
FPS = 30


def _ff(args: list[str]) -> None:
    p = subprocess.run([audio.ffmpeg(), "-v", "error", "-y", *args], capture_output=True, text=True,
                       errors="replace")
    if p.returncode != 0:
        raise audio.AudioError(f"ffmpeg falló: {p.stderr[:400]}")


def probe_duration(path: Path) -> float:
    p = subprocess.run([audio.ffmpeg(), "-i", str(path)], capture_output=True, text=True, errors="replace")
    for line in p.stderr.splitlines():
        if "Duration:" in line:
            h, m, s = line.split("Duration:")[1].split(",")[0].strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


def motion_curve(path: Path, rate: int = 4) -> np.ndarray:
    """Cuánto cambia la imagen cada 1/rate s (más = más acción)."""
    w, h = 64, 36
    p = subprocess.run([audio.ffmpeg(), "-v", "error", "-i", str(path), "-vf", f"fps={rate},scale={w}:{h},format=gray",
                        "-f", "rawvideo", "-"], capture_output=True)
    frames = np.frombuffer(p.stdout, np.uint8)
    n = len(frames) // (w * h)
    if n < 2:
        return np.zeros(max(n, 1))
    f = frames[: n * w * h].reshape(n, h, w).astype(np.float32)
    d = np.abs(np.diff(f, axis=0)).mean((1, 2))
    return np.concatenate([[d[0]], d])


def best_windows(curve: np.ndarray, rate: int, length: float, count: int, avoid: list | None = None) -> list[float]:
    """Inicios (s) de las `count` ventanas de `length` s con más movimiento, sin solaparse."""
    win = max(1, int(length * rate))
    if len(curve) <= win:
        return [0.0] * count
    score = np.convolve(curve, np.ones(win), "valid")
    score = score.copy()
    for s0 in avoid or []:
        a = int(s0 * rate)
        score[max(0, a - win): a + win] = -1
    picks = []
    for _ in range(count):
        i = int(np.argmax(score))
        if score[i] < 0:
            break
        picks.append(i / rate)
        score[max(0, i - win): i + win] = -1
    return picks


def cut_plan(beats: np.ndarray, total: float, min_cut: float = 0.9, max_cut: float = 3.0) -> list[float]:
    """Duraciones de plano que caen en golpes de la música; si no hay golpes, cortes regulares."""
    beats = beats[(beats > 0.2) & (beats < total)]
    cuts, last = [], 0.0
    for b in beats:
        if b - last >= min_cut:
            cuts.append(b - last)
            last = b
        elif not len(cuts) and b - last >= min_cut / 2:
            continue
    while sum(cuts) < total - 0.05:
        cuts.append(min(max_cut, total - sum(cuts)))
    out, acc = [], 0.0
    for c in cuts:  # partir planos demasiado largos
        while c > max_cut:
            out.append(max_cut / 2 + min_cut / 2)
            c -= out[-1]
        out.append(c)
    trimmed, acc = [], 0.0
    for c in out:
        if acc >= total - 0.05:
            break
        c = min(c, total - acc)
        if c >= 0.25:
            trimmed.append(round(c, 3))
        acc += c
    return trimmed


def _font(size: int) -> ImageFont.ImageFont:
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def title_card(text: str, size: tuple[int, int], out: Path, sub: str = "", bg=(10, 10, 14), fg=(240, 240, 240),
               logo: Path | None = None) -> Path:
    w, h = size
    im = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(im)
    y = h // 2
    if logo and logo.is_file():
        lg = Image.open(logo).convert("RGBA")
        lg.thumbnail((int(w * 0.6), int(h * 0.35)))
        im.paste(lg, ((w - lg.width) // 2, y - lg.height - 20), lg)
    big = _font(int(min(w, h) * 0.075))
    lines = _wrap(d, text, big, int(w * 0.86))
    lh = big.size + 12
    top = y - (len(lines) * lh) // 2 + (40 if logo else 0)
    for i, line in enumerate(lines):
        tw = d.textlength(line, font=big)
        d.text(((w - tw) / 2, top + i * lh), line, font=big, fill=fg)
    if sub:
        small = _font(int(min(w, h) * 0.035))
        tw = d.textlength(sub, font=small)
        d.text(((w - tw) / 2, top + len(lines) * lh + 24), sub, font=small, fill=(170, 170, 180))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


def _wrap(d, text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=font) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = wd
    return lines + ([cur] if cur else [])


def _vf(fmt: str) -> list[str]:
    """Encaje en el formato: rellena con la propia imagen desenfocada en vez de bandas negras."""
    w, h = FORMATS[fmt]
    return ["-filter_complex",
            f"[0:v]split=2[a][b];[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"boxblur=24:2,eq=brightness=-0.12[bg];[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps={FPS},format=yuv420p,setsar=1[v]", "-map", "[v]"]


def render_segment(src: Path, start: float, dur: float, fmt: str, out: Path, still: bool = False) -> Path:
    inp = (["-loop", "1", "-t", f"{dur:.3f}", "-i", str(src)] if still
           else ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src)])
    _ff([*inp, *_vf(fmt), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-t", f"{dur:.3f}",
         str(out)])
    return out


def build(clips: list[Path], music: Path | None, out_dir: Path, name: str, fmt: str = "16x9",
          seconds: float = 45, title: str = "", subtitle: str = "", end_text: str = "", logo: Path | None = None,
          title_s: float = 2.5, end_s: float = 3.0) -> dict:
    if fmt not in FORMATS:
        raise SystemExit(f"Formato desconocido {fmt}: {', '.join(FORMATS)}")
    clips = [c for c in clips if c.is_file()]
    if not clips:
        raise SystemExit("No hay clips de vídeo (graba con `sparkloom record` o pasa tus .mp4)")
    work = out_dir / f"_{fmt}"
    work.mkdir(parents=True, exist_ok=True)
    size = FORMATS[fmt]
    body = max(3.0, seconds - (title_s if title else 0) - (end_s if end_text else 0))
    beats = np.array([])
    if music:
        beats = audio.onsets(audio.read(music))
        beats = beats - (title_s if title else 0)
    plan = cut_plan(beats, body)
    info = {c: (probe_duration(c), motion_curve(c)) for c in clips}
    used: dict[Path, list[float]] = {c: [] for c in clips}
    segs, shots = [], []
    if title:
        card = title_card(title, size, work / "titulo.png", subtitle, logo=logo)
        segs.append(render_segment(card, 0, title_s, fmt, work / "s000.mp4", still=True))
    for i, dur in enumerate(plan):
        c = clips[i % len(clips)]
        total, curve = info[c]
        start = best_windows(curve, 4, dur, 1, used[c])
        start = start[0] if start else 0.0
        start = min(start, max(0.0, total - dur - 0.05))
        used[c].append(start)
        shots.append({"clip": c.name, "inicio": round(float(start), 2), "duracion": round(float(dur), 2)})
        segs.append(render_segment(c, start, dur, fmt, work / f"s{i + 1:03d}.mp4"))
    if end_text:
        card = title_card(end_text, size, work / "final.png", logo=logo)
        segs.append(render_segment(card, 0, end_s, fmt, work / "s999.mp4", still=True))
    lst = work / "lista.txt"
    lst.write_text("".join(f"file '{s.resolve().as_posix()}'\n" for s in segs), encoding="utf-8")
    silent = work / "video.mp4"
    _ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)])
    final = out_dir / f"{name}_{fmt}.mp4"
    length = probe_duration(silent)
    if music:
        _ff(["-i", str(silent), "-i", str(music), "-filter_complex",
             f"[1:a]atrim=0:{length:.3f},afade=t=out:st={max(0, length - 2.5):.3f}:d=2.5,"
             "loudnorm=I=-14:TP=-1.5:LRA=11[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
             "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(final)])
    else:
        _ff(["-i", str(silent), "-c", "copy", "-movflags", "+faststart", str(final)])
    sheet = contact(final, out_dir / f"{name}_{fmt}_fotogramas.jpg")
    res = {"video": str(final), "formato": fmt, "segundos": round(probe_duration(final), 2), "planos": shots,
           "golpes_musica": len(beats), "fotogramas": str(sheet)}
    (out_dir / f"{name}_{fmt}.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    return res


def contact(video: Path, out: Path, n: int = 12) -> Path:
    """Hoja con n fotogramas repartidos: para revisarlo sin verlo entero."""
    dur = probe_duration(video) or 1
    rate = n / dur
    _ff(["-i", str(video), "-vf", f"fps={rate:.4f},scale=320:-2,tile=4x{(n + 3) // 4}", "-frames:v", "1", str(out)])
    return out


def from_frames(frames_dir: Path, out: Path, fps: int = FPS) -> Path:
    """Secuencia PNG (Movie Maker de Godot con .png) -> MP4."""
    _ff(["-framerate", str(fps), "-pattern_type", "glob", "-i", str(frames_dir / "*.png"), "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out)])
    return out


def to_mp4(src: Path, out: Path) -> Path:
    """AVI (Movie Maker) -> MP4 ligero para compartir."""
    _ff(["-i", str(src), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-movflags", "+faststart", str(out)])
    return out
