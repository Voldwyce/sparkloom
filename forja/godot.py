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
        text = f.read_text(encoding="utf-8").replace("res://assets/forja/_psx", base)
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
            sh = f.parent / "forja_normal.gdshader"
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
    text = (GODOT_FILES / "kit" / "forja_meshlibrary.gd").read_text(encoding="utf-8")
    text = text.replace("res://assets/forja/kits/KIT_NAME", res_path(project, dest))
    out = dest / "forja_meshlibrary.gd"
    out.write_text(text, encoding="utf-8")
    return str(out)
