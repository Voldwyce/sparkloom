"""Copia assets al proyecto de Godot 4, corrige rutas res:// y crea escenas .tscn."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

# Archivos que acompañan a uno principal y deben viajar con él
COMPANIONS = (".tres", ".json", "_n.png", "_material.tres", "_preview.png")


def res_path(project: Path, file: Path) -> str:
    return "res://" + file.resolve().relative_to(project.resolve()).as_posix()


def _fix_paths(text: str, base_res: str, names: set[str]) -> str:
    def rep(m):
        fname = m.group(2)
        return f'path="{base_res}/{fname}"' if fname in names else m.group(0)
    return re.sub(r'path="((?:[^"]*/)?)([^"/]+)"', rep, text)


def scene_for(glb_res: str, node_name: str) -> str:
    return ("[gd_scene load_steps=2 format=3]\n\n"
            f'[ext_resource type="PackedScene" path="{glb_res}" id="1_glb"]\n\n'
            f'[node name="{node_name}" instance=ExtResource("1_glb")]\n')


def install(project: Path, subdir: str, kind: str, name: str, files: list[Path], scene: bool = True) -> list[str]:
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
            tscn = dest / f"{f.stem}.tscn"
            tscn.write_text(scene_for(f"{base}/{f.name}", node), encoding="utf-8")
            copied.append(str(tscn))
    return copied
