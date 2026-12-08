"""SpriteCast con el ComfyUI local, sprite stacking y registro de fallos."""
import io
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from PIL import Image, ImageOps

from sparkloom import fallos, herramientas, spritecast, stacking

REPO = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------ SpriteCast: piezas
def test_huecos_y_reparto(tmp_path):
    wf = {"1": {"_meta": {"title": "SPARKLOOM_IMAGE_3"}}, "2": {"_meta": {"title": "SPARKLOOM_IMAGE"}},
          "3": {"_meta": {"title": "SPARKLOOM_IMAGE_2"}}, "4": {"_meta": {"title": "SPARKLOOM_PROMPT"}}}
    assert spritecast.image_slots(wf) == ["SPARKLOOM_IMAGE", "SPARKLOOM_IMAGE_2", "SPARKLOOM_IMAGE_3"]
    imgs = []
    for i in range(5):
        p = tmp_path / f"{i}.png"
        Image.new("RGB", (40 + i, 30), (i * 40, 0, 0)).save(p)
        imgs.append(p)
    a = spritecast.assign(imgs, ["SPARKLOOM_IMAGE", "SPARKLOOM_IMAGE_2", "SPARKLOOM_IMAGE_3"], tmp_path)
    assert a["SPARKLOOM_IMAGE"] == imgs[0] and a["SPARKLOOM_IMAGE_2"] == imgs[1]
    assert a["SPARKLOOM_IMAGE_3"].name == "_refs_extra.png"  # 3 sobrantes juntas en el último hueco
    b = spritecast.assign(imgs[:1], ["SPARKLOOM_IMAGE", "SPARKLOOM_IMAGE_2"], tmp_path)
    assert b["SPARKLOOM_IMAGE_2"] == imgs[0]  # faltan: se repite la guía
    with pytest.raises(spritecast.SpriteCastError):
        spritecast.assign(imgs, [], tmp_path)


def test_ajuste_al_tamano(tmp_path):
    Image.new("RGB", (300, 100), "red").save(tmp_path / "a.png")
    spritecast.fit(tmp_path / "a.png", tmp_path / "b.png", "200x200")
    im = Image.open(tmp_path / "b.png")
    assert im.size == (200, 200) and im.getpixel((0, 0)) == (255, 255, 255) and im.getpixel((100, 100)) == (255, 0, 0)
    assert spritecast.round16(1023) == 1024


def test_enganche_idempotente(tmp_path):
    sd = tmp_path / "skills" / "spritecast" / "scripts"
    sd.mkdir(parents=True)
    md = sd / "manualdraw.py"
    md.write_text("import os\n\ndef draw(prompt, imgs, out, size):\n" + spritecast.PATCH_ANCHOR + "    return 0.0\n", encoding="utf-8")
    assert spritecast.apply_patch(tmp_path) is True
    assert spritecast.apply_patch(tmp_path) is False
    assert md.read_text(encoding="utf-8").count("SPRITECAST_BACKEND") == 1 and (sd / "sparkloomdraw.py").exists()
    md.write_text("def draw(prompt, imgs, out, size):\n    pass\n", encoding="utf-8")
    with pytest.raises(spritecast.SpriteCastError):
        spritecast.apply_patch(tmp_path)


# ------------------------------------------------------------ SpriteCast: de punta a punta
class FakeEdit(BaseHTTPRequestHandler):
    state = {}

    def log_message(self, *a):
        pass

    def _s(self, b, ct="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", ct)
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        d = self.rfile.read(int(self.headers["Content-Length"]))
        st = FakeEdit.state
        if self.path == "/prompt":
            st["wf"] = json.loads(d)["prompt"]
            self._s(b'{"prompt_id":"p1","node_errors":{}}')
        else:
            st.setdefault("ups", []).append(d[d.find(b"\x89PNG"):d.rfind(b"\r\n--")])
            self._s(json.dumps({"name": f"up{len(st['ups'])}.png", "subfolder": ""}).encode())

    def do_GET(self):
        st = FakeEdit.state
        if self.path.startswith("/history/"):
            self._s(json.dumps({"p1": {"status": {"status_str": "success", "completed": True}, "outputs": {
                "9": {"images": [{"filename": "o.png", "subfolder": "", "type": "output"}]}}}}).encode())
        elif self.path.startswith("/view"):  # "dibuja" sobre la guía: la misma silueta, posterizada
            n = int(st["wf"]["2"]["inputs"]["image"][2:-4])
            g = Image.open(io.BytesIO(st["ups"][n - 1])).convert("RGB")
            w, h = st["wf"]["5"]["inputs"]["width"], st["wf"]["5"]["inputs"]["height"]
            b = io.BytesIO()
            ImageOps.posterize(g, 3).resize((w, h)).save(b, "PNG")
            self._s(b.getvalue(), "image/png")
        else:
            self._s(b"{}")


SC = herramientas.spritecast_dir()


@pytest.mark.skipif(not herramientas.spritecast_installed(SC), reason="sin SpriteCast (sparkloom herramienta spritecast)")
def test_spritecast_objeto_con_comfyui_local(tmp_path):
    pytest.importorskip("playwright")
    srv = HTTPServer(("127.0.0.1", 0), FakeEdit)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    wf = {"1": {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {"prompt": ""}, "_meta": {"title": "SPARKLOOM_PROMPT"}},
          "2": {"class_type": "LoadImage", "inputs": {"image": ""}, "_meta": {"title": "SPARKLOOM_IMAGE"}},
          "3": {"class_type": "LoadImage", "inputs": {"image": ""}, "_meta": {"title": "SPARKLOOM_IMAGE_2"}},
          "4": {"class_type": "LoadImage", "inputs": {"image": ""}, "_meta": {"title": "SPARKLOOM_IMAGE_3"}},
          "5": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1},
                "_meta": {"title": "SPARKLOOM_SIZE"}},
          "6": {"class_type": "KSampler", "inputs": {"seed": 0}}}
    (tmp_path / "wf.json").write_text(json.dumps(wf), encoding="utf-8")
    (tmp_path / "sparkloom.toml").write_text(f'[comfy]\nurl = "http://127.0.0.1:{srv.server_port}"\n'
                                         f'[workflows]\nspritecast = "{(tmp_path / "wf.json").as_posix()}"\n', encoding="utf-8")
    (tmp_path / "arcade_cabinet.json").write_text((SC / "examples" / "arcade_cabinet.json").read_text(encoding="utf-8"), encoding="utf-8")
    env = {**os.environ, "SPARKLOOM_CONFIG": str(tmp_path / "sparkloom.toml"),
           "PYTHONPATH": os.pathsep.join([str(REPO), os.environ.get("PYTHONPATH", "")])}
    for step in (["isoprop", "render", "arcade_cabinet.json"], ["isoprop", "draw", "arcade_cabinet.json", "--yes"],
                 ["isoprop", "finish", "arcade_cabinet.json"]):
        p = subprocess.run([sys.executable, "-m", "sparkloom", "spritecast", *step], cwd=tmp_path, env=env,
                           capture_output=True, text=True, timeout=600)
        assert p.returncode == 0, p.stdout[-800:] + p.stderr[-800:]
    srv.shutdown()
    d = tmp_path / "arcade_cabinet"
    assert (d / "drawn.png").exists() and (d / "sprite.png").exists()
    sent = FakeEdit.state["wf"]
    assert "arcade cabinet" in sent["1"]["inputs"]["prompt"]
    assert all(sent[k]["inputs"]["image"] for k in ("2", "3", "4"))
    meta = json.loads((d / "sprite.json").read_text(encoding="utf-8"))
    assert meta["sprite"] and meta["px_per_m"] > 0


# ------------------------------------------------------------ sprite stacking
def _strip(tmp_path, n=6, w=10, h=8):
    im = Image.new("RGBA", (w * n, h))
    for k in range(n):
        for x in range(2, w - 2):
            for y in range(2, h - 2):
                im.putpixel((k * w + x, y), (200, 40 + k * 30, 40, 255))
    p = tmp_path / "s.png"
    im.save(p)
    return p


def test_tira_render_y_horneado(tmp_path):
    p = _strip(tmp_path)
    sl = stacking.load_strip(p, 6)
    assert len(sl) == 6 and sl[0].size == (10, 8)
    with pytest.raises(ValueError):
        stacking.load_strip(p, 7)
    top = stacking.render(sl, 0, squash=1.0, spacing=1.0, outline=None)
    a = top.getbbox()
    assert a[3] - a[1] == 4 + 5  # 4 px de capa + 5 de altura (n-1)
    sheet, frames = stacking.bake(sl, 8)
    assert len(frames) == 8 and sheet.width == 8 * max(f.width for f in frames)
    assert stacking.render(sl, 0, squash=0.75).height < stacking.render(sl, 0, squash=1.0).height
    sh = stacking.shade(sl, 0.5)
    assert sh[0].getpixel((5, 4))[0] < sl[0].getpixel((5, 4))[0] and sh[-1].getpixel((5, 4)) == sl[-1].getpixel((5, 4))
    gif = stacking.preview_gif(frames, tmp_path / "g.gif")
    assert Image.open(gif).n_frames == 8


def test_apilar_desde_tira(tmp_path, capsys):
    from sparkloom import cli
    p = _strip(tmp_path)
    cli.main(["apilar", str(p), "--capas", "6", "--direcciones", "4", "--out", str(tmp_path / "o")])
    res = json.loads(capsys.readouterr().out)
    assert res["capas"] == 6 and Path(res["hoja_direcciones"]).exists() and Path(res["vista_previa"]).exists()


# ------------------------------------------------------------ fallos
def test_fallos_semilla_y_reglas(tmp_path):
    reg = tmp_path / "r.json"
    m = fallos.match(["ERROR: Node not found: \"Player/Gun\"."], fallos.load(reg), "godot")
    assert m and m[0]["id"] == "godot-nodo"
    assert not fallos.match(["Node not found: x"], fallos.load(reg), "web")
    e = fallos.add("mio", r"Boom \d+", "causa", "arreglo", "godot", "juego-a", path=reg)
    assert e["proyectos"] == ["juego-a"] and not fallos.rules(fallos.load(reg))
    res = fallos.annotate({"errores_motor": ["Boom 42"]}, "juego-b", "godot", path=reg)
    assert res["fallos_conocidos"][0]["id"] == "mio"
    assert [r["id"] for r in fallos.rules(fallos.load(reg))] == ["mio"]  # 2 proyectos: regla
    with pytest.raises(ValueError):
        fallos.add("mio", "x", "c", "a", path=reg)
    sin = fallos.annotate({"errores_motor": ["algo raro"]}, "j", path=reg)
    assert "apúntalo" in sin["fallos_conocidos"]
    assert fallos.annotate({"errores_motor": []}, "j", path=reg).get("fallos_conocidos") is None
