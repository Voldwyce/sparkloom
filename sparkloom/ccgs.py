"""Puente con Claude-Code-Game-Studios (CCGS): leer el proyecto, sus fichas de assets y devolverle
los resultados (estado de cada ficha y procedencia de cada archivo), respetando sus convenciones.

- project.yaml / technical-preferences.md -> motor
- design/art/art-bible.md -> colores (paleta) y ruta para que Claude lea el estilo
- design/assets/specs/*.md -> bloques "## ASSET-NNN — Nombre" con tabla y Generation Prompt
- design/assets/asset-manifest.md -> tabla con la columna Status
- assets/provenance.yaml -> de dónde sale cada archivo (origin: ai, tool, model, date)
"""
from __future__ import annotations

import re
import time
from pathlib import Path

ASSET_ROOT = {"godot": "assets", "web": "assets", "unity": "Assets", "unreal": "Content"}
NAMING = {"godot": "snake", "web": "snake", "unity": "pascal", "unreal": "pascal"}
BLOCK_RE = re.compile(r"^##\s+(ASSET-\d+)\s*[—–-]+\s*(.+?)\s*$", re.M)


def is_ccgs(root: Path) -> bool:
    return (root / "project.yaml").is_file() and (root / ".claude").is_dir()


def engine(root: Path) -> str:
    text = (root / "project.yaml").read_text(encoding="utf-8", errors="ignore") if (root / "project.yaml").is_file() else ""
    m = re.search(r"^engine:\s*\n(?:\s+.*\n)*?\s+name:\s*['\"]?(\w+)", text, re.M)
    if m:
        return m.group(1).lower()
    tp = root / ".claude" / "docs" / "technical-preferences.md"
    if tp.is_file():
        m = re.search(r"\*\*Engine\*\*\s*:?\s*\**\s*(Godot|Unity|Unreal|Web)", tp.read_text(encoding="utf-8",
                                                                                       errors="ignore"), re.I)
        if m:
            return m.group(1).lower()
    from .engines import detect
    return detect(root)[0]


def palette_from_art_bible(root: Path, limit: int = 32) -> list[str]:
    """Paleta del juego: la de design/estilo.md (sacada de las referencias del usuario) y, si no hay, la del art bible."""
    for doc in (root / "design" / "estilo.md", root / "design" / "art" / "art-bible.md"):
        if doc.is_file():
            cols = re.findall(r"#([0-9a-fA-F]{6})\b", doc.read_text(encoding="utf-8", errors="ignore"))
            if cols:
                return list(dict.fromkeys(c.lower() for c in cols))[:limit]
    return []


def profile_toml(root: Path, name: str, palette_file: Path | None = None, eng: str | None = None,
                 framework: str | None = None) -> str:
    """Perfil para un proyecto: CCGS (con sus convenciones) o cualquier carpeta de juego."""
    from . import engines
    ccgs_proj = is_ccgs(root)
    if eng is None:
        eng, framework = (engine(root), None) if ccgs_proj else engines.detect(root)
        if eng == "web" and framework is None:
            framework = engines.detect(root)[1]
    e = engines.get(eng)
    if ccgs_proj:
        sub = ASSET_ROOT.get(e.id, "assets") + ("/Sparkloom" if e.id in ("unity", "unreal") else "")
        naming = NAMING.get(e.id, "snake")
    else:
        sub, naming = engines.assets_dir(root, e), e.naming
    lines = [f"# Perfil creado por `sparkloom link` para {root.name} ({e.label})",
             "# El estilo ([style]) lo rellena Claude leyendo el documento de arte del juego", "",
             "[project]", f'engine = "{e.id}"', f'naming = "{naming}"']
    if framework:
        lines.append(f'framework = "{framework}"')
    lines.append("")
    if ccgs_proj:
        lines += ["[ccgs]", f'root = "{root.resolve().as_posix()}"', ""]
    lines += ["[godot]   # carpeta del proyecto y de assets (vale para cualquier motor)",
              f'project = "{root.resolve().as_posix()}"', f'assets_subdir = "{sub}"', ""]
    if e.id == "web":
        lines += ["[web]   # para playtest y grabación", 'url = ""         # p. ej. http://localhost:5173 si ya lo tienes arrancado',
                  'start = ""       # p. ej. "npm run dev" (Sparkloom lo arranca y espera a la URL)', ""]
    if palette_file:
        lines += ["[pixel]", f'palette = "{palette_file.as_posix()}"', ""]
    lines += ["[style]", 'concept = ""', 'pixel = ""', 'audio = ""', 'music = ""', ""]
    return "\n".join(lines)


def _field(table: str, key: str) -> str:
    m = re.search(rf"^\|\s*{re.escape(key)}\s*\|\s*(.*?)\s*\|\s*$", table, re.M | re.I)
    return m.group(1).strip() if m else ""


def _section(body: str, title: str) -> str:
    m = re.search(rf"\*\*{re.escape(title)}:?\*\*:?\s*\n?(.*?)(?=\n\*\*[A-Z][^*]+:?\*\*|\Z)", body, re.S | re.I)
    return m.group(1).strip() if m else ""


def parse_specs(root: Path) -> list[dict]:
    out = []
    for f in sorted((root / "design" / "assets" / "specs").glob("*.md")):
        text = f.read_text(encoding="utf-8", errors="ignore")
        heads = list(BLOCK_RE.finditer(text))
        for i, h in enumerate(heads):
            body = text[h.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
            status = re.search(r"\*\*Status:?\*\*:?\s*(.+)", body)
            out.append({"id": h.group(1), "nombre": h.group(2).strip(), "archivo_ficha": str(f),
                        "categoria": _field(body, "Category"), "dimensiones": _field(body, "Dimensions"),
                        "formato": _field(body, "Format"), "naming": _field(body, "Naming"),
                        "polycount": _field(body, "Polycount"), "texture": _field(body, "Texture Res"),
                        "descripcion": _section(body, "Visual Description"),
                        "prompt": _section(body, "Generation Prompt"),
                        "estado": status.group(1).strip() if status else "Needed"})
    return out


def _num(text: str) -> int | None:
    m = re.search(r"(\d[\d.,]*)", text or "")
    return int(re.sub(r"[.,]", "", m.group(1))) if m else None


AUDIO_MUSIC = ("music", "theme", "soundtrack", "track", "música", "tema")
AUDIO_AMB = ("ambient", "ambience", "loop", "atmosphere", "ambiente", "room tone")
AUDIO_VOICE = ("voice", "dialogue", "line", "bark", "voz", "diálogo")


def to_batch(specs: list[dict], only_needed: bool = True) -> dict:
    """Fichas -> secciones de lote de Sparkloom. Lo que no encaja va a 'manual' con el motivo."""
    lote: dict[str, list] = {}
    manual = []
    for s in specs:
        if only_needed and s["estado"].lower() not in ("needed", ""):
            continue
        cat = s["categoria"].lower()
        name = Path(s["naming"]).stem if s["naming"] and not s["naming"].startswith("[") else ""
        name = re.sub(r"_\d+$", "", name) or s["nombre"]
        desc = s["prompt"] or s["descripcion"] or s["nombre"]
        base = {"name": name, "desc": desc, "asset_id": s["id"]}
        size = _num(s["dimensiones"])
        if "audio" in cat:
            low = (s["nombre"] + " " + s["descripcion"]).lower()
            if any(k in low for k in AUDIO_MUSIC):
                lote.setdefault("music", []).append({**base, "loop": "loop" in low})
            elif any(k in low for k in AUDIO_AMB):
                lote.setdefault("ambience", []).append(base)
            elif any(k in low for k in AUDIO_VOICE):
                manual.append({**base, "motivo": "voces: necesita reparto (`sparkloom cast`) y guion"})
            else:
                lote.setdefault("sfx", []).append(base)
        elif "3d" in cat or s["polycount"] and _num(s["polycount"]):
            e = {**base, "kind": "prop"}
            if _num(s["polycount"]):
                e["tris"] = _num(s["polycount"])
            lote.setdefault("model", []).append(e)
        elif cat.startswith("ui") or "icon" in s["nombre"].lower():
            lote.setdefault("icon", []).append({**base, **({"size": size} if size and size <= 128 else {})})
        elif cat in ("sprite", "environment", "vfx") or "sprite" in cat:
            if "tile" in (s["nombre"] + s["descripcion"]).lower():
                lote.setdefault("tileset", []).append({"name": name, "terrain": desc, "asset_id": s["id"]})
            else:
                lote.setdefault("sprite", []).append({**base, **({"size": size} if size and size <= 256 else {})})
        else:
            manual.append({**base, "motivo": f"categoría '{s['categoria']}' sin generador automático"})
    return {"lote": lote, "manual": manual}


def batch_toml(lote: dict, godot: bool = True) -> str:
    def val(v):
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, (int, float)):
            return str(v)
        return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'
    lines = ["# Lote generado por `sparkloom ccgs batch` desde las fichas de design/assets/specs/", "",
             "[defaults]", f"godot = {val(godot)}", "n = 4", ""]
    for section, items in lote.items():
        for e in items:
            lines.append(f"[[{section}]]")
            lines += [f"{k} = {val(v)}" for k, v in e.items()]
            lines.append("")
    return "\n".join(lines)


def set_status(root: Path, asset_id: str, status: str) -> list[str]:
    """Cambia el estado en la ficha y en el manifiesto. Devuelve los archivos tocados."""
    touched = []
    for f in (root / "design" / "assets" / "specs").glob("*.md"):
        text = f.read_text(encoding="utf-8")
        heads = list(BLOCK_RE.finditer(text))
        for i, h in enumerate(heads):
            if h.group(1) != asset_id:
                continue
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            body = text[h.end():end]
            new = re.sub(r"(\*\*Status:?\*\*:?\s*)(.+)", lambda m: m.group(1) + status, body, count=1)
            if new != body:
                f.write_text(text[:h.end()] + new + text[end:], encoding="utf-8")
                touched.append(str(f))
            break
    man = root / "design" / "assets" / "asset-manifest.md"
    if man.is_file():
        lines = man.read_text(encoding="utf-8").splitlines()
        hdr = None
        changed = False
        for i, line in enumerate(lines):
            cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
            if cells and "Status" in cells and "Asset ID" in cells:
                hdr = cells
            elif hdr and cells and cells[0] == asset_id and len(cells) == len(hdr):
                cells[hdr.index("Status")] = status
                lines[i] = "| " + " | ".join(cells) + " |"
                changed = True
        if changed:
            man.write_text("\n".join(lines) + "\n", encoding="utf-8")
            touched.append(str(man))
    return touched


def add_provenance(root: Path, files: list[Path], tool: str, models: list[str], placeholder: bool = False) -> Path:
    """Añade (o actualiza) entradas en assets/provenance.yaml con origin: ai."""
    pf = root / "assets" / "provenance.yaml"
    pf.parent.mkdir(parents=True, exist_ok=True)
    text = pf.read_text(encoding="utf-8") if pf.is_file() else (
        "# Where each file in assets/ came from, one entry per file (see CCGS one-shot-files.md)\n")
    for f in files:
        try:
            rel = f.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            continue
        text = re.sub(rf"(?ms)^- path: {re.escape(rel)}\n(?:  .*\n)*", "", text)
        entry = [f"- path: {rel}", "  origin: ai", f'  tool: "{tool}"']
        if models:
            entry.append(f'  model: "{", ".join(models)}"')
        entry += [f"  date: {time.strftime('%Y-%m-%d')}", "  ships: true"]
        if placeholder:
            entry.append("  placeholder: true")
        text = text.rstrip("\n") + "\n" + "\n".join(entry) + "\n"
    pf.write_text(text, encoding="utf-8")
    return pf
