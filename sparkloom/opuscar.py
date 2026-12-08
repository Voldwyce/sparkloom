"""Lemo-Opuscar (LemoLab): biblioteca de estilos de película hechos en código para `sparkloom-motion`.

Licencia (LICENSE de su repo):
- código (core/, tools/, código de cada demo): MIT;
- guías y STYLE.md (todo *.md y los prompts de imagen): CC BY-NC 4.0, con un permiso añadido para leerlas, seguirlas,
  copiarlas y adaptarlas para hacer tus propias películas, también comerciales y de clientes;
- las películas que haces con ella son tuyas, también las comerciales, y no piden crédito.
Por eso NO se copia al repositorio de Sparkloom: se clona en externos/ (que no se sube a git) y se lee desde ahí.
Meterla en un producto o servicio comercial pide su licencia comercial (lemomo.studio@gmail.com)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from .herramientas import EXTERNOS, HerramientaError, find_git_sh

GIT = "https://github.com/lemomo-ai/lemo-opuscar.git"
COMMIT = "439b98af08b04400f8fd8a8dd19cd773c0c96532"  # 2026-12-07, revisada con Sparkloom
# sin el código de las demos, la galería ni imágenes grandes (como hace su setup.sh); `demo <slug>` las añade
SPARSE = ["/*", "!/styles/*/demo/", "!/styleboard/", "!/docs/readme/", "!/docs/cover.jpg", "!/styles/*/poster.jpg"]
LICENCIA = ("código MIT; guías y estilos CC BY-NC 4.0 con permiso para hacer tus películas (también comerciales); "
            "las películas son tuyas sin crédito")


def carpeta() -> Path:
    return EXTERNOS / "lemo-opuscar"


def instalado(base: Path | None = None) -> bool:
    b = base or carpeta()
    return (b / "AGENTS.md").is_file() and (b / "core" / "render").is_dir()


def _git(base: Path, *args: str, run=subprocess.run):
    env = {**os.environ, "MSYS_NO_PATHCONV": "1"}  # Git Bash de Windows no debe reescribir '/styles/...'
    run(["git", "-C", str(base), *args], check=True, env=env)


def instalar(base: Path | None = None, commit: str = COMMIT, deps: bool = True, run=subprocess.run) -> dict:
    """Clona solo lo necesario (guías, core/ y cada STYLE.md), lo fija en una versión revisada y, con deps,
    instala sus paquetes (Node, navegador sin ventana y Python) con su propio setup.sh."""
    base = base or carpeta()
    if not instalado(base):
        if base.exists() and any(base.iterdir()):
            shutil.rmtree(base)
        base.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", GIT, str(base)], check=True)
        _git(base, "sparse-checkout", "set", "--no-cone", *SPARSE, run=run)
    _git(base, "checkout", "-q", commit, run=run)
    res = {"lemo_opuscar": str(base), "version": commit, "licencia": LICENCIA, "estilos": len(estilos(base))}
    if deps:
        sh = find_git_sh() if os.name == "nt" else shutil.which("sh")
        if not sh:
            raise HerramientaError("Hace falta Git Bash (Windows) o sh para instalar sus paquetes")
        setup = base / "plugin" / "skills" / "lemo-opuscar" / "scripts" / "setup.sh"
        env = {**os.environ, "LEMO_OPUSCAR_HOME": str(base)}  # no está marcada como suya: no la actualiza sola
        p = run([sh, str(setup), "deps"], env=env, capture_output=True, text=True, errors="replace")
        res["paquetes"] = "instalados" if p.returncode == 0 else f"falló: {(p.stdout + p.stderr)[-800:]}"
    res["uso"] = "skill sparkloom-motion, apartado «Película con estilo» (lee AGENTS.md de la biblioteca)"
    return res


def estilos(base: Path | None = None) -> list[dict]:
    """Los estilos con su categoría, para qué sirven y si necesitan generar imágenes (✦)."""
    out = []
    for f in sorted((base or carpeta()).glob("styles/[!_]*/style.json")):  # _template no es un estilo
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        out.append({"slug": d.get("slug", f.parent.name), "nombre": d.get("en"), "categoria": d.get("category_en"),
                    "usos": d.get("uses", []), "duracion_demo": d.get("dur"),
                    "imagenes": "image-generation" in d.get("needs", []),
                    "estilo": str(f.parent / "STYLE.md")})
    return out
