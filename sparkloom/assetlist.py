"""Lista de assets del juego (sparkloom-assets.toml) frente a lo que de verdad hay y se usa.

Una maqueta, un nodo vacío o un archivo que el juego no carga no cuentan como asset terminado: cada asset de la
lista tiene que estar instalado y referenciado desde el código o las escenas.
"""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

FILE = "sparkloom-assets.toml"
KINDS = ("modelo", "sprite", "tileset", "vfx", "ui", "fuente", "sfx", "ambiente", "musica", "voz", "entorno",
         "nivel", "textura", "material", "escena", "splat", "otro")
CODE_EXTS = {".gd", ".tscn", ".tres", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".cs", ".cpp", ".h", ".py", ".lua",
             ".html", ".json", ".gdshader", ".shader", ".uasset", ".tmj", ".tmx", ".ldtk"}
SKIP_DIRS = {"node_modules", ".git", ".godot", "dist", "build", "Library", "Temp", "Intermediate", "Saved",
             "_sparkloom", ".import", "out"}
HEADER = """# Lista de assets del juego: lo que el juego necesita y para qué.
# sparkloom assets check compara esta lista con lo instalado y con lo que usa el código.
#
# [[asset]]
# id = "zorro"                 # clave estable: la misma que usa Sparkloom al instalar (carpeta / manifiesto)
# tipo = "modelo"              # modelo, sprite, tileset, vfx, ui, fuente, sfx, ambiente, musica, voz, entorno...
# rol = "protagonista"         # para qué sirve en el juego
# spec = "low poly, 3k tris, animaciones idle/correr/saltar"
# fuente = "sparkloom 3d"          # cómo se consigue (sparkloom 3d, sparkloom sprite, sparkloom sfx, hecho a mano, comprado...)
# destino = ""                 # opcional: ruta en el juego si no es la de Sparkloom
"""


def load(project: Path) -> list[dict]:
    f = Path(project) / FILE
    if not f.is_file():
        return []
    return tomllib.loads(f.read_text(encoding="utf-8")).get("asset", [])


def _toml_str(v) -> str:
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def save(project: Path, assets: list[dict]) -> Path:
    lines = [HEADER]
    for a in assets:
        lines.append("[[asset]]")
        for k in ("id", "tipo", "rol", "spec", "fuente", "destino"):
            if a.get(k):
                lines.append(f"{k} = {_toml_str(a[k])}")
        lines.append("")
    f = Path(project) / FILE
    f.write_text("\n".join(lines), encoding="utf-8")
    return f


def add(project: Path, id_: str, tipo: str, rol: str = "", spec: str = "", fuente: str = "") -> list[dict]:
    if tipo not in KINDS:
        raise SystemExit(f"tipo '{tipo}': usa {', '.join(KINDS)}")
    assets = [x for x in load(project) if x.get("id") != id_]
    assets.append({"id": id_, "tipo": tipo, "rol": rol, "spec": spec, "fuente": fuente})
    save(project, assets)
    return assets


def installed(assets_root: Path) -> dict[str, list[str]]:
    """id -> archivos instalados por Sparkloom: la carpeta del asset es la que tiene archivos dentro, a cualquier
    profundidad (<assets>/models/<id>/, pero también <assets>/audio/sfx/<id>/)."""
    out: dict[str, list[str]] = {}
    root = Path(assets_root)
    if not root.is_dir():
        return out
    for d in sorted(p for p in root.rglob("*") if p.is_dir()):
        rel = d.relative_to(root).parts
        if any(x.startswith(("_", ".")) for x in rel) or len(rel) < 2:
            continue
        files = [str(f.relative_to(root)) for f in d.iterdir() if f.is_file() and f.suffix != ".import"]
        if files:
            out.setdefault(d.name, []).extend(files)
    return out


def code_files(project: Path, assets_root: Path) -> list[Path]:
    res = []
    ar = Path(assets_root).resolve()
    for f in Path(project).rglob("*"):
        if f.suffix.lower() not in CODE_EXTS or not f.is_file():
            continue
        parts = set(f.relative_to(project).parts)
        if parts & SKIP_DIRS or f.name in ("sparkloom_manifest.json", FILE):
            continue
        try:
            if f.resolve().is_relative_to(ar):
                continue  # los .tscn/.tres que crea Sparkloom junto al asset no cuentan como "usarlo"
        except OSError:
            continue
        res.append(f)
    return res


def check(project: Path, assets_root: Path) -> dict:
    project = Path(project)
    wanted = load(project)
    inst = installed(assets_root)
    texts = {}
    for f in code_files(project, assets_root):
        try:
            if f.stat().st_size < 2_000_000:
                texts[f] = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            pass
    rows = []
    for a in wanted:
        id_ = a["id"]
        pat = re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(id_)}(?![A-Za-z0-9_-])")
        users = [str(f.relative_to(project)) for f, t in texts.items() if pat.search(t)]
        dest_ok = bool(a.get("destino")) and (project / a["destino"].replace("res://", "")).exists()
        is_inst = id_ in inst or dest_ok
        estado = "en uso" if is_inst and users else "instalado sin usar" if is_inst else \
            "usado pero no existe" if users else "pendiente"
        rows.append({**{k: a.get(k, "") for k in ("id", "tipo", "rol")}, "estado": estado,
                     "usado_en": users[:5], "archivos": len(inst.get(id_, []))})
    listed = {a["id"] for a in wanted}
    extra = sorted(i for i in inst if i not in listed)
    count = {s: sum(1 for r in rows if r["estado"] == s) for s in
             ("en uso", "instalado sin usar", "usado pero no existe", "pendiente")}
    done = len(rows) and count["en uso"] == len(rows)
    return {"lista": FILE, "total": len(rows), "resumen": count, "terminado": bool(done), "assets": rows,
            "fuera_de_la_lista": extra}
