"""Carga de configuración (sparkloom.toml) + perfil de juego (profiles/<nombre>.toml)."""
from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def checkout_principal(repo: Path = REPO) -> Path:
    """En un worktree (p. ej. .claude/worktrees/<x>) devuelve el checkout principal, sacado del archivo .git del
    worktree (gitdir: <principal>/.git/worktrees/<x>); fuera de un worktree, el propio repo. Sirve para lo que está
    fuera de git y debe ser uno solo para todas las sesiones (externos/, registro/)."""
    git = repo / ".git"
    if not git.is_file():
        return repo
    m = re.match(r"gitdir:\s*(.+)", git.read_text(encoding="utf-8", errors="replace").strip())
    if m:
        gitdir = Path(m.group(1).strip())
        if not gitdir.is_absolute():
            gitdir = (repo / gitdir).resolve()
        if gitdir.parent.name == "worktrees" and gitdir.parents[1].name == ".git":
            return gitdir.parents[2]
    return repo


# sparkloom.toml y los perfiles son personales (fuera de git): en un worktree se usan los del checkout principal
PRINCIPAL = checkout_principal(REPO)
PROFILES = REPO / "profiles"
if (PRINCIPAL != REPO and (PRINCIPAL / "profiles").is_dir()
        and not any(not f.name.startswith("_") for f in PROFILES.glob("*.toml"))):
    PROFILES = PRINCIPAL / "profiles"

DEFAULTS = {
    "out_dir": "out",
    "profile": "",
    "comfy": {"url": "http://127.0.0.1:8188", "output_dir": "", "timeout_s": 1800,
              "mesh_subfolder": "3d", "motor_3d": "pixal3d"},  # pixal3d | trellis2 (TRELLIS.2 oscurece la textura)
    "blender": {"exe": "blender"},
    "aseprite": {"exe": "aseprite"},
    "animations": {"library": ""},
    "godot": {"project": "", "assets_subdir": "assets/sparkloom", "psx": False, "exe": "godot"},
    "project": {"engine": "godot", "naming": "kebab", "framework": "", "idioma": "es"},
    "web": {"url": "", "start": "", "optimize_models": True, "lods": "0.5,0.2", "textures": "auto",
            "max_texture": 2048},
    "vfx": {"spritefx": ""},
    "style": {"concept": "", "pixel": "", "concept_style": "hd", "pixel_style": "16bit",
              "lora": "", "lora_strength": 0.8, "lora_trigger": ""},
    "training": {"ai_toolkit": "", "steps": 2000, "rank": 16, "base_model": "Tongyi-MAI/Z-Image",
                 "comfy_loras_dir": ""},
    "review": {"port": 8765},
    "pixel": {"size": 32, "palette": "", "colors": 16, "outline": "141018"},
    "kinds": {},
    "workflows": {
        "concept": "workflows/concept_api.json",
        "textura": "workflows/textura_api.json",  # material: textura repetible desde el modelo (si falta, concept)
        "edit": "workflows/edit_api.json",
        "inpaint": "workflows/inpaint_api.json",
        "trellis2": "workflows/trellis2_api.json",
        "trellis2_mv": "workflows/trellis2_mv_api.json",
        "rig_mia": "workflows/rig_mia_api.json",
        "rig_unirig": "workflows/rig_unirig_api.json",
        "vfx_video": "workflows/vfx_video_api.json",
        "hdri": "workflows/hdri_api.json",
        "spritecast": "workflows/spritecast_api.json",
        "nivel_pintar": "workflows/nivel_pintar_api.json",      # trompe: primera vista (si falta, usa edit)
        "nivel_rellenar": "workflows/nivel_rellenar_api.json",  # trompe: rellenos con máscara (si falta, inpaint)
        "anymove_video": "workflows/anymove_video_api.json",    # anymove: vídeo de dos cámaras (si falta, vfx_video)
        "splat": "workflows/splat_api.json",
        "audio_sfx": "workflows/audio_sfx_api.json",
        "audio_ambience": "workflows/audio_ambience_api.json",
        "audio_music": "workflows/audio_music_api.json",
        "audio_voice": "workflows/audio_voice_api.json",
        "pixel_zimage": "workflows/pixel_zimage_api.json",
        "pixel_zimage_alt": "workflows/pixel_zimage_alt_api.json",
        "pixel_sdxl": "workflows/pixel_sdxl_api.json",
        "pixel_flux": "workflows/pixel_flux_api.json",
        "pixel_retro": "workflows/pixel_retro_api.json",  # Retro Diffusion: solo si su checkpoint está en ComfyUI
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
    def profile(self) -> str:
        return self.data.get("profile") or ""

    @property
    def out_dir(self) -> Path:
        d = self.resolve(self.get("out_dir"))
        if self.profile:
            d = d / self.profile
        d.mkdir(parents=True, exist_ok=True)
        return d

    def workflow(self, name: str) -> Path:
        rel = self.get("workflows", name)
        if not rel:
            raise SystemExit(f"El workflow '{name}' no está configurado en sparkloom.toml")
        return self.resolve(rel)

    def has_workflow(self, name: str) -> bool:
        rel = self.get("workflows", name)
        return bool(rel) and self.resolve(rel).is_file()


def list_profiles() -> list[str]:
    return sorted(p.stem for p in PROFILES.glob("*.toml"))


def load(path: str | None = None, profile: str | None = None) -> Config:
    data, src = _merge(DEFAULTS, {}), None
    candidates = [Path(path)] if path else [Path.cwd() / "sparkloom.toml", REPO / "sparkloom.toml",
                                                    PRINCIPAL / "sparkloom.toml"]
    for c in candidates:
        if c.is_file():
            with open(c, "rb") as fh:
                data, src = _merge(DEFAULTS, tomllib.load(fh)), c
            break
    prof = profile or os.environ.get("SPARKLOOM_PROFILE") or data.get("profile") or profile_for_dir(Path.cwd())
    if prof:
        pf = Path(prof) if Path(prof).suffix == ".toml" else PROFILES / f"{prof}.toml"
        if not pf.is_file():
            raise SystemExit(f"No existe el perfil {pf}. Perfiles: {', '.join(list_profiles()) or 'ninguno'}")
        with open(pf, "rb") as fh:
            data = _merge(data, tomllib.load(fh))
        data["profile"] = pf.stem
    return Config(data, src)


def profile_for_dir(cwd: Path) -> str | None:
    """Si estás dentro de un proyecto enlazado (`sparkloom link`), su perfil se usa sin decir nada."""
    try:
        here = cwd.resolve()
    except OSError:
        return None
    best, depth = None, -1
    for pf in sorted(PROFILES.glob("*.toml")):
        try:
            with open(pf, "rb") as fh:
                d = tomllib.load(fh)
        except (OSError, tomllib.TOMLDecodeError):
            continue
        for key in (d.get("ccgs", {}).get("root"), d.get("godot", {}).get("project")):
            if not key:
                continue
            root = Path(key).expanduser().resolve()
            if (here == root or root in here.parents) and len(root.parts) > depth:
                best, depth = pf.stem, len(root.parts)
    return best
