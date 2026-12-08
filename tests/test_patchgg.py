"""trompe y anymove (patch.gg) con el ComfyUI local: enganches, pintar vistas, filmar y el puente."""
import base64
import io
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from PIL import Image

from sparkloom import bridge, config, patchgg

REPO = Path(__file__).resolve().parent.parent


class FakeClient:
    """Cliente de ComfyUI falso: guarda lo que recibe y devuelve una imagen o un vídeo."""

    def __init__(self, out_ext=".png", size=(700, 700)):
        self.ups, self.sent, self.ext, self.size = {}, None, out_ext, size

    def upload_image(self, p):
        name = f"up{len(self.ups)}_{Path(p).name}"
        self.ups[name] = Path(p).read_bytes()
        return name

    def run(self, wf, dest, exts):
        self.sent = wf
        dest = Path(dest)
        dest.mkdir(parents=True, exist_ok=True)
        f = dest / f"out{self.ext}"
        if self.ext == ".png":
            Image.new("RGB", self.size, (200, 150, 90)).save(f)
        else:
            f.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
        return [f]


def _cfg(tmp_path, **wfs):
    lines = ["[workflows]"]
    for k, nodes in wfs.items():
        p = tmp_path / f"{k}.json"
        p.write_text(json.dumps(nodes), encoding="utf-8")
        lines.append(f'{k} = "{p.as_posix()}"')
    for k in ("nivel_pintar", "nivel_rellenar", "anymove_video", "edit", "inpaint", "vfx_video"):
        if k not in wfs:  # que no se cuelen los workflows reales del repo
            lines.append(f'{k} = "{(tmp_path / "no_existe" / f"{k}.json").as_posix()}"')
    (tmp_path / "sparkloom.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return config.load(str(tmp_path / "sparkloom.toml"))


EDIT = {"1": {"class_type": "CLIPTextEncode", "inputs": {"text": ""}, "_meta": {"title": "SPARKLOOM_PROMPT"}},
        "2": {"class_type": "LoadImage", "inputs": {"image": ""}, "_meta": {"title": "SPARKLOOM_IMAGE"}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": 1, "height": 1}, "_meta": {"title": "SPARKLOOM_SIZE"}},
        "6": {"class_type": "KSampler", "inputs": {"seed": 0}, "_meta": {"title": "SPARKLOOM_SEED"}}}
INPAINT = {**EDIT, "3": {"class_type": "LoadImage", "inputs": {"image": ""}, "_meta": {"title": "SPARKLOOM_MASK"}}}


def _data_url(im):
    b = io.BytesIO()
    im.save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


# ------------------------------------------------------------ enganches
def test_aplicar_es_idempotente_y_avisa(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hola\nmundo\n", encoding="utf-8")
    assert patchgg._apply(f, "hola\n", "hola\nSPARK\n", "SPARK") is True
    assert patchgg._apply(f, "hola\n", "hola\nSPARK\n", "SPARK") is False
    assert f.read_text(encoding="utf-8").count("SPARK") == 1
    with pytest.raises(patchgg.PatchError):
        patchgg._apply(f, "no está", "x", "OTRO")


@pytest.mark.skipif(not patchgg.trompe_installed(), reason="sin trompe (sparkloom herramienta trompe)")
def test_trompe_enganchado():
    root = patchgg.trompe_dir()
    assert patchgg.patch_trompe(root) == []  # ya estaba todo
    assert "'local-edit'" in (root / "src/providers/models.ts").read_text(encoding="utf-8")
    assert "/api/sparkloom" in (root / "vite.config.ts").read_text(encoding="utf-8")


@pytest.mark.skipif(not patchgg.anymove_installed(), reason="sin anymove (sparkloom herramienta anymove)")
def test_anymove_enganchado():
    root = patchgg.anymove_dir()
    assert patchgg.patch_anymove(root) == []
    gen = (root / "mocap/generate.py").read_text(encoding="utf-8")
    assert 'name == "local"' in gen and "REF = ref" in gen
    compile(gen, "generate.py", "exec")


# ------------------------------------------------------------ pintar (trompe)
def test_pintar_vista_entera_y_relleno(tmp_path):
    cfg = _cfg(tmp_path, edit=EDIT, inpaint=INPAINT)
    view = _data_url(Image.new("RGB", (512, 512), (128, 128, 128)))
    c = FakeClient()
    png = patchgg.paint({"kind": "edit", "prompt": "piedra", "image": view, "seed": 3, "size": 512}, cfg, tmp_path / "w", c)
    assert Image.open(io.BytesIO(png)).size == (512, 512)  # al tamaño de la vista aunque el modelo devuelva otro
    assert c.sent["1"]["inputs"]["text"] == "piedra" and c.sent["5"]["inputs"]["width"] == 512
    assert "3" not in c.sent and c.sent["6"]["inputs"]["seed"] == 3
    m = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    m.paste((255, 255, 255, 255), (0, 0, 256, 512))
    c2 = FakeClient()
    patchgg.paint({"kind": "fill", "prompt": "rellena", "image": view, "mask": _data_url(m), "seed": 1, "size": 512},
                  cfg, tmp_path / "w", c2)
    mask = Image.open(io.BytesIO(c2.ups[c2.sent["3"]["inputs"]["image"]]))
    assert mask.getpixel((10, 10)) == (255, 255, 255) and mask.getpixel((400, 10)) == (0, 0, 0)


def test_pintar_sin_workflow(tmp_path):
    cfg = _cfg(tmp_path)
    with pytest.raises(patchgg.PatchError):
        patchgg.paint({"kind": "edit", "image": _data_url(Image.new("RGB", (8, 8)))}, cfg, tmp_path, FakeClient())


def test_puente_pinta(tmp_path):
    from http.server import ThreadingHTTPServer
    jobs = bridge.Jobs(tmp_path / "puente")
    jobs.cfg, jobs.client = _cfg(tmp_path, edit=EDIT), FakeClient()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), bridge.make_handler(jobs))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    body = json.dumps({"kind": "edit", "prompt": "p", "image": _data_url(Image.new("RGB", (64, 64))), "size": 256}).encode()
    r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/v1/paint", body,
                                                      {"Content-Type": "application/json"}))
    assert r.headers["content-type"] == "image/png" and Image.open(io.BytesIO(r.read())).size == (256, 256)
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/v1/paint", b"{}",
                                                      {"Content-Type": "application/json"}))
    assert e.value.code == 400
    srv.shutdown()


# ------------------------------------------------------------ filmar (anymove)
def test_tamano_de_video():
    assert patchgg.video_size(1280, 720) == (832, 464)
    assert patchgg.video_size(640, 360, 1280) == (1280, 720)


def test_filmar_con_wan(tmp_path):
    wan = {"1": {"class_type": "CLIPTextEncode", "inputs": {"text": ""}, "_meta": {"title": "SPARKLOOM_PROMPT"}},
           "2": {"class_type": "LoadImage", "inputs": {"image": ""}, "_meta": {"title": "SPARKLOOM_IMAGE"}},
           "5": {"class_type": "WanImageToVideo", "inputs": {"width": 1, "height": 1, "length": 1},
                 "_meta": {"title": "SPARKLOOM_SIZE"}}}
    cfg = _cfg(tmp_path, vfx_video=wan)
    ref = tmp_path / "ref.png"
    Image.new("RGB", (1280, 720), "white").save(ref)
    c = FakeClient(".mp4")
    out = patchgg.film(ref, "the wolf howls", tmp_path / "v" / "local.mp4", 5, 4, cfg=cfg, client=c)
    assert out.exists() and not (tmp_path / "v" / "_sparkloom").exists()
    assert c.sent["5"]["inputs"] == {"width": 832, "height": 464, "length": 81}
    (tmp_path / "sin").mkdir()
    with pytest.raises(patchgg.PatchError):  # sin workflow de vídeo
        patchgg.film(ref, "x", tmp_path / "w.mp4", cfg=_cfg(tmp_path / "sin"), client=c)
