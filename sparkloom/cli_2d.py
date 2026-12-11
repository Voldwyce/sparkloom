"""Comandos de 2D: efectos, interfaz, fuentes, animación procedural, sprites apilados y SpriteCast.
Se registran en build_parser de cli.py a través de cli_extra.add_parsers."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

from PIL import Image
from pathlib import Path

from . import anim, engines, extras, pixel
from . import herramientas, sheet, ui, ui_ai, vfx, vfx_engines

from .cli_comun import C, godot_helper, project_info, res_of


# ------------------------------------------------------------------ efectos y juice
def spritefx_dir(cfg) -> Path | None:
    v = cfg.get("vfx", "spritefx")
    return vfx_engines.spritefx_home(str(cfg.resolve(v)) if v else None)


def vfx_motor(cfg, a) -> str:
    if a.motor != "auto":
        return a.motor
    if a.spec or (spritefx_dir(cfg) and (a.preset in vfx_engines.SPRITEFX_MAP
                                                                             or a.preset == "todos")):
        return "spritefx"
    return "procedural"


def make_vfx_frames(cfg, a, preset: str, name: str, d: Path) -> dict:
    """Frames del efecto con el motor elegido. Devuelve {frames_dir, loop, fps, particula, motor, ...}."""
    if getattr(a, "from_frames", None):  # frames de EmberGen u otra herramienta
        fdir = d / "frames" / name
        frames = vfx_engines.import_frames(Path(a.from_frames), fdir, a.size, a.grid, a.frames, not a.smooth,
                                               pixel.load_palette(a.palette) if a.palette else None)
        part = d / f"{name}_particula.png"
        Image.open(frames[len(frames) // 3]).save(part)
        return {"motor": "importado", "frames_dir": str(d / "frames"), "loop": bool(a.loop), "fps": a.fps,
                "particula": str(part), "origen": str(a.from_frames)}
    motor = vfx_motor(cfg, a)
    pal = pixel.load_palette(a.palette) if a.palette else None
    if motor == "spritefx":
        home = spritefx_dir(cfg)
        if not home:
            raise SystemExit("spritefx no está instalado: clónalo (github.com/HoangLong256/spritefx), crea su .venv "
                             "e indica la carpeta en [vfx] spritefx (lo hace scripts/setup.ps1)")
        spec = vfx_engines.spritefx_spec(home, a.spec or preset)
        sheet_json = vfx_engines.run_spritefx(home, spec, d / "spritefx")
        info = vfx_engines.spritefx_to_frames(sheet_json, d / "frames", name)
        first = sorted((d / "frames" / name).glob("*.png"))
        part = d / f"{name}_particula.png"
        if first:
            Image.open(first[len(first) // 3]).save(part)
        return {"motor": "spritefx", "frames_dir": str(d / "frames"), "loop": info["loop"], "fps": info["fps"],
                "particula": str(part), "spec": str(spec), **{k: info[k] for k in ("capas", "eventos", "paleta")}}
    if motor == "blender":  # simulación Mantaflow o volumen de ruido renderizado con Cycles
        from . import blender
        modo, tipo = vfx_engines.blender_plan(preset, getattr(a, "tipo", None))
        raw = d / "blender" / name
        ramp = vfx.RAMPS.get(a.ramp or vfx.PRESETS.get(preset, {}).get("ramp", ""), None) if not (
            a.ramp and "," in a.ramp) else a.ramp.split(",")
        n = a.frames or (16 if modo == "ruido" else 24)
        r = blender.run(cfg.get("blender", "exe"), "vfx_blender.py", {
            "modo": modo, "tipo": tipo, "out_dir": str(raw), "frames": n, "size": max(128, a.size * 2),
            "samples": a.samples, "seed": a.seed or 1, "res": a.res, "duracion": max(24, n * 2),
            "ramp": [c.lstrip("#") for c in ramp] if ramp else None})
        fdir = d / "frames" / name
        frames = vfx_engines.import_frames(raw, fdir, a.size, None, None, not a.smooth, pal)
        part = d / f"{name}_particula.png"
        Image.open(frames[len(frames) // 3]).save(part)
        return {"motor": "blender", "modo": modo, "tipo": tipo, "frames_dir": str(d / "frames"),
                "loop": modo == "ruido", "fps": a.fps, "particula": str(part), "render": r.get("dispositivo")}
    if motor == "ia":
        cli = C()
        if not cfg.has_workflow("vfx_video"):
            raise SystemExit("Falta workflows/vfx_video_api.json (Wan 2.2 imagen a vídeo; mira workflows/README.md)")
        c = cli.comfy_client(cfg)
        desc = a.desc or preset
        eng = cli.pixel_engines(cfg, None)[0] if not a.smooth else "concept"
        style = cfg.get("style", "pixel") if not a.smooth else cfg.get("style", "concept")
        key = cli.run_wf(cfg, c, eng, d / "ia", (".png", ".jpg", ".webp"), "clave",
                         prompt=vfx_engines.VFX_PROMPT.format(desc=desc, style=style or ""),
                         negative="background scenery, character, text, frame, border, white background")[0]
        up = c.upload_image(key)
        vids = cli.run_wf(cfg, c, "vfx_video", d / "ia", (".mp4", ".webm", ".gif"), "video",
                          prompt=vfx_engines.VFX_VIDEO_PROMPT.format(desc=desc), image=up)
        fdir = d / "frames" / name
        frames = vfx_engines.video_frames(vids[0], fdir, a.frames or 12, a.size, pal, not a.smooth)
        part = d / f"{name}_particula.png"
        Image.open(frames[0]).save(part)
        return {"motor": "ia", "frames_dir": str(d / "frames"), "loop": False, "fps": a.fps, "particula": str(part),
                "clave": str(key), "video": str(vids[0])}
    r = vfx.make(preset, d, name, a.size, a.frames, a.seed, not a.smooth, a.ramp.split(",") if a.ramp else None, pal)
    return {"motor": "procedural", **r, "fps": a.fps}


GRID_RE = re.compile(r"(\d+)\s*x\s*(\d+)")


WATCH_EXTS = (".png", ".tga", ".mp4", ".webm", ".mov", ".gif")


def watch_candidates(folder: Path, seen: dict) -> list[Path]:
    """Archivos nuevos o cambiados y ya terminados de escribir (tamaño estable entre dos pasadas)."""
    out = []
    for f in sorted(folder.iterdir()):
        if not f.is_file() or f.suffix.lower() not in WATCH_EXTS or f.name.startswith("."):
            continue
        st = f.stat()
        key = f"{st.st_size}:{int(st.st_mtime)}"
        if seen.get(f.name) == key:
            continue
        if seen.get("~" + f.name) == key:  # misma medida que la pasada anterior: ya está completo
            out.append(f)
        seen["~" + f.name] = key
    return out


def grid_from_name(name: str) -> str | None:
    m = GRID_RE.search(name)
    return f"{m.group(1)}x{m.group(2)}" if m else None


def cmd_vfx_watch(cfg, a):
    """Vigila una carpeta (p. ej. donde exporta EmberGen) e instala cada hoja o vídeo nuevo como efecto."""
    import copy
    cli = C()
    folder = Path(a.watch).expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    state = folder / ".sparkloom_visto.json"
    seen = json.loads(state.read_text(encoding="utf-8")) if state.is_file() else {}
    done = []
    cli.say({"vigilando": str(folder), "efecto_base": a.preset,
             "nombres": "pon la rejilla en el nombre (fuego_8x8.png) o usa --grid; vídeos y carpetas no la necesitan"})
    rounds = 0
    while True:
        rounds += 1
        for f in watch_candidates(folder, seen):
            b = copy.copy(a)
            b.watch, b.from_frames = None, str(f)
            b.grid = grid_from_name(f.stem) or a.grid
            b.name = cli.slugify(GRID_RE.sub("", f.stem).strip("_- ") or f.stem)
            b.loop = a.loop or "loop" in f.stem.lower() or "bucle" in f.stem.lower()
            try:
                out = _vfx_one(cfg, b, a.preset if a.preset != "todos" else "impacto", b.name)
                done.append({"archivo": f.name, "efecto": b.name, "ok": True})
                cli.say({"importado": f.name, "efecto": b.name, "instalado": bool(out.get("instalado"))})
            except SystemExit as e:
                done.append({"archivo": f.name, "ok": False, "error": str(e)})
                cli.say({"error": f.name, "motivo": str(e)})
            st = f.stat()
            seen[f.name] = f"{st.st_size}:{int(st.st_mtime)}"
            state.write_text(json.dumps(seen), encoding="utf-8")
        if a.once and rounds >= 2:  # dos pasadas: la primera mide, la segunda confirma que no está a medias
            break
        try:
            time.sleep(0.2 if a.once else 2.0)
        except KeyboardInterrupt:
            break
    return {"importados": done}


def cmd_vfx(cfg, a):
    cli = C()
    if getattr(a, "watch", None):
        cli.say(cmd_vfx_watch(cfg, a))
        return
    if a.preset == "todos":
        presets = list(vfx.PRESETS)
    else:
        presets = [a.preset]
    results = []
    for p in presets:
        name = (a.name if len(presets) == 1 and a.name else None) or cli.slugify(f"vfx {p}")
        results.append(_vfx_one(cfg, a, p, name))
    cli.say(results[0] if len(results) == 1 else {"efectos": results})


def _vfx_one(cfg, a, p, name):
    cli = C()
    d = cli.workdir(cfg, name)
    r = make_vfx_frames(cfg, a, p, name, d)
    res_path = res_of(cfg, "vfx", name, f"{name}_sheet.png") if cfg.get("godot", "project") else None
    sh = sheet.build(Path(r["frames_dir"]), d / f"{name}_sheet.png", fps=r.get("fps") or a.fps, res_path=res_path,
                     loop=r["loop"])
    prev = d / f"{name}_x4.png"
    pixel.upscale(Image.open(sh["png"]), 4).save(prev)
    out = {"name": name, "efecto": p, **r, "sheet": sh, "preview_x4": str(prev), "desc": f"efecto {p}"}
    if a.godot:
        root, sub, eid = project_info(cfg)
        emitter = vfx.phaser_emitter(p if p in vfx.PARTICLES else "impacto", f"{name}_particula")
        files = [Path(sh["png"]), Path(r["particula"])]
        files += [Path(v) for k, v in (r.get("capas") or {}).items() if k in ("add", "emissive")]
        out["instalado"] = cli.install(cfg, files, "vfx", name,
                                       extra={"vfx": p, "bucle": r["loop"], "emisor_phaser": emitter,
                                              "motor": r["motor"], "eventos": r.get("eventos", [])})
        if eid == "godot":
            tscn = root / sub / "vfx" / name / f"{name}_particulas.tscn"
            tscn.write_text(vfx.godot_particles(p if p in vfx.PARTICLES else "impacto",
                                                res_of(cfg, "vfx", name, Path(r["particula"]).name), name),
                            encoding="utf-8")
            out["particulas_godot"] = str(tscn)
            sm = json.loads(Path(sh["json"]).read_text(encoding="utf-8"))
            fw, fh = sm["frame_w"], sm["frame_h"]
            sw, shh = Image.open(sh["png"]).size
            t3 = root / sub / "vfx" / name / f"{name}_particulas_3d.tscn"
            t3.write_text(vfx.godot_particles_3d(p if p in vfx.PARTICLES else "impacto",
                                                 res_of(cfg, "vfx", name, f"{name}_sheet.png"), name,
                                                 max(1, sw // fw), max(1, shh // fh), r.get("fps") or a.fps,
                                                 a.size_m), encoding="utf-8")
            out["particulas_godot_3d"] = str(t3)
            out["juice"] = godot_helper(cfg, "juice/sparkloom_juice.gd")
    cli.log(d, "vfx", out)
    return out


def cmd_juice(cfg, a):
    root, sub, eid = project_info(cfg)
    if not root:
        raise SystemExit("Necesito el proyecto del juego en el perfil")
    if eid == "godot":
        C().say({"script": godot_helper(cfg, "juice/sparkloom_juice.gd"),
                 "uso": "Añádelo como autoload con el nombre Juice: Juice.shake(8, .25), Juice.hitstop(.06)..."})
    else:
        copied = engines.ensure_helpers(root, engines.get(eid), sub)
        C().say({"copiados": copied or "ya estaban", "uso": "import { Juice } from './_sparkloom/juice.js' (web)"})


def cmd_sombras_2d(cfg, a):
    root, sub, eid = project_info(cfg)
    if not root or eid != "godot":
        raise SystemExit("Las sombras por silueta son para Godot: pon el proyecto del juego en el perfil")
    C().say({"script": godot_helper(cfg, "sparkloom_sombras_2d.gd"),
             "uso": ("Añade un nodo SparkloomSombras2D (es un CanvasGroup) al mundo, fuera del nodo con y_sort y por "
                     "encima del suelo; en «objetivos» pon los Sprite2D/AnimatedSprite2D que proyectan sombra (o "
                     "llama a agregar(nodo) al crearlos). La hora va en «hora» (0–24) o con poner_hora(h). Los "
                     "sprites deben tener el origen en los pies (offset hacia arriba) para que la sombra salga de ahí."),
             "licencia": "propio de Sparkloom (idea de SDV-Radiance, MIT; sin su código)"})


# ------------------------------------------------------------------ interfaz y fuentes
def cmd_font(cfg, a):
    cli = C()
    ttf = ui.find_font(a.ttf)
    name = a.name or cli.slugify(f"fuente {ttf.stem} {a.size}")
    d = cli.workdir(cfg, name)
    r = ui.bitmap_font(ttf, a.size, d / f"{name}.png", outline=None if a.no_outline else (0, 0, 0),
                       pixel=not a.smooth, name=name)
    if a.godot:
        r["instalado"] = cli.install(cfg, [Path(r["png"]), Path(r["fnt"]), Path(r["xml"])], "fuentes", name)
    cli.log(d, "font", r)
    cli.say(r)
    return r


def cmd_ui(cfg, a):
    cli = C()
    name = a.name or cli.slugify(f"ui {a.style}")
    d = cli.workdir(cfg, name)
    if a.ai:   # 1) la IA dibuja una hoja de elementos y Sparkloom los recorta
        c = cli.comfy_client(cfg)
        style = a.desc or cfg.get("style", "pixel" if a.style == "pixel" else "concept") or a.style
        bg = "magenta"
        got = cli.run_wf(cfg, c, "concept" if a.style != "pixel" else cli.pixel_engines(cfg, None)[0],
                         d / "ia", (".png", ".jpg", ".webp"), "hoja",
                         prompt=ui_ai.UI_SHEET_PROMPT.format(style=style, bg=bg), negative=ui_ai.UI_NEG)
        res = {"hojas": [], "piezas": []}
        for g in got:
            pieces = ui_ai.extract_pieces(Image.open(g), d / "piezas")
            for p in pieces:
                p["tipo_probable"] = ui_ai.guess_role(p)
            res["hojas"].append(str(g))
            res["piezas"] = pieces
        res["contacto"] = str(pixel.contact_sheet([Path(p["archivo"]) for p in res["piezas"]], d / "_piezas.png",
                                                  cols=6, cell=160))
        res["siguiente"] = (f"Mira _piezas.png y elige: sparkloom ui --name {name} --from-pieces --map panel=N "
                            "boton_normal=N barra_fondo=N barra_relleno=N casilla=N [boton_hover=N ...] --godot")
        cli.log(d, "ui_ai", res)
        cli.say(res)
        return
    if a.from_pieces:   # 2) Claude ha elegido las piezas: kit con márgenes 9-slice calculados
        mapping = dict((k, int(v)) for k, v in (m.split("=") for m in a.map or []))
        if not mapping:
            raise SystemExit("Falta --map panel=N boton_normal=N ... (números de _piezas.png)")
        unit0 = a.unit or max(8, int(cfg.get("pixel", "size") or 16) // 2)
        pal = pixel.load_palette(a.palette or cfg.get("pixel", "palette")) if (a.palette or cfg.get("pixel", "palette")) \
            else None
        meta = ui_ai.kit_from_pieces(d / "piezas", mapping, d, unit0, a.style == "pixel", pal)
        if not (d / "cursor.png").is_file():
            ui.build(d / "_base", "minimal", None, unit0)
            shutil.copy2(d / "_base" / "cursor.png", d / "cursor.png")
            meta["piezas"]["cursor"] = {"archivo": "cursor.png", "margen": 0, "tam": [unit0, unit0]}
        return finish_ui(cfg, a, name, d, meta, unit0)
    pal_spec = a.palette or cfg.get("pixel", "palette")
    palette = None
    if pal_spec:
        palette = ["%02x%02x%02x" % tuple(int(v) for v in c) for c in pixel.load_palette(pal_spec)]
    unit = a.unit or int(cfg.get("pixel", "size") or 16) // 2 or 16
    meta = ui.build(d, a.style, palette, max(8, unit), a.base, a.accent)
    return finish_ui(cfg, a, name, d, meta, unit)


def finish_ui(cfg, a, name: str, d: Path, meta: dict, unit: int):
    cli = C()
    font = None
    if a.font_size:
        ttf = ui.find_font(a.font)
        font = ui.bitmap_font(ttf, a.font_size, d / "fuente.png", pixel=a.style != "redondeado", name=f"{name}_fuente")
    meta["preview"] = str(ui.preview(d, meta, Path(font["fnt"]) if font else None))
    col = meta["colores"]
    meta["contraste_texto"] = ui.contrast(ui._hex(col["texto"]), ui._hex(col["fondo"]))
    meta["aviso_contraste"] = ("bajo: sube el contraste del texto (mínimo 4.5 para texto normal)"
                               if meta["contraste_texto"] < 4.5 else None)
    if a.godot:
        root, sub, eid = project_info(cfg)
        files = sorted(d.glob("*.png")) + [d / "ui.json"]
        files = [f for f in files if not f.name.startswith("_")]
        if font:
            files += [Path(font["fnt"])]
        meta["instalado"] = cli.install(cfg, files, "ui", name, extra={"ui": meta["piezas"]})
        dest = root / sub / "ui" / name
        if eid == "godot":
            theme = dest / f"{name}_tema.tres"
            theme.write_text(ui.godot_theme(meta, res_of(cfg, "ui", name),
                                            res_of(cfg, "ui", name, "fuente.fnt") if font else None), encoding="utf-8")
            meta["tema_godot"] = str(theme)
        elif eid == "web":
            css = dest / f"{name}.css"
            base_url = "/" + sub.replace("public/", "", 1) + f"/ui/{name}"
            css.write_text(ui.css_theme(meta, base_url, f"{name}_fuente" if font else None), encoding="utf-8")
            meta["css"] = str(css)
        elif eid == "unity":
            for n, info in meta["piezas"].items():
                img = dest / info["archivo"]
                (dest / (info["archivo"] + ".meta")).write_text(
                    engines.unity_texture_meta(img, tuple(info["tam"]), unit, None, border=info["margen"]),
                    encoding="utf-8")
    cli.log(d, "ui", meta)
    cli.say(meta)


# ------------------------------------------------------------------ animación procedural
def cmd_anim(cfg, a):
    cli = C()
    src = Path(a.source)
    name = a.name or cli.slugify(src.stem + " anim")
    d = cli.workdir(cfg, name)
    if src.suffix.lower() in (".glb", ".gltf", ".fbx"):
        out = d / f"{name}.glb"
        r = cli.blender.run(cfg.get("blender", "exe"), "procedural_anim.py",
                            {"input": str(src.resolve()), "output": str(out), "anims": a.anims or ["respirar"],
                             "fps": a.fps, "seconds": a.seconds, "amount": a.amount})
        if a.godot:
            r["instalado"] = cli.install(cfg, [out], "models", name)
        cli.log(d, "anim3d", r)
        cli.say(r)
        return
    img = Image.open(src)
    frames_dir = d / "frames"
    for an in a.anims or ["respirar"]:
        anim.save_frames(anim.frames_2d(img, an, a.frames), frames_dir, an)
    res_path = res_of(cfg, "sprites", name, f"{name}_sheet.png") if cfg.get("godot", "project") else None
    sh = sheet.build(frames_dir, d / f"{name}_sheet.png", fps=a.fps or 10, res_path=res_path)
    prev = d / f"{name}_sheet_x4.png"
    pixel.upscale(Image.open(sh["png"]), 4).save(prev)
    r = {"name": name, "sheet": sh, "preview_x4": str(prev)}
    if a.godot:
        r["instalado"] = cli.install(cfg, [Path(sh["png"])], "sprites", name)
    cli.log(d, "anim2d", r)
    cli.say(r)


def cmd_recolor(cfg, a):
    cli = C()
    src = Path(a.image)
    pal = pixel.load_palette(a.palette or cfg.get("pixel", "palette")) if (a.palette or cfg.get("pixel", "palette")) else None
    d = cli.workdir(cfg, a.name or cli.slugify(src.stem + " variantes"))
    outs = []
    for i, im in enumerate(extras.variants(Image.open(src), a.n, pal)):
        p = d / f"{src.stem}_v{i + 1}.png"
        im.save(p)
        outs.append(p)
    sheet_p = pixel.contact_sheet([src, *outs], d / "_variantes.png", cols=a.n + 1, cell=160)
    cli.say({"variantes": [str(p) for p in outs], "hoja": str(sheet_p)})


def cmd_spritecast(cfg, a):
    """Lanza un script de SpriteCast dibujando con el ComfyUI local."""
    from . import spritecast  # noqa: PLC0415
    root = herramientas.spritecast_dir()
    if not herramientas.spritecast_installed(root):
        raise SystemExit("Instálalo antes: sparkloom herramienta spritecast")
    if not cfg.has_workflow(spritecast.WF):
        raise SystemExit("Falta workflows/spritecast_api.json (workflows/README.md, sección SpriteCast)")
    script = spritecast.scripts_dir(root) / (a.script if a.script.endswith(".py") else a.script + ".py")
    if not script.is_file():
        raise SystemExit(f"No existe {script.name}. Scripts: " + ", ".join(
            sorted(p.stem for p in spritecast.scripts_dir(root).glob("*.py") if p.stem != "sparkloomdraw")))
    env = {**os.environ, **spritecast.env(herramientas.REPO, os.environ.get("SPARKLOOM_PROFILE"))}
    args = list(a.args)
    if args and args[0] == "--":
        args = args[1:]
    raise SystemExit(subprocess.run([sys.executable, str(script), *args], env=env,
                                    cwd=a.cwd or os.getcwd()).returncode)


def cmd_apilar(cfg, a):
    """Sprite stacking desde un modelo 3D: corte exacto en Blender + horneado en N direcciones."""
    from . import blender, stacking  # noqa: PLC0415
    src = Path(a.modelo)
    out = Path(a.out or Path(cfg.get("out_dir") or "out") / "apilado" / src.stem)
    out.mkdir(parents=True, exist_ok=True)
    strip = out / f"{src.stem}_capas.png"
    if src.suffix.lower() == ".png":  # ya es una tira (de la skill sprite-stacking o hecha a mano)
        shutil.copy(src, strip)
        res = {"output": str(strip), "capas": a.capas}
    else:
        res = blender.run(cfg.get("blender", "exe"), "sprite_stack.py",
                          {"input": str(src.resolve()), "out": str(strip.resolve()), "width": a.ancho,
                           "slices": a.capas or 0})
        if "error" in res:
            raise SystemExit(res["error"])
    if a.colores:
        stacking.quantize_strip(strip, a.colores)
    slices = stacking.shade(stacking.load_strip(strip, res.get("capas") or a.capas), a.sombra)
    kw = {"squash": a.squash, "spacing": a.espaciado, "outline": None if a.sin_contorno else (20, 16, 24, 255)}
    sheet, frames = stacking.bake(slices, a.direcciones, **kw)
    sheet.save(out / f"{src.stem}_{a.direcciones}dir.png")
    gif = stacking.preview_gif(stacking.bake(slices, 48, **kw)[1], out / f"{src.stem}_giro.gif")
    res.update({"tira": str(strip), "capas": len(slices), "hoja_direcciones": str(out / f"{src.stem}_{a.direcciones}dir.png"),
                "celda": [sheet.width // a.direcciones, sheet.height], "vista_previa": str(gif),
                "siguiente": "Mira la vista previa. Para girar en tiempo real usa la tira con la skill sprite-stacking "
                             "(references/engines.md); para objetos que no giran, la hoja horneada basta."})
    C().say(res)


def cmd_ascii(cfg, a):
    """Imagen, fotogramas o vídeo -> arte ASCII de color (hojas de datos para el motor + vistas previas).
    Con --perfil (limpio, color, detalle o todos) sale cada estilo gráfico desde la misma fuente, con el mismo encuadre."""
    from . import ascii_arte  # noqa: PLC0415
    src = Path(a.entrada)
    nombre = a.nombre or src.stem
    out = Path(a.out or Path(cfg.get("out_dir") or "out") / "ascii" / nombre)
    anims = ascii_arte.animaciones_en(src)
    if anims:
        fotos = {k: ascii_arte.cargar_fotogramas(p, a.fps, a.max_fotogramas)[0] for k, p in anims.items()}
        fps = a.fps
    else:
        fotos, fps = ascii_arte.cargar_fotogramas(src, a.fps, a.max_fotogramas)
    perfiles = list(ascii_arte.PERFILES) if a.perfil == "todos" else [ascii_arte.ALIAS.get(a.perfil, a.perfil)]
    res = {"carpeta": str(out), "perfiles": {}}
    for perfil in perfiles:
        o = _opciones_ascii(ascii_arte, a, perfil)
        destino = out / perfil if a.perfil == "todos" else out
        res["perfiles"][perfil or "base"] = _ascii_uno(ascii_arte, a, fotos, anims, o, destino, nombre, fps, perfil)
    if len(perfiles) == 1:
        res = {**res, **res["perfiles"].pop(perfiles[0] or "base")}
        res.pop("perfiles")
    res["siguiente"] = ("Mira la vista (y _contact.png si es animación) con Read. Para el juego: las hojas _glifos y "
                        "_fondo + _atlas se leen con un shader de rejilla (índice de letra en A); datos en el JSON.")
    C().say(res)


def _opciones_ascii(ascii_arte, a, perfil):
    tam = lambda t: tuple(int(v) for v in t.lower().split("x")) if t else None  # noqa: E731
    charset = a.charset or ((ascii_arte.JUEGOS[a.juego] + (ascii_arte.BLOQUES if a.bloques else "")) if a.juego
                            else (ascii_arte.LIMPIO + ascii_arte.BLOQUES if a.bloques else None))
    return ascii_arte.opciones(perfil, a.ancho_px, cols=a.columnas, vista=tam(a.vista), charset=charset,
                               saturacion=a.saturacion, gamma=a.gamma, vivo=a.vivo, umbral_brillo=a.umbral_brillo,
                               piso=a.piso, umbral_forma=a.umbral_forma, estabilidad=a.estabilidad, realce=a.realce,
                               fuerza_paleta=a.fuerza_paleta, brillo=a.brillo)


def _ascii_uno(ascii_arte, a, fotos, anims, o, out, nombre, fps, perfil):
    o = dict(o)
    vista, brillo = o.pop("vista"), o.pop("brillo")
    kw = dict(o, modo=a.modo, metodo=a.metodo, celda=tuple(int(v) for v in a.celda.lower().split("x")),
              fuente=a.fuente, semilla=a.semilla, recorte=not a.sin_recorte,
              paleta=[c.strip() for c in a.paleta.split(",")] if a.paleta else None)
    guarda = dict(fps=fps, vista=vista, brillo=brillo, fuente=a.fuente, perfil=perfil)
    if not anims:
        return ascii_arte.guardar(ascii_arte.convertir(fotos, **kw), out, nombre, **guarda)
    res = {"personaje": nombre, "carpeta": str(out), "animaciones": {}}
    for k, rej in ascii_arte.convertir_animaciones(fotos, **kw).items():
        r = ascii_arte.guardar(rej, out / k, f"{nombre}_{k}", **guarda)
        res["animaciones"][k] = {c: r[c] for c in ("json", "vista", "contact", "video", "fotogramas") if c in r}
    res.update({"columnas": rej["cols"], "filas": rej["rows"], "celda_px": list(vista)})
    return res


def add_parsers(sp):
    s = sp.add_parser("ascii", help="imagen, fotogramas o vídeo -> arte ASCII de color (letra por forma y borde, "
                                    "color por celda, brillo) con hojas de datos para el motor")
    s.add_argument("entrada", help="imagen, carpeta de fotogramas (PNG en orden), vídeo/GIF, o carpeta con una "
                                   "subcarpeta por animación (mismo recorte y rejilla para todas)")
    s.add_argument("--perfil", choices=["limpio", "color", "detalle", "todos", "bajo", "medio", "alto"],
                   help="estilo gráfico con nombre (limpio = 9 letras, color = color y resplandor, detalle = todo el "
                        "ASCII); todos = los tres desde la misma fuente, en subcarpetas (bajo/medio/alto: nombres viejos)")
    s.add_argument("--ancho-px", type=int, default=960,
                   help="con --perfil: ancho en pantalla (las columnas salen de aquí y del tamaño de letra)")
    s.add_argument("--columnas", type=int, help="ancho en celdas (sin perfil: 120)")
    s.add_argument("--modo", default="letras", choices=["letras", "fondo"],
                   help="letras: letras de color sobre oscuro (personajes, efectos); fondo: color de fondo por celda "
                        "+ letra de textura (escenarios)")
    s.add_argument("--metodo", default="forma", choices=["forma", "rampa"],
                   help="forma: compara cada celda con el dibujo de cada letra (densidad + borde); rampa: solo densidad")
    s.add_argument("--celda", default="8x16", help="celda de muestreo AnchoxAlto (su proporción = la de la rejilla)")
    s.add_argument("--vista", help="tamaño de letra en pantalla AnchoxAlto (vistas y atlas; sin perfil: 10x20)")
    s.add_argument("--fuente", help="TTF monoespaciada (por defecto Cascadia Mono / Consolas / DejaVu Sans Mono)")
    s.add_argument("--juego", choices=["limpio", "completo", "rampa"],
                   help="letras permitidas: limpio (pocas, se lee mejor), completo (todo el ASCII), rampa (solo densidad)")
    s.add_argument("--charset", help="letras permitidas a mano (pisa --juego)")
    s.add_argument("--bloques", action="store_true", help="añade ░▒▓█▀▄▌▐ al juego de letras")
    s.add_argument("--fps", type=float, default=12, help="fotogramas por segundo (vídeo de entrada y vista previa)")
    s.add_argument("--max-fotogramas", type=int, default=0)
    s.add_argument("--saturacion", type=float)
    s.add_argument("--umbral-forma", type=float,
                   help="por debajo de este contraste la celda solo usa letras de rampa (menos ruido dentro del cuerpo)")
    s.add_argument("--estabilidad", type=float,
                   help="entre fotogramas, se queda la letra anterior si casi empata (menos parpadeo; 0 = nada)")
    s.add_argument("--realce", type=float, help="contraste local antes de elegir letra (0 = nada)")
    s.add_argument("--paleta", help="colores hex separados por comas hacia los que se tiñe (paleta del mundo)")
    s.add_argument("--fuerza-paleta", type=float)
    s.add_argument("--gamma", type=float)
    s.add_argument("--piso", type=float, help="densidad mínima dentro de la silueta (0 = puede quedar vacía)")
    s.add_argument("--sin-recorte", action="store_true", help="no recortar a la silueta común de los fotogramas")
    s.add_argument("--brillo", type=float, help="fuerza del brillo desenfocado en la vista previa")
    s.add_argument("--umbral-brillo", type=float, help="luz a partir de la que una celda brilla (0-1)")
    s.add_argument("--vivo", type=float,
                   help="fracción de celdas que cambian a su segunda mejor letra en cada fotograma (ruido vivo)")
    s.add_argument("--semilla", type=int, default=0)
    s.add_argument("--nombre")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_ascii)

    s = sp.add_parser("apilar", help="sprite stacking: modelo 3D (o tira PNG) → capas + sprites en N direcciones")
    s.add_argument("modelo", help=".glb/.fbx/.obj, o una tira de capas .png")
    s.add_argument("--ancho", type=int, default=48, help="px del lado mayor visto desde arriba (32 retro, 48-96 detallado)")
    s.add_argument("--capas", type=int, help="nº de capas (por defecto, proporcional a la altura)")
    s.add_argument("--direcciones", type=int, default=16)
    s.add_argument("--colores", type=int, default=24, help="paleta (0 = sin reducir)")
    s.add_argument("--squash", type=float, default=0.75, help="inclinación de cámara: 1 cenital, 0.75 vista 3/4")
    s.add_argument("--espaciado", type=float, default=1.0)
    s.add_argument("--sombra", type=float, default=0.2, help="oscurece las capas bajas (0 = nada)")
    s.add_argument("--sin-contorno", action="store_true")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_apilar)

    s = sp.add_parser("spritecast", help="ejecuta un script de SpriteCast dibujando con tu ComfyUI (sin OpenAI)")
    s.add_argument("script", help="charpipe, isoprop, pixelart, creature, seat, export...")
    s.add_argument("args", nargs=argparse.REMAINDER)
    s.add_argument("--cwd", help="carpeta de trabajo (por defecto la actual)")
    s.set_defaults(fn=cmd_spritecast)

    s = sp.add_parser("vfx", help="efectos visuales (spritefx, IA con Wan 2.2 o procedural)")
    s.add_argument("preset", help="efecto: " + ", ".join(sorted(set(vfx.PRESETS) | set(vfx_engines.SPRITEFX_MAP)))
                   + ", todos; con spritefx, también cualquier ejemplo suyo")
    s.add_argument("--motor", default="auto", choices=["auto", "spritefx", "ia", "procedural", "blender"],
                   help="auto: spritefx si está instalado, si no procedural")
    s.add_argument("--spec", help="spritefx: tu propio efecto en JSON (lo escribe Claude con la skill de spritefx)")
    s.add_argument("--desc", help="IA: descripción del efecto en inglés")
    s.add_argument("--size", type=int, default=48)
    s.add_argument("--frames", type=int)
    s.add_argument("--fps", type=float, default=14)
    s.add_argument("--size-m", type=float, default=0.5, help="tamaño de cada partícula en 3D (metros)")
    s.add_argument("--watch", help="vigila esta carpeta (p. ej. la exportación de EmberGen) e instala cada efecto nuevo")
    s.add_argument("--once", action="store_true", help="con --watch: procesa lo que haya y termina")
    s.add_argument("--from-frames", help="frames hechos fuera (EmberGen...): carpeta de PNG, hoja (con --grid) o vídeo")
    s.add_argument("--grid", help="columnas x filas de la hoja de --from-frames, p. ej. 8x8")
    s.add_argument("--tipo", help="motor blender: explosion, humo, polvo, fuego_sim (simulación) o fuego, aura, "
                                  "niebla, humo_bucle (bucle de ruido)")
    s.add_argument("--samples", type=int, default=48, help="motor blender: muestras de Cycles")
    s.add_argument("--res", type=int, default=96, help="motor blender: resolución de la simulación")
    s.add_argument("--loop", action="store_true", help="con --from-frames: el efecto es un bucle")
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--smooth", action="store_true", help="suave con brillo, no pixel art")
    s.add_argument("--ramp", help="colores propios: hex1,hex2,... (de oscuro a brillante)")
    s.add_argument("--palette")
    s.add_argument("--name")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.set_defaults(fn=cmd_vfx)

    s = sp.add_parser("juice", help="instala los ayudantes de sacudida, pausa al golpear, destellos...")
    s.set_defaults(fn=cmd_juice)

    s = sp.add_parser("sombras-2d", help="Godot 2D: sombras por silueta que siguen al sprite y giran con la hora del día")
    s.set_defaults(fn=cmd_sombras_2d)

    s = sp.add_parser("ui", help="kit de interfaz 9-slice + tema del motor (+ fuente bitmap)")
    s.add_argument("--style", default="pixel", choices=ui.STYLES)
    s.add_argument("--unit", type=int, help="tamaño base en px (por defecto, la mitad del sprite del perfil)")
    s.add_argument("--palette")
    s.add_argument("--base", help="color de fondo hex")
    s.add_argument("--accent", help="color de acento hex")
    s.add_argument("--font", help="ttf para la fuente bitmap")
    s.add_argument("--font-size", type=int, help="crea también la fuente bitmap a este tamaño")
    s.add_argument("--ai", action="store_true", help="la IA dibuja los elementos con el estilo del juego (paso 1)")
    s.add_argument("--desc", help="IA: estilo de la interfaz en inglés (por defecto, el del perfil)")
    s.add_argument("--from-pieces", action="store_true", help="paso 2: montar el kit con las piezas elegidas")
    s.add_argument("--map", nargs="*", help="papel=número de pieza, p. ej. panel=3 boton_normal=5")
    s.add_argument("--name")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.set_defaults(fn=cmd_ui)

    s = sp.add_parser("font", help="fuente bitmap (BMFont .fnt) desde una TTF, nítida para pixel art")
    s.add_argument("ttf", nargs="?", help="ruta o nombre de la TTF (usa fuentes con licencia OFL)")
    s.add_argument("--size", type=int, default=8)
    s.add_argument("--smooth", action="store_true")
    s.add_argument("--no-outline", action="store_true")
    s.add_argument("--name")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.set_defaults(fn=cmd_font)

    s = sp.add_parser("anim", help="animación procedural: 2D desde un sprite o 3D en un GLB")
    s.add_argument("source", help="PNG (2D) o GLB (3D)")
    s.add_argument("--anims", nargs="*", help="2D: " + ", ".join(anim.ANIMS_2D) + " · 3D: " + ", ".join(anim.ANIMS_3D))
    s.add_argument("--frames", type=int, default=8)
    s.add_argument("--fps", type=float)
    s.add_argument("--seconds", type=float, default=2.0)
    s.add_argument("--amount", type=float, default=1.0)
    s.add_argument("--name")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.set_defaults(fn=cmd_anim)

    s = sp.add_parser("recolor", help="variantes de color de un sprite (enemigos élite, equipos...)")
    s.add_argument("image")
    s.add_argument("--n", type=int, default=3)
    s.add_argument("--palette")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_recolor)
