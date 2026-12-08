"""Plan A, tarea A4.2: revisión de cerca. `process` deja las vistas de cerca en su propia lámina y `sparkloom revisar`
las hace para un modelo ya hecho. Sin Blender: se simula su resultado."""
import json
from pathlib import Path

from PIL import Image

from sparkloom import blender, cli
from sparkloom.config import Config


def _png(p: Path) -> str:
    p.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 64), (200, 120, 120)).save(p)
    return str(p)


def test_revisar_un_modelo_hecho(tmp_path, monkeypatch, capsys):
    (tmp_path / "silla").mkdir()
    (tmp_path / "silla" / "silla.glb").write_bytes(b"glTF")
    pedidos = []

    def falso(exe, script, args, timeout=3600):
        pedidos.append((script, args))
        out = Path(args["out_dir"])
        return {"vistas_cerca": [_png(out / f"{args['name']}_cerca_{v}.png") for v in ("front", "34", "side", "back", "arriba")]}
    monkeypatch.setattr(blender, "run", falso)
    cli.main(["revisar", str(tmp_path / "silla")])
    res = json.loads(capsys.readouterr().out)
    assert pedidos[0][0] == "vistas_cerca.py" and pedidos[0][1]["size"] == 1024
    assert pedidos[0][1]["input"].endswith("silla.glb") and pedidos[0][1]["name"] == "silla"
    assert Path(res["lamina"]).name == "_cerca.png" and Image.open(res["lamina"]).size[0] == 3 * 640
    assert "fix-texture" in res["siguiente"] and "créditos" in res["siguiente"]


def test_process_separa_las_vistas_de_cerca(tmp_path, monkeypatch):
    cfg = Config({"out_dir": str(tmp_path / "out")})
    d = tmp_path / "out" / "mesa_cerca" / "preview"   # un modelo que se llama "…_cerca" no confunde nada
    normales = [_png(d / f"mesa_cerca_{v}.png") for v in ("front", "34", "side", "back", "wire")]
    cerca = [_png(d / f"mesa_cerca_cerca_{v}.png") for v in ("front", "34", "side", "back", "arriba")]

    def falso(exe, script, args, timeout=3600):
        assert args.get("cerca", True)   # se piden por defecto
        return {"output": str(tmp_path / "mesa.glb"), "previews": normales, "previews_cerca": cerca}
    monkeypatch.setattr(blender, "run", falso)
    res = cli.process(cfg, tmp_path / "raw.glb", "mesa_cerca", "prop", {"retopo": "none"})
    assert Image.open(res["contact_sheet"]).size[0] == 5 * 320   # solo las normales
    assert Path(res["cerca"]).name == "_cerca.png" and Image.open(res["cerca"]).size[0] == 3 * 640
