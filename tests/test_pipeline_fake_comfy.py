"""Flujo completo contra un ComfyUI falso (sin GPU): pixel con varios motores y rig."""
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from pathlib import Path

from sparkloom import cli

from .test_core import fake_ai_sprite


class FakeComfy(BaseHTTPRequestHandler):
    jobs = {}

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
            wf = json.loads(data)["prompt"]
            pid = f"p{len(self.jobs)}"
            titles = {n.get("_meta", {}).get("title") for n in wf.values()}
            self.jobs[pid] = "rig" if "SPARKLOOM_MESH" in titles else "img"
            self._send(json.dumps({"prompt_id": pid, "node_errors": {}}).encode())
        else:
            self._send(json.dumps({"name": "subido.glb", "subfolder": "3d"}).encode())

    def do_GET(self):
        if self.path.startswith("/history/"):
            pid = self.path.rsplit("/", 1)[1]
            out = ({"9": {"result": [f"rig_{pid}.fbx"]}} if self.jobs.get(pid) == "rig"
                   else {"9": {"images": [{"filename": f"img_{pid}.png", "subfolder": "", "type": "output"}]}})
            self._send(json.dumps({pid: {"status": {"status_str": "success", "completed": True},
                                         "outputs": out}}).encode())
        elif self.path.startswith("/view") and ".png" in self.path:
            buf = io.BytesIO()
            fake_ai_sprite().save(buf, "PNG")
            self._send(buf.getvalue(), "image/png")
        elif self.path.startswith("/view"):
            self._send(b"Kaydara FBX Binary", "application/octet-stream")
        elif self.path == "/object_info/CheckpointLoaderSimple":  # un ComfyUI sin el checkpoint de Retro Diffusion
            self._send(json.dumps({"CheckpointLoaderSimple": {"input": {"required": {
                "ckpt_name": [["sd_xl_base_1.0.safetensors"]]}}}}).encode())
        else:
            self._send(b"{}")


@pytest.fixture()
def env(tmp_path):
    srv = HTTPServer(("127.0.0.1", 0), FakeComfy)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    wf_dir = tmp_path / "wf"
    wf_dir.mkdir()
    txt = {"1": {"class_type": "CLIPTextEncode", "inputs": {"text": ""}, "_meta": {"title": "SPARKLOOM_PROMPT"}}}
    (wf_dir / "a.json").write_text(json.dumps(txt), encoding="utf-8")
    (wf_dir / "b.json").write_text(json.dumps(txt), encoding="utf-8")
    edit = {"1": {"class_type": "CLIPTextEncode", "inputs": {"text": ""}, "_meta": {"title": "SPARKLOOM_PROMPT"}},
            "2": {"class_type": "LoadImage", "inputs": {"image": ""}, "_meta": {"title": "SPARKLOOM_IMAGE"}},
            "3": {"class_type": "LoraLoader", "inputs": {"lora_name": "x", "strength_model": 1.0},
                  "_meta": {"title": "SPARKLOOM_LORA"}}}
    (wf_dir / "edit.json").write_text(json.dumps(edit), encoding="utf-8")
    (wf_dir / "rig.json").write_text(json.dumps(
        {"2": {"class_type": "Load3D", "inputs": {"model_file": ""}, "_meta": {"title": "SPARKLOOM_MESH"}}}), encoding="utf-8")
    cfg = tmp_path / "sparkloom.toml"
    cfg.write_text(f'''out_dir = "{(tmp_path / 'out').as_posix()}"
[comfy]
url = "http://127.0.0.1:{srv.server_port}"
[workflows]
pixel_zimage = "{(wf_dir / 'a.json').as_posix()}"
pixel_flux = "{(wf_dir / 'b.json').as_posix()}"
pixel_sdxl = "{(wf_dir / 'nope.json').as_posix()}"
rig_mia = "{(wf_dir / 'rig.json').as_posix()}"
edit = "{(wf_dir / 'edit.json').as_posix()}"
concept = "{(wf_dir / 'a.json').as_posix()}"
[style]
lora = "mijuego.safetensors"
lora_trigger = "mjg style"
''', encoding="utf-8")
    yield tmp_path, cfg
    srv.shutdown()


def test_pixel_multi_engine(env, capsys):
    tmp, cfg = env
    assert cli.main(["--config", str(cfg), "pixel", "red blob", "--n", "2", "--size", "32",
                     "--colors", "6", "--name", "blob"]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["engines"] == {"zimage": 2, "flux": 2}  # sdxl no existe y retro no tiene modelo: se ignoran
    assert len(res["ranking"]) == 4 and res["best"].endswith(".png")
    assert (tmp / "out" / "blob" / "px" / "_contact.png").is_file()


def test_batch_sprites_icons(env, capsys):
    tmp, cfg = env
    lote = tmp / "lote.toml"
    lote.write_text('''
[[sprite]]
name = "blob"
desc = "red blob"
size = 32
n = 1
[[icon]]
name = "llave"
desc = "rusty key"
size = 24
n = 1
[[model]]
name = "silla"
desc = "chair"
''', encoding="utf-8")
    assert cli.main(["--config", str(cfg), "batch", str(lote)]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["ok"] == 2 and res["fallos"] == 1          # el modelo falla: no hay workflow concept
    from PIL import Image
    assert Image.open(tmp / "out" / "llave" / "llave_icon.png").size == (24, 24)
    assert (tmp / "out" / "blob" / "blob.png").is_file()


def test_rig(env, capsys):
    tmp, cfg = env
    mesh = tmp / "m.glb"
    mesh.write_bytes(b"glTF")
    assert cli.main(["--config", str(cfg), "rig", str(mesh), "--name", "heroe"]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["rigged"][0].endswith(".fbx")


def test_refine_ref_and_material(env, capsys):
    tmp, cfg = env
    base = tmp / "base.png"
    fake_ai_sprite().save(base)
    assert cli.main(["--config", str(cfg), "refine", str(base), "add a hood", "--n", "2", "--name", "pj"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert len(r["images"]) == 2 and Path(r["contact_sheet"]).is_file()
    assert cli.main(["--config", str(cfg), "concept", "rogue", "--ref", str(base), "--n", "1", "--name", "pj"]) == 0
    c = json.loads(capsys.readouterr().out)
    assert c["prompt"].startswith("rogue") and len(c["ranking"]) == 1
    assert cli.main(["--config", str(cfg), "material", "rusty metal", "--size", "64", "--name", "metal"]) == 0
    m = json.loads(capsys.readouterr().out)
    assert Path(m["normal"]).is_file() and Path(m["material"]).is_file()


def test_selftest_quick(env, capsys, monkeypatch):
    tmp, cfg = env
    proj = tmp / "juego"
    proj.mkdir()
    (proj / "project.godot").write_text("", encoding="utf-8")
    cfg.write_text(cfg.read_text(encoding="utf-8") + f'\n[godot]\nproject = "{proj.as_posix()}"\n', encoding="utf-8")
    from sparkloom import blender
    monkeypatch.setattr(blender, "run", lambda exe, script, args, timeout=0: {"blender": "test"})
    rc = cli.main(["--config", str(cfg), "selftest", "--quick"])
    rep = json.loads(capsys.readouterr().out)
    estados = {s["paso"]: s["estado"] for s in rep["pasos"]}
    assert rc == 0, rep
    assert estados["concepto"] == "ok" and estados["pixel"] == "ok" and estados["godot"] == "ok"
    assert (proj / "assets/sparkloom/_demo/sparkloom_demo.tscn").is_file()


def test_catalog_find_reuse(env, capsys):
    tmp, cfg = env
    assert cli.main(["--config", str(cfg), "pixel", "red potion bottle", "--n", "1", "--name", "pocion"]) == 0
    capsys.readouterr()
    assert cli.main(["--config", str(cfg), "catalog"]) == 0
    assert json.loads(capsys.readouterr().out)["assets"] >= 1
    assert cli.main(["--config", str(cfg), "find", "potion"]) == 0
    r = json.loads(capsys.readouterr().out)["resultados"]
    assert r and r[0]["id"] == "pocion"
    assert cli.main(["--config", str(cfg), "--profile", "_ejemplo", "reuse", "pocion"]) == 0
    res = json.loads(capsys.readouterr().out)
    assert Path(res["destino"]).is_dir() and "_ejemplo" in res["destino"]
