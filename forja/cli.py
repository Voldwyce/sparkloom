"""Forja: línea de comandos. Ejecuta `python -m forja --help`."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
import unicodedata
from pathlib import Path

from PIL import Image

from . import aseprite, blender, comfy, pixel, presets, sheet
from .config import load


# ----------------------------------------------------------------- helpers
def slugify(text: str, maxlen: int = 40) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t.lower()).strip("-")
    return t[:maxlen].strip("-") or "asset"


def workdir(cfg, name: str) -> Path:
    d = cfg.out_dir / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def log(d: Path, step: str, data: dict):
    with open(d / "forja_log.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "step": step, **data},
                            ensure_ascii=False, default=str) + "\n")


def say(data: dict):
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def comfy_client(cfg) -> comfy.Comfy:
    return comfy.Comfy(cfg.get("comfy", "url"), cfg.get("comfy", "output_dir") or None,
                       int(cfg.get("comfy", "timeout_s")))


def parse_color(s: str | None):
    if not s or s.lower() == "none":
        return None
    h = s.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def next_index(folder: Path, prefix: str, ext: str) -> int:
    nums = [int(m.group(1)) for p in folder.glob(f"{prefix}_*{ext}")
            if (m := re.search(rf"{prefix}_(\d+)", p.stem))]
    return max(nums, default=-1) + 1


# ---------------------------------------------------------------- commands
def cmd_doctor(cfg, a):
    rep = {"config": str(cfg.path) if cfg.path else "sin forja.toml (usando valores por defecto)"}
    ok = True
    try:
        st = comfy_client(cfg).ping()
        dev = st.get("devices", [{}])[0]
        rep["comfyui"] = f"OK ({dev.get('name', '?')}, VRAM {round(dev.get('vram_total', 0) / 2**30, 1)} GB)"
    except comfy.ComfyError as e:
        rep["comfyui"] = f"NO: {e}"
        ok = False
    rep["workflows"] = {}
    required = {"concept", "trellis2"}
    pixel_ok = False
    for name in cfg.get("workflows", default={}):
        path = cfg.workflow(name)
        if not path.is_file() and name not in required:
            rep["workflows"][name] = "opcional, no exportado"
            continue
        try:
            wf = comfy.load_workflow(path)
            rep["workflows"][name] = f"OK, marcadores: {sorted(comfy.markers(wf)) or 'ninguno'}"
            pixel_ok |= name.startswith("pixel_")
        except comfy.ComfyError as e:
            rep["workflows"][name] = f"NO: {e}"
            ok = False
    if not pixel_ok:
        rep["workflows"]["(pixel)"] = "NO: exporta al menos un workflow pixel_* (recomendado pixel_zimage)"
        ok = False
    try:
        rep["blender"] = blender.version(cfg.get("blender", "exe"))
        qr = blender.run(cfg.get("blender", "exe"), "check_addons.py", {})
        rep["blender_addons"] = qr
    except blender.BlenderError as e:
        rep["blender"] = f"NO: {e}"
        ok = False
    try:
        rep["aseprite"] = f"OK ({aseprite.find_exe(cfg.get('aseprite', 'exe'))})"
    except aseprite.AsepriteError as e:
        rep["aseprite"] = f"opcional: {e}"
    lib = cfg.get("animations", "library")
    rep["animaciones"] = (f"OK, {len(list(Path(lib).glob('*.fbx')))} FBX" if lib and Path(lib).is_dir()
                          else "opcional: sin biblioteca Mixamo configurada")
    gp = cfg.get("godot", "project")
    rep["godot"] = ("OK" if gp and (Path(gp) / "project.godot").is_file()
                    else "sin configurar (opcional)" if not gp else f"NO: no hay project.godot en {gp}")
    rep["listo"] = ok
    say(rep)
    return 0 if ok else 1


def cmd_concept(cfg, a):
    name = a.name or slugify(a.desc)
    d = workdir(cfg, name) / "concept"
    d.mkdir(exist_ok=True)
    prompt = presets.concept_prompt(a.desc, a.kind, a.style)
    if a.extra:
        prompt += ", " + a.extra
    wf = comfy.load_workflow(cfg.workflow(a.workflow))
    c = comfy_client(cfg)
    files = []
    start = next_index(d, "concept", ".png")
    for i in range(a.n):
        got = c.run(comfy.patch(wf, prompt=prompt, negative=presets.CONCEPT_NEGATIVE,
                                width=a.width, height=a.height), d, (".png", ".jpg", ".webp"))
        for g in got:
            target = d / f"concept_{start + len(files):02d}{g.suffix}"
            g.replace(target)
            files.append(target)
    contact = pixel.contact_sheet(files, d / "_contact.png", cols=4, cell=320)
    res = {"name": name, "prompt": prompt, "images": [str(f) for f in files], "contact_sheet": str(contact)}
    log(d.parent, "concept", res)
    say(res)


def cmd_model3d(cfg, a):
    img = Path(a.image)
    name = a.name or slugify(img.stem)
    d = workdir(cfg, name) / "raw"
    d.mkdir(exist_ok=True)
    c = comfy_client(cfg)
    uploaded = c.upload_image(img)
    wf = comfy.load_workflow(cfg.workflow(a.workflow))
    files = []
    start = next_index(d, "raw", ".glb")
    for i in range(a.n):
        got = c.run(comfy.patch(wf, image=uploaded), d, (".glb", ".gltf", ".obj", ".ply"))
        for g in got:
            target = d / f"raw_{start + len(files):02d}{g.suffix}"
            g.replace(target)
            files.append(target)
    res = {"name": name, "image": str(img), "engine": a.workflow, "meshes": [str(f) for f in files]}
    log(d.parent, "model3d", res)
    say(res)
    return files


def process(cfg, mesh: Path, name: str, preset: str, over: dict, preview: bool = True) -> dict:
    p = dict(presets.MESH_PRESETS[preset])
    p.update({k: v for k, v in over.items() if v is not None})
    d = workdir(cfg, name)
    out = d / f"{name}.glb"
    args = {"input": str(Path(mesh).resolve()), "output": str(out), "name": name,
            "preview": preview, "preview_dir": str(d / "preview"), **p}
    res = blender.run(cfg.get("blender", "exe"), "process_mesh.py", args)
    if res.get("previews"):
        res["contact_sheet"] = str(pixel.contact_sheet([Path(x) for x in res["previews"]],
                                                       d / "preview" / "_contact.png", cols=5, cell=320,
                                                       checker=False))
    res["preset"] = preset
    log(d, "process", res)
    return res


def cmd_process(cfg, a):
    name = a.name or slugify(Path(a.mesh).stem)
    say(process(cfg, Path(a.mesh), name, a.preset,
                {"tris": a.tris, "tex": a.tex, "height": a.height, "retopo": a.retopo,
                 "psx_tex": a.psx_tex}, preview=not a.no_preview))


def cmd_make3d(cfg, a):
    name = a.name or slugify(a.desc or Path(a.image).stem)
    image = a.image
    if not image:
        concept_dir = workdir(cfg, name) / "concept"
        existing = sorted(concept_dir.glob("concept_*.png")) if concept_dir.is_dir() else []
        if a.pick is None or not existing:
            ns = argparse.Namespace(desc=a.desc, kind="character" if "character" in a.preset else "prop",
                                    style="psx" if a.preset.startswith("psx") else a.style, n=a.n,
                                    name=name, extra=a.extra, workflow="concept", width=None, height=None)
            cmd_concept(cfg, ns)
            print("\nElige un concepto y repite con --pick N (mira _contact.png).", file=sys.stderr)
            return
        image = str(existing[a.pick])
    files = cmd_model3d(cfg, argparse.Namespace(image=image, name=name, n=a.variants,
                                                  workflow=a.engine))
    results = []
    for i, f in enumerate(files):
        nm = name if len(files) == 1 else f"{name}_v{i}"
        results.append(process(cfg, f, nm, a.preset, {"height": a.height, "tris": a.tris}))
    say({"name": name, "results": results})


def _pixelize_paths(paths, out_dir: Path, a, palette=None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "x8").mkdir(exist_ok=True)
    pal = palette if palette is not None else (pixel.load_palette(a.palette) if a.palette else None)
    outs = []
    for p in paths:
        img, info = pixel.pixelize(Image.open(p), size=a.size, cell=a.cell, colors=a.colors,
                                   palette=pal, outline=parse_color(a.outline),
                                   canvas=a.canvas, orphans=not a.keep_orphans)
        o = out_dir / f"{Path(p).stem}.png"
        img.save(o)
        pixel.upscale(img, 8).save(out_dir / "x8" / o.name)
        outs.append(o)
    return outs


def cmd_pixelize(cfg, a):
    paths = [Path(p) for p in a.images]
    out = Path(a.out) if a.out else paths[0].parent / "px"
    outs = _pixelize_paths(paths, out, a)
    contact = pixel.contact_sheet(outs, out / "_contact.png", cols=4, cell=256)
    say({"pixel_art": [str(o) for o in outs], "contact_sheet": str(contact)})


def pixel_engines(cfg, requested: str | None) -> list[str]:
    """Motores = workflows cuyo nombre empieza por pixel_ y existen en disco."""
    wfs = cfg.get("workflows", default={})
    names = [n.strip() for n in requested.split(",")] if requested else \
        [n for n in wfs if n.startswith("pixel_") and cfg.workflow(n).is_file()]
    if not names:
        raise SystemExit("No hay workflows de pixel art exportados (mira workflows/README.md)")
    return [n if n.startswith("pixel_") else f"pixel_{n}" for n in names]


def cmd_pixel(cfg, a):
    name = a.name or slugify(a.desc)
    d = workdir(cfg, name)
    raw = d / "raw"
    raw.mkdir(exist_ok=True)
    prompt = presets.pixel_prompt(a.desc, a.view, a.style)
    if a.extra:
        prompt += ", " + a.extra
    c = comfy_client(cfg)
    files, per_engine = [], {}
    for eng in pixel_engines(cfg, a.engines):
        wf = comfy.load_workflow(cfg.workflow(eng))
        short = eng.removeprefix("pixel_")
        start = next_index(raw, short, ".png")
        made = []
        for i in range(a.n):
            for g in c.run(comfy.patch(wf, prompt=prompt, negative=presets.PIXEL_NEGATIVE),
                           raw, (".png", ".webp", ".jpg")):
                target = raw / f"{short}_{start + len(made):02d}{g.suffix}"
                g.replace(target)
                made.append(target)
        per_engine[short] = len(made)
        files += made
    outs = _pixelize_paths(files, d / "px", a)
    contact = pixel.contact_sheet(outs, d / "px" / "_contact.png", cols=4, cell=256)
    res = {"name": name, "prompt": prompt, "engines": per_engine, "raw": [str(f) for f in files],
           "pixel_art": [str(o) for o in outs], "contact_sheet": str(contact)}
    log(d, "pixel", res)
    say(res)


def cmd_sprites3d(cfg, a):
    name = a.name or slugify(Path(a.model).stem)
    d = workdir(cfg, name)
    raw = d / "render"
    if raw.exists():
        shutil.rmtree(raw)
    cell = max(1, a.render // a.size)
    rnd = blender.run(cfg.get("blender", "exe"), "render_sprites.py",
                      {"input": str(Path(a.model).resolve()), "out_dir": str(raw), "dirs": a.dirs,
                       "size": a.size * cell, "elev": a.elev, "step": a.step,
                       "max_frames": a.max_frames, "actions": a.actions or [], "flat": not a.lit})
    # 1) reducir todos los frames  2) paleta COMÚN  3) contorno sin recortar (sin temblores)
    frames = sorted(raw.rglob("*.png"))
    small = {f: pixel.binarize_alpha(pixel.downscale_cells(Image.open(f), cell)) for f in frames}
    pal = pixel.load_palette(a.palette) if a.palette else pixel.shared_palette(list(small.values()), a.colors)
    frames_dir = d / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    color = parse_color(a.outline)
    for f, im in small.items():
        im = pixel.map_to_palette(im, pal)
        im = pixel.add_outline(im, color, do_trim=False) if color else im
        target = frames_dir / f.parent.name / f.name
        target.parent.mkdir(parents=True, exist_ok=True)
        im.save(target)
    res_path = None
    if cfg.get("godot", "project"):
        res_path = "res://" + "/".join([cfg.get("godot", "assets_subdir").strip("/"), "sprites",
                                         name, f"{name}_sheet.png"])
    sh = sheet.build(frames_dir, d / f"{name}_sheet.png", fps=a.fps, res_path=res_path)
    preview = d / f"{name}_sheet_x4.png"
    pixel.upscale(Image.open(sh["png"]), 4).save(preview)
    res = {"name": name, "render": rnd, "palette": ["%02x%02x%02x" % tuple(c) for c in pal],
           "sheet": sh, "preview_x4": str(preview)}
    log(d, "sprites3d", res)
    say(res)


def cmd_rig(cfg, a):
    mesh = Path(a.mesh)
    name = a.name or slugify(mesh.stem)
    d = workdir(cfg, name) / "rig"
    d.mkdir(exist_ok=True)
    c = comfy_client(cfg)
    uploaded = c.upload_image(mesh, subfolder=cfg.get("comfy", "mesh_subfolder") or "3d")
    wf = comfy.load_workflow(cfg.workflow(a.workflow))
    got = c.run(comfy.patch(wf, mesh=uploaded), d, (".fbx", ".glb", ".gltf"))
    res = {"name": name, "engine": a.workflow, "rigged": [str(g) for g in got]}
    log(d.parent, "rig", res)
    say(res)
    return got


def cmd_animate(cfg, a):
    rigged = Path(a.rigged)
    name = a.name or slugify(rigged.stem.replace("_rig", ""))
    anims = Path(a.anims or cfg.get("animations", "library") or "")
    if not anims.is_dir():
        raise SystemExit("Indica --anims o [animations] library en forja.toml (carpeta con FBX de Mixamo)")
    d = workdir(cfg, name)
    out = d / f"{name}_animated.glb"
    res = blender.run(cfg.get("blender", "exe"), "apply_animations.py",
                      {"input": str(rigged.resolve()), "anims_dir": str(anims.resolve()),
                       "output": str(out), "in_place": a.in_place, "fps": a.fps})
    log(d, "animate", res)
    say(res)


def cmd_character(cfg, a):
    """Personaje completo: malla limpia -> rig automático -> animaciones."""
    name = a.name or slugify(Path(a.mesh).stem)
    proc = process(cfg, Path(a.mesh), name, a.preset, {"height": a.height, "tris": a.tris})
    rig = cmd_rig(cfg, argparse.Namespace(mesh=proc["output"], name=name, workflow=a.rig_workflow))
    rigged = next((r for r in rig if r.suffix.lower() == ".fbx"), rig[0])
    if a.anims or cfg.get("animations", "library"):
        cmd_animate(cfg, argparse.Namespace(rigged=str(rigged), name=name, anims=a.anims,
                                            in_place=a.in_place, fps=30))


def cmd_aseprite(cfg, a):
    exe = cfg.get("aseprite", "exe")
    src = Path(a.source)
    if src.suffix.lower() in (".aseprite", ".ase"):
        out = Path(a.out) if a.out else src.parent / f"{src.stem}_frames"
        res = aseprite.unpack(exe, src, out)
        if a.sheet:
            res["sheet"] = sheet.build(out, src.parent / f"{src.stem}_sheet.png", fps=a.fps)
    else:
        out = Path(a.out) if a.out else src.parent / f"{src.name}.aseprite"
        res = aseprite.pack(exe, src, out)
    say(res)


def cmd_sheet(cfg, a):
    frames = Path(a.frames)
    out = Path(a.out) if a.out else frames.parent / f"{frames.name}_sheet.png"
    say(sheet.build(frames, out, fps=a.fps, res_path=a.res))


def cmd_godot(cfg, a):
    proj = Path(cfg.get("godot", "project") or "")
    if not (proj / "project.godot").is_file():
        raise SystemExit("Configura [godot] project en forja.toml (carpeta con project.godot)")
    sub = cfg.get("godot", "assets_subdir").strip("/")
    copied = []
    for f in map(Path, a.files):
        kind = a.kind or ("models" if f.suffix.lower() in (".glb", ".gltf") else "sprites")
        name = a.name or slugify(f.stem.replace("_sheet", ""))
        dest = proj / sub / kind / name
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest / f.name)
        copied.append(str(dest / f.name))
        if f.suffix == ".png" and f.with_suffix(".tres").is_file():
            res = f"res://{sub}/{kind}/{name}/{f.name}"
            t = f.with_suffix(".tres").read_text(encoding="utf-8")
            t = re.sub(r'path="[^"]*"', f'path="{res}"', t, count=1)
            (dest / f.with_suffix(".tres").name).write_text(t, encoding="utf-8")
            copied.append(str(dest / f.with_suffix(".tres").name))
    say({"copiado": copied, "nota": "Para pixel art: Proyecto > Configuración > Rendering > "
         "Textures > Default Texture Filter = Nearest"})


# ------------------------------------------------------------------ parser
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="forja", description="Forja: assets 3D y pixel art en local")
    p.add_argument("--config", help="ruta a forja.toml")
    sp = p.add_subparsers(dest="cmd", required=True)

    s = sp.add_parser("doctor", help="comprueba ComfyUI, workflows, Blender y Godot")
    s.set_defaults(fn=cmd_doctor)

    s = sp.add_parser("concept", help="genera imágenes de concepto (texto -> imagen)")
    s.add_argument("desc")
    s.add_argument("--kind", default="prop", choices=["prop", "character"])
    s.add_argument("--style", default="hd", help="hd | psx | stylized | texto libre")
    s.add_argument("--n", type=int, default=4)
    s.add_argument("--name")
    s.add_argument("--extra", help="texto extra para el prompt")
    s.add_argument("--workflow", default="concept")
    s.add_argument("--width", type=int)
    s.add_argument("--height", type=int)
    s.set_defaults(fn=cmd_concept)

    s = sp.add_parser("model3d", help="imagen -> malla 3D en bruto (TRELLIS.2)")
    s.add_argument("image")
    s.add_argument("--name")
    s.add_argument("--n", type=int, default=1, help="variantes (semillas distintas)")
    s.add_argument("--workflow", default="trellis2")
    s.set_defaults(fn=cmd_model3d)

    s = sp.add_parser("process", help="malla en bruto -> asset limpio para Godot (Blender)")
    s.add_argument("mesh")
    s.add_argument("--preset", default="prop", choices=list(presets.MESH_PRESETS))
    s.add_argument("--name")
    s.add_argument("--height", type=float, help="altura real en metros")
    s.add_argument("--tris", type=int)
    s.add_argument("--tex", type=int)
    s.add_argument("--psx-tex", type=int)
    s.add_argument("--retopo", choices=["decimate", "voxel", "quadriflow", "none"])
    s.add_argument("--no-preview", action="store_true")
    s.set_defaults(fn=cmd_process)

    s = sp.add_parser("make3d", help="todo el flujo 3D: concepto -> malla -> asset")
    s.add_argument("desc", nargs="?")
    s.add_argument("--image", help="usar esta imagen en vez de generar concepto")
    s.add_argument("--pick", type=int, help="índice del concepto elegido")
    s.add_argument("--preset", default="prop", choices=list(presets.MESH_PRESETS))
    s.add_argument("--style", default="hd")
    s.add_argument("--n", type=int, default=4, help="conceptos a generar")
    s.add_argument("--variants", type=int, default=1, help="mallas por concepto")
    s.add_argument("--engine", default="trellis2")
    s.add_argument("--height", type=float)
    s.add_argument("--tris", type=int)
    s.add_argument("--name")
    s.add_argument("--extra")
    s.set_defaults(fn=cmd_make3d)

    def px_opts(s):
        s.add_argument("--size", type=int, default=32, help="lado mayor final en píxeles")
        s.add_argument("--cell", default="auto", help="tamaño del píxel falso o 'auto'")
        s.add_argument("--colors", type=int, default=16)
        s.add_argument("--palette", help="pico8 | sweetie16 | gameboy | ruta .hex/.gpl")
        s.add_argument("--outline", default="141018", help="hex o 'none'")
        s.add_argument("--canvas", type=int, help="encajar en lienzo NxN (ancla abajo)")
        s.add_argument("--keep-orphans", action="store_true")

    s = sp.add_parser("pixel", help="texto -> sprites de pixel art (ComfyUI + limpieza)")
    s.add_argument("desc")
    s.add_argument("--view", default="side", help=" | ".join(presets.PIXEL_VIEWS))
    s.add_argument("--style", default="16bit", help=" | ".join(presets.PIXEL_STYLES))
    s.add_argument("--n", type=int, default=8)
    s.add_argument("--name")
    s.add_argument("--extra")
    s.add_argument("--engines", help="p. ej. zimage,flux,sdxl,rd (por defecto: todos los exportados)")
    px_opts(s)
    s.set_defaults(fn=cmd_pixel)

    s = sp.add_parser("pixelize", help="convierte imágenes cualesquiera en pixel art real")
    s.add_argument("images", nargs="+")
    s.add_argument("--out")
    px_opts(s)
    s.set_defaults(fn=cmd_pixelize)

    s = sp.add_parser("sprites3d", help="modelo 3D (animado) -> spritesheet pixel art + SpriteFrames")
    s.add_argument("model")
    s.add_argument("--name")
    s.add_argument("--dirs", type=int, default=8, choices=[1, 4, 8])
    s.add_argument("--size", type=int, default=48, help="píxeles del frame final")
    s.add_argument("--render", type=int, default=384, help="resolución de render antes de reducir")
    s.add_argument("--elev", type=float, default=30)
    s.add_argument("--step", type=int, default=2)
    s.add_argument("--max-frames", type=int, default=16)
    s.add_argument("--actions", nargs="*")
    s.add_argument("--colors", type=int, default=16)
    s.add_argument("--palette")
    s.add_argument("--outline", default="141018")
    s.add_argument("--fps", type=float, default=10)
    s.add_argument("--lit", action="store_true", help="iluminación con volumen en vez de plana")
    s.set_defaults(fn=cmd_sprites3d)

    s = sp.add_parser("rig", help="rig automático (Make-It-Animatable / UniRig en ComfyUI)")
    s.add_argument("mesh")
    s.add_argument("--name")
    s.add_argument("--workflow", default="rig_mia")
    s.set_defaults(fn=cmd_rig)

    s = sp.add_parser("animate", help="aplica tu biblioteca de animaciones Mixamo al personaje")
    s.add_argument("rigged")
    s.add_argument("--anims", help="carpeta con FBX (por defecto [animations] library)")
    s.add_argument("--name")
    s.add_argument("--in-place", action="store_true", help="quita el avance de la cadera")
    s.add_argument("--fps", type=int, default=30)
    s.set_defaults(fn=cmd_animate)

    s = sp.add_parser("character", help="malla -> limpia -> rig -> animaciones, de una vez")
    s.add_argument("mesh")
    s.add_argument("--preset", default="character", choices=list(presets.MESH_PRESETS))
    s.add_argument("--height", type=float, default=1.75)
    s.add_argument("--tris", type=int)
    s.add_argument("--name")
    s.add_argument("--rig-workflow", default="rig_mia")
    s.add_argument("--anims")
    s.add_argument("--in-place", action="store_true")
    s.set_defaults(fn=cmd_character)

    s = sp.add_parser("aseprite", help="frames <-> .aseprite (con etiquetas por animación)")
    s.add_argument("source", help="carpeta de frames, o archivo .aseprite para volver a frames")
    s.add_argument("--out")
    s.add_argument("--sheet", action="store_true", help="al volver, genera spritesheet + .tres")
    s.add_argument("--fps", type=float, default=10)
    s.set_defaults(fn=cmd_aseprite)

    s = sp.add_parser("sheet", help="carpeta de frames -> spritesheet + .tres")
    s.add_argument("frames")
    s.add_argument("--out")
    s.add_argument("--fps", type=float, default=8)
    s.add_argument("--res", help="ruta res:// del PNG dentro de Godot")
    s.set_defaults(fn=cmd_sheet)

    s = sp.add_parser("godot", help="copia assets al proyecto de Godot")
    s.add_argument("files", nargs="+")
    s.add_argument("--kind", choices=["models", "sprites", "textures"])
    s.add_argument("--name")
    s.set_defaults(fn=cmd_godot)
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    cfg = load(a.config)
    try:
        rc = a.fn(cfg, a)
        return rc if isinstance(rc, int) else 0
    except (comfy.ComfyError, blender.BlenderError, aseprite.AsepriteError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
