"""Comandos de herramientas: instalar externos, estudiar juegos ajenos, registro de fallos y puente local.
Se registran en build_parser de cli.py a través de cli_extra.add_parsers."""
from __future__ import annotations

import json
import os
import sys

from pathlib import Path

from . import fallos, herramientas

from .cli_comun import C


# ------------------------------------------------------------------ puente local (OhMyGame y otras apps)
def cmd_servir(cfg, a):
    """Puente en 127.0.0.1 para que OhMyGame (u otra app) genere con los modelos locales de Sparkloom."""
    from . import bridge
    if cfg.profile:  # las generaciones usan el mismo perfil (modelos, estilo, paleta) que esta sesión
        os.environ["SPARKLOOM_PROFILE"] = cfg.profile
    srv = bridge.serve(a.port, config=str(cfg.path) if cfg.path else None)
    C().say({"puente": f"http://127.0.0.1:{a.port}", "modelos": f"http://127.0.0.1:{a.port}/v1/models",
             "plugin_ohmygame": str(Path(__file__).resolve().parent.parent / "integrations" / "ohmygame" / "sparkloom-local"),
             "parar": "Ctrl+C"})
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


def cmd_herramienta(cfg, a):
    try:
        if a.nombre in ("trompe", "anymove"):
            from . import patchgg  # noqa: PLC0415
            fn = patchgg.install_trompe if a.nombre == "trompe" else patchgg.install_anymove
            res = fn(deps=not a.sin_deps)
            res["uso"] = ("sparkloom texturizar-nivel esbozo.glb --estilo '...' (skill sparkloom-nivel)" if a.nombre == "trompe"
                          else "sparkloom anymove <herramienta> ... (skill sparkloom-anymove)")
        elif a.nombre == "earshot":
            from . import oido  # noqa: PLC0415
            res = oido.instalar(escuchar=a.escuchar)
        elif a.nombre == "opuscar":
            from . import opuscar  # noqa: PLC0415
            res = opuscar.instalar()
        elif a.nombre == "terrain3d":
            from . import terreno  # noqa: PLC0415
            if not a.proyecto and not cfg.get("godot", "project"):
                raise SystemExit("Dime el proyecto de Godot: --proyecto <carpeta> (o usa un perfil enlazado)")
            res = terreno.instalar(Path(a.proyecto or cfg.get("godot", "project")),
                                   zip_path=Path(a.zip) if a.zip else None)
        elif a.nombre == "mpfb":
            from . import personaje  # noqa: PLC0415
            res = personaje.instalar(cfg.get("blender", "exe"), [Path(p) for p in (a.paquete or [])],
                                     solo_paquetes=a.solo_paquetes)
        elif a.nombre in ("universal-modder", "gdre", "stardewxnbhack", "unitypy", "il2cppdumper"):
            from . import estudiar  # noqa: PLC0415
            res = {"universal-modder": estudiar.instalar_um, "gdre": estudiar.instalar_gdre,
                   "stardewxnbhack": estudiar.instalar_xnbhack, "unitypy": estudiar.instalar_unitypy,
                   "il2cppdumper": estudiar.instalar_il2cppdumper}[a.nombre]()
        elif a.nombre == "nodos":
            res = herramientas.install_comfy_nodes(herramientas.comfy_custom_nodes(cfg), deps=not a.sin_deps)
            res["uso"] = "textura_api.json (sparkloom material en mosaico) y audio_voice_api.json (voces Qwen3-TTS)"
        elif a.nombre == "spritecast":
            res = herramientas.install_spritecast()
            res["uso"] = "skill sparkloom-sprites-3d (Claude lanza sus scripts con tu ComfyUI)"
        elif a.nombre == "rokoko":
            res = herramientas.install_rokoko(cfg.get("blender", "exe"))
            res["uso"] = "sparkloom retarget personaje.glb animacion.fbx [...] --out personaje_animado.glb"
        elif a.nombre == "qremeshify":
            res = herramientas.install_qremeshify(cfg.get("blender", "exe"),
                                                  Path(a.zip) if a.zip else None, en_blender=a.en_blender)
            res["uso"] = "sparkloom process modelo.glb --kind character  (retopo auto ya lo usa)"
        else:
            res = herramientas.compile_aseprite(tag=a.version, instalar_deps=a.deps)
            res["uso"] = "Sparkloom lo encuentra solo en externos/aseprite; sparkloom doctor lo muestra"
    except herramientas.HerramientaError as e:
        raise SystemExit(str(e)) from e
    print(json.dumps(res, ensure_ascii=False, indent=2))


def cmd_estudiar(cfg, a):
    """Cómo está hecho otro juego: escanear (motor, anti-cheat, guía), extraer (solo lectura), notas, lista."""
    from . import estudiar  # noqa: PLC0415
    try:
        if a.accion == "lista":
            res = estudiar.listar()
        elif a.accion == "notas":
            print(estudiar.notas(a.juego or ""))
            return
        elif a.accion == "escanear":
            res = estudiar.escanear(a.juego)
        else:
            from . import vault  # noqa: PLC0415
            v = vault.ruta(cfg)
            res = estudiar.extraer(a.juego, vault_dir=v)
            notas = res.get("notas", "")
            if v and notas.endswith(".md") and "30 Aprendizajes" in notas:
                # la nota ya la crea extraer; aquí solo se enlaza en MOC Aprendizajes (no pisa la nota)
                vault.estudio(v, Path(notas).stem.removeprefix("Estudio - "), res.get("motor") or "")
                res["estudio_vault"] = notas
                res["siguiente"] = "escribe el estudio en esa nota del vault y complétala en MOC Aprendizajes"
    except herramientas.HerramientaError as e:
        raise SystemExit(str(e)) from e
    print(json.dumps(res, ensure_ascii=False, indent=2))


def cmd_fallos(cfg, a):
    if a.accion == "buscar":
        txt = (sys.stdin.read() if a.texto in (None, "-") else
               Path(a.texto).read_text(encoding="utf-8", errors="replace") if Path(a.texto).is_file() else a.texto)
        m = fallos.match(txt.splitlines(), motor=a.motor)
        C().say({"conocidos": m} if m else {"conocidos": [], "nota": "Nada conocido. Cuando lo arregles: sparkloom fallos anotar"})
    elif a.accion == "anotar":
        if not (a.texto and a.patron and a.causa and a.arreglo):
            raise SystemExit("sparkloom fallos anotar <id> --patron REGEX --causa '...' --arreglo '...' [--motor godot|web] [--proyecto X]")
        res = fallos.add(a.texto, a.patron, a.causa, a.arreglo, a.motor or "todos", a.proyecto)
        from . import vault
        v = vault.ruta(cfg)
        if v:   # el registro de fallos del vault, al día
            vault.fallos_nota(v)
            res = {**res, "vault": "Registro de fallos actualizado"} if isinstance(res, dict) else res
        C().say(res)
    elif a.accion == "reglas":
        r = fallos.rules(motor=a.motor)
        C().say({"reglas": [{k: e[k] for k in ("id", "motor", "causa", "arreglo", "proyectos")} for e in r],
                 "nota": "Revisa estas antes de programar: ya fallaron en 2 o más proyectos."})
    else:
        d = fallos.load()
        C().say({"entradas": len(d["entradas"]), "reglas": len(fallos.rules(d)),
                 "aprendidas": [e["id"] for e in d["entradas"] if e.get("origen") == "aprendido"],
                 "mas_vistas": sorted(((e.get("veces", 0), e["id"]) for e in d["entradas"]), reverse=True)[:8]})


def add_parsers(sp):
    s = sp.add_parser("fallos", help="registro de fallos que aprende entre proyectos (buscar, anotar, reglas, lista)")
    s.add_argument("accion", choices=["buscar", "anotar", "reglas", "lista"])
    s.add_argument("texto", nargs="?", help="buscar: texto, archivo de log o - (entrada); anotar: id")
    s.add_argument("--patron")
    s.add_argument("--causa")
    s.add_argument("--arreglo")
    s.add_argument("--motor", choices=["godot", "web", "todos"])
    s.add_argument("--proyecto")
    s.set_defaults(fn=cmd_fallos)

    s = sp.add_parser("estudiar", help="estudiar cómo está hecho otro juego (motor, código, datos) para aprender de sus sistemas sin copiar nada: lista, escanear, extraer, notas")
    s.add_argument("accion", choices=["lista", "escanear", "extraer", "notas"])
    s.add_argument("juego", nargs="?", help="nombre aproximado (Steam/Epic/Xbox) o carpeta del juego; notas: texto a buscar")
    s.set_defaults(fn=cmd_estudiar)

    s = sp.add_parser("herramienta", help="instala o compila herramientas gratis: qremeshify (retopología), aseprite, spritecast (sprites sobre maniquí 3D), trompe, anymove, nodos (nodos de ComfyUI de Sparkloom), rokoko (retarget), earshot (efectos en CPU y oídos para Claude), opuscar (estilos de película para motion), terrain3d (terreno para Godot), universal-modder y gdre (estudiar juegos), stardewxnbhack (XNB de Stardew), unitypy (assets de Unity), il2cppdumper (Unity IL2CPP)")
    s.add_argument("nombre", choices=["qremeshify", "aseprite", "spritecast", "trompe", "anymove", "nodos", "rokoko",
                                      "earshot", "opuscar", "terrain3d", "mpfb",
                                      "universal-modder", "gdre", "stardewxnbhack", "unitypy", "il2cppdumper"])
    s.add_argument("--paquete", nargs="*", help="mpfb: zips de paquetes de assets de MakeHuman (CC0) a instalar")
    s.add_argument("--solo-paquetes", action="store_true", help="mpfb: no reinstalar la extensión")
    s.add_argument("--escuchar", action="store_true", help="earshot: añade los modelos de escucha (CPU, ~2 GB)")
    s.add_argument("--proyecto", help="terrain3d: carpeta del proyecto de Godot (por defecto la del perfil)")
    s.add_argument("--sin-deps", action="store_true", help="trompe/anymove/nodos: no instalar sus dependencias (npm, torch)")
    s.add_argument("--zip", help="qremeshify/terrain3d: zip ya descargado en vez de bajarlo")
    s.add_argument("--en-blender", action="store_true", help="qremeshify: instálalo también como extensión de Blender")
    s.add_argument("--version", help="aseprite: etiqueta a compilar (por defecto la última estable)")
    s.add_argument("--deps", action="store_true", help="aseprite (Windows): instala Git, CMake, Ninja y VS Build Tools con winget")
    s.set_defaults(fn=cmd_herramienta)

    s = sp.add_parser("servir", help="puente local (127.0.0.1) para generar desde OhMyGame u otras apps con tus modelos")
    s.add_argument("--port", type=int, default=8765)
    s.set_defaults(fn=cmd_servir)
