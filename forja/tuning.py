"""Ajuste en vivo: tuning.json (formato del panel Tune de OhMyGame, schemaVersion 1).

Cada valor: {"id", "label", "value", "min", "max", "step"} (números) o {"id", "label", "value": true/false}.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9._-]*$")


def tuning_path(project: Path, engine: str) -> Path:
    project = Path(project)
    if engine == "web":
        return project / "public" / "tuning.json" if (project / "public").is_dir() else project / "tuning.json"
    return project / "tuning.json"   # Godot: res://tuning.json; otros motores: en la raíz del proyecto


def load(path: Path) -> dict:
    if not Path(path).is_file():
        return {"schemaVersion": 1, "values": []}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path: Path, data: dict) -> Path:
    errs = validate(data)
    if errs:
        raise SystemExit("tuning.json no válido: " + "; ".join(errs))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return Path(path)


def validate(data: dict) -> list[str]:
    errs = []
    if data.get("schemaVersion") != 1:
        errs.append("schemaVersion debe ser 1")
    seen = set()
    for v in data.get("values", []):
        i = v.get("id", "")
        if not ID_RE.match(i):
            errs.append(f"id '{i}': empieza por letra; solo letras, números, '.', '_' y '-'")
        if i in seen:
            errs.append(f"id '{i}' repetido")
        seen.add(i)
        if len(str(v.get("label", ""))) > 80:
            errs.append(f"'{i}': la etiqueta pasa de 80 caracteres")
        val = v.get("value")
        if isinstance(val, bool):
            continue
        if not isinstance(val, (int, float)):
            errs.append(f"'{i}': el valor debe ser número o true/false")
            continue
        if "min" not in v or "max" not in v:
            errs.append(f"'{i}': un número necesita min y max")
        elif not v["min"] <= val <= v["max"]:
            errs.append(f"'{i}': {val} fuera de [{v['min']}, {v['max']}]")
    return errs


def parse_value(text: str):
    t = text.strip().lower()
    if t in ("true", "sí", "si", "on"):
        return True
    if t in ("false", "no", "off"):
        return False
    return float(text) if "." in text else int(text)


def add(data: dict, id_: str, value, label: str | None = None, vmin=None, vmax=None, step=None) -> dict:
    """Añade o actualiza un valor. Sin min/max en un número: rango de 0 a 2x (o de -2x a 2x si es negativo)."""
    entry = {"id": id_, "label": label or id_.split(".")[-1].replace("_", " ").capitalize(), "value": value}
    if not isinstance(value, bool):
        lo = vmin if vmin is not None else (2 * value if value < 0 else 0)
        hi = vmax if vmax is not None else (abs(value) * 2 or 1)
        entry.update({"min": lo, "max": hi})
        if step is not None:
            entry["step"] = step
        elif isinstance(value, int) and isinstance(lo, int) and isinstance(hi, int):
            entry["step"] = 1
    vals = [v for v in data.get("values", []) if v.get("id") != id_]
    old = next((v for v in data.get("values", []) if v.get("id") == id_), None)
    if old:  # conserva campos extra que hubiera (OhMyGame los respeta)
        entry = {**old, **entry}
        vals.insert(data["values"].index(old), entry)
    else:
        vals.append(entry)
    data["values"] = vals
    data.setdefault("schemaVersion", 1)
    return data
