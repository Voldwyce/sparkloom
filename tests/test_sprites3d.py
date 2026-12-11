"""sprites3d: --colors 0 deja los colores tal cual (antes fallaba en kmeans_palette con k = 0)."""
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from sparkloom import cli, pixel


def _frame(color):
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((12, 8, 52, 60), fill=color)
    return im


def test_paleta_sprites_cero_es_sin_reducir():
    fr = [_frame((200, 40, 40, 255)), _frame((30, 80, 220, 255))]
    assert pixel.paleta_sprites(fr, "", 0) is None
    pal = pixel.paleta_sprites(fr, "", 2)
    assert pal.shape == (2, 3)
    with pytest.raises(ValueError):
        pixel.kmeans_palette(np.array([[1, 2, 3], [4, 5, 6]], np.uint8), 0)


def test_sprites3d_colors_0(tmp_path, monkeypatch, capsys):
    colores = [(200, 40, 40, 255), (30, 80, 220, 255), (120, 200, 90, 255)]

    def falso_blender(exe, script, args):
        d = Path(args["out_dir"]) / "idle_s"
        d.mkdir(parents=True)
        for i, c in enumerate(colores):
            _frame(c).resize((args["size"], args["size"])).save(d / f"{i:03d}.png")
        return {"frames": len(colores)}

    monkeypatch.setattr(cli.blender, "run", falso_blender)
    cfg = tmp_path / "sparkloom.toml"
    cfg.write_text(f'out_dir = "{(tmp_path / "out").as_posix()}"\n', encoding="utf-8")
    modelo = tmp_path / "m.glb"
    modelo.write_bytes(b"")
    rc = cli.main(["--config", str(cfg), "sprites3d", str(modelo), "--name", "p", "--dirs", "1", "--size", "32",
                   "--render", "64", "--colors", "0", "--outline", "none"])
    res = json.loads(capsys.readouterr().out)
    assert rc in (0, None) and res["palette"] == []
    frames = sorted((tmp_path / "out" / "p" / "frames").rglob("*.png"))
    assert len(frames) == 3
    usados = {tuple(px[:3]) for f in frames for px in np.array(Image.open(f).convert("RGBA")).reshape(-1, 4)
              if px[3] == 255}
    assert len(usados) >= 3          # sin reducir: cada frame conserva su color
