"""Worker de Qwen3-TTS: corre en el .venv de este nodo (transformers 4.57), no en el Python de ComfyUI.

Protocolo: una petición JSON por línea en stdin; una respuesta por línea en stdout con el prefijo @@SPK.
Se cierra solo tras IDLE segundos sin trabajo para liberar la VRAM.
"""
import json
import sys
import threading
import time
import traceback
import wave

import numpy as np
import torch

IDLE = 300
_model = {"dir": None, "m": None}
_last = [time.time()]
_busy = [False]


def _reply(obj):
    sys.__stdout__.write("@@SPK " + json.dumps(obj) + "\n")
    sys.__stdout__.flush()


def _load(model_dir):
    if _model["dir"] != model_dir:
        from qwen_tts import Qwen3TTSModel
        _model["m"] = None
        torch.cuda.empty_cache()
        _model["m"] = Qwen3TTSModel.from_pretrained(model_dir, device_map="cuda:0", dtype=torch.bfloat16,
                                                    attn_implementation="sdpa")
        _model["dir"] = model_dir
    return _model["m"]


def _read_wav(path):
    with wave.open(path, "rb") as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
    return (a.reshape(-1, ch).mean(axis=1) if ch > 1 else a), sr


def _write_wav(path, a, sr):
    a = np.clip(np.asarray(a, dtype=np.float32).reshape(-1), -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes((a * 32767).astype(np.int16).tobytes())


def _run(req):
    m = _load(req["model_dir"])
    torch.manual_seed(int(req.get("seed", 0)))
    gen = {k: req[k] for k in ("top_k", "top_p", "temperature", "repetition_penalty", "max_new_tokens") if k in req}
    if req["op"] == "design":
        wavs, sr = m.generate_voice_design(text=req["text"], language=req["language"], instruct=req["instruct"], **gen)
    else:
        ref = _read_wav(req["ref_wav"])
        ref_text = (req.get("ref_text") or "").strip() or None
        wavs, sr = m.generate_voice_clone(text=req["text"], language=req["language"], ref_audio=ref, ref_text=ref_text,
                                          x_vector_only_mode=ref_text is None or bool(req.get("x_vector_only")), **gen)
    _write_wav(req["out"], wavs[0], sr)
    return {"ok": True, "sr": int(sr), "seconds": len(wavs[0]) / sr}


def _watchdog():
    while True:
        time.sleep(10)
        if not _busy[0] and time.time() - _last[0] > IDLE:
            _reply({"bye": "idle"})
            sys.__stdout__.flush()
            import os
            os._exit(0)


def main():
    sys.stdout = sys.stderr  # lo que impriman las librerías no ensucia el protocolo
    threading.Thread(target=_watchdog, daemon=True).start()
    _reply({"ready": True})
    for line in sys.stdin:
        if not line.strip():
            continue
        _busy[0] = True
        try:
            _reply(_run(json.loads(line)))
        except Exception as e:
            traceback.print_exc()
            _reply({"ok": False, "error": f"{type(e).__name__}: {e}"})
        _last[0] = time.time()
        _busy[0] = False


if __name__ == "__main__":
    main()
