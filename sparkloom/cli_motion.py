"""Órdenes de motion graphics: ideas, nuevo, grabar, hoja."""
from __future__ import annotations

import json
from pathlib import Path

from . import motion


def say(d):
    print(json.dumps(d, indent=2, ensure_ascii=False, default=str))


def _tam(a):
    if a.ancho and a.alto:
        return a.ancho, a.alto
    return motion.FORMATOS[a.formato]


def cmd_motion(cfg, a):
    if a.accion == "ideas":
        res = motion.ideas(a.objetivo or "", categoria=a.categoria, tecnica=a.tecnica, limite=a.max,
                           completos=a.completos)
        if not a.prompt_entero:
            for r in res:
                r["prompt"] = r["prompt"][:400] + ("…" if len(r["prompt"]) > 400 else "")
        say(res)
        return 0
    if a.accion == "nuevo":
        w, h = _tam(a)
        dest = Path(a.objetivo) if a.objetivo else cfg.out_dir / "motion" / (a.nombre or "animacion")
        f = motion.nuevo(dest, a.plantilla, w, h, a.duracion or 10, a.nombre or "Sparkloom motion")
        say({"html": f, "siguiente": f"edita {f} y graba: sparkloom motion grabar {f} --formato {a.formato}"})
        return 0
    if a.accion == "grabar":
        html = Path(a.objetivo)
        if html.is_dir():
            html = html / "index.html"
        w, h = _tam(a)
        out = Path(a.out) if a.out else html.parent / f"{a.nombre or html.parent.name}.mp4"
        chrome = cfg.get("playtest", "chrome") or None
        res = motion.grabar(html, out, fps=a.fps, duracion=a.duracion, ancho=w, alto=h,
                            audio=Path(a.audio) if a.audio else None, audio_pagina=not a.sin_audio, chrome=chrome)
        res["hoja"] = str(motion.hoja(Path(res["frames"]), out.with_name(out.stem + "_hoja.png")))
        say(res)
        return 0
    if a.accion == "estilos":
        from . import opuscar  # noqa: PLC0415
        if not opuscar.instalado():
            raise SystemExit("Instala antes la biblioteca de estilos: sparkloom herramienta opuscar")
        txt = (a.objetivo or "").lower()
        res = [e for e in opuscar.estilos() if not txt or txt in json.dumps(e, ensure_ascii=False).lower()]
        say({"biblioteca": str(opuscar.carpeta()), "estilos": res[: a.max if txt else None],
             "siguiente": "lee su STYLE.md y AGENTS.md de la biblioteca (skill sparkloom-motion, «Película con estilo»)"})
        return 0
    if a.accion == "hoja":
        d = Path(a.objetivo)
        say({"hoja": motion.hoja(d, Path(a.out) if a.out else d.parent / f"{d.name}_hoja.png", a.n)})
        return 0
    return 1


def add_parsers(sp):
    s = sp.add_parser("motion", help="motion graphics y explicativos como código: ideas, nuevo, grabar (a MP4), hoja, estilos (películas de Lemo-Opuscar)")
    s.add_argument("accion", choices=["ideas", "nuevo", "grabar", "hoja", "estilos"])
    s.add_argument("objetivo", nargs="?", help="ideas/estilos: texto a buscar · nuevo: carpeta · grabar: index.html o carpeta · hoja: carpeta de fotogramas")
    s.add_argument("--categoria", choices=["motion", "explainer", "3d", "interactive"])
    s.add_argument("--tecnica", help="canvas, svg, threejs, shader, gsap, css, audio, particles, physics, pixel…")
    s.add_argument("--completos", action="store_true", help="solo prompts publicados enteros")
    s.add_argument("--prompt-entero", action="store_true")
    s.add_argument("--max", type=int, default=8)
    s.add_argument("--plantilla", default="canvas", choices=list(motion.PLANTILLAS))
    s.add_argument("--formato", default="9x16", choices=list(motion.FORMATOS))
    s.add_argument("--ancho", type=int)
    s.add_argument("--alto", type=int)
    s.add_argument("--duracion", type=float, help="segundos (por defecto, SPARKLOOM.duration de la página)")
    s.add_argument("--fps", type=int, default=30)
    s.add_argument("--audio", help="audio externo a mezclar (música de ElevenLabs, voz…)")
    s.add_argument("--sin-audio", action="store_true", help="no renderizar SPARKLOOM.audio de la página")
    s.add_argument("--n", type=int, default=12)
    s.add_argument("--nombre")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_motion)
