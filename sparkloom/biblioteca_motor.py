"""Instalar en el motor del juego un asset de la biblioteca (Poly Haven, ambientCG, Sketchfab, Poly Pizza, paquetes…)
igual que uno generado: texturas PBR con su material del motor, modelos con escala y colisión, y el uso apuntado
en el catálogo para los créditos.

`process` e `install` llegan como funciones (las de cli.py) para poder probarlo sin Blender ni proyecto.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from PIL import Image

from . import biblioteca, materials

IMAGENES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr", ".webp")
# nombre del mapa -> palabras que lo delatan en los archivos de cada biblioteca (Poly Haven: diff, nor_gl, rough, ao,
# disp, arm; ambientCG: Color, NormalGL, NormalDX, Roughness, AmbientOcclusion, Displacement)
MAPAS = {
    "albedo": ("albedo", "basecolor", "base_color", "diffuse", "diff", "color", "col"),
    "normal": ("normalgl", "nor_gl", "normal_gl", "normal", "nor", "nrm"),
    "roughness": ("roughness", "rough", "rgh"),
    "ao": ("ambientocclusion", "ao", "occlusion"),
    "height": ("displacement", "disp", "height"),
}
NO_ES = ("preview", "miniatura", "thumb", "normaldx", "nor_dx")


def _palabras(nombre: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9]+", nombre.lower()) if w]


def mapas_textura(carpeta: Path) -> dict[str, Path]:
    """Elige de una carpeta de textura PBR el archivo de cada mapa (con normal de OpenGL, la que usa Godot)."""
    fotos = [f for f in carpeta.rglob("*") if f.suffix.lower() in IMAGENES
             and not any(x in f.stem.lower() for x in NO_ES)]
    out: dict[str, Path] = {}
    for mapa, claves in MAPAS.items():
        for clave in claves:   # por orden de preferencia
            hit = sorted(f for f in fotos if clave in _palabras(f.stem) or f.stem.lower().endswith(clave))
            hit = [f for f in hit if f not in out.values()]
            if hit:
                out[mapa] = hit[0]
                break
    return out


def _png(src: Path, dest: Path, modo: str) -> Path:
    Image.open(src).convert(modo).save(dest)
    return dest


def preparar_textura(carpeta: Path, nombre: str, dest: Path, res_base: str, relieve: float = 0.0) -> list[Path]:
    """Deja los mapas con los nombres de Sparkloom (<nombre>_albedo.png…) y el material de Godot (.tres).
    Con `relieve` > 0 y mapa de altura (Displacement / disp), el material lleva relieve por paralaje."""
    m = mapas_textura(carpeta)
    if "albedo" not in m:
        raise SystemExit(f"No encuentro el color (albedo) de la textura en {carpeta}")
    dest.mkdir(parents=True, exist_ok=True)
    alb = _png(m["albedo"], dest / f"{nombre}_albedo.png", "RGB")
    tam = Image.open(alb).size
    files = [alb]
    if "normal" in m:
        files.append(_png(m["normal"], dest / f"{nombre}_normal.png", "RGB"))
    else:   # sin normal: plana
        Image.new("RGB", tam, (128, 128, 255)).save(dest / f"{nombre}_normal.png")
        files.append(dest / f"{nombre}_normal.png")
    if "roughness" in m:
        files.append(_png(m["roughness"], dest / f"{nombre}_roughness.png", "L"))
    else:   # sin rugosidad: mate
        Image.new("L", tam, 204).save(dest / f"{nombre}_roughness.png")
        files.append(dest / f"{nombre}_roughness.png")
    if relieve > 0 and "height" not in m:
        raise SystemExit(f"{carpeta.name} no trae mapa de altura (Displacement / disp): no puede llevar --relieve")
    if relieve > 0:
        files.append(_png(m["height"], dest / f"{nombre}_height.png", "L"))
    tres = dest / f"{nombre}.tres"
    tres.write_text(materials.godot_material(res_base, nombre, False, 0.0, 1.0, relieve), encoding="utf-8")
    return [tres, *files]


def _malla(carpeta: Path) -> Path:
    for ext in (".glb", ".gltf", ".fbx", ".obj"):
        hit = sorted(carpeta.rglob(f"*{ext}"))
        if hit:
            return hit[0]
    raise SystemExit(f"No hay ningún modelo (.glb, .gltf, .fbx, .obj) en {carpeta}")


def instalar(cfg, ident: str, *, process: Callable, install: Callable, nombre: str | None = None,
             altura: float | None = None, colision: str | None = None, relieve: float = 0.0) -> dict:
    filas = biblioteca.cargar(cfg)
    f = next((x for x in filas if x["id"] == ident), None)
    if not f:
        raise SystemExit(f"No hay ningún asset {ident} en la biblioteca (busca con `biblioteca buscar`)")
    if not biblioteca.comercial_ok(f["licencia"]):
        raise SystemExit(f"{f['nombre']} tiene licencia {f['licencia']}: no deja vender el juego")
    nombre = nombre or re.sub(r"[^a-z0-9]+", "_", f["nombre"].lower()).strip("_")
    carpeta = biblioteca.carpeta(cfg, f)
    res: dict = {"id": ident, "nombre": nombre, "tipo": f["tipo"], "licencia": f["licencia"],
                 "autor": f.get("autor"), "url": f.get("url")}
    if f["tipo"] == "textura":
        base = "res://" + "/".join([(cfg.get("godot", "assets_subdir") or "assets/sparkloom").strip("/"), "materials", nombre])
        if relieve > 0 and (cfg.get("style", "concept_style") == "psx" or cfg.get("godot", "psx")):
            res["aviso"] = "perfil PSX: sin relieve (ese estilo quiere texturas planas)"
            relieve = 0.0
        files = preparar_textura(carpeta, nombre, cfg.out_dir / "biblioteca" / nombre, base, relieve)
        res["instalado"] = install(cfg, files, "materials", nombre)
        if relieve > 0:
            res["relieve"] = relieve
            res["ojo"] = ("con relieve el material usa las UV de la malla (Godot no lo admite en triplanar): ponlo en "
                          "suelos y muros con UV a escala. Las PlaneMesh/BoxMesh de Godot llevan UV de 0 a 1: en una copia "
                          "del material por malla pon uv1_scale = tamaño en metros / metros por repetición (en Poly "
                          "Haven, «dimensions» de la textura). De canto se ve el borde recto, y cuesta por píxel")
    elif f["tipo"] == "modelo3d":
        # sin retopología ni horneado: el modelo de biblioteca ya viene bien hecho; solo escala, origen y colisión
        proc = process(cfg, _malla(carpeta), nombre, "prop",
                       {"retopo": "none", "normal_bake": False, "height": altura, "collision": colision or "convex"})
        res["proceso"] = {k: proc.get(k) for k in ("output", "contact_sheet", "avisos") if proc.get(k)}
        res["instalado"] = install(cfg, [Path(proc["output"])], "models", nombre)
        res["siguiente"] = "revisa de cerca la hoja de contactos (Read) y, en el juego, a la distancia del jugador"
    elif f["tipo"] == "hdri":
        res["instalado"] = install(cfg, [p for p in carpeta.rglob("*") if p.is_file()], "hdri", nombre)
    elif f["tipo"] == "sonido":
        res["instalado"] = install(cfg, [p for p in carpeta.rglob("*") if p.suffix.lower() in (".ogg", ".wav", ".mp3", ".flac")],
                                   "audio/sfx", nombre)
    else:
        raise SystemExit(f"Instalar en el motor un asset de tipo {f['tipo']} aún no está hecho: usa `biblioteca usar --dest`")
    if cfg.profile and cfg.profile not in f["proyectos"]:
        f["proyectos"].append(cfg.profile)
        biblioteca._guardar(cfg, filas)
    if not biblioteca.norm_licencia(f["licencia"]).startswith("CC0"):
        res["credito"] = f"pide crédito: {f['nombre']} de {f.get('autor') or '?'} ({f['licencia']}), {f.get('url')}. " \
                         "Sale en `sparkloom biblioteca creditos`"
    return res
