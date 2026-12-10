"""Addons, extensiones y archivos .blend de terceros (Gumroad, Superhive...) para Blender y Aseprite.

`clasificar()` mira cada descarga y decide qué es sin abrir nada raro:
- extensión de Blender (zip con blender_manifest.toml) → se instala como extensión;
- addon clásico (zip con __init__.py y bl_info, o .py suelto) → se instala como addon;
- zip con varias versiones por Blender (Game Rig Tools) → se elige la de tu versión;
- .blend o zip con .blend → biblioteca de nodos/assets en externos/blender_assets;
- .aseprite-extension → extensión de Aseprite.
Las claves de licencia (.txt con "key") no se leen nunca.

CATALOGO añade lo que sabemos de cada uno: para qué sirve, licencia y si se usa en juegos,
renders o ambos. Lo que no está en el catálogo se instala igual y queda como "sin revisar".
"""
from __future__ import annotations

import json
import re
import shutil
import zipfile
from pathlib import Path

from .config import REPO

ASSETS = REPO / "externos" / "blender_assets"

# patrón del nombre de archivo → metadatos
CATALOGO = {
    r"bagapie": {"nombre": "BagaPie", "licencia": "GPL-3.0", "uso": "ambos",
                 "para": "dispersión, arrays, vallas, cables, vigas, hiedra, muros… (operadores bagapie.*)"},
    r"antiseam": {"nombre": "Anti-Seam", "licencia": "GPL-2.0", "uso": "ambos", "para": "texturas sin costuras"},
    r"texel_density": {"nombre": "Texel Density Checker", "licencia": "GPL-3.0", "uso": "juego",
                       "para": "densidad de texel uniforme (object.texel_density_*)"},
    r"geocables": {"nombre": "GeoCables", "licencia": "GPL-2.0", "uso": "ambos", "para": "cables (gc.*)"},
    r"by-gen": {"nombre": "BY-GEN", "licencia": "GPL-3.0 (contenido oficial CC0)", "uso": "ambos",
                "para": "efectos procedurales de malla, superficie y volumen (object.bygen_*)"},
    r"easyhdri": {"nombre": "Easy HDRI", "licencia": "GPL-2.0", "uso": "render", "para": "iluminación HDRI rápida"},
    r"grungit": {"nombre": "Grungit", "licencia": "revisar en su página", "uso": "ambos",
                 "para": "desgaste y suciedad, y horneado PBR (object.grungit, object.pbrbake)"},
    r"bystedtsclothbuilder": {"nombre": "Bystedt's Cloth Builder", "licencia": "GPL-3.0", "uso": "render",
                              "para": "ropa simulada (bcb.*)"},
    r"fire_scatter": {"nombre": "Fire Scatter", "licencia": "revisar en su página", "uso": "render",
                      "para": "fuego y humo dispersos"},
    r"procedural_crowds": {"nombre": "Procedural Crowds", "licencia": "revisar en su página", "uso": "render",
                           "para": "multitudes"},
    r"water_shader": {"nombre": "Water Shader", "licencia": "ver License Water Addon.pdf", "uso": "render",
                      "para": "agua realista"},
    r"tiny eye": {"nombre": "Tiny Eye", "licencia": "revisar en su página", "uso": "render", "para": "ojos realistas"},
    r"game_rig_tools": {"nombre": "Game Rig Tools", "licencia": "revisar en su página", "uso": "juego",
                        "para": "rigs para motores de juego"},
    r"pixelartaddon": {"nombre": "Pixel Art Rendering (Lucas Roedel)", "licencia": "GPL-3.0", "uso": "ambos",
                       "para": "render Eevee estilo pixel art (render.render_settings, render.lights_setup…)"},
    r"qremeshify": {"nombre": "QRemeshify", "licencia": "GPL-3.0", "uso": "juego",
                    "para": "retopología (ya la instala `sparkloom herramienta qremeshify`)", "saltar": True},
    # .blend con nodos de geometría o kits
    r"buildify": {"nombre": "Buildify", "licencia": "gratis, también comercial; no revender el archivo",
                  "uso": "ambos", "para": "edificios modulares"},
    r"blender-procedural-buildings": {"nombre": "Procedural buildings (Felipe Del Rio)", "licencia": "revisar",
                                      "uso": "ambos", "para": "edificios"},
    r"abandoned city": {"nombre": "Abandoned City Generator", "licencia": "revisar", "uso": "ambos",
                        "para": "ciudad abandonada"},
    r"autoterrain": {"nombre": "Auto-Terrainer LITE", "licencia": "revisar", "uso": "ambos", "para": "terrenos"},
    r"desert_kit": {"nombre": "Modular desert kit", "licencia": "revisar", "uso": "ambos", "para": "kit desierto"},
    r"ggene_gn_building": {"nombre": "Anime Building (GGenebrush)", "licencia": "revisar (lleva clave)", "uso": "ambos",
                           "para": "edificios estilo anime"},
    r"ivy_generator": {"nombre": "Ivy Generator", "licencia": "revisar", "uso": "ambos", "para": "hiedra"},
    r"mossify": {"nombre": "Mossify (demo)", "licencia": "revisar (demo)", "uso": "ambos", "para": "musgo"},
    r"rain_generator": {"nombre": "Rain Generator", "licencia": "revisar", "uso": "render", "para": "lluvia"},
    r"blendertopixels": {"nombre": "Blender to Pixels", "licencia": "revisar", "uso": "ambos",
                         "para": "render 3D a pixel art"},
    r"postussrbuilder": {"nombre": "Post USSR Builder", "descartado": "solo funciona en Blender 2.93"},
    r"ssgi": {"nombre": "SSGI", "descartado": "es un Blender 4.1 modificado; EEVEE de Blender 5 ya trae GI por trazado"},
    r"retrodiffusion": {"nombre": "Retro Diffusion", "descartado": "la extensión se instala a mano en Aseprite (su EULA no deja integrarla); sus modelos van por ComfyUI solo con permiso escrito del autor: copia un .safetensors a models/checkpoints (motor pixel_retro)"},
    r"pixel cursors": {"nombre": "Pixel Cursors", "descartado": "cursores de Windows: se instalan desde su .inf"},
}


def info(nombre: str) -> dict:
    low = nombre.lower()
    for pat, d in CATALOGO.items():
        if re.search(pat, low):
            return d
    return {"nombre": Path(nombre).stem, "licencia": "sin revisar", "uso": "?"}


def elegir_por_version(zips: list[str], version: tuple[int, int]) -> str | None:
    """De 'X_Blender_4_2.zip', 'X_Blender_5_0_5_1_5_2.zip'... elige el que cubre tu versión."""
    mejor, mejor_v = None, (-1, -1)
    for z in zips:
        m = re.search(r"blender_((?:\d+_?)+)", z.lower())
        if not m:
            continue
        nums = [int(x) for x in m.group(1).strip("_").split("_") if x]
        pares = [tuple(nums[i:i + 2]) for i in range(0, len(nums) - 1, 2)] or [tuple(nums)]
        if version in pares:
            return z
        for p in pares:
            if len(p) == 2 and p <= version and p > mejor_v:
                mejor, mejor_v = z, p
    return mejor


def basura(nombre: str) -> bool:
    """Metadatos de macOS que vienen en algunos zips (__MACOSX/, ._archivo): no son archivos reales."""
    return "__MACOSX/" in nombre or Path(nombre).name.startswith("._")


def clasificar(ruta: Path, version: tuple[int, int] = (5, 2)) -> dict:
    n = ruta.name
    meta = info(n)
    base = {"archivo": str(ruta), **meta}
    if meta.get("descartado") or meta.get("saltar"):
        return {**base, "tipo": "descartado" if meta.get("descartado") else "saltar"}
    low = n.lower()
    if "key" in low and low.endswith(".txt"):
        return {**base, "tipo": "clave"}
    if low.endswith(".aseprite-extension"):
        return {**base, "tipo": "aseprite"}
    if low.endswith(".blend"):
        return {**base, "tipo": "blend"}
    if low.endswith(".py"):
        txt = ruta.read_text(encoding="utf-8", errors="ignore")[:20000]
        return {**base, "tipo": "addon" if "bl_info" in txt else "otro"}
    if low.endswith(".zip"):
        with zipfile.ZipFile(ruta) as z:
            nombres = [x for x in z.namelist() if not basura(x)]
            if any(x.endswith("blender_manifest.toml") and x.count("/") <= 1 for x in nombres):
                return {**base, "tipo": "extension"}
            internos = [x for x in nombres if x.lower().endswith(".zip")]
            if internos:
                elegido = elegir_por_version(internos, version)
                if elegido:
                    return {**base, "tipo": "anidado", "interno": elegido}
            if any(x.endswith("__init__.py") and x.count("/") <= 1 for x in nombres):
                return {**base, "tipo": "addon"}
            if any(x.lower().endswith(".blend") for x in nombres):
                return {**base, "tipo": "zip_blend"}
            if any(x.lower().endswith((".blend", ".hdr", ".png")) for x in nombres):
                return {**base, "tipo": "assets"}
    if low.endswith((".pdf", ".txt", ".md")):
        return {**base, "tipo": "documento"}
    return {**base, "tipo": "otro"}


def preparar(carpeta: Path, version: tuple[int, int] = (5, 2), tmp: Path | None = None) -> dict:
    """Clasifica la carpeta y deja listas las rutas para el script de Blender."""
    tmp = tmp or (REPO / "externos" / "_addons_tmp")
    tmp.mkdir(parents=True, exist_ok=True)
    plan = {"blender": [], "blend": [], "aseprite": [], "ignorados": [], "documentos": []}
    for f in sorted(carpeta.iterdir()):
        if f.is_dir() or basura(f.name):
            continue
        c = clasificar(f, version)
        t = c["tipo"]
        if t in ("extension", "addon"):
            plan["blender"].append({**c, "instalar": str(f), "como": t})
        elif t == "anidado":
            with zipfile.ZipFile(f) as z:
                dest = tmp / Path(c["interno"]).name
                dest.write_bytes(z.read(c["interno"]))
            try:
                with zipfile.ZipFile(dest) as z2:
                    como = "extension" if any(x.endswith("blender_manifest.toml") for x in z2.namelist()) else "addon"
            except zipfile.BadZipFile:
                plan["ignorados"].append({"archivo": c["archivo"], "motivo": f"{c['interno']} no es un zip válido"})
                continue
            plan["blender"].append({**c, "instalar": str(dest), "como": como})
        elif t in ("blend", "zip_blend"):
            plan["blend"].append(c)
        elif t == "aseprite":
            plan["aseprite"].append(c)
        elif t == "documento":
            plan["documentos"].append(c["archivo"])
        elif t != "clave":
            plan["ignorados"].append({"archivo": c["archivo"], "motivo": c.get("descartado") or t})
    return plan


def copiar_blends(plan: dict, dest: Path = ASSETS) -> list[dict]:
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for c in plan["blend"]:
        f = Path(c["archivo"])
        if f.suffix.lower() == ".zip":
            with zipfile.ZipFile(f) as z:
                for x in z.namelist():
                    if x.lower().endswith(".blend") and not basura(x):
                        (dest / Path(x).name).write_bytes(z.read(x))
                        out.append({**c, "blend": str(dest / Path(x).name)})
        else:
            shutil.copy2(f, dest / f.name)
            out.append({**c, "blend": str(dest / f.name)})
    (dest / "indice.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def aseprite_dir() -> Path:
    import os
    import sys
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", "~")).expanduser() / "Aseprite" / "extensions"
    if sys.platform == "darwin":
        return Path("~/Library/Application Support/Aseprite/extensions").expanduser()
    return Path("~/.config/aseprite/extensions").expanduser()


def instalar_aseprite(plan: dict, dest: Path | None = None) -> list[str]:
    dest = dest or aseprite_dir()
    hechos = []
    for c in plan["aseprite"]:
        f = Path(c["archivo"])
        d = dest / f.stem
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        with zipfile.ZipFile(f) as z:
            z.extractall(d)
        hechos.append(f.stem)
    return hechos


def blends_instalados() -> list[dict]:
    f = ASSETS / "indice.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []
