"""Terrain3D (Tokisan Games, MIT): terreno editable y rápido para Godot 4.4+ (GDExtension en C++).

`sparkloom herramienta terrain3d --proyecto <juego>` baja la versión fijada de sus releases de GitHub y copia
addons/terrain_3d en el proyecto. Las texturas del terreno salen de los materiales PBR en mosaico de Sparkloom
(`sparkloom material`, Poly Haven, ambientCG)."""
from __future__ import annotations

import io
import json
import shutil
import urllib.request
import zipfile
from pathlib import Path

from .herramientas import HerramientaError

REPO = "TokisanGames/Terrain3D"
VERSION = "v1.0.2-stable"  # la que su autor da por buena para Godot 4.4-4.6 (Sparkloom usa 4.5)
LICENCIA = "MIT (Tokisan Games y colaboradores): incluye su LICENSE en los créditos del juego"


def _get(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "sparkloom", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL fija de GitHub)
        return r.read()


def url_zip(version: str = VERSION, get=_get) -> str:
    """La dirección del zip de esa versión, sacada de la API de GitHub (el nombre del archivo cambia entre versiones)."""
    info = json.loads(get(f"https://api.github.com/repos/{REPO}/releases/tags/{version}"))
    zips = [a["browser_download_url"] for a in info.get("assets", []) if a.get("name", "").lower().endswith(".zip")]
    if not zips:
        raise HerramientaError(f"La versión {version} de Terrain3D no tiene zip para descargar")
    return zips[0]


def instalar(proyecto: Path, version: str = VERSION, zip_path: Path | None = None, get=_get) -> dict:
    if not (proyecto / "project.godot").is_file():
        raise HerramientaError(f"{proyecto} no es un proyecto de Godot (falta project.godot)")
    data = zip_path.read_bytes() if zip_path else get(url_zip(version, get))
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        nombres = [n for n in z.namelist() if "addons/terrain_3d/" in n.replace("\\", "/")]
        if not nombres:
            raise HerramientaError("El zip no trae addons/terrain_3d")
        prefijo = nombres[0].replace("\\", "/").split("addons/terrain_3d/")[0]
        dest = proyecto / "addons" / "terrain_3d"
        if dest.exists():
            shutil.rmtree(dest)
        for n in nombres:
            rel = n.replace("\\", "/")[len(prefijo):]
            if rel.endswith("/"):
                continue
            out = proyecto / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(z.read(n))
    activar_plugin(proyecto)
    return {"terrain3d": str(proyecto / "addons" / "terrain_3d"), "version": version, "licencia": LICENCIA,
            "siguiente": "abre el proyecto en Godot una vez (registra la extensión) y añade un nodo Terrain3D; "
                         "guía: https://terrain3d.readthedocs.io"}


def activar_plugin(proyecto: Path) -> None:
    """Marca el plugin del editor como activo en project.godot (la extensión en sí se carga sola)."""
    pg = proyecto / "project.godot"
    txt = pg.read_text(encoding="utf-8")
    entrada = '"res://addons/terrain_3d/plugin.cfg"'
    if entrada in txt:
        return
    if "[editor_plugins]" in txt:
        import re  # noqa: PLC0415
        m = re.search(r"enabled=PackedStringArray\((.*?)\)", txt)
        if m:
            dentro = m.group(1).strip()
            nuevo = f"enabled=PackedStringArray({dentro + ', ' if dentro else ''}{entrada})"
            txt = txt[:m.start()] + nuevo + txt[m.end():]
        else:
            txt = txt.replace("[editor_plugins]", f"[editor_plugins]\n\nenabled=PackedStringArray({entrada})", 1)
    else:
        txt = txt.rstrip("\n") + f"\n\n[editor_plugins]\n\nenabled=PackedStringArray({entrada})\n"
    pg.write_text(txt, encoding="utf-8")
