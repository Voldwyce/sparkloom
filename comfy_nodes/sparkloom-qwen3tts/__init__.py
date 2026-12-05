"""Qwen3-TTS (Apache-2.0) para Sparkloom en un entorno aparte.

ComfyUI lleva transformers 5.x y Qwen3-TTS necesita 4.57: el modelo corre en ./.venv con worker.py
y aquí solo se le pasan textos y audios. Modelos en models/tts/Qwen3TTS/<variante>.
"""
import json
import os
import subprocess
import tempfile
import threading
import uuid
import wave
from pathlib import Path

import numpy as np
import torch

import folder_paths

ROOT = Path(__file__).parent
PY = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MODELS = Path(folder_paths.models_dir) / "tts" / "Qwen3TTS"
LANGS = ["Spanish", "English", "Chinese", "Japanese", "Korean", "German", "French", "Russian", "Portuguese", "Italian", "Auto"]
_lock = threading.Lock()
_proc = [None]


def _variants(kind):
    found = sorted(p.name for p in MODELS.glob(f"Qwen3-TTS-*-{kind}") if p.is_dir()) if MODELS.exists() else []
    return found or [f"Qwen3-TTS-12Hz-1.7B-{kind}"]


def _read(proc):
    while True:
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError("El worker de Qwen3-TTS se ha cerrado (mira la consola de ComfyUI)")
        if line.startswith("@@SPK "):
            return json.loads(line[6:])


def _worker():
    p = _proc[0]
    if p is not None and p.poll() is None:
        return p
    if not PY.exists():
        raise RuntimeError(f"Falta el entorno de Qwen3-TTS ({PY}): ejecuta `sparkloom herramienta nodos` y reinicia ComfyUI")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", TORCH_COMPILE_DISABLE="1")
    env.pop("PYTHONPATH", None)
    p = subprocess.Popen([str(PY), "-I", str(ROOT / "worker.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=None, text=True, encoding="utf-8", env=env, cwd=str(ROOT))
    _read(p)  # {"ready": true}
    _proc[0] = p
    return p


def _call(req):
    with _lock:
        for intento in (0, 1):
            p = _worker()
            try:
                p.stdin.write(json.dumps(req) + "\n")
                p.stdin.flush()
                r = _read(p)
                if r.get("bye"):  # se cerró por inactividad justo ahora
                    raise RuntimeError("idle")
                break
            except (OSError, RuntimeError):
                _proc[0] = None
                if intento:
                    raise
    if not r.get("ok"):
        raise RuntimeError("Qwen3-TTS: " + r.get("error", "error desconocido"))
    return r


def _to_wav(audio, path):
    w = audio["waveform"][0].float().mean(dim=0).cpu().numpy()
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(int(audio["sample_rate"]))
        f.writeframes((np.clip(w, -1, 1) * 32767).astype(np.int16).tobytes())


def _from_wav(path):
    with wave.open(path, "rb") as f:
        sr = f.getframerate()
        a = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return {"waveform": torch.from_numpy(a.copy()).reshape(1, 1, -1), "sample_rate": sr}


def _gen(req):
    if not Path(req["model_dir"]).is_dir():
        name = Path(req["model_dir"]).name
        raise RuntimeError(f"Falta el modelo {name}: bájalo de Hugging Face (Qwen/{name}, Apache-2.0) a {MODELS / name}")
    tmp = Path(tempfile.gettempdir()) / "sparkloom_qwen3tts"
    tmp.mkdir(exist_ok=True)
    out = tmp / f"{uuid.uuid4().hex}.wav"
    req["out"] = str(out)
    try:
        _call(req)
        return _from_wav(str(out))
    finally:
        for f in (out, Path(req.get("ref_wav", out))):
            try:
                f.unlink()
            except OSError:
                pass


def _common():
    return {
        "language": (LANGS, {"default": "Spanish"}),
        "seed": ("INT", {"default": 1, "min": 0, "max": 2**31 - 1}),
        "temperature": ("FLOAT", {"default": 0.9, "min": 0.1, "max": 2.0, "step": 0.05}),
        "top_k": ("INT", {"default": 50, "min": 1, "max": 200}),
        "top_p": ("FLOAT", {"default": 1.0, "min": 0.1, "max": 1.0, "step": 0.05}),
        "repetition_penalty": ("FLOAT", {"default": 1.05, "min": 1.0, "max": 2.0, "step": 0.01}),
        "max_new_tokens": ("INT", {"default": 2048, "min": 64, "max": 8192}),
    }


def _params(kw):
    return {k: kw[k] for k in ("seed", "temperature", "top_k", "top_p", "repetition_penalty", "max_new_tokens")}


class SparkloomQwen3TTSDesign:
    """Voz nueva a partir de una descripción en texto (modelo VoiceDesign)."""
    CATEGORY = "Sparkloom/audio"
    RETURN_TYPES = ("AUDIO",)
    FUNCTION = "run"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model_variant": (_variants("VoiceDesign"),),
                             "text": ("STRING", {"multiline": True, "default": "Hola, viajero."}),
                             "voice_description": ("STRING", {"multiline": True, "default": "voz grave de hombre mayor"}),
                             **_common()}}

    def run(self, model_variant, text, voice_description, language, **kw):
        return (_gen({"op": "design", "model_dir": str(MODELS / model_variant), "text": text,
                      "instruct": voice_description, "language": language, **_params(kw)}),)


class SparkloomQwen3TTSClone:
    """Clona la voz de un audio de referencia (modelo Base). Con ref_text clona mejor; sin él usa solo el timbre."""
    CATEGORY = "Sparkloom/audio"
    RETURN_TYPES = ("AUDIO",)
    FUNCTION = "run"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model_variant": (_variants("Base"),),
                             "text": ("STRING", {"multiline": True, "default": "Hola, viajero."}),
                             "ref_audio": ("AUDIO",),
                             "ref_text": ("STRING", {"multiline": True, "default": ""}),
                             "x_vector_only_mode": ("BOOLEAN", {"default": True}),
                             **_common()}}

    def run(self, model_variant, text, ref_audio, ref_text, x_vector_only_mode, language, **kw):
        ref = Path(tempfile.gettempdir()) / "sparkloom_qwen3tts" / f"ref_{uuid.uuid4().hex}.wav"
        ref.parent.mkdir(exist_ok=True)
        _to_wav(ref_audio, str(ref))
        return (_gen({"op": "clone", "model_dir": str(MODELS / model_variant), "text": text, "ref_wav": str(ref),
                      "ref_text": ref_text, "x_vector_only": x_vector_only_mode, "language": language,
                      **_params(kw)}),)


NODE_CLASS_MAPPINGS = {"SparkloomQwen3TTSDesign": SparkloomQwen3TTSDesign,
                       "SparkloomQwen3TTSClone": SparkloomQwen3TTSClone}
NODE_DISPLAY_NAME_MAPPINGS = {"SparkloomQwen3TTSDesign": "Qwen3-TTS diseñar voz (Sparkloom)",
                              "SparkloomQwen3TTSClone": "Qwen3-TTS clonar voz (Sparkloom)"}
