"""Flujo completo contra un ComfyUI falso (sin GPU): pixel con varios motores y rig."""
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from forja import cli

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
            self.jobs[pid] = "rig" if "FORJA_MESH" in titles else "img"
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
        else:
            self._send(b"{}")


@pytest.fixture()
def env(tmp_path):
    srv = HTTPServer(("127.0.0.1", 0), FakeComfy)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    wf_dir = tmp_path / "wf"
    wf_dir.mkdir()
    txt = {"1": {"class_type": "CLIPTextEncode", "inputs": {"text": ""}, "_meta": {"title": "FORJA_PROMPT"}}}
    (wf_dir / "a.json").write_text(json.dumps(txt))
    (wf_dir / "b.json").write_text(json.dumps(txt))
    (wf_dir / "rig.json").write_text(json.dumps(
        {"2": {"class_type": "Load3D", "inputs": {"model_file": ""}, "_meta": {"title": "FORJA_MESH"}}}))
    cfg = tmp_path / "forja.toml"
    cfg.write_text(f'''out_dir = "{(tmp_path / 'out').as_posix()}"
[comfy]
url = "http://127.0.0.1:{srv.server_port}"
[workflows]
pixel_zimage = "{(wf_dir / 'a.json').as_posix()}"
pixel_flux = "{(wf_dir / 'b.json').as_posix()}"
pixel_sdxl = "{(wf_dir / 'nope.json').as_posix()}"
rig_mia = "{(wf_dir / 'rig.json').as_posix()}"
''')
    yield tmp_path, cfg
    srv.shutdown()


def test_pixel_multi_engine(env, capsys):
    tmp, cfg = env
    assert cli.main(["--config", str(cfg), "pixel", "red blob", "--n", "2", "--size", "32",
                     "--colors", "6", "--name", "blob"]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["engines"] == {"zimage": 2, "flux": 2}  # sdxl no existe: se ignora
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
''')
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
