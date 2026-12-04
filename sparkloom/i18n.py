"""Idiomas: extrae los textos del juego a una tabla, dice qué falta por traducir y exporta al formato del
motor. La traducción la hace Claude rellenando la tabla (skill sparkloom-publicar), no un servicio externo.

Tabla: i18n/textos.csv con columnas  keys, <idioma base>, <otros...>  (formato que Godot importa tal cual).
Extrae: tr("...") y atr() de GDScript, text/tooltip de escenas .tscn, t('...') / i18n.t / $t de JS/TS,
_("...") de Python, L["..."] y Localize("...") en C#/Lua, y las líneas de dialogos.json de Sparkloom.
"""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

PATTERNS = {
    ".gd": [r'\btr\(\s*"((?:[^"\\]|\\.)+)"', r'\batr\(\s*"((?:[^"\\]|\\.)+)"'],
    ".tscn": [r'^(?:text|tooltip_text|placeholder_text|title) = "((?:[^"\\]|\\.)+)"'],
    ".js": [r'''(?:\bi18n\.)?\$?\bt\(\s*['"`]([^'"`]+)['"`]'''],
    ".ts": [r'''(?:\bi18n\.)?\$?\bt\(\s*['"`]([^'"`]+)['"`]'''],
    ".jsx": [r'''\bt\(\s*['"`]([^'"`]+)['"`]'''], ".tsx": [r'''\bt\(\s*['"`]([^'"`]+)['"`]'''],
    ".vue": [r'''\$?t\(\s*['"`]([^'"`]+)['"`]'''], ".svelte": [r'''\$?t\(\s*['"`]([^'"`]+)['"`]'''],
    ".py": [r'''\b_\(\s*['"]([^'"]+)['"]'''],
    ".cs": [r'\bLocalize\(\s*"([^"]+)"', r'\bL\["([^"]+)"\]'],
    ".lua": [r'''\bL\[\s*['"]([^'"]+)['"]\s*\]''', r'''\btr\(\s*['"]([^'"]+)['"]'''],
}
SKIP = {"node_modules", ".git", ".godot", "dist", "build", "Library", "Temp", "addons", "_sparkloom"}


def extract(project: Path) -> dict[str, str]:
    """{clave: texto base}. Si el texto ya parece una clave (MAYUS_CON_GUIONES) se usa tal cual."""
    found: dict[str, str] = {}
    for p in project.rglob("*"):
        if not p.is_file() or any(part in SKIP for part in p.relative_to(project).parts):
            continue
        pats = PATTERNS.get(p.suffix.lower())
        if not pats:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for pat in pats:
            for m in re.finditer(pat, text, re.M):
                s = m.group(1).encode().decode("unicode_escape") if "\\" in m.group(1) else m.group(1)
                if len(s.strip()) < 1 or s.startswith(("res://", "http")):
                    continue
                found.setdefault(s, s)
    for d in project.rglob("dialogos.json"):
        try:
            for lid, ln in json.loads(d.read_text(encoding="utf-8")).items():
                found.setdefault(f"DLG_{lid}".upper(), ln.get("texto", ""))
        except (json.JSONDecodeError, AttributeError):
            continue
    return found


def load_table(path: Path) -> tuple[list[str], dict[str, dict]]:
    if not path.is_file():
        return [], {}
    rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))))
    langs = [c for c in (rows[0].keys() if rows else []) if c != "keys"]
    if not rows:
        with open(path, encoding="utf-8-sig") as fh:
            head = next(csv.reader(fh), [])
        langs = [c for c in head if c != "keys"]
    return langs, {r["keys"]: r for r in rows}


def save_table(path: Path, langs: list[str], table: dict[str, dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["keys", *langs])
    for k in sorted(table):
        w.writerow([k, *[table[k].get(lang, "") for lang in langs]])
    path.write_text(buf.getvalue(), encoding="utf-8")


def merge(path: Path, found: dict[str, str], base: str, langs: list[str]) -> dict:
    old_langs, table = load_table(path)
    all_langs = list(dict.fromkeys([base, *old_langs, *langs]))
    added = 0
    for k, txt in found.items():
        if k not in table:
            table[k] = {"keys": k, base: txt}
            added += 1
        elif not table[k].get(base):
            table[k][base] = txt
    save_table(path, all_langs, table)
    return {"tabla": str(path), "idiomas": all_langs, "textos": len(table), "nuevos": added,
            "sin_usar": sorted(set(table) - set(found))[:50]}


def status(path: Path) -> dict:
    langs, table = load_table(path)
    out = {}
    for lang in langs:
        missing = [k for k, r in table.items() if not (r.get(lang) or "").strip()]
        out[lang] = {"traducidos": len(table) - len(missing), "faltan": len(missing), "ejemplos": missing[:10]}
    return {"tabla": str(path), "textos": len(table), "por_idioma": out}


def check_placeholders(path: Path) -> list[dict]:
    """Avisa si una traducción pierde marcadores ({0}, %s, {nombre}) o etiquetas [b]...[/b]/<b>."""
    langs, table = load_table(path)
    bad = []
    rx = re.compile(r"\{[^}]*\}|%[sdif]|\[/?\w+[^\]]*\]|</?\w+>")
    for k, r in table.items():
        base = sorted(rx.findall(r.get(langs[0], "") if langs else ""))
        for lang in langs[1:]:
            t = r.get(lang, "")
            if t and sorted(rx.findall(t)) != base:
                bad.append({"clave": k, "idioma": lang, "esperado": base, "tiene": sorted(rx.findall(t))})
    return bad


def export(path: Path, engine: str, project: Path, dest_rel: str = "i18n") -> dict:
    langs, table = load_table(path)
    dest = project / dest_rel
    dest.mkdir(parents=True, exist_ok=True)
    files = []
    if engine == "godot":
        target = dest / "textos.csv"
        if target.resolve() != path.resolve():
            target.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        files.append(str(target))
        pg = project / "project.godot"
        if pg.is_file():   # Godot importa el CSV y genera textos.<idioma>.translation
            tr = ", ".join(f'"res://{dest_rel}/textos.{lang}.translation"' for lang in langs)
            text = pg.read_text(encoding="utf-8")
            line = f"locale/translations=PackedStringArray({tr})"
            if "[internationalization]" in text:
                text = re.sub(r"^locale/translations=.*$", line, text, flags=re.M) if "locale/translations=" in text \
                    else text.replace("[internationalization]\n", "[internationalization]\n\n" + line + "\n", 1)
            else:
                text = text.rstrip("\n") + "\n\n[internationalization]\n\n" + line + "\n"
            pg.write_text(text, encoding="utf-8")
            files.append(str(pg))
    else:
        for lang in langs:
            f = dest / f"{lang}.json"
            f.write_text(json.dumps({k: r.get(lang) or r.get(langs[0], "") for k, r in sorted(table.items())},
                                    indent=1, ensure_ascii=False), encoding="utf-8")
            files.append(str(f))
    return {"archivos": files, "idiomas": langs}
