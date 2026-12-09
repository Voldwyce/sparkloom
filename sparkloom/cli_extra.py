"""Comandos de producción completa: verificar, jugar con Claude, explorar, simular, efectos, interfaz, fuentes,
lanzamiento, voces (labios y subtítulos), idiomas, niveles, optimización, música por capas, animación
procedural, accesibilidad, variantes de color, estado y radar. Se registran en build_parser de cli.py.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

from PIL import Image

from . import anim, ccgs, engines, explore, extras, i18n, levels, music_layers, optimize, pixel, play, playtest
from . import fallos, herramientas, release, review, sheet, sim, speech, trailer, ui, ui_ai, verify, vfx, vfx_engines, webplay


def C():
    from . import cli
    return cli


GODOT_FILES = Path(__file__).resolve().parent.parent / "godot_files"


def project_info(cfg, a=None) -> tuple[Path | None, str, str]:
    proj = getattr(a, "project", None) or cfg.get("godot", "project")
    root = Path(proj) if proj else None
    eid = engines.get(getattr(a, "engine", None) or cfg.get("project", "engine")
                      or (engines.detect(root)[0] if root else "godot")).id
    return root, (cfg.get("godot", "assets_subdir") or "assets/sparkloom").strip("/"), eid


def godot_helper(cfg, rel: str) -> str | None:
    """Copia un script de ayuda de Godot (juice, labios, música, niveles) a <assets>/_sparkloom/ una vez."""
    root, sub, eid = project_info(cfg)
    if not root or eid != "godot":
        return None
    src = GODOT_FILES / rel
    dest = root / sub / "_sparkloom" / Path(rel).name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.is_file() or dest.read_text(encoding="utf-8") != src.read_text(encoding="utf-8"):
        shutil.copy2(src, dest)
    return str(dest)


def res_of(cfg, *parts: str) -> str:
    _, sub, _ = project_info(cfg)
    return "res://" + "/".join([sub, *parts])


# ------------------------------------------------------------------ verificar
def cmd_verify(cfg, a):
    root, sub, eid = project_info(cfg, a)
    if not root:
        raise SystemExit("Necesito el proyecto: --project o [godot] project en el perfil")
    res = verify.verify(root, sub, eid, cfg.get("godot", "exe") or "godot")
    C().say(res)
    return 0 if res["ok"] else 1


# ------------------------------------------------------------------ jugar paso a paso, explorar, simular
def play_dir(cfg) -> Path:
    return cfg.out_dir / "_play"


def cmd_play(cfg, a):
    out = play_dir(cfg)
    if a.action == "start":
        root, _, eid = project_info(cfg, a)
        if eid not in ("godot", "web"):
            raise SystemExit("El control paso a paso funciona con Godot y con juegos web")
        keys = tomllib.loads(Path(a.keys).read_text(encoding="utf-8")).get("keys", {}) if a.keys else {}
        res = play.start(eid, root, out / time.strftime("%Y%m%d-%H%M%S"), exe=cfg.get("godot", "exe") or "godot",
                         url=a.url or cfg.get("web", "url") or None, start=cfg.get("web", "start") or None,
                         resolution=a.resolution, keys=keys)
        (out / "actual.txt").parent.mkdir(parents=True, exist_ok=True)
        (out / "actual.txt").write_text(str(Path(res["sesion"]).parent), encoding="utf-8")
        C().say(res)
        return
    cur = out / "actual.txt"
    if not cur.is_file():
        raise SystemExit("No hay partida abierta: `sparkloom play start`")
    sdir = Path(cur.read_text(encoding="utf-8").strip())
    if a.action == "stop":
        C().say(play.stop(sdir))
        cur.unlink(missing_ok=True)
        return
    steps = []
    if a.action == "do":
        raw = a.steps or "[]"
        steps = json.loads(Path(raw).read_text(encoding="utf-8")) if Path(raw).is_file() else json.loads(raw)
        steps = steps if isinstance(steps, list) else [steps]
    C().say(play.request(sdir, {"steps": steps, "tag": a.tag or a.action}))


def cmd_explore(cfg, a):
    root, _, eid = project_info(cfg, a)
    out = cfg.out_dir / "_explorar" / time.strftime("%Y%m%d-%H%M%S")
    w, h = (int(x) for x in a.resolution.split("x"))
    if eid == "godot":
        actions = explore.godot_actions(root)
        steps = explore.random_steps(a.steps, actions, ["W", "A", "S", "D", "Space", "Enter", "Escape"], (w, h),
                                     a.every, a.seed)
        scen = {"steps": ([{"scene": a.scene}] if a.scene else []) + steps}
        res = playtest.run(cfg.get("godot", "exe") or "godot", root, scen, out, timeout=a.timeout,
                           resolution=a.resolution)
    elif eid == "web":
        keys = list(dict.fromkeys(a.keys or explore.WEB_KEYS))
        steps = explore.random_steps(a.steps, [], keys, (w, h), a.every, a.seed)
        if a.perf:
            steps = [{"wait": 1.5}, {"perf": {"target": a.target_fps}}] + steps
        res = webplay.run(root, {"steps": steps}, out, url=a.url or cfg.get("web", "url") or None,
                          start=cfg.get("web", "start") or None, resolution=a.resolution, timeout=a.timeout)
    else:
        raise SystemExit("El explorador funciona con Godot y con juegos web")
    fallos.annotate(res, root.name, eid)
    ana = explore.analyze_frames(res.get("capturas", []))
    res["problemas"] = ana["problemas"]
    res["caidas_fps"] = explore.fps_drops(res.get("fps", []), a.min_fps)
    perf = explore.performance(res.get("fps", []), a.target_fps)
    if perf:
        res["rendimiento"] = perf
    shots = [Path(p) for p in res.get("capturas", []) if Path(p).is_file()]
    if shots:
        res["hoja"] = str(pixel.contact_sheet(shots[:24], out / "_capturas.png", cols=4, cell=320, checker=False))
    res["ok"] = res.get("ok", False) and not res["problemas"] and not res["caidas_fps"]
    C().log(out, "explore", res)
    C().say(res)
    return 0 if res["ok"] else 1


def cmd_sim(cfg, a):
    params = {}
    for p in a.param or []:
        k, v = p.split("=", 1)
        params[k] = v.split(",")
    root, _, _ = project_info(cfg, a)
    out = cfg.out_dir / "_sim" / time.strftime("%Y%m%d-%H%M%S")
    C().say(sim.run(a.command, a.runs, out, params, Path(a.cwd) if a.cwd else root, a.workers, a.timeout))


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


# ------------------------------------------------------------------ voces: labios y subtítulos
def cmd_lipsync(cfg, a):
    res = {}
    for f in map(Path, a.files):
        r = speech.lipsync(f, a.text, lang=a.lang or cfg.get("project", "idioma") or "es")
        res[f.name] = {"bocas": len(r["mouthCues"]), "metodo": r["metodo"],
                       "archivo": str(f.with_name(f.stem + "_labios.json"))}
    if not speech.rhubarb_exe():
        res["nota"] = "Sin Rhubarb Lip Sync: bocas por volumen. Con Rhubarb (MIT) en el PATH salen por fonemas."
    C().say(res)


def cmd_subs(cfg, a):
    man_f = Path(a.dialogos) if a.dialogos else cfg.out_dir / "voces" / "dialogos.json"
    man = json.loads(man_f.read_text(encoding="utf-8"))
    ids = a.ids or list(man)
    lines = [{**man[i], "mostrar_nombre": a.names} for i in ids if i in man]
    cues = speech.build_cues(lines)
    out = cfg.out_dir / "voces" / "subtitulos"
    out.mkdir(parents=True, exist_ok=True)
    name = a.name or "dialogo"
    (out / f"{name}.srt").write_text(speech.srt(cues), encoding="utf-8")
    (out / f"{name}.vtt").write_text(speech.vtt(cues), encoding="utf-8")
    C().say({"srt": str(out / f"{name}.srt"), "vtt": str(out / f"{name}.vtt"), "bloques": len(cues),
             "segundos": round(cues[-1]["fin"], 2) if cues else 0})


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


# ------------------------------------------------------------------ niveles
def cmd_level(cfg, a):
    cli = C()
    name = a.name or cli.slugify(f"nivel {a.kind} {a.seed}")
    d = cli.workdir(cfg, name)
    lv = levels.generate(a.kind, a.width, a.height, a.seed, a.enemies, a.items)
    tpng = Path(a.tileset) if a.tileset else None
    res = {"nivel": name, "tipo": a.kind, "completable": lv["completable"], "semilla": lv["semilla"],
           **levels.save(lv, d, name, tpng)}
    if a.godot:
        files = [Path(res["json"])] + ([Path(res["tiled"]), tpng, tpng.with_suffix(".json")] if tpng else [])
        res["instalado"] = cli.install(cfg, files, "niveles", name, extra={"nivel": a.kind})
        res["cargador"] = godot_helper(cfg, "levels/sparkloom_level.gd")
    cli.log(d, "level", res)
    cli.say(res)


# ------------------------------------------------------------------ optimizar
def cmd_optimize(cfg, a):
    root, sub, eid = project_info(cfg, a)
    target = Path(a.folder) if a.folder else (root / sub if root else cfg.out_dir)
    web = a.platform == "web" or (a.platform is None and eid == "web")
    budget = a.budget or optimize.BUDGETS.get(a.platform or ("web" if web else "escritorio"))
    res = {"antes": optimize.report(target, budget),
           "texturas": optimize.textures(target, apply=a.apply),
           "modelos": optimize.models(target, web, apply=a.apply),
           "audio": optimize.audio_files(target, apply=a.apply)}
    if a.apply:
        res["despues"] = optimize.report(target, budget)
    C().say(res)


# ------------------------------------------------------------------ música por capas
def cmd_music_layers(cfg, a):
    cli = C()
    src = Path(a.track)
    name = a.name or cli.slugify(src.stem + " capas")
    d = cfg.out_dir / "sonido" / name
    res = music_layers.build(src, d, name, use_demucs=not a.no_demucs)
    waves = []
    for lname, info in res["capas"].items():
        w = d / f"{Path(info['archivo']).stem}_wave.png"
        from . import audio
        audio.waveform_png(audio.read(Path(info["archivo"])), w, title=f"{lname} · {info['rms_db']} dB")
        waves.append(w)
    res["ondas"] = str(pixel.contact_sheet(waves, d / "_ondas.png", cols=1, cell=320, checker=False))
    if a.godot:
        files = [Path(f) for f in res["archivos"]]
        res["instalado"] = cli.install(cfg, files, "audio/musica", name, extra={"capas": list(res["capas"]),
                                                                                "bucle": True, "sonido": "music"})
        root, sub, eid = project_info(cfg)
        if eid == "godot":
            t = root / sub / "audio" / "musica" / name / f"{name}.tres"
            t.write_text(music_layers.godot_synchronized([res_of(cfg, "audio", "musica", name, f.name) for f in files]),
                         encoding="utf-8")
            for f in files:
                (t.parent / f"{f.name}.import").write_text(
                    __import__("sparkloom.godot", fromlist=["loop_import"]).loop_import(
                        res_of(cfg, "audio", "musica", name, f.name)), encoding="utf-8")
            res["godot"] = {"stream": str(t), "script": godot_helper(cfg, "music/sparkloom_music.gd")}
    cli.log(d, "music_layers", res)
    cli.say(res)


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


# ------------------------------------------------------------------ accesibilidad, variantes, estado, radar
def cmd_a11y(cfg, a):
    out = cfg.out_dir / "_accesibilidad"
    out.mkdir(parents=True, exist_ok=True)
    res = {}
    imgs = [Path(p) for p in a.images] if a.images else sorted((cfg.out_dir / "_playtest").rglob("[0-9][0-9]_*.png"))[-3:]
    for p in imgs:
        res[p.name] = extras.cvd_sheet(p, out / f"{p.stem}_daltonismo.png")
    pal = a.palette or cfg.get("pixel", "palette")
    if pal:
        cols = ["%02x%02x%02x" % tuple(int(v) for v in c) for c in pixel.load_palette(pal)]
        res["paleta_confusiones"] = extras.palette_confusions(cols)
    C().say(res)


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


def cmd_status(cfg, a):
    root, sub, _ = project_info(cfg)
    specs = ccgs.parse_specs(Path(cfg.get("ccgs", "root"))) if cfg.get("ccgs", "root") else None
    data = extras.status(cfg.out_dir, root, sub, specs, review.load(cfg.out_dir))
    page = extras.status_html(data, cfg.out_dir / "_estado.html", cfg.profile or "Sparkloom")
    data.pop("assets")
    if root:
        from . import assetlist
        if (root / assetlist.FILE).is_file():
            chk = assetlist.check(root, root / sub)
            data["lista_de_assets"] = {"resumen": chk["resumen"], "terminado": chk["terminado"]}
    C().say({**data, "pagina": str(page)})


def cmd_radar(cfg, a):
    res = extras.radar(a.days, a.limit)
    out = cfg.out_dir / "_radar.json"
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    C().say({**res, "guardado": str(out)})


# ------------------------------------------------------------------ parser
# ------------------------------------------------------------------ 3D de alto nivel
def _godot_dest(cfg, kind, name):
    root, sub, eid = project_info(cfg)
    return root / sub / kind / name


def cmd_hdri(cfg, a):
    """Entorno 360° (cielo + luz + reflejos) generado con IA o a partir de un panorama tuyo."""
    from . import aaa
    cli = C()
    name = a.name or cli.slugify("cielo " + (a.desc or Path(a.source or "panorama").stem)[:40])
    d = cli.workdir(cfg, name)
    if a.source:
        src = Path(a.source)
    else:
        if not a.desc:
            raise SystemExit("Describe el entorno (\"atardecer sobre un pantano\") o pasa --from panorama.png")
        if not cfg.has_workflow("hdri"):
            raise SystemExit("Falta workflows/hdri_api.json (plantilla oficial de ComfyUI de cielo HDR "
                             "equirectangular o Qwen-Image + LoRA 360; mira workflows/README.md)")
        c = cli.comfy_client(cfg)
        src = cli.run_wf(cfg, c, "hdri", d / "ia", (".png", ".jpg", ".webp", ".hdr"), "panorama",
                         prompt=aaa.HDRI_PROMPT.format(desc=a.desc), width=a.width, height=a.width // 2)[0]
    res = aaa.process_hdri(src, d, name, peak=a.peak, width=a.width)
    out = {"name": name, **res}
    if a.godot:
        root, sub, eid = project_info(cfg)
        files = [Path(res["hdr"]), Path(res["preview"])]
        out["instalado"] = cli.install(cfg, files, "entornos", name,
                                       extra={"entorno": f"entornos/{name}/{name}.hdr", "pico": res["pico"]})
        if eid == "godot":
            tres = _godot_dest(cfg, "entornos", name) / f"{name}_environment.tres"
            tres.write_text(aaa.godot_environment(res_of(cfg, "entornos", name, f"{name}.hdr")), encoding="utf-8")
            out["environment_godot"] = str(tres)
            out["uso"] = "WorldEnvironment > Environment = este .tres (cielo, luz ambiental y reflejos)"
        elif eid == "web":
            out["uso"] = "threeEnvironment(sparkloom, '" + name + "', scene, THREE, HDRLoader) en sparkloom.js, o g.setEnvironment(url)"
    cli.log(d, "hdri", out)
    cli.say(out)


def cmd_lightmap(cfg, a):
    """Hornea la luz de una escena (sombras suaves y rebotes) en una textura: luz de calidad que no cuesta FPS."""
    from . import aaa, blender
    cli = C()
    src = Path(a.scene).resolve()
    name = a.name or cli.slugify(src.stem + " horneada")
    d = cli.workdir(cfg, name)
    res = blender.run(cfg.get("blender", "exe"), "bake_lightmap.py",
                      {"input": str(src), "output": str(d / f"{name}.glb"), "lightmap": str(d / f"{name}_lightmap.png"),
                       "size": a.size or aaa.lightmap_plan(8, 512)["tam"], "samples": a.samples,
                       "hdri": str(Path(a.hdri).resolve()) if a.hdri else None, "sun": a.sun})
    out = {"name": name, **res}
    if a.godot:
        root, sub, eid = project_info(cfg)
        files = [Path(res["output"])] + ([] if eid == "godot" else [Path(res["lightmap_png"])])
        out["instalado"] = cli.install(cfg, files, "escenas", name,
                                       extra={"lightmap": f"escenas/{name}/{Path(res['lightmap_png']).name}",
                                              "lightmap_escala": res["escala_png"], "lightmap_uv": 1})
        out["uso"] = {
            "godot": "Godot hornea mejor con su LightmapGI: en el .glb importado pon Light Baking = Static Lightmaps "
                     "(ya trae UV2), añade un nodo LightmapGI y dale a Bake",
            "web": "threeApplyLightmap(sparkloom, '" + name + "', modelo, THREE) en sparkloom.js",
            "unity": "el FBX trae UV2: márcalo Contribute GI y hornea con Lightmapping (o usa el PNG como lightmap)",
            "unreal": "el FBX trae el canal de UV del lightmap: pon Light Map Coordinate Index = 1 y hornea con Lightmass",
        }.get(eid, "PNG de irradiancia: multiplícalo por el albedo usando el segundo juego de UV")
    cli.log(d, "lightmap", out)
    cli.say(out)


def cmd_splat(cfg, a):
    """Fondo/escena como Gaussian splat (aspecto fotográfico): imagen -> splat con TripoSplat en ComfyUI."""
    from . import aaa
    cli = C()
    name = a.name or cli.slugify("splat " + (a.desc or Path(a.image or a.source or "escena").stem)[:40])
    d = cli.workdir(cfg, name)
    if a.source:
        f = Path(a.source)
    else:
        if not cfg.has_workflow("splat"):
            raise SystemExit("Falta workflows/splat_api.json (plantilla oficial de ComfyUI 'TripoSplat'; "
                             "mira workflows/README.md) o pasa --from archivo.spz/.ply")
        c = cli.comfy_client(cfg)
        img = Path(a.image) if a.image else None
        if img is None:
            if not a.desc:
                raise SystemExit("Pasa una imagen, una descripción o --from")
            img = cli.run_wf(cfg, c, "concept", d / "concept", (".png", ".jpg", ".webp"), "concept",
                             prompt=f"{a.desc}, wide establishing shot, detailed environment, game scene")[0]
        f = cli.run_wf(cfg, c, "splat", d / "ia", aaa.SPLAT_EXTS, "splat", image=c.upload_image(img))[0]
    info = aaa.splat_info(f)
    out = {"name": name, **info}
    if info["mb"] > 60:
        out["aviso"] = "splat pesado para web: conviértelo a .spz o .sog (mucho más pequeños)"
    if a.godot:
        root, sub, eid = project_info(cfg)
        out["instalado"] = cli.install(cfg, [f], "splats", name, extra={"splat": f"splats/{name}/{f.name}"})
        out["uso"] = {
            "web": "npm i @sparkjsdev/spark; import * as Spark from '@sparkjsdev/spark'; threeLoadSplat(sparkloom, '" + name + "', scene, renderer, Spark). Solo con WebGLRenderer "
                   "(plantilla three, no three-aaa, que usa WebGPU)",
            "godot": "Godot no pinta splats de serie: usa un addon de Gaussian splatting de la Asset Library "
                     "(revisa su licencia) o conviértelo a malla (SplatToMesh en ComfyUI)",
            "unity": "UnityGaussianSplatting (aras-p, MIT) importa el .ply",
            "unreal": "usa un plugin de 3D Gaussian splatting para Unreal (revisa su licencia)",
        }.get(eid, "usa un visor/plug-in de Gaussian splats para tu motor")
    cli.log(d, "splat", out)
    cli.say(out)


# ------------------------------------------------------------------ ajuste en vivo
def cmd_tune(cfg, a):
    """tuning.json: los valores que definen cómo se juega, con sliders en vivo (F2)."""
    from . import playtest, tuning
    cli = C()
    root, sub, eid = project_info(cfg)
    if not root:
        raise SystemExit("Necesito un proyecto: sparkloom link <carpeta> o ejecútalo dentro de él")
    path = tuning.tuning_path(root, eid)
    data = tuning.load(path)
    out = {"archivo": str(path)}
    if a.action == "init":
        if not path.is_file():
            tuning.save(path, data)
        if eid == "godot":
            gd = godot_helper(cfg, "tune/sparkloom_tune.gd")
            res = res_of(cfg, "_sparkloom", "sparkloom_tune.gd")
            out["autoload"] = "Tune añadido" if playtest.add_autoload(root / "project.godot", "Tune", res) \
                else "Tune ya estaba"
            out["script"] = gd
            out["uso"] = 'Tune.value("player.jump", 420.0) cada vez que se use; Tune.changed para lo que se copia una vez'
        elif eid == "web":
            from . import engines
            engines.ensure_helpers(root, engines.get("web"), sub)
            vc = root / "vite.config.js"
            txt = vc.read_text(encoding="utf-8") if vc.is_file() else ""
            if "vite-plugin-sparkloom" in txt:
                out["vite"] = "ya tenía el plugin de Sparkloom"
            elif not txt or txt.strip().startswith("export default { build:"):
                from .newgame import VITE_CONFIG
                vc.write_text(VITE_CONFIG, encoding="utf-8")
                out["vite"] = "vite.config.js con el plugin de Sparkloom"
            else:
                out["vite"] = ("añade a vite.config.js: import sparkloom from './src/sparkloom/vite-plugin-sparkloom.js' y "
                               "plugins: [sparkloom()] (para que 'Guardar' escriba tuning.json)")
            out["uso"] = ("import { loadTuning, tune, onTune } from './sparkloom/tune.js'; await loadTuning(); "
                          "tune('player.jump') cada vez que se use. Panel: F2 o ?tune")
        else:
            out["uso"] = "lee tuning.json al arrancar (formato schemaVersion 1); Sparkloom solo trae panel para web y Godot"
    elif a.action == "add":
        if not a.id or a.value is None:
            raise SystemExit("sparkloom tune add <id> <valor> [--min --max --step --label]")
        data = tuning.add(data, a.id, tuning.parse_value(a.value), a.label, a.min, a.max, a.step)
        tuning.save(path, data)
        out["valor"] = next(v for v in data["values"] if v["id"] == a.id)
    elif a.action == "rm":
        data["values"] = [v for v in data["values"] if v["id"] != a.id]
        tuning.save(path, data)
        out["quitado"] = a.id
    else:
        out["valores"] = data["values"]
        errs = tuning.validate(data)
        if errs:
            out["errores"] = errs
    cli.say(out)


# ------------------------------------------------------------------ lista de assets
def cmd_assets(cfg, a):
    """Lista de assets del diseño frente a lo instalado y lo que usa el juego (definición de terminado)."""
    from . import assetlist
    root, sub, eid = project_info(cfg)
    if not root:
        raise SystemExit("Necesito un proyecto: sparkloom link <carpeta> o ejecútalo dentro de él")
    if a.action == "add":
        if not (a.id and a.tipo):
            raise SystemExit("sparkloom assets add <id> <tipo> [--rol --spec --fuente]")
        lst = assetlist.add(root, a.id, a.tipo, a.rol or "", a.spec or "", a.fuente or "")
        C().say({"lista": str(root / assetlist.FILE), "assets": len(lst)})
        return
    if a.action == "init":
        f = root / assetlist.FILE
        if not f.is_file():
            assetlist.save(root, [])
        C().say({"lista": str(f), "siguiente": "sparkloom assets add <id> <tipo> --rol ... por cada asset del diseño"})
        return
    res = assetlist.check(root, root / sub)
    C().say(res)


# ------------------------------------------------------------------ multijugador
MULTI_FILES = Path(__file__).resolve().parent.parent / "engine_files" / "multiplayer"


def cmd_multi(cfg, a):
    """Multijugador: servidor Colyseus + cliente en web; red ENet integrada en Godot; pruebas con varios jugadores."""
    from . import engines, playtest, webplay
    cli = C()
    root, sub, eid = project_info(cfg)
    if not root:
        raise SystemExit("Necesito un proyecto: sparkloom link <carpeta> o ejecútalo dentro de él")
    out = {}
    if a.action == "init":
        if eid == "web":
            srv = root / "server"
            if not srv.exists():
                shutil.copytree(MULTI_FILES / "server", srv)
                out["servidor"] = str(srv)
            else:
                out["servidor"] = "ya existía server/: no lo toco"
            ej = root / "src" / "multijugador.js"
            if (root / "src").is_dir() and not ej.exists():
                shutil.copy2(MULTI_FILES / "cliente" / "multijugador.js", ej)
                out["ejemplo"] = str(ej)
            pkg = root / "package.json"
            if pkg.is_file():
                data = json.loads(pkg.read_text(encoding="utf-8"))
                data.setdefault("dependencies", {}).setdefault("@colyseus/sdk", "^0.18.10")
                data.setdefault("scripts", {}).setdefault("servidor", "npm --prefix server start")
                pkg.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            engines.ensure_helpers(root, engines.get("web"), sub)
            out["siguiente"] = ("npm install && npm --prefix server install; reglas en server/sala.mjs; en el juego "
                                "conectar() de src/sparkloom/net.js (ejemplo en src/multijugador.js); npm run servidor + npm run dev")
        elif eid == "godot":
            gd = godot_helper(cfg, "net/sparkloom_net.gd")
            res = res_of(cfg, "_sparkloom", "sparkloom_net.gd")
            out["autoload"] = "Red añadido" if playtest.add_autoload(root / "project.godot", "Red", res) else "Red ya estaba"
            out["script"] = gd
            out["siguiente"] = ("Red.hospedar() / Red.unirse(ip); sincroniza con MultiplayerSpawner/Synchronizer y @rpc; "
                                "el anfitrión decide. Para Internet sin abrir puertos: servidor Colyseus (sparkloom multi init en "
                                "un proyecto web) con el SDK de Godot de Colyseus")
        else:
            out["siguiente"] = ("copia engine_files/multiplayer/server (Colyseus) y usa su SDK para tu motor "
                                "(Unity, Godot, Defold, GameMaker, C): https://docs.colyseus.io")
    elif a.action == "server":
        srv = root / "server"
        if not (srv / "index.mjs").is_file():
            raise SystemExit("No hay server/: sparkloom multi init")
        cli.say({"servidor": "ws://localhost:2567", "parar": "Ctrl+C"})
        subprocess.run(["node", "index.mjs"], cwd=srv)
        return
    else:
        scen = {"steps": [{"wait": 2}, {"sincronizado": 2}, {"screenshot": "inicio"}]}
        if a.scenario:
            sp_ = Path(a.scenario)
            scen = tomllib.loads(sp_.read_text(encoding="utf-8")) if sp_.suffix == ".toml" else json.loads(sp_.read_text(encoding="utf-8"))
        d = cli.workdir(cfg, "_multi")
        if eid == "web":
            srv = root / "server"
            if (srv / "node_modules").is_dir():
                p = subprocess.run([shutil.which("npm") or "npm", "test"], cwd=srv, capture_output=True, text=True, errors="replace",
                                   shell=os.name == "nt")
                tail = (p.stdout + p.stderr)[-1500:]
                out["reglas"] = {"ok": p.returncode == 0, "salida": tail}
            elif srv.is_dir():
                out["reglas"] = "sin probar: npm --prefix server install"
            out["partida"] = webplay.run_multi(root, scen, d, a.players, cfg.get("web", "url") or None,
                                               cfg.get("web", "start") or None, timeout=a.timeout,
                                               headless=not a.ver)
        elif eid == "godot":
            out["partida"] = playtest.run_multi(cfg.get("godot", "exe"), root, scen, d, a.players, a.port,
                                                timeout=a.timeout)
        else:
            raise SystemExit("sparkloom multi test funciona con proyectos web y Godot")
        out["ok"] = out["partida"]["ok"] and (not isinstance(out.get("reglas"), dict) or out["reglas"]["ok"])
    cli.say(out)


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
            res["uso"] = ("sparkloom nivel esbozo.glb --estilo '...' (skill sparkloom-nivel)" if a.nombre == "trompe"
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
        elif a.nombre in ("universal-modder", "gdre"):
            from . import estudiar  # noqa: PLC0415
            res = estudiar.instalar_um() if a.nombre == "universal-modder" else estudiar.instalar_gdre()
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


def cmd_oido(cfg, a):
    """earshot: hacer efectos gratis en CPU y escuchar audio (Claude no oye)."""
    from . import oido  # noqa: PLC0415
    from .cli import engine_id, install_audio, slugify  # noqa: PLC0415
    try:
        if a.accion == "hacer":
            nombre = a.nombre or slugify(a.texto)
            res = oido.hacer(a.texto, cfg.out_dir / "sonido" / nombre, nombre, n=a.n, formato=a.formato,
                             seed=a.seed, mono=a.mono)
            if a.godot and res["audios"]:
                res["instalado"] = install_audio(cfg, res, "audio/sfx", randomizer=True)
                res["motor_juego"] = engine_id(cfg)
        elif a.accion == "conjunto":
            res = oido.conjunto(a.texto, cfg.out_dir / "sonido" / f"conjunto_{a.texto}", formato=a.formato)
        elif a.accion == "escuchar":
            res = oido.escuchar(Path(a.texto), a.descripcion)
        else:
            res = oido.repasar(Path(a.texto), Path(a.video) if a.video else None)
    except herramientas.HerramientaError as e:
        raise SystemExit(str(e)) from e
    print(json.dumps(res, ensure_ascii=False, indent=2))


def _escena_creador(res_kit: str, res_pj: str, res_creador: str, nombre: str, res_luz: str) -> str:
    return f"""[gd_scene load_steps=5 format=3]

[ext_resource type="Script" path="{res_pj}" id="1"]
[ext_resource type="Script" path="{res_creador}" id="2"]
[ext_resource type="Script" path="{res_luz}" id="3"]

[sub_resource type="Environment" id="env"]
ambient_light_source = 2
ambient_light_color = Color(0.55, 0.55, 0.6, 1)
background_mode = 1
background_color = Color(0.16, 0.17, 0.2, 1)

[node name="Creador_{nombre}" type="Node3D"]

[node name="Personaje" type="Node3D" parent="."]
script = ExtResource("1")
kit_path = "{res_kit}"

[node name="Camara" type="Camera3D" parent="."]
transform = Transform3D(1, 0, 0, 0, 0.995, 0.0998, 0, -0.0998, 0.995, 0.5, 1.15, 2.6)

[node name="Sol" type="DirectionalLight3D" parent="."]
transform = Transform3D(0.866, -0.25, 0.433, 0, 0.866, 0.5, -0.5, -0.433, 0.75, 0, 3, 0)

[node name="LuzPersonaje" type="DirectionalLight3D" parent="."]
script = ExtResource("3")
shadow_enabled = true
exclusiva = true

[node name="Entorno" type="WorldEnvironment" parent="."]
environment = SubResource("env")

[node name="UI" type="CanvasLayer" parent="."]

[node name="Creador" type="Control" parent="UI"]
layout_mode = 3
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0
script = ExtResource("2")
personaje_path = NodePath("../../Personaje")
"""


def instalar_personaje(cfg, kit_f: Path) -> dict | None:
    """Copia el kit al proyecto de Godot con el script del personaje y una escena de creador lista para probar."""
    root, sub, eid = project_info(cfg)
    if not root or eid != "godot":
        return None
    kit = json.loads(kit_f.read_text(encoding="utf-8"))
    dest = root / sub / "personajes" / kit["nombre"]
    dest.mkdir(parents=True, exist_ok=True)
    for nombre in [kit["base"], kit_f.name] + [p["archivo"] for p in kit.get("prendas", [])]:
        shutil.copy2(kit_f.parent / nombre, dest / nombre)
    pj = godot_helper(cfg, "sparkloom_personaje.gd")
    godot_helper(cfg, "sparkloom_tarjeta.gd")   # class_name que usa el personaje
    luz = godot_helper(cfg, "sparkloom_luz_personaje.gd")
    cr = godot_helper(cfg, "sparkloom_creador.gd")
    rel = lambda f: "res://" + Path(f).resolve().relative_to(root.resolve()).as_posix()  # noqa: E731
    escena = dest / f"{kit['nombre']}_creador.tscn"
    escena.write_text(_escena_creador(rel(dest / kit_f.name), rel(pj), rel(cr), kit["nombre"], rel(luz)), encoding="utf-8")
    return {"carpeta": str(dest), "creador": str(escena), "script": pj}


def cmd_personaje_tarjeta(cfg, a, out: Path):
    """Tarjeta PNG: leer una (`tarjeta x.png`) o crear la del kit con el retrato renderizado."""
    from . import blender, tarjeta  # noqa: PLC0415
    kit_f = out / f"{a.nombre}_kit.json"
    kit = json.loads(kit_f.read_text(encoding="utf-8")) if kit_f.is_file() else None
    try:
        if a.archivo:
            datos = tarjeta.leer(Path(a.archivo))
            if datos is None:
                raise SystemExit(f"{a.archivo} no lleva tarjeta de Sparkloom")
            datos, avisos = tarjeta.validar(datos, kit)
            print(json.dumps({"tarjeta": a.archivo, "datos": datos, "estado": tarjeta.a_estado(datos),
                              "avisos": avisos}, ensure_ascii=False, indent=2))
            return
        if kit is None:
            raise SystemExit(f"No hay kit '{a.nombre}' en {out}: créalo antes con `sparkloom personaje base` o `kit`")
        estado = json.loads(Path(a.estado).read_text(encoding="utf-8")) if a.estado else {}
        if "bloques" in estado:   # nos han pasado otra tarjeta ya leída
            estado = tarjeta.a_estado(estado)
        puestas = dict(estado.get("puestas", {}))
        por_id = {p["id"]: p["ranura"] for p in kit.get("prendas", [])}
        for pid in a.puestas or []:
            if pid not in por_id:
                raise SystemExit(f"'{pid}' no está en el kit; hay: {', '.join(por_id)}")
            puestas[por_id[pid]] = pid
        tintes = {**estado.get("tintes", {}), **tarjeta.parse_tintes(a.tintes)}
        datos, avisos = tarjeta.validar(tarjeta.desde_estado({"puestas": puestas, "tintes": tintes}, kit["nombre"]),
                                        kit)
    except tarjeta.TarjetaError as e:
        raise SystemExit(str(e)) from e
    est = tarjeta.a_estado(datos)
    r = blender.run(cfg.get("blender", "exe"), "personaje_vistas.py", {
        "kit": str(kit_f.resolve()), "out_dir": str((out / "preview").resolve()), "size": 704,
        "puestas": list(est["puestas"].values()), "tintes": est["tintes"], "solo_retrato": True})
    if "error" in r:
        raise SystemExit(r["error"])
    salida = Path(a.salida) if a.salida else out / f"{a.nombre}_tarjeta.png"
    tarjeta.escribir(Path(r["retrato"]), datos, salida)
    print(json.dumps({"tarjeta": str(salida), "estado": est, "avisos": avisos,
                      "siguiente": "mira el retrato con Read; en Godot: personaje.cargar_tarjeta(ruta)"},
                     ensure_ascii=False, indent=2))


def cmd_personaje(cfg, a):
    from . import blender, personaje  # noqa: PLC0415
    exe = cfg.get("blender", "exe")
    out = Path(a.out) if a.out else cfg.out_dir / "personajes" / a.nombre
    if a.accion == "tarjeta":
        return cmd_personaje_tarjeta(cfg, a, out)
    if a.accion == "base":
        args = personaje.args_base(a)
    elif a.accion == "kit":
        if not a.archivo:
            raise SystemExit("Dime el personaje riggeado: sparkloom personaje kit <archivo.glb|fbx>")
        args = {"modo": "kit", "input": str(Path(a.archivo).resolve()), "nombre": a.nombre}
    else:
        base = out / f"{a.nombre}_base.glb"
        if not base.is_file():
            raise SystemExit(f"No hay kit '{a.nombre}' en {out}: créalo antes con `sparkloom personaje base` o `kit`")
        if not a.archivo:
            raise SystemExit("Dime la prenda: sparkloom personaje vestir <archivo.glb> --nombre <kit>")
        args = {"modo": "vestir", "base": str(base.resolve()), "prenda": str(Path(a.archivo).resolve()),
                "nombre": a.nombre, "id": a.id, "ranura": a.ranura, "holgura": a.holgura}
    args["out_dir"] = str(out.resolve())
    res = blender.run(exe, "personaje.py", args)
    if "error" in res:
        raise SystemExit(res["error"])
    kit_f = out / f"{a.nombre}_kit.json"
    if a.godot and kit_f.is_file():
        res["godot"] = instalar_personaje(cfg, kit_f)
    if kit_f.is_file():   # vestido y sin las zonas tapadas, como en el juego (también tras `vestir`)
        r = blender.run(exe, "personaje_vistas.py", {"kit": str(kit_f.resolve()),
                                                      "out_dir": str((out / "preview").resolve()), "size": 768})
        res["vistas"] = r.get("vistas", [])
        res["vestido"] = r.get("vestido")
    res["siguiente"] = ("mira las vistas con Read; prendas nuevas: genera la prenda (Meshy/TRELLIS) en la pose y "
                        "tamaño del cuerpo base y `sparkloom personaje vestir <prenda.glb> --nombre "
                        f"{a.nombre} --godot`; en Godot, abre {a.nombre}_creador.tscn")
    print(json.dumps(res, ensure_ascii=False, indent=2))


def cmd_optimizar(cfg, a):
    from . import optimizar  # noqa: PLC0415
    root, _, eid = project_info(cfg, a)
    if not root or eid != "godot":
        raise SystemExit("De momento solo Godot: configura [godot] project o usa --project")
    exe = cfg.get("godot", "exe") or os.environ.get("SPARKLOOM_GODOT") or "godot"
    try:
        res = optimizar.optimizar(exe, root, a.escena, aplicar=a.aplicar, fsr=a.fsr, minimo=a.minimo)
    except RuntimeError as e:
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


def _carpeta_material(cfg, ref: str) -> Path:
    """Una carpeta con los mapas, o el id de una textura de la biblioteca (ambientCG, Poly Haven, propia)."""
    p = Path(ref)
    if p.is_dir():
        return p.resolve()
    from . import biblioteca  # noqa: PLC0415
    f = next((x for x in biblioteca.cargar(cfg) if x["id"] == ref), None)
    if not f:
        raise SystemExit(f"'{ref}' no es una carpeta ni un id de la biblioteca: búscalo con "
                         f"`sparkloom biblioteca buscar <texto> --tipo textura` o impórtalo de ambientCG/Poly Haven")
    return biblioteca.carpeta(cfg, f).resolve()


def cmd_materiales(cfg, a):
    from . import blender  # noqa: PLC0415
    exe = cfg.get("blender", "exe")
    src = Path(a.modelo).resolve()
    if a.ver:
        print(json.dumps(blender.run(exe, "materiales_biblioteca.py", {"input": str(src), "ver": True}),
                         ensure_ascii=False, indent=2))
        return
    zonas = []
    for z in a.zona or []:
        if "=" not in z:
            raise SystemExit(f"--zona '{z}': usa <material o número o *>=<id o carpeta>[@metros]")
        slot, ref = z.split("=", 1)
        escala = 1.0
        if "@" in ref:
            ref, e = ref.rsplit("@", 1)
            escala = float(e)
        zonas.append({"slot": slot.strip(), "carpeta": str(_carpeta_material(cfg, ref.strip())), "escala": escala})
    if not zonas:
        raise SystemExit("Dime qué cambiar: --zona Tapa=Wood049@0.5 (mira los nombres con --ver)")
    out = Path(a.out).resolve() if a.out else src.with_name(src.stem + "_mat.glb")
    res = blender.run(exe, "materiales_biblioteca.py", {"input": str(src), "out": str(out), "res": a.res,
                                                       "uv_nuevo": a.uv_nuevo, "zonas": zonas})
    if "error" in res:
        raise SystemExit(res["error"])
    r = blender.run(exe, "vistas_cerca.py", {"input": str(out), "out_dir": str(out.parent / "preview"),
                                             "name": out.stem, "size": 512})
    res["vistas"] = r.get("vistas_cerca", [])
    res["siguiente"] = "mira las vistas con Read; si se estira, cambia la escala (@metros) o usa --uv-nuevo"
    print(json.dumps(res, ensure_ascii=False, indent=2))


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


def _bridge_thread(cfg, port: int):
    """Arranca el puente de Sparkloom en segundo plano (trompe le pide cada vista). Devuelve (servidor, puerto)."""
    import threading  # noqa: PLC0415
    from . import bridge  # noqa: PLC0415
    for p in (port, 0):
        try:
            srv = bridge.serve(p, config=str(cfg.path) if cfg.path else None)
            break
        except OSError:  # puerto ocupado (quizá ya corre `sparkloom servir`): uno libre
            continue
    else:
        raise SystemExit("No puedo abrir el puente de Sparkloom")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def cmd_nivel(cfg, a):
    """Texturiza un nivel entero (trompe) pintando con el ComfyUI local."""
    from . import patchgg  # noqa: PLC0415
    root = patchgg.trompe_dir()
    if not patchgg.trompe_installed(root):
        raise SystemExit("Instálalo antes: sparkloom herramienta trompe")
    if not a.plan and not a.seguir:
        if not (cfg.has_workflow("nivel_pintar") or cfg.has_workflow("edit")):
            raise SystemExit("Falta workflows/nivel_pintar_api.json o edit_api.json (workflows/README.md, sección trompe)")
        if not a.estilo:
            raise SystemExit("Di los materiales con --estilo, sin nombrar objetos: 'piedra caliza gastada y yeso ocre, tejas de barro'")
    src = Path(a.esbozo).resolve()
    if not src.is_file():
        raise SystemExit(f"No existe {src}")
    lv = root / "levels"
    lv.mkdir(exist_ok=True)
    shutil.copy(src, lv / src.name)
    rid = a.seguir or a.id or re.sub(r"[^\w.-]", "-", src.stem)
    args = ["--level", f"levels/{src.name}", "--id", rid, "--first", "local-edit", "--fill", "local-fill",
            "--views", str(a.vistas), "--spacing", str(a.separacion), "--aerial", str(a.aereas),
            "--roofs", str(a.tejados), "--holes", str(a.huecos), "--atlas", str(a.atlas),
            "--view-size", str(a.tam_vista)]
    if a.estilo:
        args += ["--style", a.estilo]
    if a.tejado:
        args += ["--roof-style", a.tejado]
    if a.luz:
        args += ["--lighting", a.luz]
    if a.plan:
        args.append("--plan-only")
    if a.seguir:
        args = [x for x in args if x not in ("--id", rid)] + ["--resume", a.seguir]
    srv, port = (None, None) if a.plan else _bridge_thread(cfg, int(cfg.get("review", "port") or 8765))
    env = {**os.environ}
    if port:
        env["SPARKLOOM_BRIDGE"] = f"http://127.0.0.1:{port}"
    node = shutil.which("node") or shutil.which("node.exe")
    if not node:
        raise SystemExit("Falta Node.js: winget install OpenJS.NodeJS.LTS")
    try:
        p = subprocess.run([node, "scripts/texture.mjs", *args], cwd=root, env=env)
    finally:
        if srv:
            srv.shutdown()
    if p.returncode != 0:
        raise SystemExit(p.returncode)
    run = root / "runs" / rid
    res = {"id": rid, "plan": bool(a.plan)}
    if not a.plan and (run / "level_textured.glb").exists():
        out = Path(a.out or Path(cfg.get("out_dir") or "out") / "nivel" / rid)
        out.mkdir(parents=True, exist_ok=True)
        for f in ("level_textured.glb", "texture.png", "sky.jpg", "run.json"):
            if (run / f).exists():
                shutil.copy(run / f, out / f)
        res.update({"glb": str(out / "level_textured.glb"), "textura": str(out / "texture.png"),
                    "vistas_guardadas": str(run),
                    "siguiente": "Míralo en el motor con luz real. Huecos o zonas pobres: sparkloom nivel ... --seguir "
                                 f"{rid} --vistas 30 (pinta solo lo que falta)."})
    C().say(res)


def _git_bash() -> str | None:
    if os.name != "nt":
        return shutil.which("bash")
    sh = herramientas.find_git_sh()  # el bash de Git, no el de WSL (System32\bash.exe)
    if sh:
        b = Path(sh).with_name("bash.exe")
        return str(b if b.exists() else sh)
    return None


def cmd_anymove(cfg, a):
    """Ejecuta una herramienta de anymove con el vídeo local (ComfyUI) por defecto."""
    from . import patchgg  # noqa: PLC0415
    root = patchgg.anymove_dir()
    if not patchgg.anymove_installed(root):
        raise SystemExit("Instálalo antes: sparkloom herramienta anymove")
    env = {**os.environ, "SPARKLOOM_ROOT": str(herramientas.REPO), "ANYMOVE_VIDEO": os.environ.get("ANYMOVE_VIDEO", "local"),
           "PYTHONUTF8": "1"}
    if cfg.path:
        env["SPARKLOOM_CONFIG"] = str(cfg.path)
    bl = cfg.get("blender", "exe")
    if bl:
        env["BLENDER"] = bl
    args = list(a.args)
    if args and args[0] == "--":
        args = args[1:]
    vpy = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    py = str(vpy) if vpy.exists() else sys.executable
    tool = a.herramienta
    if tool in ("python", "py"):
        cmd = [py, *args]
    elif tool.endswith(".py") or (root / "tools" / f"{tool}.py").exists():
        cmd = [py, str(root / "tools" / (tool if tool.endswith(".py") else tool + ".py")), *args]
    elif (root / "tools" / f"{tool}.sh").exists():
        bash = _git_bash()
        if not bash:
            raise SystemExit("anymove necesita Git Bash (winget install Git.Git)")
        cmd = [bash, f"tools/{tool}.sh", *args]
    else:
        tools = sorted({p.stem for p in (root / "tools").iterdir() if p.suffix in (".sh", ".py") and not p.stem.startswith("_")})
        raise SystemExit(f"No existe la herramienta {tool}. Hay: {', '.join(tools)}, o 'python -m mocap.<módulo>'")
    raise SystemExit(subprocess.run(cmd, cwd=root, env=env).returncode)


def add_parsers(sp):
    s = sp.add_parser("nivel", help="texturiza un nivel 3D entero desde su esbozo gris (trompe + tu ComfyUI)")
    s.add_argument("esbozo", help=".glb con UVs, Y arriba y, mejor, materiales con nombre (muros, tejado, suelo...)")
    s.add_argument("--estilo", help="materiales, nunca objetos: 'piedra caliza gastada y yeso ocre, tejas de barro'")
    s.add_argument("--tejado", help="material de los tejados (pasadas de tejado)")
    s.add_argument("--vistas", type=int, default=60)
    s.add_argument("--separacion", type=float, default=4.0, help="metros entre puntos de cámara")
    s.add_argument("--tejados", type=int, default=0, help="vistas de dron sobre los tejados")
    s.add_argument("--aereas", type=int, default=0, help="vistas del anillo alto y del exterior")
    s.add_argument("--huecos", type=int, default=8, help="vistas para rellenar lo que no ha visto nadie")
    s.add_argument("--luz", choices=["overcast", "outdoor", "indoor"], help="overcast (por defecto): textura sin sombras")
    s.add_argument("--atlas", type=int, default=4096)
    s.add_argument("--tam-vista", type=int, default=1024)
    s.add_argument("--plan", action="store_true", help="solo planifica cámaras y dice cuántas vistas (no pinta)")
    s.add_argument("--seguir", metavar="ID", help="continúa una pasada: pinta solo lo que falta o quedó pobre")
    s.add_argument("--id")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_nivel)
    s = sp.add_parser("anymove", help="animaciones de criaturas desde un vídeo de dos cámaras (anymove + tu ComfyUI)")
    s.add_argument("herramienta", help="film, capture, prep, rig, train, pack... (tools/*.sh o *.py) o 'python'")
    s.add_argument("args", nargs=argparse.REMAINDER)
    s.set_defaults(fn=cmd_anymove)

    s = sp.add_parser("fallos", help="registro de fallos que aprende entre proyectos (buscar, anotar, reglas, lista)")
    s.add_argument("accion", choices=["buscar", "anotar", "reglas", "lista"])
    s.add_argument("texto", nargs="?", help="buscar: texto, archivo de log o - (entrada); anotar: id")
    s.add_argument("--patron")
    s.add_argument("--causa")
    s.add_argument("--arreglo")
    s.add_argument("--motor", choices=["godot", "web", "todos"])
    s.add_argument("--proyecto")
    s.set_defaults(fn=cmd_fallos)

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

    s = sp.add_parser("oido", help="earshot: efectos gratis en CPU (hacer, conjunto) y escuchar audio (escuchar, repasar)")
    s.add_argument("accion", choices=["hacer", "conjunto", "escuchar", "repasar"])
    s.add_argument("texto", help="hacer: petición en inglés · conjunto: ui|game|arcade|film · escuchar/repasar: archivo")
    s.add_argument("descripcion", nargs="?", help="escuchar: lo que debería sonar, para puntuar si encaja")
    s.add_argument("--nombre")
    s.add_argument("--n", type=int, default=3, help="tomas distintas (variaciones)")
    s.add_argument("--formato", default="ogg", choices=["ogg", "wav", "flac", "mp3", "m4a", "webm"])
    s.add_argument("--seed", type=int)
    s.add_argument("--mono", action="store_true", help="para sonidos posicionados en 3D")
    s.add_argument("--godot", action="store_true", help="instálalo en el motor del perfil (Godot: AudioStreamRandomizer)")
    s.add_argument("--video", help="repasar: vídeo para comprobar la sincronía")
    s.set_defaults(fn=cmd_oido)

    s = sp.add_parser("personaje", help="personaje modular: base (MPFB2/MakeHuman, CC0), kit (desde uno riggeado), vestir (prenda nueva al kit), tarjeta (PNG con el personaje dentro); ropa y pelo intercambiables en el juego")
    s.add_argument("accion", choices=["base", "kit", "vestir", "tarjeta"])
    s.add_argument("archivo", nargs="?", help="kit: personaje riggeado · vestir: prenda sin rig (GLB/OBJ/FBX) · "
                                              "tarjeta: PNG a leer (sin él, crea la del kit)")
    s.add_argument("--puestas", nargs="*", help="tarjeta: ids de las prendas puestas")
    s.add_argument("--tintes", nargs="*", help="tarjeta: colores, ranura=#rrggbb (pelo=#7a3b2e piel=#f2d0b8)")
    s.add_argument("--estado", help="tarjeta: JSON de SparkloomPersonaje.estado() u otra tarjeta leída")
    s.add_argument("--salida", help="tarjeta: PNG de salida (por defecto <out>/<nombre>_tarjeta.png)")
    s.add_argument("--nombre", default="personaje", help="nombre del kit")
    for k in ("genero", "edad", "peso", "musculo", "altura", "proporciones"):
        s.add_argument(f"--{k}", type=float, help="base: 0..1" + (" (0 mujer, 1 hombre)" if k == "genero" else ""))
    s.add_argument("--pelo", nargs="*", help="base: peinados de MPFB (long01, short02...)")
    s.add_argument("--ropa", nargs="*", help="base: prendas de MPFB (female_casualsuit01...)")
    s.add_argument("--piel", help="base: piel de MPFB (young_caucasian_female...)")
    s.add_argument("--sin-cara", action="store_true", help="base: sin ojos, cejas ni pestañas")
    s.add_argument("--id", help="vestir: nombre de la prenda")
    s.add_argument("--ranura", choices=["pelo", "torso", "piernas", "cuerpo_entero", "calzado", "manos", "cabeza", "accesorio"])
    s.add_argument("--holgura", type=float, default=0.006, help="vestir: separación de la tela (fracción de la altura)")
    s.add_argument("--out")
    s.add_argument("--godot", action="store_true", help="instálalo en el proyecto con el script y una escena de creador")
    s.set_defaults(fn=cmd_personaje)

    s = sp.add_parser("optimizar", help="rendimiento de una escena 3D de Godot: MultiMesh, distancias de dibujado, LOD, sombras, oclusores (--aplicar para arreglar lo seguro)")
    s.add_argument("escena", help="escena .tscn (ruta o res://)")
    s.add_argument("--aplicar", action="store_true", help="aplica los arreglos seguros (deja <escena>.bak)")
    s.add_argument("--fsr", action="store_true", help="activa FSR al 77 %% (más FPS, algo menos nítido)")
    s.add_argument("--minimo", type=int, default=8, help="copias iguales a partir de las que se junta en MultiMesh")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.set_defaults(fn=cmd_optimizar)

    s = sp.add_parser("estudiar", help="estudiar cómo está hecho otro juego (motor, código, datos) para aprender de sus sistemas sin copiar nada: lista, escanear, extraer, notas")
    s.add_argument("accion", choices=["lista", "escanear", "extraer", "notas"])
    s.add_argument("juego", nargs="?", help="nombre aproximado (Steam/Epic/Xbox) o carpeta del juego; notas: texto a buscar")
    s.set_defaults(fn=cmd_estudiar)

    s = sp.add_parser("materiales", help="cambia la textura de la IA por materiales PBR reales de biblioteca (madera, metal, piedra...) en las zonas que digas y lo hornea")
    s.add_argument("modelo", help="GLB/FBX")
    s.add_argument("--zona", nargs="*", help="<material|número|*>=<id de biblioteca o carpeta>[@metros por repetición]")
    s.add_argument("--ver", action="store_true", help="lista los materiales (zonas) del modelo")
    s.add_argument("--res", type=int, default=2048)
    s.add_argument("--uv-nuevo", action="store_true", help="rehace las UV (si las del generador son malas)")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_materiales)

    s = sp.add_parser("herramienta", help="instala o compila herramientas gratis: qremeshify (retopología), aseprite, spritecast (sprites sobre maniquí 3D), trompe, anymove, nodos (nodos de ComfyUI de Sparkloom), rokoko (retarget), earshot (efectos en CPU y oídos para Claude), opuscar (estilos de película para motion), terrain3d (terreno para Godot)")
    s.add_argument("nombre", choices=["qremeshify", "aseprite", "spritecast", "trompe", "anymove", "nodos", "rokoko",
                                      "earshot", "opuscar", "terrain3d", "mpfb",
                                      "universal-modder", "gdre"])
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

    s = sp.add_parser("verify", help="comprueba que lo instalado se abre de verdad (y con Godot, si está)")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.set_defaults(fn=cmd_verify)

    s = sp.add_parser("play", help="partida paso a paso para que Claude juegue mirando la pantalla")
    s.add_argument("action", choices=["start", "do", "look", "stop"])
    s.add_argument("steps", nargs="?", help='do: paso o lista JSON, p. ej. \'{"key": "D", "hold": 0.5}\' o archivo')
    s.add_argument("--tag")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.add_argument("--url")
    s.add_argument("--keys", help="toml con [keys] acción = tecla (web)")
    s.add_argument("--resolution", default="1280x720")
    s.set_defaults(fn=cmd_play)

    s = sp.add_parser("explore", help="explorador automático: juega al azar buscando errores y atascos")
    s.add_argument("--steps", type=int, default=120)
    s.add_argument("--every", type=int, default=6, help="captura cada N pasos")
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--keys", nargs="*", help="web: teclas a usar")
    s.add_argument("--scene")
    s.add_argument("--min-fps", type=float, default=30)
    s.add_argument("--perf", action="store_true", help="mide FPS en cada nivel de calidad (plantilla three-aaa) y elige el mejor que llegue al objetivo")
    s.add_argument("--target-fps", type=float, default=55)
    s.add_argument("--project")
    s.add_argument("--engine")
    s.add_argument("--url")
    s.add_argument("--timeout", type=float, default=600)
    s.add_argument("--resolution", default="1280x720")
    s.set_defaults(fn=cmd_explore)

    s = sp.add_parser("sim", help="balance: corre la lógica del juego muchas veces y resume los números")
    s.add_argument("command", help='comando con {seed}; debe imprimir una línea JSON al final')
    s.add_argument("--runs", type=int, default=200)
    s.add_argument("--param", nargs="*", help="nombre=v1,v2,v3 (prueba cada combinación)")
    s.add_argument("--cwd")
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--timeout", type=float, default=120)
    s.add_argument("--project")
    s.set_defaults(fn=cmd_sim)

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

    s = sp.add_parser("lipsync", help="bocas sincronizadas con la voz (Rhubarb si está; si no, por volumen)")
    s.add_argument("--lang", help="idioma de la voz (es, en...): fuera del inglés Rhubarb usa su reconocedor fonético")
    s.add_argument("files", nargs="+")
    s.add_argument("--text")
    s.set_defaults(fn=cmd_lipsync)

    s = sp.add_parser("subs", help="subtítulos SRT/VTT de una secuencia de líneas de diálogo")
    s.add_argument("ids", nargs="*")
    s.add_argument("--dialogos")
    s.add_argument("--names", action="store_true", help="poner el nombre del personaje")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_subs)

    s = sp.add_parser("i18n", help="idiomas: extraer textos, ver qué falta, comprobar y exportar")
    s.add_argument("action", choices=["extract", "status", "check", "export"])
    s.add_argument("--base", default="es")
    s.add_argument("--langs", nargs="*", help="idiomas a añadir (en, fr, de, pt...)")
    s.add_argument("--table")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.set_defaults(fn=cmd_i18n)

    s = sp.add_parser("level", help="nivel generado y comprobado: " + ", ".join(levels.KINDS))
    s.add_argument("kind", choices=list(levels.KINDS))
    s.add_argument("--width", type=int, default=48)
    s.add_argument("--height", type=int, default=32)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--enemies", type=int, default=6)
    s.add_argument("--items", type=int, default=6)
    s.add_argument("--tileset", help="PNG de un tileset de Sparkloom (para Tiled y la vista previa)")
    s.add_argument("--name")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.set_defaults(fn=cmd_level)

    s = sp.add_parser("optimize", help="tamaño: texturas, modelos y audio, con presupuesto por plataforma")
    s.add_argument("folder", nargs="?")
    s.add_argument("--platform", choices=list(optimize.BUDGETS))
    s.add_argument("--budget", type=float, help="MB")
    s.add_argument("--apply", action="store_true", help="aplicar (si no, solo informa)")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.set_defaults(fn=cmd_optimize)

    s = sp.add_parser("music-layers", help="música adaptativa: capas calma/tensión/combate sincronizadas")
    s.add_argument("track")
    s.add_argument("--no-demucs", action="store_true")
    s.add_argument("--name")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.set_defaults(fn=cmd_music_layers)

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

    s = sp.add_parser("a11y", help="accesibilidad: daltonismo sobre capturas y colores que se confunden")
    s.add_argument("images", nargs="*")
    s.add_argument("--palette")
    s.set_defaults(fn=cmd_a11y)

    s = sp.add_parser("recolor", help="variantes de color de un sprite (enemigos élite, equipos...)")
    s.add_argument("image")
    s.add_argument("--n", type=int, default=3)
    s.add_argument("--palette")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_recolor)

    s = sp.add_parser("status", help="estado del juego: qué hay generado, revisado, instalado y pendiente")
    s.set_defaults(fn=cmd_status)

    s = sp.add_parser("radar", help="modelos nuevos en Hugging Face por tarea, con su licencia")
    s.add_argument("--days", type=int, default=30)
    s.add_argument("--limit", type=int, default=30)
    s.set_defaults(fn=cmd_radar)

    s = sp.add_parser("tune", help="ajuste en vivo: tuning.json con sliders mientras el juego corre (F2)")
    s.add_argument("action", choices=["init", "add", "rm", "list"])
    s.add_argument("id", nargs="?")
    s.add_argument("value", nargs="?", help="número o true/false")
    s.add_argument("--label")
    s.add_argument("--min", type=float)
    s.add_argument("--max", type=float)
    s.add_argument("--step", type=float)
    s.set_defaults(fn=cmd_tune)

    s = sp.add_parser("assets", help="lista de assets del juego frente a lo instalado y lo que usa el código")
    s.add_argument("action", choices=["init", "add", "check"], nargs="?", default="check")
    s.add_argument("id", nargs="?")
    s.add_argument("tipo", nargs="?")
    s.add_argument("--rol")
    s.add_argument("--spec")
    s.add_argument("--fuente")
    s.set_defaults(fn=cmd_assets)

    s = sp.add_parser("multi", help="multijugador: servidor y cliente (web: Colyseus; Godot: ENet) y pruebas con varios jugadores")
    s.add_argument("action", choices=["init", "server", "test"])
    s.add_argument("--jugadores", dest="players", type=int, default=2)
    s.add_argument("--escenario", dest="scenario", help="pasos (TOML/JSON); \"jugador\": n para uno solo, {\"sincronizado\": 2} compara")
    s.add_argument("--port", type=int, default=7777, help="Godot: puerto del anfitrión")
    s.add_argument("--timeout", type=float, default=300)
    s.add_argument("--ver", action="store_true", help="web: muestra los navegadores")
    s.set_defaults(fn=cmd_multi)

    s = sp.add_parser("servir", help="puente local (127.0.0.1) para generar desde OhMyGame u otras apps con tus modelos")
    s.add_argument("--port", type=int, default=8765)
    s.set_defaults(fn=cmd_servir)

    s = sp.add_parser("hdri", help="entorno 360° HDR (cielo, luz y reflejos) con IA o desde tu panorama")
    s.add_argument("desc", nargs="?")
    s.add_argument("--from", dest="source", help="panorama equirectangular propio (.png/.jpg/.hdr)")
    s.add_argument("--name")
    s.add_argument("--width", type=int, default=4096)
    s.add_argument("--peak", type=float, default=16.0, help="brillo máximo del sol/luces al pasar a HDR")
    s.add_argument("--godot", "--instalar", action="store_true", dest="godot")
    s.set_defaults(fn=cmd_hdri)

    s = sp.add_parser("lightmap", help="hornea luz y sombras de una escena en una textura (Blender/Cycles)")
    s.add_argument("scene", help=".glb/.gltf/.fbx/.blend")
    s.add_argument("--name")
    s.add_argument("--size", type=int)
    s.add_argument("--samples", type=int, default=128)
    s.add_argument("--hdri", help="cielo .hdr (p. ej. de sparkloom hdri)")
    s.add_argument("--sun", action="store_true", help="añade un sol aunque la escena ya tenga luces")
    s.add_argument("--godot", "--instalar", action="store_true", dest="godot")
    s.set_defaults(fn=cmd_lightmap)

    s = sp.add_parser("splat", help="escena/fondo como Gaussian splat (TripoSplat) para verse fotográfico")
    s.add_argument("image", nargs="?")
    s.add_argument("--desc")
    s.add_argument("--from", dest="source", help="splat ya hecho (.spz/.ply/.splat/.sog)")
    s.add_argument("--name")
    s.add_argument("--godot", "--instalar", action="store_true", dest="godot")
    s.set_defaults(fn=cmd_splat)

# trailer y webplay se importan para que estén disponibles al registrar (y para pyflakes)
_ = (trailer, webplay)
