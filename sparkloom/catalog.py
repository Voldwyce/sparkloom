"""Catálogo de todo lo generado, en todos los juegos: buscar y reutilizar en vez de regenerar."""
from __future__ import annotations

import difflib
import json
import re
import time
from pathlib import Path

from . import review


def _first_prompt(log: Path) -> tuple[str, str]:
    desc, kind = "", ""
    for line in log.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not desc and rec.get("desc"):
            desc = rec["desc"]
        elif not desc and rec.get("prompt"):
            parts = [x.strip() for x in rec["prompt"].split(",")]
            parts = [x for x in parts if not re.match(r"^(pixel art sprite|seamless tileable texture)", x)] or parts
            desc = re.sub(r"^seamless tileable texture of\s*", "", parts[0])
        if not kind:
            kind = rec.get("kind") or ({"pixel": "sprite", "tileset": "tileset", "cards": "cartas",
                                        "material": "material", "sprites3d": "sprites"}.get(rec.get("step"), ""))
        if not kind and rec.get("preset"):
            kind = str(rec["preset"]).replace("psx_", "")
    return desc, kind


def scan(root: Path) -> list[dict]:
    items = []
    for log in root.rglob("sparkloom_log.jsonl"):
        d = log.parent
        if any(p.startswith("_") for p in d.relative_to(root).parts):
            continue
        profile = d.parent.name if d.parent != root else ""
        desc, kind = _first_prompt(log)
        thumb = next((d / p.format(n=d.name) for p in review.PREVIEWS if (d / p.format(n=d.name)).is_file()), None)
        rev = review.load(d.parent) if (d.parent / "_review.json").is_file() else {}
        items.append({"id": f"{profile}/{d.name}" if profile else d.name, "name": d.name, "profile": profile,
                      "kind": kind, "desc": desc, "path": str(d), "final": review.best_final(d),
                      "thumb": str(thumb) if thumb else None,
                      "estado": rev.get(d.name, {}).get("estado", "sin revisar"),
                      "fecha": time.strftime("%Y-%m-%d", time.localtime(log.stat().st_mtime))})
    return sorted(items, key=lambda x: x["id"])


def build(root: Path) -> dict:
    items = scan(root)
    (root / "_catalogo.json").write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"assets": len(items), "catalogo": str(root / "_catalogo.json"),
            "por_juego": {p or "(sin perfil)": sum(1 for i in items if i["profile"] == p)
                          for p in sorted({i["profile"] for i in items})}}


def _tokens(s: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9áéíóúñü]+", s.lower()) if len(t) > 2}


def search(root: Path, query: str, kind: str | None = None, top: int = 12, only_ok: bool = False) -> list[dict]:
    items = scan(root)
    q = _tokens(query)
    out = []
    for it in items:
        if kind and it["kind"] != kind:
            continue
        if only_ok and it["estado"] == "rehacer":
            continue
        text = f"{it['name'].replace('-', ' ')} {it['desc']}"
        toks = _tokens(text)
        overlap = len(q & toks) / max(1, len(q))
        fuzzy = max((difflib.SequenceMatcher(None, a, b).ratio() for a in q for b in toks), default=0)
        score = 0.7 * overlap + 0.3 * fuzzy + (0.05 if it["estado"] == "aprobado" else 0)
        if score > 0.35:
            out.append({**it, "score": round(score, 3)})
    return sorted(out, key=lambda x: -x["score"])[:top]


def find(root: Path, asset_id: str) -> dict | None:
    for it in scan(root):
        if it["id"] == asset_id or it["name"] == asset_id:
            return it
    return None
