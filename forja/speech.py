"""Labios y subtítulos para las voces.

Labios: con Rhubarb Lip Sync (MIT, si está instalado) o, si no, por el volumen de la voz. Mismo formato
JSON que Rhubarb ({"mouthCues": [{"start", "end", "value"}]}) con las bocas A-H y X:
  A cerrada (m, b, p) · B entreabierta · C abierta · D muy abierta · E redondeada · F labios juntos (u, w)
  G dientes y labio (f, v) · H lengua (l) · X reposo
Subtítulos: SRT y WebVTT a partir de las líneas de diálogo, con cortes de 42 caracteres y 2 líneas.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from . import audio


def rhubarb_exe() -> str | None:
    return shutil.which("rhubarb")


def rhubarb_cmd(exe: str, wav: Path, out: Path, dialog: Path | None, lang: str) -> list[str]:
    """Rhubarb reconoce bien inglés; para otros idiomas su reconocedor 'phonetic' (independiente del idioma) da
    bocas mucho más fieles. El texto (--dialogFile) solo ayuda al reconocedor inglés."""
    cmd = [exe, "-f", "json", "-o", str(out)]
    if lang.lower().startswith("en"):
        if dialog:
            cmd += ["--dialogFile", str(dialog)]
    else:
        cmd += ["--recognizer", "phonetic"]
    return cmd + [str(wav)]


def lipsync(audio_path: Path, text: str | None = None, out: Path | None = None, lang: str = "es") -> dict:
    out = out or audio_path.with_name(audio_path.stem + "_labios.json")
    exe = rhubarb_exe()
    if exe:
        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "v.wav"
            audio.write(wav, audio.read(audio_path, sr=16000), sr=16000)
            dialog = None
            if text:
                dialog = Path(td) / "t.txt"
                dialog.write_text(text, encoding="utf-8")
            cmd = rhubarb_cmd(exe, wav, out, dialog, lang)
            if subprocess.run(cmd, capture_output=True).returncode == 0:
                data = json.loads(out.read_text(encoding="utf-8"))
                data["metodo"] = "rhubarb" + ("" if lang.lower().startswith("en") else " (fonético)")
                out.write_text(json.dumps(data, indent=1), encoding="utf-8")
                return data
    data = amplitude_cues(audio.read(audio_path))
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return data


def amplitude_cues(x: np.ndarray, sr: int = audio.SR, fps: int = 24) -> dict:
    """Plan B sin Rhubarb: abre más la boca cuanto más fuerte suena; cierra en silencios."""
    mono = x.mean(1) if x.ndim == 2 else x
    hop = sr // fps
    n = len(mono) // hop
    env = np.array([np.sqrt(np.mean(mono[i * hop:(i + 1) * hop] ** 2)) for i in range(n)]) if n else np.zeros(0)
    if not len(env):
        return {"mouthCues": [], "metodo": "volumen"}
    ref = np.percentile(env[env > 1e-4], 90) if (env > 1e-4).any() else 1
    cues, cur, start = [], None, 0.0
    for i, e in enumerate(env):
        k = e / (ref + 1e-9)
        v = "X" if k < 0.08 else "B" if k < 0.3 else "C" if k < 0.6 else "D"
        # variedad: alterna con bocas redondeadas en tramos largos abiertos
        if v in ("C", "D") and i % 7 == 3:
            v = "E"
        t = i / fps
        if v != cur:
            if cur is not None:
                cues.append({"start": round(start, 3), "end": round(t, 3), "value": cur})
            cur, start = v, t
    cues.append({"start": round(start, 3), "end": round(n / fps, 3), "value": cur})
    return {"mouthCues": cues, "metodo": "volumen"}


# ------------------------------------------------------------------ subtítulos
def wrap(text: str, width: int = 42, lines: int = 2) -> list[str]:
    """Parte el texto en bloques de hasta `lines` líneas de `width` caracteres."""
    words, blocks, cur = text.split(), [], []
    line = ""
    for w in words:
        if len(line) + len(w) + (1 if line else 0) <= width:
            line = f"{line} {w}".strip()
        else:
            cur.append(line)
            line = w
            if len(cur) == lines:
                blocks.append("\n".join(cur))
                cur = []
    if line:
        cur.append(line)
    if cur:
        blocks.append("\n".join(cur))
    return blocks


def _ts(t: float, sep: str) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d}{sep}{int(round((s - int(s)) * 1000)):03d}"


def build_cues(lines: list[dict], gap: float = 0.3) -> list[dict]:
    """lines: [{"texto", "segundos", "personaje"?}] -> cues con inicio/fin; los bloques largos se reparten."""
    t, cues = 0.0, []
    for ln in lines:
        dur = float(ln.get("segundos") or max(1.2, len(ln["texto"]) / 15))
        text = (f"{ln['personaje']}: " if ln.get("mostrar_nombre") and ln.get("personaje") else "") + ln["texto"]
        blocks = wrap(text)
        total = sum(len(b) for b in blocks) or 1
        for b in blocks:
            d = dur * len(b) / total
            cues.append({"inicio": t, "fin": t + d, "texto": b})
            t += d
        t += gap
    return cues


def srt(cues: list[dict]) -> str:
    return "\n".join(f"{i}\n{_ts(c['inicio'], ',')} --> {_ts(c['fin'], ',')}\n{c['texto']}\n"
                     for i, c in enumerate(cues, 1))


def vtt(cues: list[dict]) -> str:
    return "WEBVTT\n\n" + "\n".join(f"{_ts(c['inicio'], '.')} --> {_ts(c['fin'], '.')}\n{c['texto']}\n" for c in cues)
