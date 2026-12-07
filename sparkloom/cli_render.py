"""Órdenes de render y de addons de Blender: Sparkloom también hace imágenes, vídeos y escenas,
no solo assets de juego."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from . import addons, blender, herramientas


def say(d):
    print(json.dumps(d, indent=2, ensure_ascii=False, default=str))


def _blender_version(cfg) -> tuple[int, int]:
    try:
        v = blender.version(cfg.get("blender", "exe"))
        import re
        m = re.search(r"(\d+)\.(\d+)", v)
        return (int(m.group(1)), int(m.group(2))) if m else (5, 2)
    except Exception:  # noqa: BLE001
        return (5, 2)


def cmd_addons(cfg, a):
    if a.accion == "lista":
        say({"blends": addons.blends_instalados(), "catalogo": {v["nombre"]: {k: v.get(k) for k in ("uso", "licencia", "para", "descartado") if v.get(k)}
                                                                 for v in addons.CATALOGO.values()}})
        return 0
    carpeta = Path(a.carpeta).expanduser()
    if not carpeta.is_dir():
        raise SystemExit(f"No existe la carpeta {carpeta}")
    plan = addons.preparar(carpeta, _blender_version(cfg))
    blends = addons.copiar_blends(plan)
    res = {"ignorados": plan["ignorados"], "documentos": plan["documentos"]}
    if not a.sin_aseprite:
        res["aseprite"] = addons.instalar_aseprite(plan)
    items = [{"instalar": c["instalar"], "como": c["como"], "nombre": c["nombre"]} for c in plan["blender"]]
    r = blender.run(cfg.get("blender", "exe"), "instalar_addons.py",
                    {"items": items, "blends": [b["blend"] for b in blends]}, timeout=1800)
    res["blender"] = [{k: x.get(k) for k in ("nombre", "ok", "modulos", "error")} | {"operadores": len(x.get("operadores", []))}
                      for x in r["addons"]]
    # guarda qué grupos de nodos tiene cada .blend para `sparkloom generar`
    por_blend = {b["blend"]: b for b in r["blends"]}
    for b in blends:
        b.update({k: v for k, v in por_blend.get(b["blend"], {}).items() if k != "blend"})
    (addons.ASSETS / "indice.json").write_text(json.dumps(blends, indent=2, ensure_ascii=False), encoding="utf-8")
    (addons.ASSETS / "operadores.json").write_text(json.dumps(
        {x["nombre"]: x.get("operadores", []) for x in r["addons"]}, indent=2, ensure_ascii=False), encoding="utf-8")
    res["blends"] = [{"nombre": b["nombre"], "grupos_nodos": b.get("grupos_nodos"), "error": b.get("error")} for b in blends]
    res["version_blender"] = r.get("version")
    say(res)
    return 0


def _buscar_blend(spec: str) -> tuple[str, str]:
    """'Buildify:Nombre del grupo' o 'ruta.blend:Grupo' → (ruta, grupo)."""
    ruta, _, grupo = spec.rpartition(":") if ":" in spec[3:] else (spec, "", "")
    if Path(ruta).is_file():
        return ruta, grupo
    for b in addons.blends_instalados():
        if ruta.lower() in b["nombre"].lower() or ruta.lower() in Path(b["blend"]).stem.lower():
            if not grupo and b.get("grupos_nodos"):
                grupo = b["grupos_nodos"][0]
            return b["blend"], grupo
    raise SystemExit(f"No encuentro el generador '{ruta}'. Instala con `sparkloom addons instalar <carpeta>` "
                     f"y mira los nombres con `sparkloom addons lista`.")


def _params(lista):
    out = {}
    for kv in lista or []:
        k, _, v = kv.partition("=")
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            pass
        out[k] = v
    return out


def _video(frames_dir: Path, out: Path, fps: int) -> Path | None:
    ff = shutil.which("ffmpeg")
    if not ff:
        return None
    subprocess.run([ff, "-y", "-framerate", str(fps), "-i", str(frames_dir / "%04d.png"), "-c:v", "libx264",
                    "-preset", "veryfast", "-pix_fmt", "yuv420p", str(out)], capture_output=True, check=False)
    return out if out.is_file() else None


def cmd_render(cfg, a):
    out_dir = cfg.out_dir / "renders"
    nombre = a.nombre or (Path(a.modelos[0]).stem if a.modelos else "escena")
    gens = []
    for g in a.generador or []:
        ruta, grupo = _buscar_blend(g)
        gens.append({"blend": ruta, "grupo": grupo, "params": _params(a.param), "tam": a.tam})
    args = {"modelos": [str(Path(m).resolve()) if Path(m).exists() else m for m in a.modelos],
            "generadores": gens, "ops": [json.loads(o) for o in a.op or []],
            "hdri": str(Path(a.hdri).resolve()) if a.hdri else None, "fuerza_hdri": a.fuerza_hdri,
            "rotacion_hdri": a.rotacion_hdri, "suelo": a.suelo, "motor": a.motor, "muestras": a.muestras,
            "resolucion": [a.ancho, a.alto], "giratoria": a.giratoria, "niebla": a.niebla, "dof": a.dof,
            "contorno": a.contorno,
            "camara": {"elevacion": a.elevacion, "azimut": a.azimut, "lente": a.lente, "margen": a.margen}}
    if a.giratoria:
        args["salida"] = str((Path(a.out) if a.out else out_dir / nombre).resolve())
    else:
        args["salida"] = str((Path(a.out) if a.out else out_dir / f"{nombre}.png").resolve())
    if a.blend:
        args["guardar_blend"] = str(Path(a.blend).resolve())
    Path(args["salida"]).parent.mkdir(parents=True, exist_ok=True)
    res = blender.run(cfg.get("blender", "exe"), "render_escena.py", args, timeout=a.timeout)
    if a.giratoria:
        v = _video(Path(args["salida"]), Path(args["salida"] + ".mp4"), a.fps)
        res["video"] = str(v) if v else "sin ffmpeg: quedan los fotogramas"
    if a.pixel and not a.giratoria:
        from PIL import Image
        from . import pixel as px
        im = Image.open(args["salida"]).convert("RGBA")
        im = im.resize((a.pixel, max(1, round(im.height * a.pixel / im.width))), Image.BOX)
        im = px.binarize_alpha(im)
        im = px.map_to_palette(im, px.shared_palette([im], a.colores))
        px.upscale(im, 4).save(args["salida"].replace(".png", f"_pixel{a.pixel}.png"))
        res["pixel"] = args["salida"].replace(".png", f"_pixel{a.pixel}.png")
    say(res)
    return 0


def cmd_generar(cfg, a):
    ruta, grupo = _buscar_blend(a.generador)
    if a.entradas:
        args = {"generadores": [{"blend": ruta, "grupo": grupo, "params": {}}]}
        r = blender.run(cfg.get("blender", "exe"), "render_escena.py", args)
        say({"grupo": grupo, "entradas": r["generadores"][0]["entradas"]})
        return 0
    out = Path(a.out) if a.out else cfg.out_dir / "generado" / f"{a.nombre or grupo.replace(' ', '_')}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    args = {"generadores": [{"blend": ruta, "grupo": grupo, "params": _params(a.param), "tam": a.tam,
                             "aplicar": True, "nombre": a.nombre}], "exportar": str(out.resolve())}
    if a.blend:
        args["guardar_blend"] = str(Path(a.blend).resolve())
    r = blender.run(cfg.get("blender", "exe"), "render_escena.py", args)
    say({**r, "siguiente": "sparkloom process para LOD/colisiones, o sparkloom render para verlo"})
    return 0


def cmd_retarget(cfg, a):
    from . import herramientas
    if not herramientas.rokoko_installed():
        raise SystemExit("Falta Rokoko: sparkloom herramienta rokoko")
    out = Path(a.out) if a.out else Path(a.personaje).with_name(Path(a.personaje).stem + "_animado.glb")
    mapa = _params(a.par)
    r = blender.run(cfg.get("blender", "exe"), "retarget_rokoko.py",
                    {"personaje": str(Path(a.personaje).resolve()), "animaciones": [str(Path(x).resolve()) for x in a.animaciones],
                     "output": str(out.resolve()), "mapa": mapa, "usar_pose": a.pose})
    say(r)
    return 0


def add_parsers(sp):
    s = sp.add_parser("retarget", help="pasa animaciones entre esqueletos distintos (Mixamo, UE, Rigify, Meshy…) con Rokoko")
    s.add_argument("personaje", help=".glb/.fbx con esqueleto")
    s.add_argument("animaciones", nargs="+", help=".fbx/.glb/.bvh con la animación")
    s.add_argument("--par", action="append", help="hueso_origen=hueso_destino si alguno no se empareja solo")
    s.add_argument("--pose", default="REST", choices=["REST", "CURRENT"])
    s.add_argument("--out")
    s.set_defaults(fn=cmd_retarget)

    s = sp.add_parser("addons", help="instala addons/extensiones/.blend descargados (Gumroad…) en Blender y Aseprite")
    s.add_argument("accion", choices=["instalar", "lista"])
    s.add_argument("carpeta", nargs="?", help="carpeta con las descargas")
    s.add_argument("--sin-aseprite", action="store_true")
    s.set_defaults(fn=cmd_addons)

    s = sp.add_parser("render", help="renderiza modelos y generadores: imagen, giratoria (vídeo) o escena .blend")
    s.add_argument("modelos", nargs="*", help=".glb/.fbx/.obj o archivo.blend[:Colección]")
    s.add_argument("--generador", action="append", help="'Buildify' o 'archivo.blend:Grupo' (repetible)")
    s.add_argument("--param", action="append", help="entrada del generador: nombre=valor (repetible)")
    s.add_argument("--tam", type=float, nargs="+", help="escala del objeto base del generador")
    s.add_argument("--op", action="append", help='operador de un addon en JSON: {"op":"bagapie.xxx","args":{}}')
    s.add_argument("--hdri", help=".hdr/.exr (o importa uno: sparkloom biblioteca importar <id> --tipo-ph hdris)")
    s.add_argument("--fuerza-hdri", type=float, default=1.0)
    s.add_argument("--rotacion-hdri", type=float, default=0)
    s.add_argument("--suelo", choices=["sombra", "plano"])
    s.add_argument("--motor", default="eevee", choices=["eevee", "cycles", "workbench"])
    s.add_argument("--muestras", type=int, default=64)
    s.add_argument("--ancho", type=int, default=1920)
    s.add_argument("--alto", type=int, default=1080)
    s.add_argument("--giratoria", type=int, default=0, help="nº de fotogramas de la vuelta 360 (vídeo)")
    s.add_argument("--fps", type=int, default=24)
    s.add_argument("--niebla", type=float, default=0)
    s.add_argument("--dof", type=float, default=0, help="apertura f/ (desenfoque de fondo)")
    s.add_argument("--contorno", action="store_true", help="líneas tipo cómic")
    s.add_argument("--elevacion", type=float, default=20)
    s.add_argument("--azimut", type=float, default=35)
    s.add_argument("--lente", type=float, default=50)
    s.add_argument("--margen", type=float, default=1.15)
    s.add_argument("--pixel", type=int, help="además, versión pixel art de este ancho")
    s.add_argument("--colores", type=int, default=24)
    s.add_argument("--blend", help="guarda la escena .blend para retocarla a mano")
    s.add_argument("--nombre")
    s.add_argument("--out")
    s.add_argument("--timeout", type=int, default=7200)
    s.set_defaults(fn=cmd_render)

    s = sp.add_parser("generar", help="geometría procedural de un .blend (Buildify, hiedra, terreno…) → .glb")
    s.add_argument("generador", help="'Buildify' o 'archivo.blend:Grupo'")
    s.add_argument("--param", action="append")
    s.add_argument("--tam", type=float, nargs="+")
    s.add_argument("--entradas", action="store_true", help="solo lista las entradas del grupo de nodos")
    s.add_argument("--nombre")
    s.add_argument("--blend")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_generar)
