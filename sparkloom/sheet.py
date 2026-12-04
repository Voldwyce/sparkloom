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


NORMAL_SHADER = """shader_type canvas_item;
// Sparkloom: aplica el normal map del spritesheet (misma distribución que el color)
// para que el sprite reaccione a las PointLight2D / DirectionalLight2D.
uniform sampler2D normal_sheet : hint_normal, filter_nearest;
void fragment() {
\tNORMAL_MAP = texture(normal_sheet, UV).rgb;
}
"""


def _pack(imgs: dict, fw: int, fh: int, cols: int) -> Image.Image:
    sheet = Image.new("RGBA", (fw * cols, fh * len(imgs)), (0, 0, 0, 0))
    for r, fs in enumerate(imgs.values()):
        for c, im in enumerate(fs):
            sheet.paste(im, (c * fw + (fw - im.width) // 2, r * fh + (fh - im.height)), im)
    return sheet


def build(frames_dir: Path, out_png: Path, fps: float = 8, res_path: str | None = None,
          loop: bool = True, normals_dir: Path | None = None) -> dict:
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
    res_path = res_path or f"res://{out_png.name}"
    tres.write_text(godot_spriteframes(meta, res_path, loop), encoding="utf-8")
    res = {"png": str(out_png), "json": str(out_png.with_suffix(".json")), "tres": str(tres),
           "frame": [fw, fh], "animations": {k: len(v) for k, v in meta["animations"].items()}}
    if normals_dir and normals_dir.is_dir():
        n_anims = collect(normals_dir)
        n_imgs = {a: [Image.open(f).convert("RGBA") for f in n_anims.get(a, [])] for a in anims}
        if all(len(n_imgs[a]) == len(imgs[a]) for a in anims):
            n_png = out_png.with_name(out_png.stem + "_n.png")
            _pack(n_imgs, fw, fh, cols).save(n_png)
            base = res_path.rsplit("/", 1)[0]
            shader = out_png.parent / "sparkloom_normal.gdshader"
            shader.write_text(NORMAL_SHADER, encoding="utf-8")
            mat = out_png.with_name(out_png.stem + "_material.tres")
            mat.write_text(
                '[gd_resource type="ShaderMaterial" load_steps=3 format=3]\n\n'
                f'[ext_resource type="Shader" path="{base}/sparkloom_normal.gdshader" id="1_sh"]\n'
                f'[ext_resource type="Texture2D" path="{base}/{n_png.name}" id="2_nrm"]\n\n'
                '[resource]\nshader = ExtResource("1_sh")\n'
                'shader_parameter/normal_sheet = ExtResource("2_nrm")\n', encoding="utf-8")
            res.update({"normals_png": str(n_png), "material": str(mat), "shader": str(shader)})
        else:
            res["normals_error"] = "los frames de normales no coinciden con los de color"
    return res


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
