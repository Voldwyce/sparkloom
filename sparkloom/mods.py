"""Juegos de Godot que aceptan mods: instala Godot Mod Loader (GodotModding, CC0) y un mod de ejemplo.

`sparkloom mods instalar [--project <juego>]` copia addons/mod_loader y addons/JSON_Schema_Validator, pone sus dos
autoloads los primeros (lo exige el cargador) y crea mods-unpacked/<Autor>-Ejemplo con su manifest.json y mod_main.gd.
Los jugadores meten sus mods como .zip en la carpeta `mods` junto al ejecutable. Guía: wiki.godotmodding.com"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from .herramientas import EXTERNOS, HerramientaError

GIT = "https://github.com/GodotModding/godot-mod-loader.git"
COMMIT = "2fbf7b0671aec9e1999617055e40c275214d3ae9"   # revisada 2026-12-09 (Godot 4.3+)
LICENCIA = "CC0 1.0 (GodotModding): sin obligaciones"
AUTOLOADS = (("ModLoaderStore", "*res://addons/mod_loader/mod_loader_store.gd"),
             ("ModLoader", "*res://addons/mod_loader/mod_loader.gd"))


def origen(base: Path | None = None, run=subprocess.run) -> Path:
    base = base or EXTERNOS / "godot-mod-loader"
    if not (base / "addons" / "mod_loader").is_dir():
        if base.exists():
            shutil.rmtree(base)
        base.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "-q", GIT, str(base)], check=True)
    run(["git", "-C", str(base), "checkout", "-q", COMMIT], check=True)
    return base


def poner_autoloads(proyecto: Path) -> None:
    """Los autoloads del cargador van los primeros de [autoload]."""
    pg = proyecto / "project.godot"
    txt = pg.read_text(encoding="utf-8")
    for nombre, _ in AUTOLOADS:
        txt = re.sub(rf"^{nombre}=.*\n", "", txt, flags=re.M)
    lineas = "".join(f'{n}="{r}"\n' for n, r in AUTOLOADS)
    if re.search(r"^\[autoload\]\s*$", txt, flags=re.M):
        txt = re.sub(r"^\[autoload\]\s*\n\n?", "[autoload]\n\n" + lineas, txt, count=1, flags=re.M)
    else:
        txt = txt.rstrip("\n") + "\n\n[autoload]\n\n" + lineas
    pg.write_text(txt, encoding="utf-8")


def mod_ejemplo(proyecto: Path, autor: str = "Sparkloom", nombre: str = "Ejemplo", version_juego: str = "0.1.0",
                version_cargador: str = "7.0.0") -> Path:
    d = proyecto / "mods-unpacked" / f"{autor}-{nombre}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "manifest.json").write_text(json.dumps({
        "name": nombre, "namespace": autor, "version_number": "0.1.0",
        "description": "Mod de ejemplo: copia esta carpeta para empezar el tuyo.", "website_url": "", "dependencies": [],
        "extra": {"godot": {"authors": [autor], "optional_dependencies": [], "compatible_game_version": [version_juego],
                            "compatible_mod_loader_version": [version_cargador], "incompatibilities": [],
                            "load_before": [], "tags": [], "config_schema": {}, "description_rich": "", "image": None}}},
        indent="\t", ensure_ascii=False) + "\n", encoding="utf-8")
    (d / "mod_main.gd").write_text(f'''extends Node
## Punto de entrada del mod. El cargador lo crea al arrancar el juego, antes que las escenas.
## - Cambiar un script del juego: ModLoaderMod.install_script_extension(ruta_a_tu_extension.gd)
##   (tu script hace `extends "res://ruta/del/original.gd"` y sobreescribe funciones llamando a super()).
## - Añadir contenido (cartas, enemigos, niveles): déjalo en esta carpeta y regístralo en _ready()
##   con la función que el juego exponga para ello.

const MOD_DIR := "{autor}-{nombre}"


func _init() -> void:
\tvar dir := ModLoaderMod.get_unpacked_dir().path_join(MOD_DIR)
\tModLoaderLog.info("cargado desde %s" % dir, MOD_DIR)


func _ready() -> void:
\t# Ejemplo: si el juego tiene un registro de contenido como autoload (p. ej. Datos con registrar(id, datos)),
\t# aquí ya existe: los autoloads del juego van detrás del cargador y el _ready de los mods corre después.
\t# var datos := get_node_or_null("/root/Datos")
\t# if datos:
\t# \tdatos.registrar("farol", {{"nombre": "Farol", "peso": 2.5}})
\tpass
''', encoding="utf-8")
    return d


def instalar(proyecto: Path, autor: str = "Sparkloom", fuente: Path | None = None, run=subprocess.run) -> dict:
    if not (proyecto / "project.godot").is_file():
        raise HerramientaError(f"{proyecto} no es un proyecto de Godot")
    src = fuente or origen(run=run)
    for addon in ("mod_loader", "JSON_Schema_Validator"):
        dst = proyecto / "addons" / addon
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src / "addons" / addon, dst)
    version = "7.0.0"
    store = proyecto / "addons" / "mod_loader" / "mod_loader_store.gd"
    m = re.search(r'MODLOADER_VERSION\s*:?=\s*"([^"]+)"', store.read_text(encoding="utf-8", errors="ignore"))
    if m:
        version = m.group(1)
    poner_autoloads(proyecto)
    ejemplo = mod_ejemplo(proyecto, autor, version_cargador=version)
    return {"mod_loader": str(proyecto / "addons" / "mod_loader"), "version": version, "licencia": LICENCIA,
            "mod_de_ejemplo": str(ejemplo),
            "siguiente": "abre el proyecto en Godot una vez; diseña el contenido del juego como datos (recursos o JSON "
                         "en carpetas) y expón una función para registrarlo, así un mod añade cartas, enemigos o "
                         "niveles sin tocar tu código. Prueba el mod de ejemplo con `sparkloom playtest` y mira el "
                         "registro. Steam Workshop: Godot Workshop Utility (ver wiki.godotmodding.com)."}
