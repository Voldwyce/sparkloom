"""Copia assets al proyecto de Godot 4, corrige rutas res:// y crea escenas .tscn."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

GODOT_FILES = Path(__file__).resolve().parent.parent / "godot_files"

# Archivos que acompañan a uno principal y deben viajar con él
COMPANIONS = (".tres", ".json", "_n.png", "_material.tres", "_preview.png")


def res_path(project: Path, file: Path) -> str:
    return "res://" + file.resolve().relative_to(project.resolve()).as_posix()


def _fix_paths(text: str, base_res: str, names: set[str]) -> str:
    def rep(m):
        fname = m.group(2)
        return f'path="{base_res}/{fname}"' if fname in names else m.group(0)
    return re.sub(r'path="((?:[^"]*/)?)([^"/]+)"', rep, text)


def scene_for(glb_res: str, node_name: str, overrides: dict[str, str] | None = None) -> str:
    """Escena que instancia el GLB; overrides = {nodo_malla: res_material} para material_override."""
    overrides = overrides or {}
    ext = [f'[ext_resource type="PackedScene" path="{glb_res}" id="1_glb"]']
    for i, mat in enumerate(overrides.values(), start=2):
        ext.append(f'[ext_resource type="Material" path="{mat}" id="{i}_mat"]')
    out = [f"[gd_scene load_steps={len(ext) + 1} format=3]", "", *ext, "",
           f'[node name="{node_name}" instance=ExtResource("1_glb")]']
    for i, node in enumerate(overrides, start=2):
        out += ["", f'[node name="{node}" parent="."]', f'material_override = ExtResource("{i}_mat")']
    return "\n".join(out) + "\n"


def ensure_psx(project: Path, subdir: str) -> str:
    """Copia los shaders PSX una vez al proyecto y devuelve su carpeta res://."""
    dest = project / subdir / "_psx"
    dest.mkdir(parents=True, exist_ok=True)
    base = res_path(project, dest)
    for f in (GODOT_FILES / "psx").iterdir():
        text = f.read_text(encoding="utf-8").replace("res://assets/sparkloom/_psx", base)
        (dest / f.name).write_text(text, encoding="utf-8")
    return base


def psx_material(shader_res: str, tex_res: str) -> str:
    return ('[gd_resource type="ShaderMaterial" load_steps=3 format=3]\n\n'
            f'[ext_resource type="Shader" path="{shader_res}" id="1_sh"]\n'
            f'[ext_resource type="Texture2D" path="{tex_res}" id="2_tex"]\n\n'
            '[resource]\nshader = ExtResource("1_sh")\n'
            'shader_parameter/albedo_tex = ExtResource("2_tex")\n')


def install(project: Path, subdir: str, kind: str, name: str, files: list[Path], scene: bool = True,
            psx_nodes: list[str] | None = None) -> list[str]:
    if not (project / "project.godot").is_file():
        raise SystemExit(f"No hay project.godot en {project}")
    dest = project / subdir / kind / name
    dest.mkdir(parents=True, exist_ok=True)
    todo: list[Path] = []
    for f in files:
        todo.append(f)
        for suf in COMPANIONS:
            c = f.with_name(f.stem + suf) if suf.startswith("_") else f.with_suffix(suf)
            if c.is_file() and c not in todo:
                todo.append(c)
        if f.with_name(f.stem + "_material.tres").is_file():
            sh = f.parent / "sparkloom_normal.gdshader"
            if sh.is_file() and sh not in todo:
                todo.append(sh)
    names = {f.name for f in todo}
    base = res_path(project, dest)
    copied = []
    for f in todo:
        target = dest / f.name
        if f.suffix in (".tres", ".tscn"):
            target.write_text(_fix_paths(f.read_text(encoding="utf-8"), base, names), encoding="utf-8")
        else:
            shutil.copy2(f, target)
        copied.append(str(target))
        if scene and f.suffix.lower() in (".glb", ".gltf") and f in files:
            node = "".join(p.capitalize() for p in re.split(r"[^A-Za-z0-9]+", f.stem) if p) or "Asset"
            overrides = {}
            if psx_nodes:
                psx_base = ensure_psx(project, subdir)
                for mesh_node in psx_nodes:
                    tex = f.with_name(f"{mesh_node}_albedo.png")
                    if not tex.is_file():
                        continue
                    shutil.copy2(tex, dest / tex.name)
                    mat = dest / f"{mesh_node}_psx.tres"
                    mat.write_text(psx_material(f"{psx_base}/psx_lit.gdshader", f"{base}/{tex.name}"),
                                   encoding="utf-8")
                    overrides[mesh_node] = f"{base}/{mat.name}"
                    copied += [str(dest / tex.name), str(mat)]
            tscn = dest / f"{f.stem}.tscn"
            tscn.write_text(scene_for(f"{base}/{f.name}", node, overrides), encoding="utf-8")
            copied.append(str(tscn))
    return copied


def install_kit_script(project: Path, subdir: str, kit: str) -> str:
    dest = project / subdir / "kits" / kit
    dest.mkdir(parents=True, exist_ok=True)
    text = (GODOT_FILES / "kit" / "sparkloom_meshlibrary.gd").read_text(encoding="utf-8")
    text = text.replace("res://assets/sparkloom/kits/KIT_NAME", res_path(project, dest))
    out = dest / "sparkloom_meshlibrary.gd"
    out.write_text(text, encoding="utf-8")
    return str(out)


# ------------------------------------------------------------ escena de prueba
def _xform(x=0.0, y=0.0, z=0.0, yaw=0.0, pitch=0.0) -> str:
    import math
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    # base = Ry(yaw) * Rx(pitch), por columnas como en Transform3D(xx, xy, xz, yx, yy, yz, zx, zy, zz, ox, oy, oz)
    bx = (cy, 0.0, -sy)
    by = (sy * sp, cp, cy * sp)
    bz = (sy * cp, -sp, cy * cp)
    v = [*bx, *by, *bz, x, y, z]
    return "Transform3D(" + ", ".join(f"{n:.6g}" for n in v) + ")"


def _first_anim(tres: Path) -> str | None:
    m = re.search(r'"name": &"([^"]+)"', tres.read_text(encoding="utf-8"))
    return m.group(1) if m else None


def demo_scene(project: Path, subdir: str, psx_post: bool = False, spacing: float = 4.0) -> dict:
    """Escena con todo lo instalado por Sparkloom: modelos, sprites, materiales y previews 2D."""
    root = project / subdir
    dest = root / "_demo"
    dest.mkdir(parents=True, exist_ok=True)
    cam_script = dest / "sparkloom_fly_camera.gd"
    cam_script.write_text((GODOT_FILES / "sparkloom_fly_camera.gd").read_text(encoding="utf-8"), encoding="utf-8")
    ext, nodes, subs = [], [], []

    def add_ext(kind: str, path: Path) -> str:
        rid = f"{len(ext) + 1}_r"
        ext.append(f'[ext_resource type="{kind}" path="{res_path(project, path)}" id="{rid}"]')
        return rid

    scenes = sorted(p for p in root.rglob("*.tscn") if "_demo" not in p.parts)
    frames = sorted(p for p in root.rglob("*_sheet.tres") if "_demo" not in p.parts)
    mats = sorted(p for p in root.rglob("*.tres") if "materials" in p.parts and "_demo" not in p.parts)
    flat = sorted(p for p in root.rglob("*.png") if "_demo" not in p.parts and
                  (p.stem.endswith(("_icon", "_preview")) or "cards" in p.parts) and "_psx" not in p.parts)
    per_row = 6
    items = [("scene", p) for p in scenes] + [("frames", p) for p in frames] +             [("mat", p) for p in mats] + [("png", p) for p in flat]
    for i, (kind, p) in enumerate(items):
        x, z = (i % per_row) * spacing, -(i // per_row) * spacing
        label = re.sub(r"[^A-Za-z0-9_]", "_", p.stem)[:40] or f"item{i}"
        nname = f"{label}_{i}"
        if kind == "scene":
            rid = add_ext("PackedScene", p)
            nodes.append(f'[node name="{nname}" parent="." instance=ExtResource("{rid}")]\ntransform = {_xform(x, 0, z)}')
        elif kind == "frames":
            rid = add_ext("SpriteFrames", p)
            anim = _first_anim(p)
            body = [f'[node name="{nname}" type="AnimatedSprite3D" parent="."]', f"transform = {_xform(x, 1.0, z)}",
                    "billboard = 1", "texture_filter = 0", "pixel_size = 0.03", f'sprite_frames = ExtResource("{rid}")']
            if anim:
                body += [f'animation = &"{anim}"', f'autoplay = "{anim}"']
            nodes.append("\n".join(body))
        elif kind == "mat":
            rid = add_ext("Material", p)
            sid = f"SphereMesh_{i}"
            subs.append(f'[sub_resource type="SphereMesh" id="{sid}"]')
            nodes.append(f'[node name="{nname}" type="MeshInstance3D" parent="."]\ntransform = {_xform(x, 1.0, z)}\n'
                         f'mesh = SubResource("{sid}")\nmaterial_override = ExtResource("{rid}")')
        else:
            rid = add_ext("Texture2D", p)
            nodes.append(f'[node name="{nname}" type="Sprite3D" parent="."]\ntransform = {_xform(x, 1.2, z)}\n'
                         f'billboard = 1\ntexture_filter = 0\npixel_size = 0.01\ntexture = ExtResource("{rid}")')
        nodes.append(f'[node name="{nname}_label" type="Label3D" parent="."]\ntransform = {_xform(x, 2.6, z)}\n'
                     f'billboard = 1\ntext = "{p.stem}"\nfont_size = 48\npixel_size = 0.004')
    cam_id = add_ext("Script", cam_script)
    post = ""
    if psx_post and (root / "_psx" / "psx_post.gdshader").is_file():
        sh = add_ext("Shader", root / "_psx" / "psx_post.gdshader")
        subs.append(f'[sub_resource type="ShaderMaterial" id="PostMat"]\nshader = ExtResource("{sh}")')
        post = ('[node name="PSX" type="CanvasLayer" parent="."]\n\n'
                '[node name="Post" type="ColorRect" parent="PSX"]\nanchors_preset = 15\nanchor_right = 1.0\n'
                'anchor_bottom = 1.0\ngrow_horizontal = 2\ngrow_vertical = 2\nmouse_filter = 2\n'
                'material = SubResource("PostMat")')
    subs += ['[sub_resource type="Environment" id="Env"]\nbackground_mode = 1\n'
             'background_color = Color(0.06, 0.06, 0.08, 1)\nambient_light_source = 2\n'
             'ambient_light_color = Color(0.55, 0.55, 0.6, 1)\nambient_light_energy = 0.6\n'
             'fog_enabled = true\nfog_light_color = Color(0.08, 0.08, 0.1, 1)\nfog_density = 0.015',
             '[sub_resource type="PlaneMesh" id="Floor"]\nsize = Vector2(200, 200)',
             '[sub_resource type="StandardMaterial3D" id="FloorMat"]\nalbedo_color = Color(0.22, 0.22, 0.24, 1)']
    rows = max(1, (len(items) + per_row - 1) // per_row)
    cx = (min(len(items), per_row) - 1) * spacing / 2
    head = [f"[gd_scene load_steps={len(ext) + len(subs) + 1} format=3]", "", *ext, "", *(s + "\n" for s in subs)]
    base_nodes = [
        '[node name="SparkloomDemo" type="Node3D"]',
        '[node name="WorldEnvironment" type="WorldEnvironment" parent="."]\nenvironment = SubResource("Env")',
        f'[node name="Sun" type="DirectionalLight3D" parent="."]\ntransform = {_xform(0, 10, 0, 0.6, -0.9)}\n'
        'shadow_enabled = true',
        '[node name="Floor" type="MeshInstance3D" parent="."]\nmesh = SubResource("Floor")\n'
        'material_override = SubResource("FloorMat")',
        f'[node name="Camera" type="Camera3D" parent="."]\ntransform = {_xform(cx, 2.2, spacing * 1.5, 0, -0.15)}\n'
        f'current = true\nscript = ExtResource("{cam_id}")',
    ]
    text = "\n".join(head) + "\n" + "\n\n".join(base_nodes + nodes + ([post] if post else [])) + "\n"
    out = dest / "sparkloom_demo.tscn"
    out.write_text(text, encoding="utf-8")
    return {"escena": str(out), "res": res_path(project, out), "modelos": len(scenes), "sprites": len(frames),
            "materiales": len(mats), "imagenes": len(flat), "filas": rows}


# ------------------------------------------------------------------ audio
def audio_randomizer(stream_res: list[str], pitch: float = 1.08, volume_db: float = 1.5) -> str:
    """AudioStreamRandomizer: cada vez suena una variante, con un poco de tono y volumen al azar."""
    ext = [f'[ext_resource type="AudioStream" path="{r}" id="{i}_a"]' for i, r in enumerate(stream_res, 1)]
    body = [f"random_pitch = {pitch}", f"random_volume_offset_db = {volume_db}", f"streams_count = {len(stream_res)}"]
    for i in range(len(stream_res)):
        body += [f'stream_{i}/stream = ExtResource("{i + 1}_a")', f"stream_{i}/weight = 1.0"]
    return (f'[gd_resource type="AudioStreamRandomizer" load_steps={len(ext) + 1} format=3]\n\n'
            + "\n".join(ext) + "\n\n[resource]\n" + "\n".join(body) + "\n")


def loop_import(source_res: str) -> str:
    """Ajustes de importación para que Godot repita el .ogg en bucle (Godot completa el resto)."""
    return ('[remap]\n\nimporter="oggvorbisstr"\ntype="AudioStreamOggVorbis"\n\n'
            f'[deps]\n\nsource_file="{source_res}"\n\n'
            "[params]\n\nloop=true\nloop_offset=0\nbpm=0\nbeat_count=0\nbar_beats=4\n")


def install_plain(dest: Path, files: list[Path]) -> list[str]:
    """Para Unity, Unreal u otros: copia los archivos (GLB, PNG, OGG, JSON) sin recursos de Godot."""
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for f in files:
        for c in [f, f.with_suffix(".json")]:
            if c.is_file():
                shutil.copy2(c, dest / c.name)
                out.append(str(dest / c.name))
    return out


def audio_player_3d(name: str, stream_res: str, unit_size: float = 4.0, max_distance: float = 40.0) -> str:
    """Escena con un AudioStreamPlayer3D listo para colgar de un objeto (atenuación por distancia y Doppler)."""
    kind = "AudioStreamRandomizer" if stream_res.endswith(".tres") else "AudioStream"
    return f"""[gd_scene load_steps=2 format=3]

[ext_resource type="{kind}" path="{stream_res}" id="1_snd"]

[node name="{name}" type="AudioStreamPlayer3D"]
stream = ExtResource("1_snd")
attenuation_model = 0
unit_size = {unit_size}
max_distance = {max_distance}
doppler_tracking = 2
"""
