"""Notas de campo: lo que se aprende al usar Sparkloom (fallos, trucos, ajustes que funcionan),
guardado como Markdown para que Claude lo consulte antes de repetir un error.

notas/base/   notas generales que vienen con Sparkloom (en git)
notas/        tus notas (fuera de git salvo que las compartas con --compartir)
"""
from __future__ import annotations

import re
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "notas"


def _slug(t: str) -> str:
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:50] or "nota"


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()


def add(title: str, text: str, tags: list[str] | None = None, shared: bool = False, root: Path = ROOT) -> Path:
    d = root / ("base" if shared else "")
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{_slug(title)}.md"
    if p.exists():
        p.write_text(p.read_text(encoding="utf-8").rstrip() + f"\n\n**{time.strftime('%Y-%m-%d')}:** {text}\n",
                     encoding="utf-8")
        return p
    p.write_text(f"---\ntitulo: {title}\netiquetas: [{', '.join(tags or [])}]\nfecha: {time.strftime('%Y-%m-%d')}\n"
                 f"---\n\n{text}\n", encoding="utf-8")
    return p


def _parse(p: Path) -> dict:
    raw = p.read_text(encoding="utf-8")
    meta, body = {}, raw
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    tags = [t.strip() for t in meta.get("etiquetas", "").strip("[]").split(",") if t.strip()]
    return {"archivo": str(p), "titulo": meta.get("titulo", p.stem), "etiquetas": tags, "texto": body.strip(),
            "base": p.parent.name == "base"}


def all_notes(root: Path = ROOT) -> list[dict]:
    if not root.is_dir():
        return []
    return [_parse(p) for p in sorted(root.rglob("*.md")) if p.name != "README.md"]


def search(query: str, root: Path = ROOT, limit: int = 8) -> list[dict]:
    words = [w for w in re.split(r"\W+", _norm(query)) if len(w) > 2]
    scored = []
    for n in all_notes(root):
        title, tags, text = _norm(n["titulo"]), _norm(" ".join(n["etiquetas"])), _norm(n["texto"])
        s = sum(5 * (w in title) + 3 * (w in tags) + min(3, text.count(w)) for w in words)
        if s:
            scored.append((s, n))
    scored.sort(key=lambda x: -x[0])
    return [{**n, "puntos": s, "texto": n["texto"][:600]} for s, n in scored[:limit]]
