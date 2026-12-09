"""Comandos de publicación: builds, itch.io, Steam, arte de tienda, kit de prensa, idiomas y radar.
Se registran en build_parser de cli.py a través de cli_extra.add_parsers."""
from __future__ import annotations

import json
import shutil
import time
import tomllib

from pathlib import Path

from . import extras, i18n, pixel
from . import release

from .cli_comun import C, project_info


# ------------------------------------------------------------------ lanzamiento
def cmd_build(cfg, a):
    root, _, eid = project_info(cfg, a)
    out = Path(a.out) if a.out else cfg.out_dir / "_builds" / time.strftime("%Y%m%d-%H%M%S")
    cmds = release.build_commands(eid, root, out, cfg.get("godot", "exe") or "godot", a.preset)
    if a.dry_run:
        C().say({"comandos": [" ".join(map(str, c["cmd"])) for c in cmds]})
        return
    res = release.run_commands(cmds)
    for r in res:
        r["mb"] = round(release.folder_size(Path(r["salida"])) / 1048576, 2)
    C().say({"builds": res, "carpeta": str(out)})
    return 0 if all(r["ok"] for r in res) else 1


def cmd_publish_itch(cfg, a):
    cmd = release.butler_command(Path(a.folder), a.target, a.channel, a.version)
    if a.dry_run or not shutil.which("butler"):
        C().say({"comando": " ".join(cmd), "nota": "Instala butler (itch.io) e inicia sesión con `butler login` "
                 "si no lo está; Sparkloom no guarda claves." if not shutil.which("butler") else "simulación"})
        return
    import subprocess
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    C().say({"ok": p.returncode == 0, "salida": (p.stdout + p.stderr)[-1500:]})
    return p.returncode


def cmd_steam(cfg, a):
    depots = dict(x.split("=", 1) for x in a.depot)
    out = cfg.out_dir / "_steam"
    C().say(release.steam_scripts(out, a.app, depots, a.desc or "Sparkloom build", a.branch or ""))


def cmd_store_art(cfg, a):
    cli = C()
    out = cfg.out_dir / "_tienda"
    art = Path(a.art) if a.art else None
    if not art:   # arte clave generado con el workflow de concepto
        c = cli.comfy_client(cfg)
        prompt = (f"key art for a video game titled {a.title}, {a.desc or ''}, {cfg.get('style', 'concept') or ''}, "
                  "dramatic composition, cinematic lighting, no text, wide shot").replace(" ,", "")
        got = cli.run_wf(cfg, c, "concept", out / "raw", (".png", ".jpg", ".webp"), "keyart", prompt=prompt,
                         negative="text, letters, logo, watermark, frame, border", width=1920, height=1088)
        art = got[0]
    res = {"arte": str(art), "imagenes": release.store_art(art, a.title, out, Path(a.logo) if a.logo else None,
                                                           Path(a.font) if a.font else None)}
    shots = [Path(p) for p in a.screens] if a.screens else sorted((cfg.out_dir / "_playtest").rglob("[0-9][0-9]_*.png"))
    if shots:
        res["capturas"] = release.screenshots_1080(release.pick_screenshots(shots, a.n_screens), out / "capturas")
    res["hoja"] = str(pixel.contact_sheet([Path(p) for p in res["imagenes"].values()], out / "_hoja.png", cols=3,
                                          cell=360, checker=False))
    res["nota"] = ("Revisa la hoja: el logo debe leerse en la cápsula pequeña. Steam no permite reseñas, premios "
                   "ni texto promocional en las cápsulas.")
    cli.say(res)


def cmd_presskit(cfg, a):
    info = tomllib.loads(Path(a.info).read_text(encoding="utf-8"))
    out = cfg.out_dir / "_prensa"
    imgs = [str(p) for p in sorted((cfg.out_dir / "_tienda").glob("*.png")) if not p.name.startswith("_")]
    imgs += [str(p) for p in sorted((cfg.out_dir / "_tienda" / "capturas").glob("*.png"))]
    trailers = sorted((cfg.out_dir / "_trailers").rglob("*_16x9.mp4"))
    page = release.presskit(out, info, imgs, str(trailers[-1]) if trailers else None)
    C().say({"pagina": str(page), "imagenes": len(imgs), "trailer": str(trailers[-1]) if trailers else None})


# ------------------------------------------------------------------ idiomas
def cmd_i18n(cfg, a):
    root, _, eid = project_info(cfg, a)
    table = Path(a.table) if a.table else (root / "i18n" / "textos.csv" if root else cfg.out_dir / "i18n" / "textos.csv")
    if a.action == "extract":
        C().say(i18n.merge(table, i18n.extract(root), a.base, a.langs or []))
    elif a.action == "status":
        C().say(i18n.status(table))
    elif a.action == "check":
        bad = i18n.check_placeholders(table)
        C().say({"problemas": bad})
        return 1 if bad else 0
    elif a.action == "export":
        C().say(i18n.export(table, eid, root))


def cmd_radar(cfg, a):
    res = extras.radar(a.days, a.limit)
    out = cfg.out_dir / "_radar.json"
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    C().say({**res, "guardado": str(out)})


def add_parsers(sp):
    s = sp.add_parser("build", help="exporta el juego (Godot, web, Unity, Unreal)")
    s.add_argument("--preset", nargs="*", help="Godot: solo estos presets")
    s.add_argument("--out")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_build)

    s = sp.add_parser("publish-itch", help="sube una build a itch.io con butler")
    s.add_argument("folder")
    s.add_argument("target", help="usuario/juego")
    s.add_argument("channel", help="windows | linux | mac | html5 ...")
    s.add_argument("--version")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_publish_itch)

    s = sp.add_parser("steam", help="scripts de SteamPipe (.vdf) para subir builds")
    s.add_argument("--app", required=True)
    s.add_argument("--depot", nargs="+", required=True, help="id_depot=carpeta_build")
    s.add_argument("--desc")
    s.add_argument("--branch", help="rama a la que publicar (vacío = no publica)")
    s.set_defaults(fn=cmd_steam)

    s = sp.add_parser("store-art", help="cápsulas de Steam, portada de itch y capturas a 1080p")
    s.add_argument("--title", required=True)
    s.add_argument("--art", help="arte clave (si no, se genera)")
    s.add_argument("--desc", help="qué debe salir en el arte clave")
    s.add_argument("--logo")
    s.add_argument("--font")
    s.add_argument("--screens", nargs="*")
    s.add_argument("--n-screens", type=int, default=6)
    s.set_defaults(fn=cmd_store_art)

    s = sp.add_parser("presskit", help="kit de prensa (página HTML) con imágenes, tráiler y datos")
    s.add_argument("info", help="toml con titulo, lema, descripcion, caracteristicas, [datos], [enlaces], contacto")
    s.set_defaults(fn=cmd_presskit)

    s = sp.add_parser("i18n", help="idiomas: extraer textos, ver qué falta, comprobar y exportar")
    s.add_argument("action", choices=["extract", "status", "check", "export"])
    s.add_argument("--base", default="es")
    s.add_argument("--langs", nargs="*", help="idiomas a añadir (en, fr, de, pt...)")
    s.add_argument("--table")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.set_defaults(fn=cmd_i18n)

    s = sp.add_parser("radar", help="modelos nuevos en Hugging Face por tarea, con su licencia")
    s.add_argument("--days", type=int, default=30)
    s.add_argument("--limit", type=int, default=30)
    s.set_defaults(fn=cmd_radar)
