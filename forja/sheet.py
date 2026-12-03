"""Empaqueta frames en un spritesheet + JSON + SpriteFrames (.tres) de Godot 4.

Estructura de entrada:  frames_dir/<animacion>/<n>.png
(una fila por animación, en orden alfabético; frames ordenados por número).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image


def _num(p: Path):
    m = re.findall(r"\d+", p.stem)
    return (int(m[-1]) if m else 0, p.name)


def collect(frames_dir: Path) -> dict[str, list[Path]]:
    anims = {}
    for d in sorted(p for p in frames_dir.iterdir() if p.is_dir()):
        frames = sorted(d.glob("*.png"), key=_num)
        if frames:
            anims[d.name] = frames
    if not anims:  # carpeta plana = una sola animación
        frames = sorted(frames_dir.glob("*.png"), key=_num)
        if frames:
            anims["default"] = frames
    return anims


def build(frames_dir: Path, out_png: Path, fps: float = 8, res_path: str | None = None,
          loop: bool = True) -> dict:
    anims = collect(frames_dir)
    if not anims:
        raise SystemExit(f"No hay frames PNG en {frames_dir}")
    imgs = {a: [Image.open(f).convert("RGBA") for f in fs] for a, fs in anims.items()}
    fw = max(i.width for fs in imgs.values() for i in fs)
    fh = max(i.height for fs in imgs.values() for i in fs)
    cols = max(len(fs) for fs in imgs.values())
    sheet = Image.new("RGBA", (fw * cols, fh * len(imgs)), (0, 0, 0, 0))
    meta = {"frame_w": fw, "frame_h": fh, "fps": fps, "animations": {}}
    for r, (name, fs) in enumerate(imgs.items()):
        rects = []
        for c, im in enumerate(fs):
            x, y = c * fw + (fw - im.width) // 2, r * fh + (fh - im.height)
            sheet.paste(im, (x, y), im)
            rects.append([c * fw, r * fh, fw, fh])
        meta["animations"][name] = rects
    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png)
    out_png.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    tres = out_png.with_suffix(".tres")
    tres.write_text(godot_spriteframes(meta, res_path or f"res://{out_png.name}", loop),
                    encoding="utf-8")
    return {"png": str(out_png), "json": str(out_png.with_suffix(".json")), "tres": str(tres),
            "frame": [fw, fh], "animations": {k: len(v) for k, v in meta["animations"].items()}}


def godot_spriteframes(meta: dict, texture_res: str, loop: bool = True) -> str:
    subs, anims, n = [], [], 0
    for name, rects in meta["animations"].items():
        frames = []
        for x, y, w, h in rects:
            sid = f"AtlasTexture_{n}"
            subs.append(f'[sub_resource type="AtlasTexture" id="{sid}"]\n'
                        f'atlas = ExtResource("1_tex")\nregion = Rect2({x}, {y}, {w}, {h})\n')
            frames.append('{\n"duration": 1.0,\n"texture": SubResource("%s")\n}' % sid)
            n += 1
        anims.append('{\n"frames": [%s],\n"loop": %s,\n"name": &"%s",\n"speed": %.1f\n}'
                     % (", ".join(frames), "true" if loop else "false", name, meta["fps"]))
    head = (f'[gd_resource type="SpriteFrames" load_steps={n + 2} format=3]\n\n'
            f'[ext_resource type="Texture2D" path="{texture_res}" id="1_tex"]\n\n')
    return head + "\n".join(subs) + "\n[resource]\nanimations = [" + ", ".join(anims) + "]\n"
