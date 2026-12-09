"""Funciones que comparten varios módulos de comandos (cli_3d, cli_2d, cli_juego, cli_sonido, cli_publicar, cli_herramientas).
Se registran en build_parser de cli.py a través de cli_extra.add_parsers."""
from __future__ import annotations

import shutil

from pathlib import Path

from . import engines


def C():
    from . import cli
    return cli


GODOT_FILES = Path(__file__).resolve().parent.parent / "godot_files"


def project_info(cfg, a=None) -> tuple[Path | None, str, str]:
    proj = getattr(a, "project", None) or cfg.get("godot", "project")
    root = Path(proj) if proj else None
    eid = engines.get(getattr(a, "engine", None) or cfg.get("project", "engine")
                      or (engines.detect(root)[0] if root else "godot")).id
    return root, (cfg.get("godot", "assets_subdir") or "assets/sparkloom").strip("/"), eid


def godot_helper(cfg, rel: str) -> str | None:
    """Copia un script de ayuda de Godot (juice, labios, música, niveles) a <assets>/_sparkloom/ una vez."""
    root, sub, eid = project_info(cfg)
    if not root or eid != "godot":
        return None
    src = GODOT_FILES / rel
    dest = root / sub / "_sparkloom" / Path(rel).name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.is_file() or dest.read_text(encoding="utf-8") != src.read_text(encoding="utf-8"):
        shutil.copy2(src, dest)
    return str(dest)


def res_of(cfg, *parts: str) -> str:
    _, sub, _ = project_info(cfg)
    return "res://" + "/".join([sub, *parts])
