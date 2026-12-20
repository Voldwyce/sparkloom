"""Sparkloom: línea de comandos. Ejecuta `python -m sparkloom --help`."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import tomllib
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image

from . import aseprite, audio, fallos, herramientas, blender, cards, catalog, ccgs, comfy, engines, newgame, webplay, notes, playtest, publish, trailer, godot, materials, pixel, presets, review, sheet, tileset, training
from .config import list_profiles, load


# ----------------------------------------------------------------- helpers
SEP = "-"        # "_" con [project] naming = "snake" (Godot/CCGS), "" con "pascal" (Unity/Unreal)
NAMING = "kebab"
USED_WF: set[str] = set()   # workflows usados en esta ejecución (para créditos y procedencia)


def slugify(text: str, maxlen: int = 40) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    if NAMING == "pascal":
        return "".join(w[:1].upper() + w[1:] for w in re.split(r"[^a-zA-Z0-9]+", t) if w)[:maxlen] or "Asset"
    t = re.sub(r"[^a-zA-Z0-9]+", SEP, t.lower()).strip(SEP)
    return t[:maxlen].strip(SEP) or "asset"


def workdir(cfg, name: str) -> Path:
    d = cfg.out_dir / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def log(d: Path, step: str, data: dict):
    with open(d / "sparkloom_log.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "step": step, **data},
                            ensure_ascii=False, default=str) + "\n")


def say(data: dict):
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def comfy_client(cfg) -> comfy.Comfy:
    return comfy.Comfy(cfg.get("comfy", "url"), cfg.get("comfy", "output_dir") or None,
                       int(cfg.get("comfy", "timeout_s")))


def parse_color(s: str | None):
    if not s or str(s).lower() == "none":
        return None
    h = str(s).lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def next_index(folder: Path, prefix: str, ext: str) -> int:
    nums = [int(m.group(1)) for p in folder.glob(f"{prefix}_*{ext}")
            if (m := re.search(rf"{re.escape(prefix)}_(\d+)", p.stem))]
    return max(nums, default=-1) + 1


def opt(cfg, a, key: str, section: str, default=None):
    """Argumento de la línea de comandos > perfil/sparkloom.toml > valor por defecto."""
    v = getattr(a, key, None)
    if v is not None:
        return v
    v = cfg.get(section, key)
    return default if v in (None, "") else v


def px_settings(cfg, a) -> dict:
    return {"size": int(opt(cfg, a, "size", "pixel", 32)), "cell": getattr(a, "cell", None) or "auto",
            "colors": int(opt(cfg, a, "colors", "pixel", 16)), "palette": opt(cfg, a, "palette", "pixel", "") or None,
            "outline": opt(cfg, a, "outline", "pixel", "141018"), "canvas": getattr(a, "canvas", None),
            "orphans": not getattr(a, "keep_orphans", False)}


def lora_for(cfg):
    name = cfg.get("style", "lora")
    return (name, float(cfg.get("style", "lora_strength") or 0.8)) if name else None


def with_trigger(cfg, prompt: str) -> str:
    trig = cfg.get("style", "lora_trigger")
    return f"{trig}, {prompt}" if trig and cfg.get("style", "lora") else prompt


def run_wf(cfg, c, name: str, dest: Path, exts, prefix: str, **patch) -> list[Path]:
    wf = comfy.load_workflow(cfg.workflow(name))
    USED_WF.add(name)
    patch.setdefault("lora", lora_for(cfg))
    if "prompt" in patch:
        patch["prompt"] = with_trigger(cfg, patch["prompt"])
    start = next_index(dest, prefix, exts[0])
    out = []
    for g in c.run(comfy.patch(wf, **patch), dest, exts):
        target = dest / f"{prefix}_{start + len(out):02d}{g.suffix}"
        g.replace(target)
        out.append(target)
    return out


# ------------------------------------------------------------- 3D: pasos
def gen_concepts(cfg, desc, kind, style, n, name, extra=None, refs: list | None = None) -> dict:
    d = workdir(cfg, name) / "concept"
    d.mkdir(exist_ok=True)
    extras = ", ".join(x for x in (cfg.get("style", "concept"), extra) if x)
    prompt = presets.concept_prompt(desc, kind, style, extras)
    c = comfy_client(cfg)
    files = []
    if refs:  # referencia(s) + texto: modelo de edición
        if not cfg.has_workflow("edit"):
            raise SystemExit("Para usar --ref hace falta workflows/edit_api.json (mira workflows/README.md)")
        ups = [c.upload_image(Path(r)) for r in refs]
        extra_imgs = {"SPARKLOOM_IMAGE_2": ups[1]} if len(ups) > 1 else None
        for _ in range(n):
            files += run_wf(cfg, c, "edit", d, (".png", ".jpg", ".webp"), "concept",
                            image=ups[0], images=extra_imgs, prompt=prompt)
    else:
        for _ in range(n):
            files += run_wf(cfg, c, "concept", d, (".png", ".jpg", ".webp"), "concept",
                            prompt=prompt,
                            **({"negative": presets.CAPTURA_NEGATIVE, "width": 1344, "height": 768}
                               if kind == "captura" else {"negative": presets.CONCEPT_NEGATIVE}))
    ranked = pixel.rank(files)
    contact = pixel.contact_sheet([p for p, _ in ranked], d / "_contact.png", cols=4, cell=320)
    res = {"name": name, "kind": kind, "desc": desc, "prompt": prompt, "ranking": [(str(p), s["score"]) for p, s in ranked],
           "best": str(ranked[0][0]), "contact_sheet": str(contact)}
    log(d.parent, "concept", res)
    return res


def gen_refine(cfg, image: Path, instruction: str, name: str, n: int = 3) -> dict:
    """Refinado iterativo: "igual pero con capucha", "más oxidado"... sobre un concepto."""
    if not cfg.has_workflow("edit"):
        raise SystemExit("Falta workflows/edit_api.json (mira workflows/README.md)")
    d = workdir(cfg, name) / "concept"
    d.mkdir(exist_ok=True)
    c = comfy_client(cfg)
    up = c.upload_image(image)
    prompt = (f"{instruction}. Keep everything else identical: same design, colors, proportions, "
              "framing and plain background")
    files = []
    for _ in range(n):
        files += run_wf(cfg, c, "edit", d, (".png", ".jpg", ".webp"), "concept", image=up, prompt=prompt)
    contact = pixel.contact_sheet([image, *files], d / "_refine.png", cols=4, cell=320)
    res = {"name": name, "base": str(image), "instruction": instruction, "images": [str(f) for f in files],
           "contact_sheet": str(contact), "next": "elige con make3d --pick N (índice de concept_NN)"}
    log(d.parent, "refine", res)
    return res


def gen_views(cfg, image: Path, kind: str, name: str) -> dict:
    if not cfg.has_workflow("edit"):
        raise SystemExit("Falta workflows/edit_api.json (mira workflows/README.md)")
    d = workdir(cfg, name) / "concept" / "views"
    d.mkdir(parents=True, exist_ok=True)
    c = comfy_client(cfg)
    up = c.upload_image(image)
    out = {}
    for view in ("side", "back"):
        got = run_wf(cfg, c, "edit", d, (".png", ".jpg", ".webp"), view,
                     image=up, prompt=presets.view_prompt(kind, view))
        out[view] = str(got[0])
    shutil.copy2(image, d / f"front{image.suffix}")
    out["front"] = str(d / f"front{image.suffix}")
    out["contact_sheet"] = str(pixel.contact_sheet([Path(out[v]) for v in ("front", "side", "back")],
                                                   d / "_contact.png", cols=3, cell=320))
    log(d.parent.parent, "views", out)
    return out


def gen_mesh(cfg, image: Path, name: str, n: int = 1, views: dict | None = None,
             motor: str | None = None) -> list[Path]:
    motor = motor or cfg.get("comfy", "motor_3d") or "pixal3d"
    d = workdir(cfg, name) / "raw"
    d.mkdir(exist_ok=True)
    c = comfy_client(cfg)
    up = c.upload_image(image)
    use_mv = bool(views) and cfg.has_workflow("trellis2_mv")
    files = []
    for _ in range(n):
        if use_mv:
            imgs = {"SPARKLOOM_IMAGE_SIDE": c.upload_image(Path(views["side"])),
                    "SPARKLOOM_IMAGE_BACK": c.upload_image(Path(views["back"]))}
            files += run_wf(cfg, c, "trellis2_mv", d, (".glb", ".gltf", ".obj", ".ply"), "raw",
                            image=up, images=imgs, motor_3d=motor)
        else:
            files += run_wf(cfg, c, "trellis2", d, (".glb", ".gltf", ".obj", ".ply"), "raw", image=up,
                            motor_3d=motor)
    log(d.parent, "model3d", {"image": str(image), "multiview": use_mv, "motor": motor,
                              "meshes": [str(f) for f in files]})
    return files


def lamina_cerca(vistas: list[Path], out: Path) -> Path:
    """Lámina de las vistas de cerca (grandes: 3 por fila a 640 px) para revisar manchas, costuras y zonas negras."""
    return pixel.contact_sheet(vistas, out, cols=3, cell=640, checker=False)


def cmd_revisar(cfg, a):
    """Vistas de cerca de un modelo ya hecho, para revisarlo a la distancia del jugador."""
    src = Path(a.modelo)
    if src.is_dir():
        hit = sorted(src.glob("*.glb")) + sorted(src.glob("*.gltf"))
        if not hit:
            raise SystemExit(f"No hay ningún .glb/.gltf en {src}")
        src = hit[0]
    nombre = a.nombre or src.stem
    out = Path(a.out) if a.out else src.parent / "preview"
    r = blender.run(cfg.get("blender", "exe"), "vistas_cerca.py",
                    {"input": str(src.resolve()), "out_dir": str(out.resolve()), "name": nombre, "size": a.size})
    vistas = [Path(x) for x in r["vistas_cerca"]]
    say({"modelo": str(src), "vistas": [str(v) for v in vistas], "lamina": str(lamina_cerca(vistas, out / "_cerca.png")),
         "siguiente": "mírala con Read: manchas, costuras, zonas negras o estiradas. Si hay alguna: "
                      "`sparkloom fix-texture <modelo> --view <vista> --box x0 y0 x1 y1` (vistas front/34/side/back) "
                      "o retexturizar con `sparkloom meshy retextura` (cuesta créditos: confirma antes)"})


def cmd_qa(cfg, a):
    """Control de calidad con números (qa_check de blender-skills): z-fighting, piezas sueltas, normales, UV, pesos..."""
    src = Path(a.modelo)
    if src.is_dir():
        hit = sorted(src.glob("*.glb")) + sorted(src.glob("*.gltf")) + sorted(src.glob("*.fbx"))
        if not hit:
            raise SystemExit(f"No hay ningún modelo en {src}")
        src = hit[0]
    out_dir = src.parent / "qa"
    r = blender.run(cfg.get("blender", "exe"), "qa_asset.py",
                    {"input": str(src.resolve()), "perfil": a.perfil, "max_tris": a.max_tris,
                     "out_dir": str(out_dir.resolve())})
    res = {"modelo": str(src), "ok": r["ok"], "errores": r["qa"].get("errors", []), "avisos": r["qa"].get("warnings", [])}
    if r.get("vistas"):
        res["marcas"] = r.get("marcas", {})
        res["hoja"] = str(pixel.contact_sheet([Path(v) for v in r["vistas"] + r.get("cerca", [])], out_dir / "_qa.png",
                                              cols=4, cell=420))
        res["siguiente"] = ("mira la hoja con Read: rojo = caras que se pisan (parpadean), naranja = caras pegadas espalda "
                            "con espalda (sobran), amarillo = piezas sueltas; arregla lo real (skill blender-asset-qa)")
    else:
        res["siguiente"] = "si hay errores, arréglalos (skill blender-asset-qa) y repite; luego `sparkloom vistas-cerca` para mirarlo"
    say(res)


def process(cfg, mesh: Path, name: str, preset: str, over: dict, preview: bool = True) -> dict:
    p = dict(presets.MESH_PRESETS[preset])
    p.update({k: v for k, v in over.items() if v is not None})
    d = workdir(cfg, name)
    out = d / f"{name}.glb"
    args = {"input": str(Path(mesh).resolve()), "output": str(out), "name": name,
            "preview": preview, "preview_dir": str(d / "preview"),
            "qremeshify_path": cfg.get("blender", "qremeshify") or str(herramientas.qremeshify_dir()), **p}
    qr_limit = int(cfg.get("blender", "qremeshify_timeout") or 600)
    if p.get("retopo") in ("auto", "qremeshify"):
        try:  # QRemeshify a veces no termina con algunas mallas (patas finas, colas): con límite de tiempo
            res = blender.run(cfg.get("blender", "exe"), "process_mesh.py", args, timeout=qr_limit)
        except subprocess.TimeoutExpired:
            res = blender.run(cfg.get("blender", "exe"), "process_mesh.py", {**args, "retopo": "decimate"})
            res.setdefault("avisos", []).append(
                f"QRemeshify no terminó en {qr_limit} s: retopología por simplificación (triángulos)")
    else:
        res = blender.run(cfg.get("blender", "exe"), "process_mesh.py", args)
    if res.get("previews"):
        res["contact_sheet"] = str(pixel.contact_sheet([Path(x) for x in res["previews"]],
                                                       d / "preview" / "_contact.png", cols=5, cell=320,
                                                       checker=False))
        cerca = [Path(x) for x in res.get("previews_cerca") or []]
        if cerca:   # revisión de cerca: mírala con Read antes de dar el modelo por bueno
            res["cerca"] = str(lamina_cerca(cerca, d / "preview" / "_cerca.png"))
    res["preset"] = preset
    log(d, "process", res)
    return res


def rig(cfg, mesh: Path, name: str, workflow: str) -> list[Path]:
    if not cfg.has_workflow(workflow):
        raise SystemExit(f"Falta el workflow {workflow} (mira workflows/README.md)")
    d = workdir(cfg, name) / "rig"
    d.mkdir(exist_ok=True)
    c = comfy_client(cfg)
    sub = cfg.get("comfy", "mesh_subfolder") or "3d"
    fixed = None  # nodos que eligen la malla de un desplegable fijado al arrancar ComfyUI (UniRig): nombre fijo
    wf_json = comfy.load_workflow(cfg.workflow(workflow))
    for nid in comfy.find(wf_json, "SPARKLOOM_MESH"):
        node = wf_json[nid]
        key = next((k for k in comfy.MESH_KEYS if isinstance(node["inputs"].get(k), str)), None)
        opts = c.combo_options(node["class_type"], key) if key else None
        if opts is not None:
            fixed = f"sparkloom_rig{mesh.suffix.lower()}"
            if f"{sub}/{fixed}" not in opts:
                c.upload_image(mesh, subfolder=sub, name=fixed)
                raise SystemExit(f"El nodo {node['class_type']} solo acepta mallas que ya estaban al arrancar ComfyUI. "
                                 f"He dejado {sub}/{fixed}: reinicia ComfyUI una vez y repite (después ya no hace falta).")
    up = c.upload_image(mesh, subfolder=sub, name=fixed)
    inp = cfg.get("comfy", "input_dir") or (str(Path(cfg.get("comfy", "output_dir")).parent / "input")
                                            if cfg.get("comfy", "output_dir") else "")
    mesh_abs = str(Path(inp) / up) if inp and (Path(inp) / up).is_file() else None
    got = run_wf(cfg, c, workflow, d, (".fbx", ".glb", ".gltf"), f"{name}_rig", mesh=up, mesh_abs=mesh_abs)
    ajustes = {}
    out = []
    for g in got:  # pies en el suelo y la altura de la malla de entrada (MIA y UniRig centran y reescalan)
        if g.suffix.lower() not in (".glb", ".fbx"):
            out.append(g)
            continue
        dst = g.with_suffix(".glb")  # un FBX (UniRig) sale también en GLB, listo para el motor
        try:
            ajustes[g.name] = blender.run(cfg.get("blender", "exe"), "fit_rig.py",
                                          {"input": str(g), "output": str(dst), "ref": str(mesh.resolve())})
            out.append(dst)
        except blender.BlenderError as e:
            ajustes[g.name] = f"sin ajustar: {str(e)[:200]}"
            out.append(g)
        if dst != g and g not in out:
            out.append(g)
    log(d.parent, "rig", {"engine": workflow, "rigged": [str(g) for g in out], "ajuste": ajustes})
    return out


def animate(cfg, rigged: Path, name: str, anims: str | None, in_place=False, fps=30) -> dict:
    lib = Path(anims or cfg.get("animations", "library") or "")
    if not lib.is_dir():
        raise SystemExit("Indica --anims o [animations] library en sparkloom.toml (carpeta con FBX de Mixamo)")
    d = workdir(cfg, name)
    out = d / f"{name}_animated.glb"
    res = blender.run(cfg.get("blender", "exe"), "apply_animations.py",
                      {"input": str(rigged.resolve()), "anims_dir": str(lib.resolve()),
                       "output": str(out), "in_place": in_place, "fps": fps})
    log(d, "animate", res)
    return res


def resolve_preset(cfg, kind: str, style: str, preset: str | None) -> str:
    return preset or presets.preset_for(kind, style, cfg.get("kinds", default={}))


def parts_for(glb: Path) -> list[str]:
    """Nombres de las mallas de un GLB procesado (para el material PSX), leídos de su sparkloom_log."""
    log_f = glb.parent / "sparkloom_log.jsonl"
    if not log_f.is_file() or "_animated" in glb.stem:
        return []
    for line in reversed(log_f.read_text(encoding="utf-8").splitlines()):
        rec = json.loads(line)
        if rec.get("step") == "process" and Path(rec.get("output", "")).name == glb.name:
            return rec.get("parts") or []
    return []


def engine_id(cfg) -> str:
    return engines.get(cfg.get("project", "engine")).id


def install(cfg, files: list[Path], kind_dir: str, name: str, extra: dict | None = None) -> list[str]:
    """Deja los archivos en el proyecto del juego, en el formato de su motor."""
    proj = cfg.get("godot", "project")
    if not proj:
        raise SystemExit("Configura [godot] project (carpeta del proyecto) en el perfil, o usa `sparkloom link`")
    eid = engine_id(cfg)
    subdir = cfg.get("godot", "assets_subdir").strip("/")
    if eid != "godot":
        def convert(src, dest, colliders, target):
            return blender.run(cfg.get("blender", "exe"), "convert_model.py",
                               {"input": str(Path(src).resolve()), "output": str(Path(dest).resolve()),
                                "colliders": colliders, "target": target})

        def transcode(src, dest):
            audio.write(Path(dest), audio.read(Path(src)))
        def web_model(glb: Path) -> dict:
            from . import aaa
            tmp = glb.with_name(glb.stem + "_opt.glb")
            lods = tuple(float(x) for x in str(cfg.get("web", "lods") or "").split(",") if x.strip())
            r = aaa.web_model(glb, tmp, lods=lods, textures=cfg.get("web", "textures") or "auto",
                              max_texture=int(cfg.get("web", "max_texture") or 2048))
            if r.get("ok"):
                tmp.replace(glb)
                for x in r["lods"]:  # los LOD salen como <modelo>_opt_lodNN: se renombran
                    p = Path(x["archivo"])
                    newp = p.with_name(p.name.replace("_opt_lod", "_lod"))
                    p.replace(newp)
                    x["archivo"] = str(newp)
            return r
        res = engines.install(Path(proj), subdir, kind_dir, name, files, eid, convert, transcode,
                              ppu=int(cfg.get("pixel", "size") or 32), extra=extra,
                              web_model=web_model if cfg.get("web", "optimize_models") not in (False, "false", 0) else None)
        out = res["copiados"]
    else:
        psx = bool(cfg.get("godot", "psx"))
        nodes = [n for f in files if f.suffix.lower() in (".glb", ".gltf") for n in parts_for(f)] if psx else None
        out = godot.install(Path(proj), subdir, kind_dir, name, files, psx_nodes=nodes or None)
    root = cfg.get("ccgs", "root")
    if root:  # CCGS pide una línea de procedencia por archivo de assets/
        models = [m["modelo"] for m in publish.models_in([cfg.workflow(w) for w in sorted(USED_WF)])]
        ccgs.add_provenance(Path(root), [Path(f) for f in out if not str(f).endswith((".import", ".meta"))
                                         and not str(f).endswith("sparkloom_manifest.json") and "/_sparkloom/" not in
                                         Path(f).as_posix()],
                            "Sparkloom (ComfyUI + Blender, local)", models)
    return out


def pick_variant(cfg, name: str, results: list[dict], concept: Path) -> dict:
    """Varias mallas: se queda la que más se parece al concepto y la deja como <name>.glb."""
    scored = []
    for r in results:
        prev = [Path(p) for p in r.get("previews", []) if not p.endswith("_wire.png")]
        scored.append((pixel.best_match(prev, concept)["score"] if prev else 0.0, r))
    scored.sort(key=lambda t: -t[0])
    best = scored[0][1]
    d = workdir(cfg, name)
    src = Path(best["output"])
    shutil.copy2(src, d / f"{name}.glb")
    for f in src.parent.glob("*.png"):
        shutil.copy2(f, d / f.name)
    if (src.parent / "preview").is_dir():
        shutil.copytree(src.parent / "preview", d / "preview", dirs_exist_ok=True)
        for f in (d / "preview").glob(f"{src.stem}_*.png"):
            f.replace(f.with_name(f.name.replace(src.stem, name, 1)))
    chosen = {**best, "output": str(d / f"{name}.glb"), "variant": src.stem,
              "similarity": [(r["output"], round(sc, 3)) for sc, r in scored]}
    log(d, "process", chosen)
    return chosen


def make_model(cfg, *, desc=None, image=None, name=None, kind="prop", style=None, preset=None, n=4,
               pick=None, auto=False, views=False, variants=1, height=None, tris=None, extra=None,
               do_rig=False, anims=None, to_godot=False, part_names=None, refs=None, over=None,
               install_kind="models", install_name=None) -> dict:
    style = style or cfg.get("style", "concept_style") or "hd"
    name = name or slugify(desc or Path(image).stem)
    res: dict = {"name": name, "kind": kind}
    if not image:
        cdir = workdir(cfg, name) / "concept"
        existing = sorted(cdir.glob("concept_*.png")) if cdir.is_dir() else []
        if pick is not None and existing:
            image = existing[pick]
        else:
            con = gen_concepts(cfg, desc, kind, style, n, name, extra, refs)
            res["concept"] = con
            if not auto:
                res["next"] = "Elige un concepto (mira _contact.png) y repite con --pick N, o usa --auto"
                return res
            image = Path(con["best"])
    image = Path(image)
    res["image"] = str(image)
    v = gen_views(cfg, image, kind, name) if views else None
    if v:
        res["views"] = v
    meshes = gen_mesh(cfg, image, name, variants, v)
    preset = resolve_preset(cfg, kind, style, preset)
    res["preset"] = preset
    results = []
    for i, m in enumerate(meshes):
        nm = name if len(meshes) == 1 else f"{name}_v{i}"
        results.append(process(cfg, m, nm, preset, {"height": height, "tris": tris, "part_names": part_names,
                                                     **(over or {})}))
    res["results"] = results
    if len(results) > 1:
        res["chosen"] = pick_variant(cfg, name, results, image)
        final = Path(res["chosen"]["output"])
    else:
        final = Path(results[0]["output"])
    if do_rig and kind in presets.RIG_WORKFLOW and not cfg.has_workflow(presets.RIG_WORKFLOW[kind]):
        res["rig"] = f"omitido: falta el workflow {presets.RIG_WORKFLOW[kind]}"
    elif do_rig and kind in presets.RIG_WORKFLOW:
        rigged = rig(cfg, final, name, presets.RIG_WORKFLOW[kind])
        res["rig"] = [str(r) for r in rigged]
        if kind == "character" and (anims or cfg.get("animations", "library")):
            rfile = next((r for r in rigged if r.suffix.lower() == ".fbx"), rigged[0])
            an = animate(cfg, rfile, name, anims)
            res["animate"] = an
            final = Path(an["output"])
    res["final"] = str(final)
    if to_godot:
        res["godot"] = install(cfg, [final], install_kind, install_name or name)
    return res


# ---------------------------------------------------------- pixel: pasos
def pixel_engines(cfg, requested: str | None) -> list[str]:
    wfs = cfg.get("workflows", default={})
    names = [n.strip() for n in requested.split(",")] if requested else \
        [n for n in wfs if n.startswith("pixel_") and cfg.has_workflow(n)]
    names = [n if n.startswith("pixel_") else f"pixel_{n}" for n in names]
    if not names:
        raise SystemExit("No hay workflows de pixel art exportados (mira workflows/README.md)")
    return names


def pixelize_paths(paths, out_dir: Path, ps: dict, palette=None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "x8").mkdir(exist_ok=True)
    pal = palette if palette is not None else (pixel.load_palette(ps["palette"]) if ps["palette"] else None)
    outs = []
    for p in paths:
        img, _info = pixel.pixelize(Image.open(p), size=ps["size"], cell=ps["cell"], colors=ps["colors"],
                                    palette=pal, outline=parse_color(ps["outline"]),
                                    canvas=ps["canvas"], orphans=ps["orphans"])
        o = out_dir / f"{Path(p).stem}.png"
        img.save(o)
        pixel.upscale(img, 8).save(out_dir / "x8" / o.name)
        outs.append(o)
    return outs


def gen_pixel(cfg, desc, name, view, style, n, engines, ps, extra=None) -> dict:
    d = workdir(cfg, name)
    raw = d / "raw"
    raw.mkdir(exist_ok=True)
    style = style or cfg.get("style", "pixel_style") or "16bit"
    extras = ", ".join(x for x in (cfg.get("style", "pixel"), extra) if x)
    prompt = presets.pixel_prompt(desc, view, style, extras)
    c = comfy_client(cfg)
    files, per_engine = [], {}
    elegidos = pixel_engines(cfg, engines)
    if not engines:  # por defecto solo los motores cuyo modelo tiene ComfyUI (Retro Diffusion es de pago, aparte)
        sin_modelo = {e: f for e in elegidos if (f := c.modelos_que_faltan(comfy.load_workflow(cfg.workflow(e))))}
        elegidos = [e for e in elegidos if e not in sin_modelo] or elegidos
        if sin_modelo:
            log(d, "pixel_motores_sin_modelo", {e: f for e, f in sin_modelo.items()})
    for eng in elegidos:
        short = eng.removeprefix("pixel_")
        made = []
        for _ in range(n):
            made += run_wf(cfg, c, eng, raw, (".png", ".webp", ".jpg"), short,
                           prompt=prompt, negative=presets.PIXEL_NEGATIVE)
        per_engine[short] = len(made)
        files += made
    outs = pixelize_paths(files, d / "px", ps)
    ranked = pixel.rank(outs)
    contact = pixel.contact_sheet([p for p, _ in ranked], d / "px" / "_contact.png", cols=4, cell=256)
    res = {"name": name, "kind": "icon" if view == "icon" else "sprite", "desc": desc, "prompt": prompt,
           "engines": per_engine,
           "ranking": [(str(p), s["score"]) for p, s in ranked], "best": str(ranked[0][0]),
           "contact_sheet": str(contact)}
    log(d, "pixel", res)
    return res


# ---------------------------------------------------------------- comandos
def cmd_doctor(cfg, a):
    rep = {"config": str(cfg.path) if cfg.path else "sin sparkloom.toml (valores por defecto)",
           "perfil": cfg.profile or "ninguno", "perfiles_disponibles": list_profiles()}
    ok = True
    try:
        st = comfy_client(cfg).ping()
        dev = st.get("devices", [{}])[0]
        rep["comfyui"] = f"OK ({dev.get('name', '?')}, VRAM {round(dev.get('vram_total', 0) / 2**30, 1)} GB)"
        rep["comfyui_modo"] = comfy.modo_arranque(st)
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
        rep["blender_addons"] = blender.run(cfg.get("blender", "exe"), "check_addons.py", {})
    except blender.BlenderError as e:
        rep["blender"] = f"NO: {e}"
        ok = False
    try:
        rep["aseprite"] = f"OK ({aseprite.find_exe(cfg.get('aseprite', 'exe'))})"
    except aseprite.AsepriteError as e:
        rep["aseprite"] = f"opcional: {e}"
    need = {}  # nodos propios (comfy_nodes/) que piden los workflows exportados
    for name in cfg.get("workflows", default={}):
        if cfg.has_workflow(name):
            try:
                for n in comfy.load_workflow(cfg.workflow(name)).values():
                    if str(n.get("class_type", "")).startswith("Sparkloom"):
                        need.setdefault(n["class_type"], set()).add(name)
            except comfy.ComfyError:
                pass
    if need and not str(rep.get("comfyui", "")).startswith("NO"):
        cl = comfy_client(cfg)
        falta = sorted({w for ct, ws in need.items() if not cl.has_node(ct) for w in ws})
        rep["nodos_sparkloom"] = ("OK" if not falta else
                                  f"NO: sparkloom herramienta nodos y reinicia ComfyUI (los piden: {', '.join(falta)})")
        ok &= not falta
    rep["spritecast"] = ("OK (dibuja con workflows/spritecast_api.json)" if herramientas.spritecast_installed()
                         else "opcional: sparkloom herramienta spritecast")
    from . import patchgg  # noqa: PLC0415
    from . import oido, opuscar  # noqa: PLC0415
    rep["earshot"] = oido.sistema_ok()
    rep["lemo_opuscar"] = ("OK (sparkloom motion estilos)" if opuscar.instalado()
                           else "opcional: sparkloom herramienta opuscar (estilos de película para motion)")
    rep["trompe"] = ("OK (sparkloom nivel)" if patchgg.trompe_installed() else "opcional: sparkloom herramienta trompe")
    rep["anymove"] = ("OK (sparkloom anymove)" if patchgg.anymove_installed()
                      else "opcional: sparkloom herramienta anymove")
    rep["qremeshify"] = ("OK (retopología en quads gratis)" if herramientas.qremeshify_installed()
                         else "opcional: sparkloom herramienta qremeshify")
    from . import addons as _addons, pago as _pago  # noqa: PLC0415
    rep["servicios_pago"] = {s: ("clave puesta" if _pago.configurado(s) else f"sin clave ({v['env']})")
                             for s, v in _pago.SERVICIOS.items()}
    rep["generadores_blender"] = len(_addons.blends_instalados()) or "ninguno: sparkloom addons instalar <carpeta>"
    from . import fuentes as _fuentes  # noqa: PLC0415
    import os as _os  # noqa: PLC0415
    rep["bibliotecas_gratis"] = {"polyhaven": "sin clave", "ambientcg": "sin clave",
                                 **{f: ("clave puesta" if _os.environ.get(v) else f"sin clave ({v}, opcional)")
                                    for f, v in _fuentes.CLAVES.items()}}
    rep["rokoko"] = "OK (sparkloom retarget)" if herramientas.rokoko_installed() else "opcional: sparkloom herramienta rokoko"
    lib = cfg.get("animations", "library")
    rep["animaciones"] = (f"OK, {len(list(Path(lib).glob('*.fbx')))} FBX" if lib and Path(lib).is_dir()
                          else "opcional: sin biblioteca Mixamo configurada")
    gp = cfg.get("godot", "project")
    rep["godot"] = ("OK" if gp and (Path(gp) / "project.godot").is_file()
                    else "sin configurar (opcional)" if not gp else f"NO: no hay project.godot en {gp}")
    rep["ffmpeg"] = (f"OK ({shutil.which('ffmpeg')})" if shutil.which("ffmpeg")
                     else "opcional: hace falta para sonido y tráilers (winget install Gyan.FFmpeg)")
    gexe = cfg.get("godot", "exe") or "godot"
    rep["godot_exe"] = (f"OK ({shutil.which(gexe) or gexe})" if shutil.which(gexe) or Path(gexe).is_file()
                        else "opcional: pon la ruta de Godot en [godot] exe para playtest y grabar")
    rep["sonido"] = {w: cfg.has_workflow(w) for w in ("audio_sfx", "audio_ambience", "audio_music", "audio_voice")}
    rep["3d_alto_nivel"] = {
        "hdri": cfg.has_workflow("hdri"), "splat": cfg.has_workflow("splat"),
        "node_gltf_transform": "OK" if shutil.which("npx") or shutil.which("gltf-transform")
        else "opcional: instala Node.js para optimizar modelos web (meshopt, LODs)",
        "ktx2": "OK" if shutil.which("ktx") or shutil.which("toktx")
        else "opcional: KTX-Software (comando ktx) para texturas KTX2 en web; sin él, WebP"}
    from . import estudiar as _est, nanobanana as _nb  # noqa: PLC0415
    rep["universal_modder"] = ("OK (sparkloom estudiar)" if _est.um_instalado()
                               else "opcional: sparkloom herramienta universal-modder (estudiar juegos ajenos)")
    rep["gdre"] = "OK" if _est.gdre_exe() else "opcional: sparkloom herramienta gdre (estudiar juegos de Godot)"
    rep["estudiar_xnb_unity_il2cpp"] = {
        "stardewxnbhack": "OK" if _est.xnbhack_exe() else "opcional: sparkloom herramienta stardewxnbhack",
        "unitypy": "OK" if _est.unitypy_instalado() else "opcional: sparkloom herramienta unitypy",
        "il2cppdumper": "OK" if _est.il2cppdumper_exe() else "opcional: sparkloom herramienta il2cppdumper"}
    rep["mpfb"] = ("OK (sparkloom personaje base)" if (herramientas.EXTERNOS / "mpfb2").is_dir()
                   else "opcional: sparkloom herramienta mpfb (personajes MakeHuman con ropa intercambiable)")
    rep["antigravity"] = ("OK (sparkloom nanobanana)" if _nb.agy_exe()
                          else "opcional: instala la CLI de Antigravity (agy) para Nano Banana 3 con tu cuenta")
    rep["listo"] = ok
    if getattr(a, "falta", False):   # solo lo que falta, con la orden para ponerlo
        say({"listo": ok, **doctor_falta(rep)})
        return 0 if ok else 1
    say(rep)
    return 0 if ok else 1


# Claves del informe que no son «cosas que faltan» aunque su valor lo parezca.
_DOCTOR_INFORMATIVO = {"listo", "perfil", "addons_necesarios", "comfyui_modo"}


def doctor_falta(rep: dict) -> dict:
    """Del informe de `doctor`, solo lo que falta: lo imprescindible (NO: ...) separado de lo opcional."""
    qr_ok = str(rep.get("qremeshify", "")).startswith("OK")   # se carga desde externos/, no como extensión

    def plano(d, pref=""):
        for k, v in d.items():
            if k in _DOCTOR_INFORMATIVO:
                continue
            if isinstance(v, dict):
                yield from plano(v, f"{pref}{k}.")
            elif v is False:
                if k == "qremeshify_extension" and qr_ok:
                    continue
                yield f"{pref}{k}", ("opcional, de pago (no hace falta: se usa QRemeshify)"
                                     if k == "quad_remesher_operador" else "opcional, no exportado/configurado")
            elif isinstance(v, str) and v.lower().startswith(("no:", "opcional", "sin clave (", "ninguno")):
                yield f"{pref}{k}", v

    todo = dict(plano(rep))
    return {"imprescindible": {k: v for k, v in todo.items() if v.lower().startswith("no:")},
            "opcional": {k: v for k, v in todo.items() if not v.lower().startswith("no:")}}


def cmd_concept(cfg, a):
    say(gen_concepts(cfg, a.desc, a.kind, a.style or cfg.get("style", "concept_style"), a.n,
                     a.name or slugify(a.desc), a.extra, a.ref))


def cmd_views(cfg, a):
    img = Path(a.image)
    say(gen_views(cfg, img, a.kind, a.name or slugify(img.stem)))


def cmd_model3d(cfg, a):
    img = Path(a.image)
    name = a.name or slugify(img.stem)
    views = None
    if a.side and a.back:
        views = {"side": a.side, "back": a.back}
    files = gen_mesh(cfg, img, name, a.n, views, getattr(a, "motor", None))
    say({"name": name, "meshes": [str(f) for f in files]})


def cmd_process(cfg, a):
    name = a.name or slugify(Path(a.mesh).stem)
    preset = resolve_preset(cfg, a.kind, cfg.get("style", "concept_style") or "hd", a.preset)
    over = {"tris": a.tris, "tex": a.tex, "height": a.height, "retopo": a.retopo, "psx_tex": a.psx_tex,
            "collision": a.collision, "origin": a.origin,
            "keep_parts": True if a.parts else None, "part_names": a.part_names}
    say(process(cfg, Path(a.mesh), name, preset, over, preview=not a.no_preview))


def cmd_make3d(cfg, a):
    say(make_model(cfg, desc=a.desc, image=a.image, name=a.name, kind=a.kind, style=a.style,
                   preset=a.preset, n=a.n, pick=a.pick, auto=a.auto, views=a.views, variants=a.variants,
                   height=a.height, tris=a.tris, extra=a.extra, do_rig=a.rig, anims=a.anims,
                   to_godot=a.godot, part_names=a.part_names, refs=a.ref))


def cmd_rig(cfg, a):
    mesh = Path(a.mesh)
    name = a.name or slugify(mesh.stem)
    wf = a.workflow or presets.RIG_WORKFLOW.get(a.kind, "rig_mia")
    say({"name": name, "engine": wf, "rigged": [str(r) for r in rig(cfg, mesh, name, wf)]})


def cmd_animate(cfg, a):
    rigged = Path(a.rigged)
    say(animate(cfg, rigged, a.name or slugify(rigged.stem.replace("_rig", "")), a.anims, a.in_place, a.fps))


def cmd_character(cfg, a):
    """Personaje o criatura completos desde una malla en bruto: limpia -> rig -> animaciones."""
    name = a.name or slugify(Path(a.mesh).stem)
    preset = resolve_preset(cfg, a.kind, cfg.get("style", "concept_style") or "hd", a.preset)
    proc = process(cfg, Path(a.mesh), name, preset, {"height": a.height, "tris": a.tris})
    rigged = rig(cfg, Path(proc["output"]), name, a.rig_workflow or presets.RIG_WORKFLOW[a.kind])
    res = {"name": name, "process": proc, "rig": [str(r) for r in rigged]}
    if a.kind == "character" and (a.anims or cfg.get("animations", "library")):
        rfile = next((r for r in rigged if r.suffix.lower() == ".fbx"), rigged[0])
        res["animate"] = animate(cfg, rfile, name, a.anims, a.in_place)
    say(res)


def cmd_pixel(cfg, a):
    ps = px_settings(cfg, a)
    say(gen_pixel(cfg, a.desc, a.name or slugify(a.desc), a.view, a.style, a.n, a.engines, ps, a.extra))


def cmd_pixelize(cfg, a):
    paths = [Path(p) for p in a.images]
    out = Path(a.out) if a.out else paths[0].parent / "px"
    outs = pixelize_paths(paths, out, px_settings(cfg, a))
    ranked = pixel.rank(outs)
    contact = pixel.contact_sheet([p for p, _ in ranked], out / "_contact.png", cols=4, cell=256)
    say({"ranking": [(str(p), s["score"]) for p, s in ranked], "contact_sheet": str(contact)})


def cmd_icons(cfg, a):
    ps = px_settings(cfg, a)
    ps["outline"] = ps["outline"] if a.outline is None else a.outline
    pal = pixel.load_palette(ps["palette"]) if ps["palette"] else None
    made = []
    for desc in a.descs:
        name = slugify(desc)
        r = gen_pixel(cfg, desc, name, "icon", a.style, a.n, a.engines, {**ps, "size": max(8, a.size - 6)})
        best = Image.open(r["best"])
        icon = pixel.icon_plate(best, a.size, pal, "none" if a.no_plate else "plate")
        out = workdir(cfg, name) / f"{name}_icon.png"
        icon.save(out)
        pixel.upscale(icon, 8).save(out.with_name(out.stem + "_x8.png"))
        made.append(out)
    contact = pixel.contact_sheet(made, cfg.out_dir / "_iconos.png", cols=6, cell=128)
    say({"icons": [str(m) for m in made], "contact_sheet": str(contact)})


def cmd_sprites3d(cfg, a):
    name = a.name or slugify(Path(a.model).stem)
    d = workdir(cfg, name)
    raw = d / "render"
    if raw.exists():
        shutil.rmtree(raw)
    cam_name = a.camera or ("iso" if (a.iso or cfg.get("sprites", "iso")) else cfg.get("sprites", "camera"))
    cam = presets.camera(cam_name)
    normals = a.normals or bool(cfg.get("sprites", "normals"))
    elev = a.elev if a.elev is not None else (cfg.get("sprites", "elev") if not cam_name and cfg.get("sprites", "elev")
                                              is not None else cam["elev"])
    dirs = a.dirs or cam["dirs"]
    views = None
    if dirs not in (1, 2, 4, 8):  # giro: N vistas repartidas en 360°
        views = {f"g{round(i * 360 / dirs):03d}": i * 360 / dirs for i in range(dirs)}
    size = int(opt(cfg, a, "size", "pixel", 48))
    cell = max(1, a.render // size)
    rnd = blender.run(cfg.get("blender", "exe"), "render_sprites.py",
                      {"input": str(Path(a.model).resolve()), "out_dir": str(raw), "dirs": dirs, "views": views,
                       "size": size * cell, "elev": elev, "step": a.step, "yaw": cam["yaw"],
                       "max_frames": a.max_frames if not views else 1, "actions": a.actions or [],
                       "flat": not a.lit, "normals": normals})
    frames = sorted(f for f in raw.rglob("*.png") if not f.parent.name.endswith("__n"))
    small = {f: pixel.binarize_alpha(pixel.downscale_cells(Image.open(f), cell)) for f in frames}
    pal = pixel.paleta_sprites(list(small.values()), opt(cfg, a, "palette", "pixel", ""),
                               int(opt(cfg, a, "colors", "pixel", 16)))
    frames_dir, normals_dir = d / "frames", d / "frames_n"
    for fd in (frames_dir, normals_dir):
        if fd.exists():
            shutil.rmtree(fd)
    color = parse_color(opt(cfg, a, "outline", "pixel", "141018"))
    for f, im in small.items():
        out_im = pixel.map_to_palette(im, pal) if pal is not None else im   # --colors 0: colores tal cual
        out_im = pixel.add_outline(out_im, color, do_trim=False) if color else out_im
        target = frames_dir / f.parent.name / f.name
        target.parent.mkdir(parents=True, exist_ok=True)
        out_im.save(target)
        nf = f.parent.with_name(f.parent.name + "__n") / f.name
        if normals and nf.is_file():
            n = np.array(pixel.downscale_cells(Image.open(nf).convert("RGBA"), cell).convert("RGBA"))
            if color:
                n = np.pad(n, ((1, 1), (1, 1), (0, 0)))
            alpha = np.array(out_im)[..., 3]
            flat = (n[..., 3] == 0) & (alpha > 0)
            n[flat] = [128, 128, 255, 255]
            n[..., 3] = alpha
            nt = normals_dir / f.parent.name / f.name
            nt.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(n, "RGBA").save(nt)
    res_path = None
    if cfg.get("godot", "project"):
        res_path = "res://" + "/".join([cfg.get("godot", "assets_subdir").strip("/"), "sprites",
                                         name, f"{name}_sheet.png"])
    sh = sheet.build(frames_dir, d / f"{name}_sheet.png", fps=a.fps, res_path=res_path,
                     normals_dir=normals_dir if normals else None)
    preview = d / f"{name}_sheet_x4.png"
    pixel.upscale(Image.open(sh["png"]), 4).save(preview)
    res = {"name": name, "camara": cam_name or "tresquartos", "elev": elev, "render": rnd, "palette": ["%02x%02x%02x" % tuple(c) for c in pal] if pal is not None else [],
           "sheet": sh, "preview_x4": str(preview)}
    if normals and sh.get("normals_png"):
        pn = d / f"{name}_sheet_n_x4.png"
        pixel.upscale(Image.open(sh["normals_png"]), 4).save(pn)
        res["normals_preview_x4"] = str(pn)
    log(d, "sprites3d", res)
    say(res)


def cmd_tileset(cfg, a):
    name = a.name or slugify(a.terrain)
    d = workdir(cfg, name)
    tile = int(a.tile or opt(cfg, a, "size", "pixel", 16))
    colors = int(a.colors or 8)
    texs = []
    for desc, given in ((a.terrain, a.image_a), (a.on, a.image_b)):
        if given:
            texs.append(Image.open(given))
            continue
        c = comfy_client(cfg)
        eng = pixel_engines(cfg, a.engines)[0]
        style = cfg.get("style", "pixel_style") or "16bit"
        got = run_wf(cfg, c, eng, d / "raw", (".png", ".webp", ".jpg"), slugify(desc)[:20],
                     prompt=presets.pixel_prompt(desc, "tile", style, cfg.get("style", "pixel") or ""),
                     negative=presets.PIXEL_NEGATIVE)
        texs.append(Image.open(got[0]))
    palette_spec = opt(cfg, a, "palette", "pixel", "")
    pal = pixel.load_palette(palette_spec) if palette_spec else None
    ta = tileset.texture_from_image(texs[0], tile, colors, pal)
    tb = tileset.texture_from_image(texs[1], tile, colors, pal)
    res_path = None
    if cfg.get("godot", "project"):
        res_path = "res://" + "/".join([cfg.get("godot", "assets_subdir").strip("/"), "tilesets", name,
                                         f"{name}.png"])
    res = tileset.build(ta, tb, tile, d / f"{name}.png", name, res_path)
    res.update({"desc": f"{a.terrain} on {a.on}", "kind": "tileset"})
    log(d, "tileset", res)
    say(res)


def cmd_cards(cfg, a):
    deck = a.deck or cfg.get("cards", "deck") or "spanish"
    name = a.name or f"baraja-{deck}"
    d = workdir(cfg, name)
    art = Path(a.art) if a.art else d / "art"
    art.mkdir(parents=True, exist_ok=True)
    w = int(a.width or cfg.get("cards", "width") or 64)
    h = int(a.height or cfg.get("cards", "height") or 96)
    generated = {}
    if a.generate:
        ps = px_settings(cfg, a)
        for fname, prompt in cards.missing_art(deck, art).items():
            is_icon = "_" not in Path(fname).stem
            view = "icon" if is_icon else "card"
            size = max(10, w // 5) if is_icon else max(24, min(w - 12, h - 18))
            r = gen_pixel(cfg, prompt, f"{name}-{Path(fname).stem}", view, a.style, a.n, a.engines,
                          {**ps, "size": size})
            shutil.copy2(r["best"], art / fname)
            generated[fname] = r["contact_sheet"]
    res = cards.build(deck, art, d / "cartas", w, h, a.with_8_9)
    res["generated"] = generated
    res["missing"] = list(cards.missing_art(deck, art))
    log(d, "cards", res)
    say(res)


def cmd_refine(cfg, a):
    img = Path(a.image)
    name = a.name or (img.parent.parent.name if img.parent.name == "concept" else slugify(img.stem))
    say(gen_refine(cfg, img, a.instruction, name, a.n))


def cmd_kit(cfg, a):
    """Kit modular: piezas a medida de rejilla que encajan sin rendijas + MeshLibrary para GridMap."""
    name = a.name or slugify(a.desc)
    style = a.style or cfg.get("style", "concept_style") or "hd"
    pieces = a.pieces or list(presets.DEFAULT_KIT)
    out, thumbs = {}, []
    for piece in pieces:
        if piece not in presets.KIT_PIECES:
            raise SystemExit(f"Pieza desconocida: {piece}. Opciones: {', '.join(presets.KIT_PIECES)}")
        pdesc, dims_fn = presets.KIT_PIECES[piece]
        dims = [round(x, 3) for x in dims_fn(a.grid, a.height, a.thickness)]
        pname = f"{name}{SEP}{piece}"
        try:
            r = make_model(cfg, desc=f"{pdesc}, {a.desc}", name=pname, kind="module", style=style,
                           n=a.n, auto=True, variants=a.variants, height=dims[2],
                           over={"fit_dims": dims, "snap": True},
                           to_godot=a.godot, install_kind="kits", install_name=name)
            out[piece] = {"glb": r.get("final"), "dims": dims}
            thumbs.append(cfg.out_dir / pname / "preview" / f"{pname}_34.png")
        except (Exception, SystemExit) as e:  # noqa: BLE001
            out[piece] = {"error": str(e)[:300]}
    res = {"kit": name, "grid_m": a.grid, "height_m": a.height, "pieces": out}
    thumbs = [t for t in thumbs if t.is_file()]
    if thumbs:
        res["contact_sheet"] = str(pixel.contact_sheet(thumbs, cfg.out_dir / f"_kit_{name}.png", cols=4, cell=256))
    if a.godot and cfg.get("godot", "project") and engine_id(cfg) == "godot":
        res["meshlibrary_script"] = godot.install_kit_script(Path(cfg.get("godot", "project")),
                                                             cfg.get("godot", "assets_subdir").strip("/"), name)
        res["nota"] = "En Godot abre sparkloom_meshlibrary.gd y pulsa File > Run: crea el MeshLibrary para GridMap."
    say(res)


def cmd_material(cfg, a):
    name = a.name or slugify(a.desc)
    d = workdir(cfg, name)
    style = cfg.get("style", "concept_style") or "hd"
    wf_name = None
    if a.image:
        src = Path(a.image)
    else:
        c = comfy_client(cfg)
        wf_name = "textura" if cfg.has_workflow("textura") else "concept"  # textura: repetible sin mezclar bordes
        got = run_wf(cfg, c, wf_name, d / "raw", (".png", ".jpg", ".webp"), "tex",
                     prompt=presets.material_prompt(a.desc, style, cfg.get("style", "concept") or ""),
                     negative="object, perspective, horizon, shadow, text, watermark, border, frame")
        src = got[0]
    psx = a.psx_size if a.psx_size is not None else (128 if style == "psx" else 0)
    res_base = None
    if cfg.get("godot", "project"):
        res_base = "res://" + "/".join([cfg.get("godot", "assets_subdir").strip("/"), "materials", name])
    res = materials.build(Image.open(src), d, name, a.size, psx, a.normal_strength, a.roughness,
                          a.metallic, res_base, a.uv_scale, a.relieve or 0.0)
    if a.relieve and not res["relieve"]:
        res["aviso"] = "perfil PSX: sin relieve (ese estilo quiere texturas planas)"
    res["seam_ratio_origen"] = round(pixel.seam_ratio(Image.open(src)), 2)
    res["mosaico"] = ("del modelo (workflow textura)" if not a.image and wf_name == "textura"
                      else "mezcla de bordes" if res["seam_ratio_origen"] >= 1.6 else "ya era repetible")
    res.update({"desc": a.desc, "kind": "material"})
    if a.godot:
        res["godot"] = install(cfg, [Path(res["material"]), Path(res["albedo"]), Path(res["normal"]),
                                     Path(res["roughness"])] + ([Path(res["height"])] if res["relieve"] else []),
                               "materials", name)
    log(d, "material", res)
    say(res)


def cmd_train_style(cfg, a):
    name = a.name or f"{cfg.profile or 'sparkloom'}-estilo"
    trigger = a.trigger or cfg.get("style", "lora_trigger") or f"{name.replace('-', '')} style"
    d = cfg.out_dir / "_lora" / name
    if a.images:
        items = [(p, training.describe(p.parent.parent) or p.stem.replace("_", " "))
                 for p in sorted(Path(a.images).glob("*.png"))]
    else:
        items = training.collect_from_review(cfg.out_dir, review.load(cfg.out_dir))
    ds = training.build_dataset(items, d / "dataset", trigger)
    res = {"name": name, "trigger": trigger, **ds}
    if not ds["ok"]:
        res["aviso"] = (f"Solo hay {ds['images']} imágenes; hacen falta al menos {training.MIN_IMAGES} "
                        "(aprueba más en `sparkloom galeria` o usa --images).")
        say(res)
        return 1
    tk = cfg.get("training", "ai_toolkit")
    if not tk:
        res["siguiente"] = "Instala ai-toolkit (github.com/ostris/ai-toolkit) y pon su carpeta en [training] ai_toolkit"
        say(res)
        return 0
    tk = Path(tk)
    example = Path(cfg.get("training", "example")) if cfg.get("training", "example") else         training.find_example(tk, cfg.get("training", "base_model"))
    conf = training.make_config(example, d / f"{name}.yaml", name, d / "dataset", trigger,
                                int(a.steps or cfg.get("training", "steps")), int(cfg.get("training", "rank")),
                                d / "output")
    res.update({"config": str(conf), "basado_en": str(example)})
    if a.run:
        code = training.run(tk, conf)
        lora = training.latest_lora(d / "output", name)
        res["entrenamiento"] = "ok" if code == 0 and lora else f"falló (código {code})"
        if lora:
            res["lora"] = str(lora)
            dest_dir = cfg.get("training", "comfy_loras_dir")
            if dest_dir:
                shutil.copy2(lora, Path(dest_dir) / f"{name}.safetensors")
                res["copiado_a_comfyui"] = str(Path(dest_dir) / f"{name}.safetensors")
            res["siguiente"] = (f'En el perfil: [style] lora = "{name}.safetensors", lora_trigger = "{trigger}". '
                                "Y en tus workflows, un LoraLoader titulado SPARKLOOM_LORA.")
    else:
        res["siguiente"] = "Revisa el YAML y lanza con --run (2.000 pasos ≈ 1-2 h en una GPU de 16 GB)"
    say(res)


def cmd_review(cfg, a):
    if a.pending:
        say(review.pending(cfg.out_dir))
        return
    review.serve(cfg.out_dir, a.port or int(cfg.get("review", "port")), cfg.profile)


def inpaint_crop_box(mask: np.ndarray, size: tuple[int, int], context: float = 3.0, min_side: int = 128):
    """Cuadrado alrededor de la máscara con contexto (context x su lado mayor), dentro de la imagen."""
    ys, xs = np.nonzero(mask)
    w, h = size
    side = int(min(max(min_side, max(np.ptp(xs) + 1, np.ptp(ys) + 1) * context), w, h))
    cx, cy = (xs.min() + xs.max()) // 2, (ys.min() + ys.max()) // 2
    x0 = int(min(max(0, cx - side // 2), w - side))
    y0 = int(min(max(0, cy - side // 2), h - side))
    return x0, y0, x0 + side, y0 + side


def ai_inpaint_crop(cfg, base: Image.Image, mask: np.ndarray, work: Path, img_name: str, prompt: str,
                    res: int = 1024) -> Image.Image:
    """Inpaint con IA de una zona pequeña de un atlas: recorta alrededor de la zona, rellena el fondo negro del atlas
    con los colores vecinos (el modelo copiaría el negro), lo amplía a `res`, pinta y lo devuelve a su sitio."""
    box = inpaint_crop_box(mask, base.size)
    crop = base.crop(box).convert("RGBA")
    cm = mask[box[1]:box[3], box[0]:box[2]]
    rgb = np.array(crop)[..., :3].astype(int)
    empty = (rgb.sum(axis=2) < 12) | (np.array(crop)[..., 3] < 8)  # fuera de las islas UV
    filled = pixel.inpaint_diffuse(crop, (empty | cm), iters=250) if (empty | cm).any() else crop
    big = filled.convert("RGB").resize((res, res), Image.LANCZOS)
    big_mask = Image.fromarray((cm * 255).astype(np.uint8)).resize((res, res), Image.NEAREST)
    p_img, p_mask = work / f"{img_name}_recorte.png", work / f"{img_name}_recorte_mask.png"
    big.save(p_img)
    Image.merge("RGB", (big_mask,) * 3).save(p_mask)
    c = comfy_client(cfg)
    got = run_wf(cfg, c, "inpaint", work, (".png", ".jpg", ".webp"), f"{img_name}_ia", image=c.upload_image(p_img),
                 images={"SPARKLOOM_MASK": c.upload_image(p_mask)}, prompt=prompt)
    small = Image.open(got[0]).convert("RGBA").resize(crop.size, Image.LANCZOS)
    patch = base.convert("RGBA").copy()
    patch.paste(small, box[:2])
    return patch


def fix_texture(cfg, glb: Path, view: str, box: list[float], hint: str = "", method: str = "auto") -> dict:
    """Retoca la textura en la zona marcada (caja 0-1 sobre la vista de la revisión)."""
    d = glb.resolve().parent  # rutas absolutas: Blender en Windows no resuelve las relativas como Python
    name = glb.stem
    work = d / "_fix" / time.strftime("%Y%m%d-%H%M%S")
    work.mkdir(parents=True, exist_ok=True)
    exe = cfg.get("blender", "exe")
    mk = blender.run(exe, "fix_texture.py", {"mode": "mask", "input": str(glb.resolve()), "out_dir": str(work),
                                             "view": view, "box": box})
    use_ai = method == "ia" or (method == "auto" and cfg.has_workflow("inpaint"))
    desc = hint or (catalog._first_prompt(d / "sparkloom_log.jsonl")[0] if (d / "sparkloom_log.jsonl").is_file() else "")
    fixed, how = {}, {}
    for img_name, info in mk["images"].items():
        base = Image.open(info["albedo"]).convert("RGBA")
        mask = np.array(Image.open(info["mask"]).convert("L")) > 127
        if use_ai:
            patch = ai_inpaint_crop(cfg, base, mask, work, img_name,
                                    f"seamless continuous texture detail of {desc or 'the surrounding surface'}, "
                                    "matching colors and pattern of the surrounding area, no seams")
            how[img_name] = "ia (ComfyUI inpaint)"
        else:
            patch = pixel.inpaint_diffuse(base, mask)
            how[img_name] = "local (difusión desde el borde)"
        out = pixel.composite_masked(base, patch, mask)
        p = work / f"{img_name}_fixed.png"
        out.save(p)
        fixed[img_name] = str(p)
    backup = d / f"{name}.orig.glb"
    if not backup.exists():
        shutil.copy2(glb, backup)
    res = blender.run(exe, "fix_texture.py", {"mode": "apply", "input": str(glb.resolve()), "output": str(glb.resolve()),
                                              "images": fixed, "preview_dir": str(d / "preview"), "name": name})
    for img_name, p in fixed.items():  # texturas sueltas (las usa el material PSX en Godot)
        loose = d / f"{img_name}.png"
        if loose.is_file():
            Image.open(p).convert("RGB").resize(Image.open(loose).size, Image.NEAREST).save(loose)
    prev = [Path(x) for x in res.get("previews", [])]
    result = {"glb": str(glb), "copia_original": str(backup), "metodo": how,
              "zona": {k: v["coverage"] for k, v in mk["images"].items()}, "trabajo": str(work)}
    if prev:
        result["contact_sheet"] = str(pixel.contact_sheet(prev, d / "preview" / "_contact.png", cols=5, cell=320,
                                                          checker=False))
    log(d, "fix_texture", result)
    return result


def cmd_fix_texture(cfg, a):
    glb = Path(a.asset)
    if glb.is_dir():
        glb = glb / f"{glb.name}.glb"
    if not glb.is_file():
        raise SystemExit(f"No encuentro {glb}")
    say(fix_texture(cfg, glb, a.view, a.box, a.hint or "", a.method))


def root_out(cfg) -> Path:
    return cfg.resolve(cfg.get("out_dir"))


def cmd_catalog(cfg, a):
    say(catalog.build(root_out(cfg)))


def cmd_find(cfg, a):
    res = catalog.search(root_out(cfg), " ".join(a.query), a.kind, a.top, a.only_ok)
    thumbs = [Path(r["thumb"]) for r in res if r["thumb"]]
    out = {"resultados": [{k: r[k] for k in ("id", "kind", "desc", "estado", "score", "final")} for r in res]}
    if thumbs:
        out["contact_sheet"] = str(pixel.contact_sheet(thumbs, root_out(cfg) / "_busqueda.png", cols=4, cell=256))
    say(out)


def cmd_reuse(cfg, a):
    """Trae un asset de otro juego al perfil actual (copia o reprocesa con el estilo de este juego)."""
    it = catalog.find(root_out(cfg), a.asset)
    if not it:
        raise SystemExit(f"No encuentro '{a.asset}' en el catálogo (prueba `sparkloom find ...`)")
    src = Path(it["path"])
    name = a.name or it["name"]
    dest = cfg.out_dir / name
    if dest.resolve() == src.resolve():
        raise SystemExit("Ese asset ya es de este perfil")
    res = {"origen": it["id"], "destino": str(dest)}
    raw = sorted((src / "raw").glob("raw_*.glb")) if (src / "raw").is_dir() else []
    if a.reprocess and raw:
        kind = it["kind"] if it["kind"] in presets.KINDS else "prop"
        preset = resolve_preset(cfg, kind, cfg.get("style", "concept_style") or "hd", None)
        shutil.copytree(src / "concept", dest / "concept", dirs_exist_ok=True) if (src / "concept").is_dir() else None
        r = process(cfg, raw[0], name, preset, {})
        res.update({"reprocesado_con": preset, "final": r["output"], "contact_sheet": r.get("contact_sheet")})
        final = Path(r["output"])
    else:
        shutil.copytree(src, dest, dirs_exist_ok=True)
        final = Path(review.best_final(dest)) if review.best_final(dest) else None
        res["final"] = str(final) if final else None
    log(dest, "reuse", res)
    if a.godot and final:
        kind_dir = "models" if final.suffix == ".glb" else "sprites"
        res["godot"] = install(cfg, [final], kind_dir, name)
    say(res)


def cmd_demo(cfg, a):
    proj = cfg.get("godot", "project")
    if not proj:
        raise SystemExit("Configura [godot] project en sparkloom.toml o en el perfil")
    if engine_id(cfg) != "godot":
        raise SystemExit("La escena de prueba es de Godot. En otros motores tienes sparkloom_manifest.json con todo "
                         "lo instalado y el ayudante de _sparkloom/ para cargarlo.")
    res = godot.demo_scene(Path(proj), cfg.get("godot", "assets_subdir").strip("/"),
                           psx_post=bool(a.psx or cfg.get("godot", "psx")))
    res["como_verla"] = ("Abre la escena en Godot y pulsa F6. Ratón para mirar, WASD/Q/E para moverte, "
                         "Shift rápido, P activa/desactiva el post-proceso PSX, Esc suelta el ratón.")
    say(res)


SELFTEST_HINTS = [
    ("No puedo conectar con ComfyUI", "Arranca ComfyUI y revisa [comfy] url en sparkloom.toml."),
    ("formato de interfaz", "Ese workflow está guardado con Save: vuelve a exportarlo con Workflow > Export (API)."),
    ("No existe", "Falta exportar ese workflow: mira workflows/README.md."),
    ("SPARKLOOM_PROMPT", "Pon el título SPARKLOOM_PROMPT al nodo de texto positivo y vuelve a exportar."),
    ("SPARKLOOM_MESH", "Pon el título SPARKLOOM_MESH al nodo que carga la malla y vuelve a exportar."),
    ("SPARKLOOM_MASK", "Pon el título SPARKLOOM_MASK al Load Image de la máscara en inpaint_api.json."),
    ("no encontré archivos", "El workflow no guarda nada o lo guarda fuera: añade SaveImage/SaveGLB o configura [comfy] output_dir."),
    ("out of memory", "Falta VRAM: cierra juegos/navegador con GPU o baja la resolución en el workflow."),
    ("No encuentro Blender", "Pon la ruta completa de blender.exe en [blender] exe."),
    ("No encuentro Aseprite", "Pon la ruta de Aseprite.exe en [aseprite] exe (opcional)."),
    ("project.godot", "Revisa [godot] project: debe ser la carpeta que contiene project.godot."),
    ("ComfyUI respondió 400", "Algún nodo del workflow tiene un error: ábrelo en ComfyUI y dale a Run para ver cuál."),
    ("Falta ffmpeg", "Instala ffmpeg (winget install Gyan.FFmpeg) y abre una terminal nueva."),
    ("No encuentro Godot", "Pon la ruta del ejecutable de Godot en [godot] exe."),
    ("SPARKLOOM_DURATION", "Pon el título SPARKLOOM_DURATION al nodo con los segundos del audio y vuelve a exportar."),
]


def hint_for(err: str) -> str:
    return next((h for k, h in SELFTEST_HINTS if k.lower() in err.lower()), "Mira el error completo arriba.")


def cmd_selftest(cfg, a):
    """Recorre cada pieza con un asset mínimo y dice qué funciona y cómo arreglar lo que no."""
    cfg.data["profile"] = "_selftest"
    out = cfg.out_dir
    steps, ctx = [], {}

    def step(name, fn, needs=(), optional=False):
        if any(n not in ctx for n in needs):
            steps.append({"paso": name, "estado": "saltado", "motivo": f"depende de: {', '.join(needs)}"})
            return
        t0 = time.time()
        try:
            r = fn()
            ctx[name] = r
            steps.append({"paso": name, "estado": "ok", "seg": round(time.time() - t0, 1)})
        except (Exception, SystemExit) as e:  # noqa: BLE001
            msg = str(e)[:400]
            steps.append({"paso": name, "estado": "opcional" if optional else "FALLO", "error": msg,
                          "arreglo": hint_for(msg)})

    ps = {"size": 32, "cell": "auto", "colors": 12, "palette": None, "outline": "141018", "canvas": None,
          "orphans": True}
    step("comfyui", lambda: comfy_client(cfg).ping())
    step("blender", lambda: blender.run(cfg.get("blender", "exe"), "check_addons.py", {}))
    step("concepto", lambda: gen_concepts(cfg, "small wooden crate", "prop", "hd", 1, "caja"), ("comfyui",))
    step("pixel", lambda: gen_pixel(cfg, "red potion bottle", "pocion", "icon", None, 1, None, ps), ("comfyui",))
    step("icono", lambda: pixel.icon_plate(Image.open(ctx["pixel"]["best"]), 24).save(out / "pocion_icon.png")
         or str(out / "pocion_icon.png"), ("pixel",))
    step("edicion", lambda: gen_refine(cfg, Path(ctx["concepto"]["best"]), "make it darker and older", "caja", 1),
         ("concepto",), optional=True)
    if not a.quick:
        step("malla_3d", lambda: gen_mesh(cfg, Path(ctx["concepto"]["best"]), "caja", 1), ("concepto",))
        step("procesado", lambda: process(cfg, ctx["malla_3d"][0], "caja", "prop", {"tris": 800, "tex": 512}),
             ("malla_3d", "blender"))
        step("pieza_kit", lambda: process(cfg, ctx["malla_3d"][0], "caja-modulo", "module",
                                          {"tris": 300, "tex": 256, "fit_dims": [2, 0.2, 3]}), ("malla_3d", "blender"))
        def quiet(fn):
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                return fn()
        step("sprites_3d", lambda: quiet(lambda: cmd_sprites3d(cfg, argparse.Namespace(
            model=ctx["procesado"]["output"], name="caja-sprites", dirs=4, size=32, render=256, elev=30, iso=False, camera=None,
            normals=True, step=2, max_frames=4, actions=None, colors=12, palette=None, outline=None, fps=8,
            lit=False))), ("procesado",))
        step("retoque_textura", lambda: fix_texture(cfg, Path(ctx["procesado"]["output"]), "34",
                                                    [0.4, 0.4, 0.6, 0.6], method="local"), ("procesado",),
             optional=True)
    step("material", lambda: materials.build(Image.open(ctx["concepto"]["best"]), out / "material", "prueba", 256),
         ("concepto",))
    step("tileset", lambda: tileset.build(tileset.texture_from_image(Image.open(ctx["concepto"]["best"]), 16, 6),
                                          tileset.texture_from_image(Image.open(ctx["pixel"]["best"]), 16, 6),
                                          16, out / "tileset" / "prueba.png"), ("concepto", "pixel"))
    step("aseprite", lambda: aseprite.pack(cfg.get("aseprite", "exe"), out / "caja-sprites" / "frames",
                                           out / "caja-sprites" / "frames.aseprite"), ("sprites_3d",), optional=True)
    step("revision_movil", lambda: review.pending(out))
    # Sonido y juego: opcionales (cada uno solo si está configurado)
    step("ffmpeg", audio.ffmpeg, optional=True)
    for wf, kind, prompt, secs in (("audio_sfx", "sfx", "wooden box dropped on the floor", 1.0),
                                   ("audio_music", "music", "short calm piano loop", 10.0)):
        if cfg.has_workflow(wf):
            step(f"sonido_{kind}", lambda wf=wf, kind=kind, prompt=prompt, secs=secs: gen_audio(
                cfg, kind, wf, prompt, f"prueba{SEP}{kind}", 1, secs, loop=kind == "music", sub="sonido"),
                ("comfyui", "ffmpeg"), optional=True)
    gexe = cfg.get("godot", "exe") or "godot"
    if cfg.get("godot", "project") and (shutil.which(gexe) or Path(gexe).is_file()):
        def smoke():
            r = playtest.run(gexe, Path(cfg.get("godot", "project")), playtest.load_scenario(None, None, 3),
                             out / "_playtest", timeout=120)
            if not r["ok"]:
                raise RuntimeError(f"el juego no pasó la prueba de humo: {(r['errores_motor'] or r['fallos'])[:3]}"
                                   f" (log: {r['log']})")
            return r
        step("playtest", smoke, optional=True)
    if cfg.get("godot", "project") and engine_id(cfg) != "godot":
        step("motor", lambda: install(cfg, [out / "pocion_icon.png"], "_selftest", "pocion"), ("pixel",))
    elif cfg.get("godot", "project"):
        def to_godot():
            done = []
            if "procesado" in ctx:
                done += install(cfg, [Path(ctx["procesado"]["output"])], "_selftest", "caja")
            done += install(cfg, [out / "pocion_icon.png"], "_selftest", "pocion")
            return godot.demo_scene(Path(cfg.get("godot", "project")), cfg.get("godot", "assets_subdir").strip("/"),
                                    psx_post=bool(cfg.get("godot", "psx")))
        step("godot", to_godot, ("pixel",))
    else:
        steps.append({"paso": "godot", "estado": "saltado", "motivo": "sin [godot] project"})
    ok = sum(1 for s_ in steps if s_["estado"] == "ok")
    fails = [s_ for s_ in steps if s_["estado"] == "FALLO"]
    report = {"ok": ok, "fallos": len(fails), "pasos": steps, "salida": str(out)}
    (out / "selftest.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    say(report)
    return 0 if not fails else 1


# ------------------------------------------------------------------ sonido
AUDIO_EXTS = (".flac", ".wav", ".ogg", ".mp3", ".opus")


def gen_audio(cfg, kind: str, workflow: str, prompt: str, name: str, n: int, seconds: float | None,
              loop: bool = False, lyrics: str | None = None, extra_fields: dict | None = None,
              out_names: list[str] | None = None, sub: str | None = None) -> dict:
    """Genera n audios con un workflow de ComfyUI y los deja listos (limpios, volumen, bucle)."""
    if not cfg.has_workflow(workflow):
        raise SystemExit(f"Falta workflows/{workflow}_api.json (mira workflows/README.md, sección Sonido)")
    d = workdir(cfg, name) if not sub else (cfg.out_dir / sub / name)
    d.mkdir(parents=True, exist_ok=True)
    raw = d / "raw"
    raw.mkdir(exist_ok=True)
    wf = comfy.load_workflow(cfg.workflow(workflow))
    have = comfy.markers(wf)
    fields = dict(extra_fields or {})
    if seconds and "SPARKLOOM_DURATION" in have:
        fields["SPARKLOOM_DURATION"] = float(seconds)
    if kind == "music":
        fields["SPARKLOOM_LYRICS"] = lyrics or "[instrumental]"
    c = comfy_client(cfg)
    files, results = [], []
    for i in range(n):
        # con efectos muy cortos el modelo a veces devuelve silencio: se repite la toma
        for intento in range(3):
            got = run_wf(cfg, c, workflow, raw, AUDIO_EXTS, "gen", prompt=prompt, fields=fields)
            if not audio.is_silent(audio.read(got[0])):
                break
        files.append(got[0])
    for i, f in enumerate(files):
        stem = out_names[i] if out_names else (name if n == 1 else f"{name}{SEP}{i + 1:02d}")
        dest = d / f"{stem}.ogg"
        info = audio.process(f, dest, kind, loop=loop, max_s=seconds * 1.5 if seconds else None)
        audio.waveform_png(audio.read(dest), d / f"{stem}_wave.png",
                           title=f"{stem} · {info['segundos']} s · {info['rms_db']} dB")
        results.append({"archivo": str(dest), **info})
    waves = [Path(r["archivo"]).with_name(Path(r["archivo"]).stem + "_wave.png") for r in results]
    contact = pixel.contact_sheet(waves, d / "_ondas.png", cols=2, cell=320, checker=False)
    res = {"name": name, "kind": kind, "desc": prompt, "workflow": workflow, "audios": results,
           "ondas": str(contact),
           "nota": "Claude no puede oírlo: la decisión final, en `review` (tiene reproductor) o escuchándolo."}
    log(d, f"audio_{kind}", res)
    return res


def install_audio(cfg, res: dict, kind_dir: str, randomizer: bool = False, loop: bool = False) -> list[str]:
    files = [Path(r["archivo"]) for r in res["audios"]]
    copied = install(cfg, files, kind_dir, res["name"],
                     extra={"bucle": loop, "variaciones": randomizer and len(files) > 1, "sonido": res["kind"]})
    if engine_id(cfg) != "godot":
        return copied
    proj = Path(cfg.get("godot", "project"))
    dest = proj / cfg.get("godot", "assets_subdir").strip("/") / kind_dir / res["name"]
    base = godot.res_path(proj, dest)
    if randomizer and len(files) > 1:
        t = dest / f"{res['name']}.tres"
        t.write_text(godot.audio_randomizer([f"{base}/{f.name}" for f in files]), encoding="utf-8")
        copied.append(str(t))
        if cfg.get("ccgs", "root"):
            ccgs.add_provenance(Path(cfg.get("ccgs", "root")), [t], "Sparkloom (recurso de Godot generado por código)", [])
    if loop:
        for f in files:
            imp = dest / f"{f.name}.import"
            imp.write_text(godot.loop_import(f"{base}/{f.name}"), encoding="utf-8")
            copied.append(str(imp))
    return copied


def cmd_sfx(cfg, a):
    name = a.name or slugify(a.desc)
    prompt = ", ".join(x for x in (a.desc, cfg.get("style", "audio") or "", "isolated sound effect, clean, no music")
                       if x)
    res = gen_audio(cfg, "ui" if a.ui else "sfx", "audio_sfx", prompt, name, a.n, a.seconds, sub="sonido")
    if getattr(a, "espacial", False):  # en 3D el motor posiciona el sonido: tiene que ser mono
        for r in res["audios"]:
            x = audio.read(Path(r["archivo"]))
            if x.ndim == 2:
                audio.write(Path(r["archivo"]), x.mean(1))
        res["mono"] = True
    if a.godot:
        res["godot"] = install_audio(cfg, res, "audio/sfx", randomizer=True)
        if getattr(a, "espacial", False) and engine_id(cfg) == "godot":
            proj = Path(cfg.get("godot", "project"))
            dest = proj / cfg.get("godot", "assets_subdir").strip("/") / "audio/sfx" / res["name"]
            base = godot.res_path(proj, dest)
            stream = f"{base}/{res['name']}.tres" if (dest / f"{res['name']}.tres").is_file() else \
                f"{base}/{Path(res['audios'][0]['archivo']).name}"
            t = dest / f"{res['name']}_3d.tscn"
            t.write_text(godot.audio_player_3d(res["name"], stream), encoding="utf-8")
            res["godot"].append(str(t))
    say(res)


def cmd_ambience(cfg, a):
    name = a.name or slugify(a.desc)
    wf = "audio_ambience" if cfg.has_workflow("audio_ambience") else "audio_sfx"
    prompt = f"{a.desc}, continuous ambient background soundscape, no music, steady"
    res = gen_audio(cfg, "ambience", wf, prompt, name, a.n, a.seconds, loop=True, sub="sonido")
    if a.godot:
        res["godot"] = install_audio(cfg, res, "audio/ambientes", loop=True)
    say(res)


def cmd_music(cfg, a):
    if getattr(a, "stinger", False):
        a.seconds, a.loop = min(a.seconds, 4.0), False
    name = a.name or slugify(a.desc)
    lyrics = Path(a.lyrics).read_text(encoding="utf-8") if a.lyrics and Path(a.lyrics).is_file() else a.lyrics
    prompt = ", ".join(x for x in (a.desc, cfg.get("style", "music") or "", "game soundtrack") if x)
    res = gen_audio(cfg, "music", "audio_music", prompt, name, a.n, a.seconds, loop=a.loop, lyrics=lyrics,
                    sub="sonido")
    if a.godot:
        res["godot"] = install_audio(cfg, res, "audio/musica", loop=a.loop)
    say(res)


def cast_dir(cfg) -> Path:
    d = cfg.out_dir / "_reparto"
    d.mkdir(parents=True, exist_ok=True)
    return d


def cmd_cast(cfg, a):
    """Reparto: una voz fija por personaje (descrita con texto o clonada de un audio tuyo)."""
    d = cast_dir(cfg)
    if a.list or not a.character:
        say({"reparto": [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))]})
        return
    who = slugify(a.character)
    rec = {"personaje": a.character, "id": who, "desc": a.desc or "", "idioma": a.lang, "ref": None}
    if a.ref:
        ref = d / f"{who}_ref.wav"
        audio.write(ref, audio.normalize(audio.trim_silence(audio.read(Path(a.ref))), -19))
        rec["ref"] = str(ref)
        if getattr(a, "ref_text", None):
            rec["ref_text"] = a.ref_text.strip()
        if getattr(a, "origen", None):
            rec["origen"] = a.origen
    elif a.desc:
        wf = comfy.load_workflow(cfg.workflow("audio_voice"))
        if "SPARKLOOM_VOICE_DESC" not in comfy.markers(wf):
            raise SystemExit("El workflow de voz no admite descripción (SPARKLOOM_VOICE_DESC): pasa --ref con un audio")
        sample = a.sample or ("Hola. Esta es mi voz. ¿Me oyes bien? Vamos, no tenemos toda la noche."
                              if a.lang == "es" else "Hello. This is my voice. Can you hear me? Come on.")
        r = gen_audio(cfg, "voice", "audio_voice", sample, f"{who}{SEP}muestra", 1, None,
                      extra_fields={"SPARKLOOM_VOICE_DESC": a.desc}, sub="_reparto")
        ref = d / f"{who}_ref.wav"
        audio.write(ref, audio.read(Path(r["audios"][0]["archivo"])))
        rec["ref"] = str(ref)
        rec["muestra"] = r["audios"][0]["archivo"]
    (d / f"{who}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
    say(rec)


def speak(cfg, who: str, text: str, line_id: str) -> dict:
    rec_f = cast_dir(cfg) / f"{slugify(who)}.json"
    if not rec_f.is_file():
        raise SystemExit(f"'{who}' no está en el reparto: `sparkloom cast \"{who}\" --desc ...` o --ref audio.wav")
    rec = json.loads(rec_f.read_text(encoding="utf-8"))
    wf = comfy.load_workflow(cfg.workflow("audio_voice"))
    have = comfy.markers(wf)
    fields = {}
    if rec.get("ref") and "SPARKLOOM_AUDIO" in have:
        c = comfy_client(cfg)
        fields["SPARKLOOM_AUDIO"] = c.upload_image(Path(rec["ref"]), subfolder="audio")
        if rec.get("ref_text"):
            fields["SPARKLOOM_REF_TEXT"] = rec["ref_text"]
    elif rec.get("desc") and "SPARKLOOM_VOICE_DESC" in have:
        fields["SPARKLOOM_VOICE_DESC"] = rec["desc"]
    else:
        raise SystemExit("El workflow de voz necesita SPARKLOOM_AUDIO (clonar) o SPARKLOOM_VOICE_DESC (describir)")
    return gen_audio(cfg, "voice", "audio_voice", text, rec["id"], 1, None, extra_fields=fields,
                     out_names=[line_id], sub="voces")


def cmd_voice(cfg, a):
    lines = []
    if a.script:
        spec = tomllib.loads(Path(a.script).read_text(encoding="utf-8"))
        lines = [(x["personaje"], x["texto"], x.get("id") or f"{slugify(x['personaje'])}{SEP}{i + 1:03d}")
                 for i, x in enumerate(spec.get("linea", []))]
    elif a.character and a.text:
        lines = [(a.character, a.text, a.id or slugify(a.text)[:30])]
    else:
        raise SystemExit("Usa: voice <personaje> \"texto\"  o  voice --script dialogos.toml")
    manifest_f = cfg.out_dir / "voces" / "dialogos.json"
    manifest = json.loads(manifest_f.read_text(encoding="utf-8")) if manifest_f.is_file() else {}
    out, errors = [], {}
    for who, text, lid in lines:
        try:
            r = speak(cfg, who, text, lid)
            info = r["audios"][0]
            from . import speech
            lips = speech.lipsync(Path(info["archivo"]), text, lang=cfg.get("project", "idioma") or "es")
            info["labios"] = str(Path(info["archivo"]).with_name(Path(info["archivo"]).stem + "_labios.json"))
            info["labios_metodo"] = lips["metodo"]
            manifest[lid] = {"personaje": who, "texto": text, "archivo": Path(info["archivo"]).name,
                             "labios": Path(info["labios"]).name,
                             "carpeta": slugify(who), "segundos": info["segundos"]}
            out.append({"id": lid, **info})
            if a.godot:
                install(cfg, [Path(info["archivo"]), Path(info["labios"])], "audio/voces", slugify(who))
        except (Exception, SystemExit) as e:  # noqa: BLE001
            errors[lid] = str(e)[:300]
    manifest_f.parent.mkdir(parents=True, exist_ok=True)
    manifest_f.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    if a.godot and cfg.get("godot", "project"):
        install(cfg, [manifest_f], "audio/voces", "_dialogos")
    say({"lineas": out, "errores": errors, "manifiesto": str(manifest_f)})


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
    say(sheet.build(frames, out, fps=a.fps, res_path=a.res, normals_dir=Path(a.normals) if a.normals else None))


def cmd_godot(cfg, a):
    copied = []
    for f in map(Path, a.files):
        kind = a.kind or ("models" if f.suffix.lower() in (".glb", ".gltf") else "sprites")
        name = a.name or slugify(re.sub(r"_(sheet|animated|icon)$", "", f.stem))
        copied += install(cfg, [f], kind, name)
    say({"copiado": copied, "nota": "Para pixel art: Project Settings > Rendering > Textures > "
         "Default Texture Filter = Nearest. Sprites con normales: asigna <nombre>_sheet_material.tres "
         "como material del AnimatedSprite2D."})


# ------------------------------------------------------------------- lotes
def cmd_batch(cfg, a):
    """Genera una lista entera de assets sin supervisión (p. ej. de noche) y deja un informe."""
    spec = tomllib.loads(Path(a.file).read_text(encoding="utf-8"))
    dflt = spec.get("defaults", {})
    stamp = time.strftime("%Y%m%d-%H%M%S")
    rep_dir = cfg.out_dir / "_lotes" / stamp
    rep_dir.mkdir(parents=True, exist_ok=True)
    report, thumbs = [], []

    def done_before(name, filename):
        return not a.force and (cfg.out_dir / name / filename).is_file()

    def item(kind_label, entry, fn):
        name = entry.get("name") or slugify(entry.get("desc") or entry.get("terrain") or kind_label)
        if a.only and name not in a.only:
            return
        t0 = time.time()
        USED_WF.clear()
        try:
            out = fn(name, {**dflt, **entry})
            report.append({"tipo": kind_label, "name": name, "ok": True, "seg": round(time.time() - t0), **out})
            if entry.get("asset_id") and cfg.get("ccgs", "root") and not out.get("saltado"):
                # generado y en el juego, pendiente de que lo apruebes: CCGS lo verá "In Progress"
                ccgs.set_status(Path(cfg.get("ccgs", "root")), entry["asset_id"], "In Progress")
            if out.get("thumb"):
                thumbs.append(Path(out["thumb"]))
        except (Exception, SystemExit) as e:  # noqa: BLE001 - un fallo no para el lote
            report.append({"tipo": kind_label, "name": name, "ok": False, "error": str(e)[:500]})
        (rep_dir / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str),
                                             encoding="utf-8")

    def do_model(name, e):
        if done_before(name, f"{name}.glb"):
            return {"saltado": "ya existía", "thumb": str(cfg.out_dir / name / "preview" / f"{name}_34.png")}
        r = make_model(cfg, desc=e["desc"], name=name, kind=e.get("kind", "prop"), style=e.get("style"),
                       preset=e.get("preset"), n=int(e.get("n", 4)), auto=True, views=bool(e.get("views")),
                       variants=int(e.get("variants", 2)), height=e.get("height"), tris=e.get("tris"),
                       extra=e.get("extra"), do_rig=bool(e.get("rig", e.get("kind") in ("character", "creature"))),
                       to_godot=bool(e.get("godot")), part_names=e.get("part_names"))
        return {"final": r.get("final"), "thumb": str(cfg.out_dir / name / "preview" / f"{name}_34.png")}

    def do_sprite(name, e, icon=False):
        target = f"{name}_icon.png" if icon else f"{name}.png"
        if done_before(name, target):
            return {"saltado": "ya existía", "thumb": str(cfg.out_dir / name / target)}
        ps = px_settings(cfg, argparse.Namespace(**{k: e.get(k) for k in ("size", "colors", "palette", "outline")}))
        size = int(e.get("size", ps["size"]))
        r = gen_pixel(cfg, e["desc"], name, "icon" if icon else e.get("view", "side"), e.get("style"),
                      int(e.get("n", 2)), e.get("engines"), {**ps, "size": max(8, size - 6) if icon else size})
        best = Image.open(r["best"])
        if icon:
            pal = pixel.load_palette(ps["palette"]) if ps["palette"] else None
            best = pixel.icon_plate(best, size, pal, e.get("plate", "plate"))
        out = cfg.out_dir / name / target
        best.save(out)
        if e.get("godot"):
            install(cfg, [out], "icons" if icon else "sprites", name)
        return {"final": str(out), "thumb": str(out)}

    def do_tileset(name, e):
        if done_before(name, f"{name}.png"):
            return {"saltado": "ya existía", "thumb": str(cfg.out_dir / name / f"{name}_preview.png")}
        ns = argparse.Namespace(terrain=e["terrain"], on=e.get("on", "plain ground"), name=name, tile=e.get("tile"),
                                colors=e.get("colors"), image_a=None, image_b=None, engines=e.get("engines"),
                                palette=e.get("palette"), size=None)
        cmd_tileset(cfg, ns)
        return {"final": str(cfg.out_dir / name / f"{name}.tres"),
                "thumb": str(cfg.out_dir / name / f"{name}_preview.png")}

    def do_cards(name, e):
        ns = argparse.Namespace(deck=e.get("deck"), name=e.get("name"), art=e.get("art"), width=e.get("width"),
                                height=e.get("height"), generate=e.get("generate", True), style=e.get("style"),
                                n=int(e.get("n", 2)), engines=e.get("engines"), with_8_9=bool(e.get("with_8_9")),
                                size=None, colors=None, palette=None, outline=None, cell=None, canvas=None,
                                keep_orphans=False)
        cmd_cards(cfg, ns)
        deck_name = e.get("name") or f"baraja-{e.get('deck') or cfg.get('cards', 'deck') or 'spanish'}"
        return {"thumb": str(cfg.out_dir / deck_name / "cartas" / "baraja_preview.png")}

    def do_audio(kind):
        def run(name, e):
            ogg = cfg.out_dir / "sonido" / name / (f"{name}.ogg" if int(e.get("n", 1)) == 1 else f"{name}{SEP}01.ogg")
            if done_before(f"sonido/{name}", ogg.name):
                return {"saltado": "ya existía", "thumb": str(ogg.parent / "_ondas.png")}
            desc = e["desc"]
            if kind == "sfx":
                res = gen_audio(cfg, "sfx", "audio_sfx", f"{desc}, isolated sound effect, clean, no music", name,
                                int(e.get("n", 4)), float(e.get("seconds", 2)), sub="sonido")
                if e.get("godot"):
                    install_audio(cfg, res, "audio/sfx", randomizer=True)
            elif kind == "ambience":
                wf = "audio_ambience" if cfg.has_workflow("audio_ambience") else "audio_sfx"
                res = gen_audio(cfg, "ambience", wf, f"{desc}, continuous ambient background soundscape, no music",
                                name, int(e.get("n", 1)), float(e.get("seconds", 30)), loop=True, sub="sonido")
                if e.get("godot"):
                    install_audio(cfg, res, "audio/ambientes", loop=True)
            else:
                loop = bool(e.get("loop"))
                res = gen_audio(cfg, "music", "audio_music", f"{desc}, game soundtrack", name, int(e.get("n", 1)),
                                float(e.get("seconds", 90)), loop=loop, lyrics=e.get("lyrics"), sub="sonido")
                if e.get("godot"):
                    install_audio(cfg, res, "audio/musica", loop=loop)
            return {"final": res["audios"][0]["archivo"], "thumb": res["ondas"],
                    "avisos": sorted({w for r in res["audios"] for w in r["avisos"]})}
        return run

    for e in spec.get("model", []):
        item("modelo", e, do_model)
    for e in spec.get("sprite", []):
        item("sprite", e, lambda n, x: do_sprite(n, x))
    for e in spec.get("icon", []):
        item("icono", e, lambda n, x: do_sprite(n, x, icon=True))
    for e in spec.get("tileset", []):
        item("tileset", e, do_tileset)
    for e in spec.get("cards", []):
        item("cartas", e, do_cards)
    for e in spec.get("sfx", []):
        item("efecto", {**e, "n": e.get("n", 4)}, do_audio("sfx"))
    for e in spec.get("ambience", []):
        item("ambiente", {**e, "n": e.get("n", 1)}, do_audio("ambience"))
    for e in spec.get("music", []):
        item("musica", {**e, "n": e.get("n", 1)}, do_audio("music"))

    thumbs = [t for t in thumbs if t.is_file()]
    sheet_path = pixel.contact_sheet(thumbs, rep_dir / "report.png", cols=5, cell=256) if thumbs else None
    ok = sum(1 for r in report if r["ok"])
    say({"lote": a.file, "ok": ok, "fallos": len(report) - ok, "informe": str(rep_dir / "report.json"),
         "hoja": str(sheet_path) if sheet_path else None,
         "errores": [{r["name"]: r["error"]} for r in report if not r["ok"]]})


# ------------------------------------------------------------------ playtest, vídeo y publicación
def game_project(cfg, a) -> Path:
    proj = getattr(a, "project", None) or cfg.get("godot", "project")
    if not proj or not Path(proj).is_dir():
        raise SystemExit("Necesito la carpeta del juego: --project <carpeta> o [godot] project en el perfil")
    return Path(proj)


def cmd_playtest(cfg, a):
    proj = game_project(cfg, a)
    eid = engines.get(getattr(a, "engine", None) or cfg.get("project", "engine") or engines.detect(proj)[0]).id
    scen = playtest.load_scenario(Path(a.scenario) if a.scenario else None, a.scene, a.seconds)
    out = cfg.out_dir / "_playtest" / time.strftime("%Y%m%d-%H%M%S")
    movie = out / "partida.avi" if a.record else None
    if eid == "web":
        res = webplay.run(proj, scen, out, url=a.url or cfg.get("web", "url") or None,
                          start=cfg.get("web", "start") or None, record=a.record, resolution=a.resolution,
                          timeout=a.timeout)
        movie = Path(res.pop("video_bruto")) if res.get("video_bruto") else None
    elif eid == "godot":
        if not (proj / "project.godot").is_file():
            raise SystemExit(f"No hay project.godot en {proj}")
        url = cfg.get("comfy", "url") or "http://127.0.0.1:8188"
        ocupada = playtest.comfy_ocupada(url)
        aviso_gpu = None
        if ocupada:
            aviso_gpu = "ComfyUI está generando ahora: comparte la GPU y los FPS medidos salen peores de lo real"
        elif ocupada is False and a.liberar_gpu:
            import urllib.request
            urllib.request.urlopen(urllib.request.Request(url.rstrip("/") + "/free", method="POST",
                                   data=b'{"unload_models": true, "free_memory": true}',
                                   headers={"Content-Type": "application/json"}), timeout=10).read()
            aviso_gpu = "ComfyUI liberado (modelos descargados de la GPU) antes de medir"
        res = playtest.run(cfg.get("godot", "exe") or "godot", proj, scen, out, movie=movie, timeout=a.timeout,
                           fps=a.fps, resolution=a.resolution,
                           sin_foco=not getattr(a, "con_foco", False))
    else:
        raise SystemExit(f"El playtest automático funciona con Godot y con juegos web; {engines.get(eid).label} "
                         "aún no (sus assets sí). Para grabar, usa OBS y pásale los vídeos a `sparkloom trailer`.")
    if eid == "godot" and aviso_gpu:
        res["aviso_gpu"] = aviso_gpu
    fallos.annotate(res, proj.name, eid)
    shots = [Path(p) for p in res["capturas"] if Path(p).is_file()]
    if shots:
        res["hoja"] = str(pixel.contact_sheet(shots, out / "_capturas.png", cols=3, cell=420, checker=False))
    if movie and movie.is_file():
        try:
            res["video"] = str(trailer.to_mp4(movie, out / "partida.mp4"))
            res["fotogramas"] = str(trailer.contact(Path(res["video"]), out / "partida_fotogramas.jpg"))
            movie.unlink()
        except audio.AudioError as e:
            res["video"] = str(movie)
            res["aviso_video"] = str(e)
    log(out, "playtest", res)
    say(res)
    return 0 if res["ok"] else 1


def cmd_record(cfg, a):
    a.record = True
    return cmd_playtest(cfg, a)


def cmd_trailer(cfg, a):
    clips = [Path(c) for c in a.clips] if a.clips else sorted((cfg.out_dir / "_playtest").rglob("partida.mp4"))
    music = Path(a.music) if a.music else None
    name = a.name or "trailer"
    out = cfg.out_dir / "_trailers" / name
    res = [trailer.build(clips, music, out, name, fmt, a.seconds, a.title or "", a.subtitle or "", a.end or "",
                         Path(a.logo) if a.logo else None) for fmt in a.format]
    log(out, "trailer", {"videos": res})
    say({"videos": res, "nota": "Revisa la hoja de fotogramas; para verlo entero, ábrelo o usa `review`."})


def cmd_notes(cfg, a):
    if a.action == "add":
        if not a.text:
            raise SystemExit('Uso: notes add "título" --text "qué pasó y cómo se arregla" [--tags a,b]')
        from . import vault
        tags = [t.strip() for t in (a.tags or "").split(",") if t.strip()]
        v = vault.ruta(cfg)
        if v and not a.compartir:   # el vault es la memoria: la nota va directa a su bandeja
            say({"guardada": str(vault.nota_bandeja(v, a.query, a.text, tags)), "vault": True,
                 "siguiente": "clasifícala en 30 Aprendizajes (Errores o Descubrimientos) y enlázala en su MOC"})
            return
        say({"guardada": str(notes.add(a.query, a.text, tags, a.compartir))})
    elif a.action == "find":
        from . import vault
        say({"notas": notes.search(a.query or "", vault=vault.ruta(cfg))})
    else:
        say({"notas": [{"titulo": n["titulo"], "etiquetas": n["etiquetas"], "archivo": n["archivo"]}
                       for n in notes.all_notes()]})


def cmd_publish_check(cfg, a):
    root = Path(a.project or cfg.get("godot", "project") or ".")
    wfs = [cfg.workflow(k) for k in cfg.data.get("workflows", {})]
    res = publish.check(root, [cfg.out_dir], wfs, game=a.game or root.name, naming=cfg.get("project", "naming"),
                        assets_dir=cfg.get("godot", "assets_subdir") or "assets")
    out = cfg.out_dir / "_publicar"
    out.mkdir(parents=True, exist_ok=True)
    (out / "CREDITOS.md").write_text(res.pop("creditos_md"), encoding="utf-8")
    (out / "steam_ia.txt").write_text(res.pop("steam_ia"), encoding="utf-8")
    res["archivos"] = {"creditos": str(out / "CREDITOS.md"), "steam_ia": str(out / "steam_ia.txt")}
    say(res)
    return 0 if res["resumen"].startswith("LISTO") else 1


def link_project(root: Path, name: str | None = None, engine: str | None = None, force: bool = False,
                 web_start: str = "", web_url: str = "") -> dict:
    root = root.resolve()
    if not root.is_dir():
        raise SystemExit(f"No existe {root}")
    name = name or re.sub(r"[^a-z0-9]+", "-", root.name.lower()).strip("-")
    here = Path(__file__).resolve().parent.parent
    prof = here / "profiles" / f"{name}.toml"
    if prof.exists() and not force:
        raise SystemExit(f"Ya existe {prof} (usa --force para rehacerlo)")
    pal_file = None
    cols = ccgs.palette_from_art_bible(root)
    if len(cols) >= 2:
        pal_file = here / "palettes" / f"{name}.hex"
        pal_file.write_text("\n".join(cols) + "\n", encoding="utf-8")
    eng, fw = (ccgs.engine(root), None) if ccgs.is_ccgs(root) else engines.detect(root)
    if eng == "web" and not fw:
        fw = engines.detect(root)[1]
    if engine:
        e = engines.get(engine)
        eng, fw = e.id, (engine if e.id == "web" and engine not in ("web", "vanilla") else fw)
    text = ccgs.profile_toml(root, name, pal_file, eng, fw)
    if web_start:
        text = text.replace('start = ""', f'start = "{web_start}"')
    if web_url:
        text = text.replace('url = ""', f'url = "{web_url}"')
    prof.write_text(text, encoding="utf-8")
    res = {"perfil": name, "archivo": str(prof), "motor": engines.get(eng).label, "framework": fw,
           "ccgs": ccgs.is_ccgs(root), "paleta": str(pal_file) if pal_file else None,
           "art_bible": str(root / "design/art/art-bible.md") if (root / "design/art/art-bible.md").is_file()
           else None,
           "siguiente": f"dentro de la carpeta, `sparkloom` usa el perfil {name} solo; Claude rellena [style]"}
    if eng == "godot" and (root / "project.godot").is_file():
        playtest.install(root)
        res["playtest"] = "autoload SparkloomPlaytest instalado (no hace nada si no se lanza con --sparkloom-playtest)"
    return res


def cmd_link(cfg, a):
    say(link_project(Path(a.project), a.name, a.engine, a.force))


def cmd_new(cfg, a):
    """Juego nuevo: plantilla CCGS (o esqueleto propio) + plugin de Sparkloom + perfil, en un paso."""
    title = a.name
    slug = newgame.slug(title)
    dest = (Path(a.dir) if a.dir else Path.cwd()) / slug
    template = None if a.template in ("ninguna", "none", "no") else newgame.plantilla(a.template)
    if template is None and not a.engine:
        raise SystemExit("Sin plantilla hace falta el motor: --engine godot | three | phaser | pixi | babylon | web | "
                         "unity | unreal | bevy | love2d | raylib | monogame | defold | pygame")
    steps = []
    if template:
        newgame.clone_template(template, dest)
        steps.append(f"plantilla copiada ({template})")
        if ccgs.is_ccgs(dest):
            capa = newgame.aplicar_capa(dest)
            if capa:
                steps.append("capa de Sparkloom encima de CCGS: " + ", ".join(capa))
    else:
        dest.mkdir(parents=True, exist_ok=True)
        if any(dest.iterdir()):
            raise SystemExit(f"{dest} ya existe y no está vacía")
    eng = engines.get(a.engine or "web")
    fw = a.engine if eng.id == "web" and a.engine not in (None, "web") else ("vanilla" if eng.id == "web" else None)
    if not template:
        if eng.id == "godot":
            ver = newgame.version_godot(cfg.get("godot", "exe"))
            steps.append(f"esqueleto de Godot {ver or '4.5 (no encuentro Godot: pon [godot] exe)'}: "
                         + ", ".join(newgame.scaffold_godot(dest, title, a.dim, ver)))
        elif eng.id == "web":
            steps.append(f"esqueleto web ({fw}, Vite): " + ", ".join(newgame.scaffold_web(dest, title, fw)))
        else:
            newgame.scaffold_note(dest, eng.label)
            steps.append(f"carpeta preparada: crea el proyecto con {eng.label} dentro")
    if newgame.git_init(dest):
        steps.append("repositorio git nuevo (sin commits)")
    steps.append("plugins activados para este proyecto en "
                 f"{newgame.enable_plugin(dest, eng.id, not a.sin_skills_externas).name}: Sparkloom"
                 + ("" if a.sin_skills_externas else
                    " y awesome-gamedev-agent-skills (router, su motor, disciplinas, géneros y flujos)"
                    + (" y el plugin oficial de Unreal (MCP del editor)" if eng.id == "unreal" else "")))
    if not a.sin_skills_externas and newgame.linea_router(dest):
        steps.append("CLAUDE.md: línea para que el router de awesome-gamedev arranque solo")
    web = eng.id == "web"
    if web and fw in ("three", "three-aaa") and not a.sin_skills_externas:
        steps.append("skills de Three.js (threejs-game-skills, MIT): " +
                     ("instaladas en el proyecto; empieza por threejs-game-director" if newgame.skills_threejs(dest)
                      else "no se pudieron instalar (falta Node o red): npx skills add "
                           f"{newgame.THREEJS_SKILLS} --skill '*' -a claude-code -y"))
    link = link_project(dest, slug, a.engine or ("web" if template else None), force=a.force,
                        web_start="npm run dev" if web else "", web_url="http://localhost:5173" if web else "")
    nxt = [f"cd {dest}", "claude   (acepta el plugin de Sparkloom cuando lo pregunte)"]
    if template:
        engine_arg = {"godot": "godot", "unity": "unity", "unreal": "unreal"}.get(eng.id, "web")
        nxt += [f"/setup-engine {engine_arg}" + (f"  (y elige {fw})" if web and fw not in (None, "vanilla") else ""),
                "/start   (o /prototype con tu idea)",
                "si cambias de motor con /setup-engine: sparkloom link . --force"]
    elif web:
        nxt.insert(1, "npm install")
        nxt.append("sparkloom playtest --seconds 3   (arranca npm run dev y comprueba que va)")
    elif eng.id == "godot":
        nxt.append("abre la carpeta en Godot una vez para que importe el proyecto")
    if eng.id == "unreal" and not a.sin_skills_externas:
        nxt.append("Unreal Editor: activa los plugins ModelContextProtocol y AllToolsets, ejecuta "
                   "ModelContextProtocol.StartServer y luego ModelContextProtocol.GenerateClientConfig ClaudeCode "
                   "(crea el .mcp.json)")
    from . import vault
    v = None if getattr(a, "sin_vault", False) else vault.ruta(cfg)
    perfil = link.get("perfil", "") if isinstance(link, dict) else ""
    ficha = vault.juego_nuevo(v, title, eng.label, str(dest), perfil) if v else None
    if ficha:
        steps.append(f"ficha del juego en el vault: {ficha}")
    say({"juego": title, "carpeta": str(dest), "motor": eng.label, "framework": fw, "pasos": steps,
         "perfil": link, "siguiente": nxt})


def ccgs_root(cfg, a) -> Path:
    r = getattr(a, "project", None) or cfg.get("ccgs", "root")
    if not r:
        raise SystemExit("Sin proyecto CCGS: usa `sparkloom link <carpeta>` y --profile, o --project")
    return Path(r)


def cmd_vault(cfg, a):
    """Vault de Obsidian: regenerar lo automático y copiar el estado de un juego (o de Sparkloom)."""
    from . import vault
    v = Path(a.ruta) if a.ruta else vault.ruta(cfg)
    if not v or not v.is_dir():
        raise SystemExit('No hay vault: pon [vault] ruta = "C:/.../Sparkloom Vault" en sparkloom.toml (o --ruta)')
    if a.accion == "actualizar":
        say({"vault": str(v), **vault.actualizar(v)})
        return
    if a.juego:
        proj = Path(cfg.get("godot", "project") or ".")
        est = Path(a.estado) if a.estado else proj / "docs" / "ESTADO.md"
    else:
        est = Path(a.estado) if a.estado else vault.REPO / "docs" / "ESTADO.md"
    if not est.is_file():
        raise SystemExit(f"No encuentro {est} (usa --estado <ruta del ESTADO.md>)")
    say({"nota": str(vault.estado(v, est, a.juego))})


def cmd_estilo(cfg, a):
    """Estilo del juego: `referencias` lo saca de las imágenes del usuario y `comparar` mide un asset contra ellas;
    `lista|aplicar|quitar` ponen o quitan un shader del motor (recetas), que no tocan lo que se genera."""
    from . import estilos
    if a.accion in ("referencias", "comparar"):
        from . import referencias
        raiz = Path(a.project or cfg.get("godot", "project") or ".")
        datos_f = raiz / "design" / "estilo-referencias.json"
        if a.accion == "comparar":
            if not a.receta:
                raise SystemExit("Uso: sparkloom estilo comparar <imagen del asset>")
            say(referencias.comparar(Path(a.receta), referencias.cargar(datos_f)))
            return
        carpeta = Path(a.receta or raiz / "references")
        lamina = carpeta / "lamina.png"
        fotos = referencias.imagenes(carpeta, sin=lamina)
        if not fotos:
            raise SystemExit(f"No hay imágenes en {carpeta}: pon ahí las referencias que te gusten")
        pixel.contact_sheet(fotos, lamina, cols=3, cell=256, checker=False)
        datos = referencias.analizar(fotos, a.colores)
        referencias.guardar(datos, datos_f)
        md = raiz / "design" / "estilo.md"
        hecho = referencias.escribir(md, fotos, datos, lamina.as_posix())
        say({"estilo": str(md), "estado": hecho, "lamina": str(lamina), "datos": str(datos_f),
             "paleta": [c["hex"] for c in datos["paleta"]], "rango": datos["rango"],
             "siguiente": ("mira la lámina con Read y pregunta al usuario, referencia por referencia, qué se coge y qué "
                           "no, y qué hay que evitar; apúntalo con sus palabras en estilo.md, rellena «Para los prompts» "
                           "y copia esas líneas al [style] del perfil. Luego `sparkloom link . --force` toma la paleta")})
        return
    if a.accion == "lista":
        say(estilos.lista())
        return
    proj = Path(a.project or cfg.get("godot", "project") or ".")
    if a.accion == "quitar":
        say(estilos.quitar(proj))
        return
    if not a.receta:
        raise SystemExit("Uso: sparkloom estilo aplicar <receta> [--variante X] [--desde zip]  (mira `estilo lista`)")
    say(estilos.aplicar(proj, a.receta, a.variante, Path(a.desde) if a.desde else None))


def cmd_lamina(cfg, a):
    """Lámina de referencias: las imágenes de una carpeta (capturas de juegos parecidos, conceptos) en una sola
    hoja con el nombre de cada una, para revisarlas de un vistazo con el usuario."""
    carpeta = Path(a.carpeta)
    exts = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
    out = Path(a.out) if a.out else carpeta / "lamina.png"
    fotos = (sorted(f for f in carpeta.iterdir() if f.suffix.lower() in exts and f.resolve() != out.resolve())
             if carpeta.is_dir() else [])
    if not fotos:
        raise SystemExit(f"No hay imágenes en {carpeta}")
    pixel.contact_sheet(fotos, out, cols=a.cols, cell=a.cell, checker=False)
    say({"lamina": str(out), "imagenes": len(fotos),
         "siguiente": "míralas con Read y enséñaselas al usuario antes de decidir el estilo"})


def cmd_ccgs(cfg, a):
    if a.action == "actualizar":   # la versión de CCGS fijada en plantillas/ccgs.toml, no un juego
        from . import ccgs_update
        say(ccgs_update.actualizar(a.version, a.aplicar, url=a.url,
                                   informes=Path(__file__).resolve().parent.parent / "out" / "_ccgs"))
        return
    root = ccgs_root(cfg, a)
    if a.action == "specs":
        specs = ccgs.parse_specs(root)
        say({"fichas": [{k: v for k, v in s.items() if k not in ("prompt", "descripcion")} for s in specs]})
    elif a.action == "batch":
        conv = ccgs.to_batch(ccgs.parse_specs(root), only_needed=not a.all)
        f = Path(a.out or (Path(__file__).resolve().parent.parent / "lotes" / f"ccgs-{root.name.lower()}.toml"))
        f.write_text(ccgs.batch_toml(conv["lote"]), encoding="utf-8")
        say({"lote": str(f), "assets": {k: len(v) for k, v in conv["lote"].items()}, "a_mano": conv["manual"],
             "siguiente": f"sparkloom --profile <perfil> batch {f}"})
    elif a.action == "status":
        if not (a.asset and a.value):
            raise SystemExit("Uso: ccgs status ASSET-001 Done")
        say({"tocados": ccgs.set_status(root, a.asset, a.value)})


# ------------------------------------------------------------------ parser
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sparkloom", description="Sparkloom: assets 3D y pixel art en local")
    p.add_argument("--config", help="ruta a sparkloom.toml")
    p.add_argument("--profile", help="perfil de juego (profiles/<nombre>.toml)")
    sp = p.add_subparsers(dest="cmd", required=True)
    kinds = list(presets.KINDS)

    s = sp.add_parser("doctor", help="comprueba ComfyUI, workflows, Blender, Aseprite, Godot y las herramientas opcionales")
    s.add_argument("--falta", "--todo", action="store_true", dest="falta",
                   help="solo lo que falta o es opcional, con la orden para instalarlo")
    s.set_defaults(fn=cmd_doctor)

    s = sp.add_parser("concept", help="genera imágenes de concepto (texto -> imagen); --kind captura: escena del juego terminado")
    s.add_argument("desc")
    s.add_argument("--kind", default="prop", choices=kinds + ["captura"],
                   help="tipo de objeto; captura = captura objetivo del juego terminado (escena con interfaz)")
    s.add_argument("--style", help="hd | psx | stylized | texto libre (por defecto: perfil)")
    s.add_argument("--n", type=int, default=4)
    s.add_argument("--name")
    s.add_argument("--extra")
    s.add_argument("--ref", nargs="+", help="imagen(es) de referencia (1-2) además del texto")
    s.set_defaults(fn=cmd_concept)

    s = sp.add_parser("refine", help="refina un concepto con una instrucción (\"igual pero con capucha\")")
    s.add_argument("image")
    s.add_argument("instruction")
    s.add_argument("--n", type=int, default=3)
    s.add_argument("--name")
    s.set_defaults(fn=cmd_refine)

    s = sp.add_parser("views", help="a partir del concepto, genera vista lateral y trasera")
    s.add_argument("image")
    s.add_argument("--kind", default="prop", choices=kinds)
    s.add_argument("--name")
    s.set_defaults(fn=cmd_views)

    s = sp.add_parser("model3d", help="imagen -> malla 3D en bruto (TRELLIS.2)")
    s.add_argument("image")
    s.add_argument("--name")
    s.add_argument("--n", type=int, default=1, help="variantes (semillas distintas)")
    s.add_argument("--side", help="vista lateral (con workflow trellis2_mv)")
    s.add_argument("--back", help="vista trasera (con workflow trellis2_mv)")
    s.add_argument("--motor", choices=list(comfy.MOTORES_3D),
                   help="modelo de la plantilla Pixal3D & TRELLIS.2 (por defecto [comfy] motor_3d = pixal3d: "
                        "colores fieles; trellis2 oscurece la textura)")
    s.set_defaults(fn=cmd_model3d)

    s = sp.add_parser("process", help="malla en bruto -> asset limpio para Godot (Blender)")
    s.add_argument("mesh")
    s.add_argument("--kind", default="prop", choices=kinds)
    s.add_argument("--preset", choices=list(presets.MESH_PRESETS))
    s.add_argument("--name")
    s.add_argument("--height", type=float, help="altura real en metros")
    s.add_argument("--tris", type=int)
    s.add_argument("--tex", type=int)
    s.add_argument("--psx-tex", type=int)
    s.add_argument("--retopo", choices=["auto", "qremeshify", "quadriflow", "decimate", "voxel", "none"],
                   help="auto: QRemeshify si está instalado, si no QuadriFlow")
    s.add_argument("--collision", choices=["none", "convex", "trimesh"])
    s.add_argument("--origin", choices=["base", "center", "grip"])
    s.add_argument("--parts", action="store_true", help="separa piezas con su pivote (ruedas, puertas)")
    s.add_argument("--part-names", nargs="*")
    s.add_argument("--no-preview", action="store_true")
    s.set_defaults(fn=cmd_process)

    s = sp.add_parser("make3d", help="flujo 3D completo: concepto -> (vistas) -> malla -> asset -> (rig) -> Godot")
    s.add_argument("desc", nargs="?")
    s.add_argument("--image", help="usar esta imagen en vez de generar concepto")
    s.add_argument("--kind", default="prop", choices=kinds)
    s.add_argument("--pick", type=int, help="índice del concepto elegido")
    s.add_argument("--auto", action="store_true", help="elige solo el mejor concepto")
    s.add_argument("--views", action="store_true", help="genera vistas lateral y trasera")
    s.add_argument("--preset", choices=list(presets.MESH_PRESETS))
    s.add_argument("--style")
    s.add_argument("--n", type=int, default=4, help="conceptos a generar")
    s.add_argument("--variants", type=int, default=1, help="mallas por concepto")
    s.add_argument("--height", type=float)
    s.add_argument("--tris", type=int)
    s.add_argument("--part-names", nargs="*")
    s.add_argument("--rig", action="store_true", help="personajes y criaturas: rig (y animaciones)")
    s.add_argument("--anims")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true", help="copia el resultado al proyecto de Godot")
    s.add_argument("--ref", nargs="+", help="imagen(es) de referencia para el concepto")
    s.add_argument("--name")
    s.add_argument("--extra")
    s.set_defaults(fn=cmd_make3d)

    s = sp.add_parser("rig", help="rig automático (Make-It-Animatable para humanoides, UniRig para criaturas)")
    s.add_argument("mesh")
    s.add_argument("--kind", default="character", choices=["character", "creature"])
    s.add_argument("--workflow")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_rig)

    s = sp.add_parser("animate", help="aplica tu biblioteca de animaciones Mixamo al personaje")
    s.add_argument("rigged")
    s.add_argument("--anims", help="carpeta con FBX (por defecto [animations] library)")
    s.add_argument("--name")
    s.add_argument("--in-place", action="store_true", help="quita el avance de la cadera")
    s.add_argument("--fps", type=int, default=30)
    s.set_defaults(fn=cmd_animate)

    s = sp.add_parser("character", aliases=["rigear"], help="malla -> limpia -> rig -> animaciones, de una vez (personaje de una pieza; con ropa y pelo intercambiables: `personaje`)")
    s.add_argument("mesh")
    s.add_argument("--kind", default="character", choices=["character", "creature"])
    s.add_argument("--preset", choices=list(presets.MESH_PRESETS))
    s.add_argument("--height", type=float, default=1.75)
    s.add_argument("--tris", type=int)
    s.add_argument("--name")
    s.add_argument("--rig-workflow")
    s.add_argument("--anims")
    s.add_argument("--in-place", action="store_true")
    s.set_defaults(fn=cmd_character)

    def px_opts(s, size_default=None):
        s.add_argument("--size", type=int, default=size_default, help="lado mayor final en píxeles (perfil)")
        s.add_argument("--cell", default=None, help="tamaño del píxel falso o 'auto'")
        s.add_argument("--colors", type=int)
        s.add_argument("--palette", help="pico8 | sweetie16 | gameboy | ruta .hex/.gpl")
        s.add_argument("--outline", help="hex o 'none'")
        s.add_argument("--canvas", type=int, help="encajar en lienzo NxN (ancla abajo)")
        s.add_argument("--keep-orphans", action="store_true")

    s = sp.add_parser("pixel", help="texto -> sprites de pixel art con varios motores")
    s.add_argument("desc")
    s.add_argument("--view", default="side", help=" | ".join(presets.PIXEL_VIEWS))
    s.add_argument("--style", help=" | ".join(presets.PIXEL_STYLES))
    s.add_argument("--n", type=int, default=4)
    s.add_argument("--name")
    s.add_argument("--extra")
    s.add_argument("--engines", help="p. ej. zimage,sdxl (por defecto: todos los exportados)")
    px_opts(s)
    s.set_defaults(fn=cmd_pixel)

    s = sp.add_parser("pixelize", help="convierte imágenes cualesquiera en pixel art real")
    s.add_argument("images", nargs="+")
    s.add_argument("--out")
    px_opts(s)
    s.set_defaults(fn=cmd_pixelize)

    s = sp.add_parser("icons", help="iconos de inventario en lote, con marco y paleta común")
    s.add_argument("descs", nargs="+", help='p. ej. "rusty key" "health potion"')
    s.add_argument("--size", type=int, default=24)
    s.add_argument("--no-plate", action="store_true")
    s.add_argument("--style")
    s.add_argument("--n", type=int, default=2)
    s.add_argument("--engines")
    s.add_argument("--colors", type=int)
    s.add_argument("--palette")
    s.add_argument("--outline")
    s.set_defaults(fn=cmd_icons, cell=None, canvas=None, keep_orphans=False)

    s = sp.add_parser("sprites3d", help="modelo 3D (animado) -> spritesheet + SpriteFrames (+ normales, iso)")
    s.add_argument("model")
    s.add_argument("--name")
    s.add_argument("--camera", choices=list(presets.CAMERAS),
                   help="; ".join(f"{k}: {v['help']}" for k, v in presets.CAMERAS.items()))
    s.add_argument("--dirs", type=int, help="direcciones (1, 2, 4, 8 o N vistas de giro); por defecto, las de la cámara")
    s.add_argument("--size", type=int, help="píxeles del frame final (perfil)")
    s.add_argument("--render", type=int, default=384, help="resolución de render antes de reducir")
    s.add_argument("--elev", type=float, help="ángulo de cámara a mano (pisa el de --camera)")
    s.add_argument("--iso", action="store_true", help="atajo de --camera iso")
    s.add_argument("--normals", action="store_true", help="también normal maps para luces 2D")
    s.add_argument("--step", type=int, default=2)
    s.add_argument("--max-frames", type=int, default=16)
    s.add_argument("--actions", nargs="*")
    s.add_argument("--colors", type=int, help="colores de la paleta común (0 = sin reducir)")
    s.add_argument("--palette")
    s.add_argument("--outline")
    s.add_argument("--fps", type=float, default=10)
    s.add_argument("--lit", action="store_true", help="iluminación con volumen en vez de plana")
    s.set_defaults(fn=cmd_sprites3d)

    s = sp.add_parser("tileset", help="tileset de 47 piezas con encaje automático + TileSet de Godot")
    s.add_argument("terrain", help='terreno principal, p. ej. "lush green grass"')
    s.add_argument("--on", default="dry brown dirt", help="terreno de fondo")
    s.add_argument("--tile", type=int, help="tamaño de pieza (16, 32...)")
    s.add_argument("--colors", type=int, default=8)
    s.add_argument("--palette")
    s.add_argument("--image-a", help="textura propia para el terreno")
    s.add_argument("--image-b", help="textura propia para el fondo")
    s.add_argument("--engines")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_tileset, size=None)

    s = sp.add_parser("cards", help="baraja completa (española o póker) en pixel art")
    s.add_argument("--deck", choices=list(cards.DECKS))
    s.add_argument("--generate", action="store_true", help="genera con IA el arte que falte")
    s.add_argument("--art", help="carpeta con <palo>.png y <palo>_<figura>.png")
    s.add_argument("--width", type=int)
    s.add_argument("--height", type=int)
    s.add_argument("--with-8-9", action="store_true")
    s.add_argument("--style")
    s.add_argument("--n", type=int, default=2)
    s.add_argument("--engines")
    s.add_argument("--name")
    px_opts(s)
    s.set_defaults(fn=cmd_cards)

    s = sp.add_parser("aseprite", help="frames <-> .aseprite (con etiquetas por animación)")
    s.add_argument("source", help="carpeta de frames, o archivo .aseprite para volver a frames")
    s.add_argument("--out")
    s.add_argument("--sheet", action="store_true", help="al volver, genera spritesheet + .tres")
    s.add_argument("--fps", type=float, default=10)
    s.set_defaults(fn=cmd_aseprite)

    s = sp.add_parser("sheet", help="carpeta de frames -> spritesheet + .tres (+ normales)")
    s.add_argument("frames")
    s.add_argument("--out")
    s.add_argument("--fps", type=float, default=8)
    s.add_argument("--res", help="ruta res:// del PNG dentro de Godot")
    s.add_argument("--normals", help="carpeta de frames de normales con la misma estructura")
    s.set_defaults(fn=cmd_sheet)

    s = sp.add_parser("install", aliases=["godot"],
                      help="copia assets al proyecto del juego en el formato de su motor (Godot: .tscn/.tres)")
    s.add_argument("files", nargs="+")
    s.add_argument("--kind", help="models | sprites | icons | tilesets | cards")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_godot)

    s = sp.add_parser("kit-modular", aliases=["kit"], help="kit modular a rejilla (paredes, suelos, puertas...) + MeshLibrary (piezas de escenario; los personajes con ropa intercambiable son `personaje kit`)")
    s.add_argument("desc", help='estilo del kit, p. ej. "abandoned wooden house, peeling wallpaper"')
    s.add_argument("--pieces", nargs="*", help=" | ".join(presets.KIT_PIECES))
    s.add_argument("--grid", type=float, default=2.0, help="tamaño de la rejilla en metros")
    s.add_argument("--height", type=float, default=3.0, help="altura de pared en metros")
    s.add_argument("--thickness", type=float, default=0.2)
    s.add_argument("--n", type=int, default=4)
    s.add_argument("--variants", type=int, default=2)
    s.add_argument("--style")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_kit)

    s = sp.add_parser("material", help="material PBR repetible (albedo, normal, rugosidad) + StandardMaterial3D (para ponerlo en un modelo generado: `aplicar-material`)")
    s.add_argument("desc")
    s.add_argument("--image", help="usar esta imagen en vez de generarla")
    s.add_argument("--size", type=int, default=1024)
    s.add_argument("--psx-size", type=int, help="textura pequeña con nearest (por defecto 128 si el perfil es PSX)")
    s.add_argument("--normal-strength", type=float, default=4.0)
    s.add_argument("--roughness", type=float, default=0.8)
    s.add_argument("--metallic", type=float, default=0.0)
    s.add_argument("--uv-scale", type=float, default=1.0)
    s.add_argument("--relieve", type=float, nargs="?", const=3.0,
                   help="relieve falso por paralaje con el mapa de altura (3 = normal; 5 o más, más hondo pero de cerca emborrona los cantos; hasta 16); usa las UV de la malla, no triplanar")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_material)

    s = sp.add_parser("train-style", help="entrena un LoRA de estilo del juego con los assets aprobados")
    s.add_argument("--name")
    s.add_argument("--trigger", help="palabra clave del estilo")
    s.add_argument("--images", help="carpeta de imágenes en lugar de las aprobadas en review")
    s.add_argument("--steps", type=int)
    s.add_argument("--run", action="store_true", help="lanza el entrenamiento (ai-toolkit)")
    s.set_defaults(fn=cmd_train_style)

    s = sp.add_parser("galeria", aliases=["review"], help="galería para revisar desde el móvil (aprobar / rehacer) (para mirar tú un modelo de cerca: `vistas-cerca`)")
    s.add_argument("--port", type=int)
    s.add_argument("--pending", action="store_true", help="muestra decisiones pendientes y sale")
    s.set_defaults(fn=cmd_review)

    s = sp.add_parser("fix-texture", help="retoca la textura en una zona marcada sobre una vista de la revisión")
    s.add_argument("asset", help="GLB o carpeta del asset")
    s.add_argument("--view", default="34", choices=["front", "34", "side", "back"])
    s.add_argument("--box", type=float, nargs=4, required=True, metavar=("X0", "Y0", "X1", "Y1"),
                   help="caja en coordenadas 0-1 de preview/<n>_<vista>.png (izquierda, arriba, derecha, abajo)")
    s.add_argument("--hint", help="qué debería haber ahí (en inglés), p. ej. 'rusty metal'")
    s.add_argument("--method", default="auto", choices=["auto", "ia", "local"])
    s.set_defaults(fn=cmd_fix_texture)

    s = sp.add_parser("catalog", help="actualiza el catálogo de todos los assets de todos los juegos")
    s.set_defaults(fn=cmd_catalog)

    s = sp.add_parser("find", help="busca en el catálogo (en todos los juegos)")
    s.add_argument("query", nargs="+")
    s.add_argument("--kind")
    s.add_argument("--top", type=int, default=12)
    s.add_argument("--only-ok", action="store_true", help="excluye lo marcado para rehacer")
    s.set_defaults(fn=cmd_find)

    s = sp.add_parser("reuse", help="trae un asset de otro juego al perfil actual")
    s.add_argument("asset", help="id del catálogo (perfil/nombre)")
    s.add_argument("--reprocess", action="store_true", help="vuelve a procesarlo con los presets de este juego")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_reuse)

    s = sp.add_parser("demo", help="escena de prueba en Godot con todo lo instalado")
    s.add_argument("--psx", action="store_true", help="añade el post-proceso PSX")
    s.set_defaults(fn=cmd_demo)

    s = sp.add_parser("selftest", help="prueba de arranque: recorre cada pieza y dice cómo arreglar lo que falle")
    s.add_argument("--quick", action="store_true", help="sin la parte 3D (más rápido)")
    s.set_defaults(fn=cmd_selftest)

    s = sp.add_parser("sfx", help="efectos de sonido (con variaciones) -> OGG + AudioStreamRandomizer")
    s.add_argument("desc", help='en inglés, concreto: "heavy wooden door creaking open slowly"')
    s.add_argument("--n", type=int, default=4, help="variaciones")
    s.add_argument("--seconds", type=float, default=2.0)
    s.add_argument("--ui", action="store_true", help="sonido de interfaz (más corto y suave)")
    s.add_argument("--3d", dest="espacial", action="store_true",
                   help="para juegos 3D: mono y, en Godot, una escena con AudioStreamPlayer3D")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_sfx)

    s = sp.add_parser("ambience", help="ambiente en bucle sin corte (lluvia, zumbido, bosque...)")
    s.add_argument("desc")
    s.add_argument("--seconds", type=float, default=30)
    s.add_argument("--n", type=int, default=2)
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_ambience)

    s = sp.add_parser("music", help="música (ACE-Step): temas o bucles")
    s.add_argument("desc", help='géneros/instrumentos/ánimo, p. ej. "slow dark synth ambient, 70 bpm"')
    s.add_argument("--seconds", type=float, default=90)
    s.add_argument("--loop", action="store_true", help="bucle sin corte para fondo de nivel")
    s.add_argument("--lyrics", help="texto o archivo con la letra (por defecto instrumental)")
    s.add_argument("--stinger", action="store_true", help="pieza corta (3 s) para victoria, derrota, descubrir algo...")
    s.add_argument("--n", type=int, default=2)
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_music)

    s = sp.add_parser("cast", help="reparto de voces: una voz fija por personaje")
    s.add_argument("character", nargs="?")
    s.add_argument("--desc", help='cómo suena, p. ej. "anciana ronca, habla despacio, acento andaluz"')
    s.add_argument("--ref", help="audio tuyo para clonar (5-15 s, con permiso de quien habla)")
    s.add_argument("--ref-text", help="lo que se dice en --ref, palabra por palabra: clona mucho mejor que solo el timbre")
    s.add_argument("--origen", help="de dónde sale la referencia (p. ej. 'ElevenLabs Voice Design, voz SL Guardia')")
    s.add_argument("--lang", default="es")
    s.add_argument("--sample", help="frase de muestra para fijar la voz")
    s.add_argument("--list", action="store_true")
    s.set_defaults(fn=cmd_cast)

    s = sp.add_parser("voice", help="líneas de diálogo con la voz de cada personaje")
    s.add_argument("character", nargs="?")
    s.add_argument("text", nargs="?")
    s.add_argument("--id")
    s.add_argument("--script", help="dialogos.toml con [[linea]] personaje / texto / id")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.set_defaults(fn=cmd_voice)

    for cmd, fn, hlp in (("playtest", cmd_playtest, "juega solo con un escenario de pasos y recoge capturas y errores"),
                         ("record", cmd_record, "graba una partida (Movie Maker de Godot) -> MP4 para tráilers")):
        s = sp.add_parser(cmd, help=hlp)
        s.add_argument("scenario", nargs="?", help="escenario .toml/.json (ver godot_files/playtest/ejemplo.toml); "
                                                   "sin él: arranca, espera y captura cada segundo")
        s.add_argument("--scene", help="escena con la que empezar (res://...)")
        s.add_argument("--seconds", type=float, default=6, help="duración de la prueba de humo sin escenario")
        s.add_argument("--project", help="carpeta del proyecto de Godot (por defecto, la del perfil)")
        s.add_argument("--timeout", type=float, default=300)
        s.add_argument("--fps", type=int, default=30)
        s.add_argument("--resolution", default="1280x720")
        s.add_argument("--record", action="store_true", help="grabar vídeo además")
        s.add_argument("--url", help="web: dirección del juego si ya está arrancado")
        s.add_argument("--engine", help="forzar godot o web (por defecto, el del perfil o el detectado)")
        s.add_argument("--liberar-gpu", action="store_true",
                       help="si ComfyUI está parado, descarga sus modelos de la GPU antes de medir el rendimiento")
        s.add_argument("--con-foco", action="store_true",
                       help="ventana normal: se queda el foco y el juego puede capturar el ratón (por defecto, "
                            "ventana sin foco en una esquina y ratón libre, para no quitarle el PC a nadie)")
        s.set_defaults(fn=fn)

    s = sp.add_parser("trailer", help="tráiler/vídeo corto: cortes al ritmo, momentos con acción y rótulos")
    s.add_argument("clips", nargs="*", help="vídeos (por defecto, las grabaciones de `record`)")
    s.add_argument("--music", help="pista de música (p. ej. una de `sparkloom music`)")
    s.add_argument("--format", nargs="+", default=["16x9"], choices=list(trailer.FORMATS),
                   help="16x9 (Steam/YouTube), 9x16 (TikTok/Reels/Shorts), 1x1")
    s.add_argument("--seconds", type=float, default=45)
    s.add_argument("--title")
    s.add_argument("--subtitle")
    s.add_argument("--end", help='rótulo final, p. ej. "Añádelo a tu lista de deseos"')
    s.add_argument("--logo")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_trailer)

    s = sp.add_parser("notes", help="notas de campo: lo aprendido (fallos y trucos) para no repetirlo")
    s.add_argument("action", choices=["add", "find", "list"])
    s.add_argument("query", nargs="?", help="título (add) o búsqueda (find)")
    s.add_argument("--text")
    s.add_argument("--tags")
    s.add_argument("--compartir", action="store_true", help="guardarla en notas/base (va a git)")
    s.set_defaults(fn=cmd_notes)

    s = sp.add_parser("publish-check", help="antes de publicar: secretos, archivos, nombres, créditos y declaración de IA")
    s.add_argument("--project")
    s.add_argument("--game", help="nombre del juego para los créditos")
    s.set_defaults(fn=cmd_publish_check)

    s = sp.add_parser("link", help="conecta un proyecto (CCGS o cualquier carpeta de juego) y crea su perfil")
    s.add_argument("project")
    s.add_argument("--name", help="nombre del perfil (por defecto, el de la carpeta)")
    s.add_argument("--engine", help="forzar motor/framework: " + ", ".join(engines.ENGINES) +
                   " (o three, babylon, phaser, pixi...); por defecto se detecta")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_link)

    s = sp.add_parser("new", help="juego nuevo: plantilla Claude-Code-Game-Studios (o esqueleto) + Sparkloom enlazada")
    s.add_argument("name", help='nombre del juego, p. ej. "Mi juego"')
    s.add_argument("--engine", help="godot | three | phaser | pixi | babylon | web | unity | unreal | bevy | love2d | "
                                    "raylib | monogame | defold | pygame (con plantilla, por defecto web)")
    s.add_argument("--template", help="URL o carpeta de la plantilla (por defecto CCGS en la versión de plantillas/ccgs.toml); 'ninguna' = esqueleto propio")
    s.add_argument("--dir", help="carpeta donde crearlo (por defecto, la actual)")
    s.add_argument("--dim", choices=["2d", "3d"], default="3d", help="Godot sin plantilla: escena 2D o 3D")
    s.add_argument("--force", action="store_true", help="sobrescribir el perfil si ya existe")
    s.add_argument("--sin-skills-externas", action="store_true",
                   help="no activar awesome-gamedev-agent-skills (guías de código de juego, Apache-2.0) ni el plugin de Unreal")
    s.add_argument("--sin-vault", action="store_true",
                   help="no crear la ficha del juego en el vault (pruebas y prototipos que no son un juego de verdad)")
    s.set_defaults(fn=cmd_new)

    s = sp.add_parser("vistas-cerca", aliases=["revisar"], help="vistas de cerca (1024 px) de un modelo ya hecho para revisar su textura a la distancia del jugador (la galería del usuario es `galeria`)")
    s.add_argument("modelo", help="GLB/GLTF o carpeta del asset")
    s.add_argument("--nombre")
    s.add_argument("--out", help="carpeta de salida (por defecto, preview/ junto al modelo)")
    s.add_argument("--size", type=int, default=1024)
    s.set_defaults(fn=cmd_revisar)

    s = sp.add_parser("qa", help="control de calidad con números de un modelo (z-fighting, piezas sueltas, normales, UV, pesos, materiales)")
    s.add_argument("modelo", help="GLB/GLTF/FBX o carpeta del asset")
    s.add_argument("--perfil", default="game", choices=["game", "render", "print", "roblox"])
    s.add_argument("--max-tris", type=int, default=300000)
    s.set_defaults(fn=cmd_qa)

    s = sp.add_parser("vault", help="vault de Obsidian: actualizar lo automático (comandos, skills, fallos, notas) y copiar el ESTADO de un juego")
    s.add_argument("accion", choices=["actualizar", "estado"])
    s.add_argument("--juego", help="estado: nombre del juego en el vault (por defecto, el ESTADO de Sparkloom)")
    s.add_argument("--estado", help="estado: ruta del ESTADO.md (por defecto, docs/ESTADO.md del juego del perfil)")
    s.add_argument("--ruta", help="carpeta del vault (por defecto, [vault] ruta de sparkloom.toml)")
    s.set_defaults(fn=cmd_vault)

    s = sp.add_parser("estilo", help="estilo del juego desde las referencias del usuario (referencias, comparar) y shaders del motor (lista, aplicar, quitar)")
    s.add_argument("accion", choices=["referencias", "comparar", "lista", "aplicar", "quitar"])
    s.add_argument("receta", nargs="?", help="referencias: carpeta de imágenes (por defecto references/); comparar: imagen del asset; "
                                            "aplicar: id del shader (cartoon-tinta, realista-pbr, psx)")
    s.add_argument("--colores", type=int, default=12, help="referencias: colores de la paleta común")
    s.add_argument("--variante", help="aplicar: variante de la receta (por defecto, la de la receta)")
    s.add_argument("--desde", help="aplicar: zip descargado con el addon que no se puede redistribuir")
    s.add_argument("--project", help="carpeta del proyecto de Godot (por defecto, la del perfil)")
    s.set_defaults(fn=cmd_estilo)

    s = sp.add_parser("lamina", help="lámina de referencias: las imágenes de una carpeta en una hoja con sus nombres")
    s.add_argument("carpeta", nargs="?", default="references", help="carpeta con las imágenes (por defecto references/)")
    s.add_argument("--out", help="archivo de salida (por defecto <carpeta>/lamina.png)")
    s.add_argument("--cols", type=int, default=3)
    s.add_argument("--cell", type=int, default=420, help="tamaño de cada casilla en píxeles")
    s.set_defaults(fn=cmd_lamina)

    s = sp.add_parser("ccgs", help="fichas de assets de Claude-Code-Game-Studios (ver, pasar a lote, marcar estado) "
                                   "y `actualizar` la versión de CCGS que usa Sparkloom")
    s.add_argument("action", choices=["specs", "batch", "status", "actualizar"])
    s.add_argument("asset", nargs="?", help="ASSET-NNN (status)")
    s.add_argument("value", nargs="?", help="Needed | In Progress | Done | Approved (status)")
    s.add_argument("--project")
    s.add_argument("--all", action="store_true", help="incluir fichas que no están en Needed")
    s.add_argument("--out", help="archivo del lote")
    s.add_argument("--version", help="actualizar: versión de CCGS que mirar (por defecto, la última publicada)")
    s.add_argument("--aplicar", action="store_true", help="actualizar: fijar esa versión en plantillas/ccgs.toml")
    s.add_argument("--url", help="actualizar: repositorio de CCGS (por defecto, el de plantillas/ccgs.toml)")
    s.set_defaults(fn=cmd_ccgs)

    from . import cli_extra, cli_motion, cli_pago, cli_render
    cli_extra.add_parsers(sp)
    cli_pago.add_parsers(sp)
    cli_render.add_parsers(sp)
    cli_motion.add_parsers(sp)

    s = sp.add_parser("batch", help="genera una lista de assets sin supervisión (ver lotes/ejemplo.toml)")
    s.add_argument("file")
    s.add_argument("--only", nargs="*", help="solo estos nombres")
    s.add_argument("--force", action="store_true", help="rehacer aunque ya existan")
    s.set_defaults(fn=cmd_batch)
    return p


def main(argv=None):
    from . import pago as _pago  # noqa: PLC0415
    for flujo in (sys.stdout, sys.stderr):   # en Windows, al redirigir, la salida sale en cp1252 y rompe las tildes
        if hasattr(flujo, "reconfigure") and (flujo.encoding or "").lower().replace("-", "") != "utf8":
            flujo.reconfigure(encoding="utf-8", errors="replace")
    a = build_parser().parse_args(argv)
    cfg = load(a.config, a.profile)
    global SEP, NAMING
    NAMING = cfg.get("project", "naming") or "kebab"
    SEP = {"snake": "_", "pascal": ""}.get(NAMING, "-")
    try:
        rc = a.fn(cfg, a)
        return rc if isinstance(rc, int) else 0
    except (comfy.ComfyError, blender.BlenderError, aseprite.AsepriteError, _pago.PagoError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
