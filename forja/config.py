"""Carga de configuración (forja.toml) con valores por defecto."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "out_dir": "out",
    "comfy": {"url": "http://127.0.0.1:8188", "output_dir": "", "timeout_s": 1800,
              "mesh_subfolder": "3d"},
    "blender": {"exe": "blender"},
    "aseprite": {"exe": "aseprite"},
    "animations": {"library": ""},
    "godot": {"project": "", "assets_subdir": "assets/forja"},
    "workflows": {
        "concept": "workflows/concept_api.json",
        "trellis2": "workflows/trellis2_api.json",
        "rig_mia": "workflows/rig_mia_api.json",
        "pixel_zimage": "workflows/pixel_zimage_api.json",
        "pixel_flux": "workflows/pixel_flux_api.json",
        "pixel_sdxl": "workflows/pixel_sdxl_api.json",
        "pixel_zimage_alt": "workflows/pixel_zimage_alt_api.json",
    },
}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


@dataclass
class Config:
    data: dict = field(default_factory=dict)
    path: Path | None = None

    def get(self, *keys, default=None):
        cur = self.data
        for k in keys:
            if not isinstance(cur, dict) or k not in cur:
                return default
            cur = cur[k]
        return cur

    def resolve(self, p: str | Path) -> Path:
        """Rutas relativas se resuelven contra la raíz del repo."""
        p = Path(p).expanduser()
        return p if p.is_absolute() else (REPO / p)

    @property
    def out_dir(self) -> Path:
        d = self.resolve(self.get("out_dir"))
        d.mkdir(parents=True, exist_ok=True)
        return d

    def workflow(self, name: str) -> Path:
        rel = self.get("workflows", name)
        if not rel:
            raise SystemExit(f"El workflow '{name}' no está configurado en forja.toml")
        return self.resolve(rel)


def load(path: str | None = None) -> Config:
    candidates = [Path(path)] if path else [Path.cwd() / "forja.toml", REPO / "forja.toml"]
    for c in candidates:
        if c.is_file():
            with open(c, "rb") as fh:
                return Config(_merge(DEFAULTS, tomllib.load(fh)), c)
    return Config(_merge(DEFAULTS, {}), None)
