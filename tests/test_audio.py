"""Sonido: procesado real con ffmpeg y flujo completo contra un ComfyUI falso que devuelve audio."""
import io
import json
import shutil
import threading
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import pytest

from sparkloom import audio, cli, godot

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")


def tone_wav(seconds=2.0, freq=330, lead=0.4, amp=0.5) -> bytes:
    sr = 22050
    t = np.arange(int(sr * seconds)) / sr
    x = amp * np.sin(2 * np.pi * freq * t) * np.minimum(1, t * 8)
    x = np.concatenate([np.zeros(int(sr * lead)), x, np.zeros(int(sr * lead))])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


class FakeAudioComfy(BaseHTTPRequestHandler):
    seen = []
    silencios = 0   # cuántas tomas devuelve en silencio antes de sonar

    def log_message(self, *a):
        pass

    def _send(self, body, ct="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", ct)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        data = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/prompt":
            FakeAudioComfy.seen.append(json.loads(data)["prompt"])
            self._send(json.dumps({"prompt_id": f"a{len(self.seen)}", "node_errors": {}}).encode())
        else:
            self._send(json.dumps({"name": "ref.wav", "subfolder": "audio"}).encode())

    def do_GET(self):
        if self.path.startswith("/history/"):
            pid = self.path.rsplit("/", 1)[1]
            out = {"9": {"audio": [{"filename": f"snd_{pid}.flac", "subfolder": "audio", "type": "output"}]}}
            self._send(json.dumps({pid: {"status": {"status_str": "success", "completed": True},
                                         "outputs": out}}).encode())
        elif self.path.startswith("/view"):
            amp = 0.5
            if FakeAudioComfy.silencios:
                FakeAudioComfy.silencios -= 1
                amp = 0.0
            self._send(tone_wav(freq=200 + 30 * len(self.seen), amp=amp), "audio/wav")
        else:
            self._send(b"{}")


@pytest.fixture()
def env(tmp_path):
    FakeAudioComfy.seen = []
    FakeAudioComfy.silencios = 0
    srv = HTTPServer(("127.0.0.1", 0), FakeAudioComfy)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    wf = tmp_path / "wf"
    wf.mkdir()
    base = {"1": {"class_type": "TextEncodeAceStepAudio", "inputs": {"tags": "", "text": ""},
                  "_meta": {"title": "SPARKLOOM_PROMPT"}},
            "2": {"class_type": "EmptyLatentAudio", "inputs": {"seconds": 10}, "_meta": {"title": "SPARKLOOM_DURATION"}},
            "3": {"class_type": "KSampler", "inputs": {"seed": 1}, "_meta": {"title": "SPARKLOOM_SEED"}}}
    music = dict(base, **{"4": {"class_type": "PrimitiveStringMultiline", "inputs": {"value": ""},
                                "_meta": {"title": "SPARKLOOM_LYRICS"}}})
    voice = {"1": {"class_type": "TTS", "inputs": {"text": ""}, "_meta": {"title": "SPARKLOOM_PROMPT"}},
             "2": {"class_type": "PrimitiveString", "inputs": {"value": ""}, "_meta": {"title": "SPARKLOOM_VOICE_DESC"}},
             "3": {"class_type": "LoadAudio", "inputs": {"audio": ""}, "_meta": {"title": "SPARKLOOM_AUDIO"}},
             "4": {"class_type": "Clone", "inputs": {"ref_audio": ["3", 0], "ref_text": "", "x_vector_only_mode": True}}}
    for n, w in (("sfx", base), ("music", music), ("voice", voice)):
        (wf / f"{n}.json").write_text(json.dumps(w), encoding="utf-8")
    proj = tmp_path / "juego"
    proj.mkdir()
    (proj / "project.godot").write_text("[application]\n", encoding="utf-8")
    cfg = tmp_path / "sparkloom.toml"
    cfg.write_text(f'''out_dir = "{(tmp_path / 'out').as_posix()}"
[comfy]
url = "http://127.0.0.1:{srv.server_port}"
[godot]
project = "{proj.as_posix()}"
assets_subdir = "assets"
[project]
naming = "snake"
[workflows]
audio_sfx = "{(wf / 'sfx.json').as_posix()}"
audio_music = "{(wf / 'music.json').as_posix()}"
audio_voice = "{(wf / 'voice.json').as_posix()}"
''', encoding="utf-8")
    yield tmp_path, cfg, proj
    srv.shutdown()


def test_loop_and_normalize():
    sr = audio.SR
    t = np.arange(int(sr * 2.9973)) / sr   # no cuadra con el ciclo: el corte salta
    x = np.stack([np.sin(2 * np.pi * 110 * t) * (0.3 + 0.2 * np.sin(t))] * 2, 1).astype(np.float32)
    assert audio.loop_seam(x) > 3          # cortado a lo bruto: salto audible
    y = audio.make_loop(x)
    assert audio.loop_seam(y) < 3
    z = audio.normalize(x * 0.01, -18)
    assert abs(audio.db(audio.rms(z)) + 18) < 1.5 and np.abs(z).max() <= 1


def test_sfx_variations_to_godot(env, capsys):
    tmp, cfg, proj = env
    cli.main(["--config", str(cfg), "sfx", "metal door slam", "--n", "3", "--seconds", "1.5", "--godot"])
    res = json.loads(capsys.readouterr().out)
    assert res["name"] == "metal_door_slam" and len(res["audios"]) == 3
    a0 = res["audios"][0]
    assert a0["archivo"].endswith("metal_door_slam_01.ogg") and not a0["avisos"]
    assert a0["segundos"] < 2.5   # silencio recortado
    assert FakeAudioComfy.seen[0]["2"]["inputs"]["seconds"] == 1.5
    t = proj / "assets/audio/sfx/metal_door_slam/metal_door_slam.tres"
    txt = t.read_text(encoding="utf-8")
    assert "AudioStreamRandomizer" in txt and "streams_count = 3" in txt
    assert 'path="res://assets/audio/sfx/metal_door_slam/metal_door_slam_02.ogg"' in txt
    assert Path(res["ondas"]).is_file()


def test_sfx_silent_take_is_regenerated(env, capsys):
    """Con efectos muy cortos el modelo a veces da silencio: se repite la toma en vez de guardar un .ogg vacío."""
    tmp, cfg, proj = env
    FakeAudioComfy.silencios = 1
    cli.main(["--config", str(cfg), "sfx", "wood knock", "--n", "1", "--seconds", "0.5"])
    res = json.loads(capsys.readouterr().out)
    assert len(FakeAudioComfy.seen) == 2
    assert res["audios"][0]["segundos"] > 0.5
    assert len(audio.read(Path(res["audios"][0]["archivo"]))) > 0
    with pytest.raises(audio.AudioError, match="silencio"):
        silencio = tmp / "silencio.wav"
        silencio.write_bytes(tone_wav(amp=0.0))
        audio.process(silencio, tmp / "x.ogg", "sfx")


def test_music_loop_lyrics(env, capsys):
    tmp, cfg, proj = env
    cli.main(["--config", str(cfg), "music", "slow synth", "--n", "1", "--loop", "--seconds", "20", "--godot"])
    res = json.loads(capsys.readouterr().out)
    assert FakeAudioComfy.seen[0]["4"]["inputs"]["value"] == "[instrumental]"
    assert "costura_bucle" in res["audios"][0]
    imp = next((proj / "assets/audio/musica").rglob("*.ogg.import"))
    assert "loop=true" in imp.read_text(encoding="utf-8")


def test_cast_and_dialogue(env, capsys):
    tmp, cfg, proj = env
    cli.main(["--config", str(cfg), "cast", "Vieja Rosa", "--desc", "anciana ronca"])
    rec = json.loads(capsys.readouterr().out)
    assert rec["id"] == "vieja_rosa" and Path(rec["ref"]).is_file()
    script = tmp / "dialogos.toml"
    script.write_text('[[linea]]\npersonaje = "Vieja Rosa"\ntexto = "No abras esa puerta."\nid = "rosa_puerta"\n'
                      '[[linea]]\npersonaje = "Nadie"\ntexto = "..."\n', encoding="utf-8")
    cli.main(["--config", str(cfg), "voice", "--script", str(script), "--godot"])
    res = json.loads(capsys.readouterr().out)
    assert [x["id"] for x in res["lineas"]] == ["rosa_puerta"]
    assert "nadie_002" in res["errores"]
    # clonar: la referencia se sube y va al nodo SPARKLOOM_AUDIO
    assert FakeAudioComfy.seen[-1]["3"]["inputs"]["audio"].endswith("ref.wav")
    man = json.loads((proj / "assets/audio/voces/_dialogos/dialogos.json").read_text(encoding="utf-8"))
    assert man["rosa_puerta"]["archivo"] == "rosa_puerta.ogg"
    assert (proj / "assets/audio/voces/vieja_rosa/rosa_puerta.ogg").is_file()


def test_cast_clona_con_texto_de_referencia(env, capsys):
    tmp, cfg, proj = env
    cli.main(["--config", str(cfg), "cast", "Vieja Rosa", "--desc", "anciana ronca"])
    muestra = json.loads(capsys.readouterr().out)["ref"]
    cli.main(["--config", str(cfg), "cast", "Guardia", "--ref", muestra, "--ref-text", "Alto ahí.",
              "--origen", "ElevenLabs Voice Design"])
    rec = json.loads(capsys.readouterr().out)
    assert rec["ref_text"] == "Alto ahí." and rec["origen"] == "ElevenLabs Voice Design"
    cli.main(["--config", str(cfg), "voice", "Guardia", "Circula.", "--id", "g1"])
    capsys.readouterr()
    nodo = FakeAudioComfy.seen[-1]["4"]["inputs"]
    assert nodo["ref_text"] == "Alto ahí." and nodo["x_vector_only_mode"] is False


def test_randomizer_resource():
    t = godot.audio_randomizer(["res://a.ogg", "res://b.ogg"])
    assert t.count("[ext_resource") == 2 and "stream_1/stream" in t


def test_batch_sound_updates_ccgs(env, capsys):
    tmp, cfg, proj = env
    (proj / ".claude").mkdir()
    (proj / "project.yaml").write_text("engine:\n  name: Godot\n", encoding="utf-8")
    spec = proj / "design/assets/specs"
    spec.mkdir(parents=True)
    (spec / "a-assets.md").write_text("## ASSET-007 — Door Slam\n\n| Field | Value |\n|---|---|\n| Category | Audio |\n"
                                      "| Naming | sfx_door_slam_01.ogg |\n\n**Generation Prompt:**\nheavy door slam\n\n"
                                      "**Status:** Needed\n", encoding="utf-8")
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("[project]", f'[ccgs]\nroot = "{proj.as_posix()}"\n[project]'), encoding="utf-8")
    cli.main(["--config", str(cfg), "ccgs", "batch", "--out", str(tmp / "l.toml")])
    capsys.readouterr()
    cli.main(["--config", str(cfg), "batch", str(tmp / "l.toml")])
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] == 1, rep
    assert "**Status:** In Progress" in (spec / "a-assets.md").read_text(encoding="utf-8")
    prov = (proj / "assets/provenance.yaml").read_text(encoding="utf-8")
    assert "assets/audio/sfx/sfx_door_slam/sfx_door_slam_01.ogg" in prov and "origin: ai" in prov
    assert (proj / "assets/audio/sfx/sfx_door_slam/sfx_door_slam.tres").is_file()
