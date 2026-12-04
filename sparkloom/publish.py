"""Chequeo antes de publicar: secretos, archivos que no deben salir, nombres, y créditos/licencias
de todo lo generado con Sparkloom (más un borrador de la declaración de IA de Steam).

No sustituye a leer las licencias: resume lo que Sparkloom sabe de los modelos que has usado.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

# Modelos conocidos (subcadena en el workflow, en minúsculas) -> (nombre, licencia, nota)
MODELS = [
    ("z_image", "Z-Image Turbo", "Apache-2.0", ""),
    ("z-image", "Z-Image Turbo", "Apache-2.0", ""),
    ("flux-2-klein-4b", "FLUX.2 klein 4B", "Apache-2.0", ""),
    ("flux2-klein-4b", "FLUX.2 klein 4B", "Apache-2.0", ""),
    ("flux-2-klein-9b", "FLUX.2 klein 9B", "No comercial", "NO usar en un juego que vendas"),
    ("flux2-dev", "FLUX.2 dev", "No comercial", "NO usar en un juego que vendas"),
    ("flux1-dev", "FLUX.1 dev", "No comercial", "NO usar en un juego que vendas"),
    ("sd_xl", "Stable Diffusion XL", "CreativeML Open RAIL++-M", "uso comercial permitido con restricciones de uso"),
    ("sdxl", "Stable Diffusion XL", "CreativeML Open RAIL++-M", "uso comercial permitido con restricciones de uso"),
    ("pixel-art-xl", "Pixel Art XL (LoRA, nerijs)", "CreativeML Open RAIL++-M", ""),
    ("trellis", "TRELLIS.2", "MIT", ""),
    ("hunyuan", "Hunyuan3D", "Tencent Hunyuan Community", "excluye la UE, Reino Unido y Corea del Sur"),
    ("make-it-animatable", "Make-It-Animatable", "Apache-2.0", ""),
    ("unirig", "UniRig", "MIT", ""),
    ("ace_step", "ACE-Step", "MIT (1.5) / Apache-2.0 (v1)", ""),
    ("ace-step", "ACE-Step", "MIT (1.5) / Apache-2.0 (v1)", ""),
    ("stable_audio", "Stable Audio", "Stability AI Community License",
     "gratis si ingresas menos de 1 M$/año; hay que registrarse en stability.ai"),
    ("stable-audio", "Stable Audio", "Stability AI Community License",
     "gratis si ingresas menos de 1 M$/año; hay que registrarse en stability.ai"),
    ("musicgen", "MusicGen", "CC-BY-NC (pesos)", "NO usar en un juego que vendas"),
    ("audiogen", "AudioGen", "CC-BY-NC (pesos)", "NO usar en un juego que vendas"),
    ("xtts", "XTTS v2", "Coqui Public Model License (no comercial)", "NO usar en un juego que vendas"),
    ("kokoro", "Kokoro TTS", "Apache-2.0", ""),
    ("qwen3-tts", "Qwen3-TTS", "Apache-2.0", ""),
    ("qwen3_tts", "Qwen3-TTS", "Apache-2.0", ""),
    ("chatterbox", "Chatterbox", "MIT", "clonar voces solo con permiso de quien habla"),
]

SECRET_PATTERNS = [
    ("clave de OpenAI/Anthropic", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{20,}")),
    ("clave de AWS", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("token de GitHub", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("token de Hugging Face", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("clave de Google", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("token de Discord", re.compile(r"[MN][A-Za-z\d]{23,}\.[\w-]{6}\.[\w-]{27}")),
    ("clave privada", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("webhook de Discord", re.compile(r"discord(?:app)?\.com/api/webhooks/\d+/")),
    ("clave de Steam Web API", re.compile(r"(?i)steam[_-]?(?:web[_-]?)?api[_-]?key\s*[:=]\s*['\"]?[0-9A-F]{32}")),
]
FORBIDDEN = [
    (re.compile(r"(^|/)\.env(\..*)?$"), "archivo .env (secretos)"),
    (re.compile(r"\.(pem|key|p12|pfx|keystore|jks)$"), "clave o certificado"),
    (re.compile(r"(^|/)export_credentials\.cfg$"), "credenciales de exportación de Godot"),
    (re.compile(r"\.blend\d+$"), "copia de seguridad de Blender"),
    (re.compile(r"(^|/)(Thumbs\.db|\.DS_Store)$"), "basura del sistema"),
    (re.compile(r"(^|/)sparkloom_log\.jsonl$"), "registro interno de Sparkloom"),
]
SKIP_DIRS = {".git", ".godot", ".import", "node_modules", "__pycache__", ".venv", "venv", "Library", "Intermediate",
             "Saved", "DerivedDataCache", "build", "export", "exports"}
TEXT_EXT = {".gd", ".cs", ".py", ".json", ".cfg", ".toml", ".yaml", ".yml", ".txt", ".md", ".tres", ".tscn", ".ini",
            ".js", ".ts", ".env", ".godot", ".csv", ".xml", ".sh", ".ps1", ".bat", ".lua", ".shader", ".gdshader"}


def walk(root: Path):
    for p in root.rglob("*"):
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]) or not p.is_file():
            continue
        yield p, rel.as_posix()


def scan(root: Path, big_mb: float = 100, naming: str | None = None, assets_dir: str = "assets") -> dict:
    secrets, forbidden, big, names = [], [], [], []
    for p, rel in walk(root):
        for rx, why in FORBIDDEN:
            if rx.search(rel):
                forbidden.append({"archivo": rel, "motivo": why})
        size = p.stat().st_size
        if size > big_mb * 1024 * 1024:
            big.append({"archivo": rel, "mb": round(size / 1048576, 1)})
        if p.suffix.lower() in TEXT_EXT and size < 2 * 1024 * 1024:
            text = p.read_text(encoding="utf-8", errors="ignore")
            for what, rx in SECRET_PATTERNS:
                m = rx.search(text)
                if m:
                    line = text[: m.start()].count("\n") + 1
                    secrets.append({"archivo": rel, "linea": line, "tipo": what,
                                    "muestra": m.group(0)[:6] + "…"})
        if naming == "snake" and rel.startswith(assets_dir.strip("/") + "/") and not p.name.endswith(".import"):
            if re.search(r"[A-Z\s\-]", p.stem):
                names.append(rel)
    return {"secretos": secrets, "prohibidos": forbidden, "grandes": big, "nombres_incorrectos": names[:100]}


def godot_checks(root: Path) -> list[str]:
    out = []
    pg = root / "project.godot"
    if not pg.is_file():
        return out
    text = pg.read_text(encoding="utf-8", errors="ignore")
    if "config/name=" not in text:
        out.append("project.godot sin nombre de aplicación (config/name)")
    if "config/icon=" not in text:
        out.append("sin icono del proyecto (config/icon)")
    if "run/main_scene=" not in text:
        out.append("sin escena principal (run/main_scene)")
    if not (root / "export_presets.cfg").is_file():
        out.append("sin export_presets.cfg: crea los presets de exportación en Godot")
    if "SparkloomPlaytest=" in text:
        out.append("el autoload SparkloomPlaytest está registrado: es inofensivo, pero puedes quitarlo antes de exportar")
    return out


def models_in(workflow_files: list[Path]) -> list[dict]:
    found = {}
    for wf in workflow_files:
        if not wf.is_file():
            continue
        text = wf.read_text(encoding="utf-8", errors="ignore").lower()
        for key, name, lic, note in MODELS:
            if key in text:
                found.setdefault(name, {"modelo": name, "licencia": lic, "nota": note, "workflows": set()})
                found[name]["workflows"].add(wf.stem.replace("_api", ""))
    return [{**v, "workflows": sorted(v["workflows"])} for v in found.values()]


AI_TYPES = {"concept": "arte conceptual", "make3d": "modelos 3D", "model3d": "modelos 3D", "pixel": "sprites de pixel art",
            "sprites3d": "sprites renderizados desde modelos 3D", "icons": "iconos", "tileset": "tilesets",
            "cards": "cartas", "kit": "piezas modulares 3D", "material": "texturas y materiales",
            "audio_sfx": "efectos de sonido", "audio_ui": "sonidos de interfaz", "audio_ambience": "ambientes sonoros",
            "audio_music": "música", "audio_voice": "voces de personajes", "rig": "rigging automático",
            "character": "personajes 3D animados"}


def usage(out_dirs: list[Path]) -> dict:
    """Qué se ha generado y con qué workflows, leyendo los sparkloom_log.jsonl."""
    kinds, wfs, count = set(), set(), 0
    for d in out_dirs:
        for log in d.rglob("sparkloom_log.jsonl") if d.is_dir() else []:
            for line in log.read_text(encoding="utf-8", errors="ignore").splitlines():
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                count += 1
                step = e.get("step") or e.get("paso") or ""
                kinds.add(step)
                data = e.get("data") or e
                for k in ("workflow", "engine", "engines"):
                    v = data.get(k) if isinstance(data, dict) else None
                    if isinstance(v, str):
                        wfs.add(v)
                    elif isinstance(v, list):
                        wfs.update(x for x in v if isinstance(x, str))
                if step.startswith("pixel"):
                    wfs.update(("pixel_zimage",))
                if step in ("concept", "make3d", "character"):
                    wfs.update(("concept", "trellis2"))
    return {"pasos": sorted(k for k in kinds if k), "workflows": sorted(wfs), "registros": count}


def credits_md(game: str, models: list[dict], kinds: list[str], tools: list[str]) -> str:
    lines = [f"# Créditos y licencias de herramientas · {game}", "",
             "Contenido creado con ayuda de modelos de IA ejecutados en local (Sparkloom) y revisado a mano.", "",
             "## Modelos", "", "| Modelo | Licencia | Nota |", "|---|---|---|"]
    for m in models:
        lines.append(f"| {m['modelo']} | {m['licencia']} | {m['nota']} |")
    lines += ["", "## Herramientas", ""] + [f"- {t}" for t in tools]
    lines += ["", "## Qué se generó con IA", ""] + [f"- {AI_TYPES.get(k, k)}" for k in kinds if k in AI_TYPES]
    return "\n".join(lines) + "\n"


def steam_disclosure(kinds: list[str]) -> str:
    what = sorted({AI_TYPES[k] for k in kinds if k in AI_TYPES})
    lst = ", ".join(what) if what else "[describe qué partes]"
    return ("BORRADOR (revísalo: Steam pide describir el contenido generado con IA)\n\n"
            "Contenido pregenerado: durante el desarrollo usamos modelos de IA ejecutados en local para crear "
            f"{lst}. Todo el material se revisó, editó y seleccionó a mano antes de incluirlo en el juego, y "
            "los modelos usados permiten el uso comercial.\n\n"
            "Contenido generado en directo: el juego no genera contenido con IA mientras se juega. "
            "[Cámbialo si no es así]\n")


def check(root: Path, out_dirs: list[Path], workflow_files: list[Path], game: str = "", naming: str | None = None,
          assets_dir: str = "assets", tools: list[str] | None = None) -> dict:
    res = scan(root, naming=naming, assets_dir=assets_dir)
    res["godot"] = godot_checks(root)
    use = usage(out_dirs)
    used_files = [w for w in workflow_files if not use["workflows"] or w.stem.replace("_api", "") in use["workflows"]
                  or any(w.stem.startswith(k) for k in use["workflows"])]
    models = models_in(used_files or workflow_files)
    res["modelos"] = models
    res["licencias_problema"] = [m for m in models if m["nota"].startswith("NO") or "excluye" in m["nota"]]
    res["uso"] = use
    res["creditos_md"] = credits_md(game or root.name, models, use["pasos"],
                                    tools or ["Blender (GPL)", "Godot Engine (MIT)", "ComfyUI (GPL-3.0)", "ffmpeg"])
    res["steam_ia"] = steam_disclosure(use["pasos"])
    blocking = len(res["secretos"]) + len(res["prohibidos"]) + len(res["licencias_problema"])
    res["resumen"] = ("LISTO salvo avisos" if not blocking else
                      f"{blocking} problema(s) que arreglar antes de publicar")
    return res
