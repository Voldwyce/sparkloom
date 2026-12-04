"""Motores y frameworks: qué formatos quiere cada uno y cómo dejarle los assets listos.

Godot tiene su propio módulo (godot.py) con escenas y recursos nativos. Aquí está el resto:
web (Three.js, Babylon.js, PlayCanvas, Phaser, PixiJS, Kaplay, Excalibur...), Unity, Unreal,
Bevy, LÖVE, raylib, MonoGame, Defold, pygame y "otro". Para cada uno:
- modelos: GLB o FBX, con las colisiones como las espera (UCX_ en Unreal, archivo aparte en el resto)
- sprites: atlas en el formato que lee (TexturePacker JSON, .meta de Unity, .atlas de Defold,
  .paper2dsprites de Unreal)
- tilesets: Tiled (.tsx) con terreno automático (wangset), que leen casi todos
- audio: OGG, más M4A en web (Safari) o WAV en Unreal
- sparkloom_manifest.json con todo lo instalado, y un ayudante por motor (JS, C#, Python de Unreal)
"""
from __future__ import annotations

import json
import re
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

ENGINE_FILES = Path(__file__).resolve().parent.parent / "engine_files"


@dataclass(frozen=True)
class Engine:
    id: str
    label: str
    assets: str                 # carpeta de assets por defecto (relativa al proyecto)
    naming: str                 # kebab | snake | pascal
    model: str = "glb"          # glb | fbx | none
    colliders: str = "separate"  # ucx | separate | keep | drop
    fbx_target: str = "generic"
    atlas: tuple = ("texturepacker",)
    audio: tuple = ("ogg",)
    tiles: tuple = ("tiled",)
    helpers: tuple = ()
    playtest: str | None = None  # godot | web | None
    frameworks: tuple = ()
    notes: dict = field(default_factory=dict)


ENGINES: dict[str, Engine] = {e.id: e for e in (
    Engine("godot", "Godot 4", "assets/sparkloom", "snake", playtest="godot", atlas=(), tiles=()),
    Engine("web", "Web (Three.js, Babylon, PlayCanvas, Phaser, PixiJS, Kaplay, Excalibur...)", "public/assets/sparkloom",
           "kebab", audio=("ogg", "m4a"), helpers=("web",), playtest="web",
           frameworks=("three", "three-aaa", "babylon", "playcanvas", "phaser", "pixi", "kaplay", "excalibur", "threlte",
                       "react-three-fiber", "aframe")),
    Engine("unity", "Unity", "Assets/Sparkloom", "pascal", model="fbx", fbx_target="unity", atlas=("unity",),
           helpers=("unity",)),
    Engine("unreal", "Unreal Engine 5", "Content/Sparkloom", "pascal", model="fbx", colliders="ucx",
           fbx_target="unreal", atlas=("paper2d",), audio=("wav",), helpers=("unreal",)),
    Engine("bevy", "Bevy (Rust)", "assets/sparkloom", "snake"),
    Engine("love2d", "LÖVE (Lua)", "assets/sparkloom", "snake", model="none"),
    Engine("raylib", "raylib (C/C++ y bindings)", "resources/sparkloom", "snake", audio=("ogg", "wav")),
    Engine("monogame", "MonoGame / FNA (C#)", "Content/sparkloom", "pascal", model="fbx"),
    Engine("defold", "Defold", "assets/sparkloom", "snake", atlas=("defold",)),
    Engine("pygame", "pygame / Python", "assets/sparkloom", "snake", model="none"),
    Engine("otro", "Otro motor o framework", "assets/sparkloom", "kebab"),
)}
ALIASES = {"web": "web", "three": "web", "three-aaa": "web", "threejs": "web", "babylon": "web", "phaser": "web", "pixi": "web",
           "playcanvas": "web", "kaplay": "web", "excalibur": "web", "love": "love2d", "löve": "love2d",
           "fna": "monogame", "generic": "otro", "other": "otro", "unreal5": "unreal", "ue5": "unreal"}

WEB_DEPS = {"three": "three", "@babylonjs/core": "babylon", "babylonjs": "babylon", "playcanvas": "playcanvas",
            "phaser": "phaser", "pixi.js": "pixi", "kaplay": "kaplay", "kaboom": "kaplay", "excalibur": "excalibur",
            "@react-three/fiber": "react-three-fiber", "@threlte/core": "threlte", "aframe": "aframe"}


def get(engine_id: str | None) -> Engine:
    eid = (engine_id or "godot").lower()
    eid = ALIASES.get(eid, eid)
    return ENGINES.get(eid, ENGINES["otro"])


def detect(root: Path) -> tuple[str, str | None]:
    """(motor, framework) mirando los archivos del proyecto."""
    if (root / "project.godot").is_file():
        return "godot", None
    if (root / "ProjectSettings" / "ProjectVersion.txt").is_file() or (
            (root / "Assets").is_dir() and (root / "ProjectSettings").is_dir()):
        return "unity", None
    if any(root.glob("*.uproject")):
        return "unreal", None
    if (root / "game.project").is_file():
        return "defold", None
    cargo = root / "Cargo.toml"
    if cargo.is_file() and re.search(r"^\s*bevy\s*=", cargo.read_text(encoding="utf-8", errors="ignore"), re.M):
        return "bevy", None
    pkg = root / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
        fw = next((v for k, v in WEB_DEPS.items() if k in deps), None)
        return "web", fw
    if (root / "main.lua").is_file() and (root / "conf.lua").is_file() or (root / "main.lua").is_file():
        return "love2d", None
    for cs in root.glob("*.csproj"):
        if "MonoGame" in cs.read_text(encoding="utf-8", errors="ignore") or "FNA" in cs.name:
            return "monogame", None
    for f in ("CMakeLists.txt", "build.zig", "Makefile"):
        p = root / f
        if p.is_file() and "raylib" in p.read_text(encoding="utf-8", errors="ignore").lower():
            return "raylib", None
    for f in ("requirements.txt", "pyproject.toml"):
        p = root / f
        if p.is_file() and "pygame" in p.read_text(encoding="utf-8", errors="ignore").lower():
            return "pygame", None
    if (root / "index.html").is_file():
        html = (root / "index.html").read_text(encoding="utf-8", errors="ignore").lower()
        fw = next((v for k, v in WEB_DEPS.items() if k.split("/")[-1] in html), None)
        return "web", fw
    return "otro", None


def assets_dir(root: Path, eng: Engine) -> str:
    if eng.id == "web" and not (root / "public").is_dir():
        return "assets/sparkloom"
    return eng.assets


# ------------------------------------------------------------------ sprites
def frame_rects(meta: dict) -> list[tuple[str, str, list[int]]]:
    """[(animación, nombre_frame, [x, y, w, h])] desde el JSON de sheet.build."""
    out = []
    for anim, rects in meta["animations"].items():
        for i, r in enumerate(rects):
            out.append((anim, f"{anim}_{i:03d}", r))
    return out


def texturepacker_json(meta: dict, image_name: str, size: tuple[int, int]) -> dict:
    """Formato "JSON Hash" de TexturePacker: lo leen Phaser, PixiJS (con animaciones), Babylon,
    Excalibur, Paper2D de Unreal y librerías de LÖVE, MonoGame, Bevy o raylib."""
    frames = {}
    for _, fname, (x, y, w, h) in frame_rects(meta):
        frames[fname] = {"frame": {"x": x, "y": y, "w": w, "h": h}, "rotated": False, "trimmed": False,
                         "spriteSourceSize": {"x": 0, "y": 0, "w": w, "h": h}, "sourceSize": {"w": w, "h": h},
                         "pivot": {"x": 0.5, "y": 1.0}}
    anims = {a: [f"{a}_{i:03d}" for i in range(len(r))] for a, r in meta["animations"].items()}
    return {"frames": frames, "animations": anims,
            "meta": {"app": "sparkloom", "version": "1.0", "image": image_name, "format": "RGBA8888",
                     "size": {"w": size[0], "h": size[1]}, "scale": "1",
                     "sparkloom": {"fps": meta.get("fps", 8), "frame_w": meta["frame_w"], "frame_h": meta["frame_h"]}}}


def _unity_guid(path: Path) -> str:
    meta = path.with_name(path.name + ".meta")
    if meta.is_file():  # conserva el GUID que ya tenga Unity: si cambia, se rompen las referencias
        m = re.search(r"^guid:\s*([0-9a-f]{32})", meta.read_text(encoding="utf-8", errors="ignore"), re.M)
        if m:
            return m.group(1)
    return uuid.uuid5(uuid.NAMESPACE_URL, "sparkloom:" + path.as_posix().lower()).hex


def unity_texture_meta(path: Path, size: tuple[int, int], ppu: int, sprites: list[tuple[str, list[int]]] | None,
                       pixel_art: bool = True, border: int = 0) -> str:
    """.meta de una textura para Unity: sprite con filtro de punto y sin compresión; con `sprites`,
    hoja cortada en frames (Unity cuenta la Y desde abajo)."""
    w, h = size
    lines = ["fileFormatVersion: 2", f"guid: {_unity_guid(path)}", "TextureImporter:",
             "  internalIDToNameTable: []", "  externalObjects: {}", "  serializedVersion: 12",
             "  mipmaps:", "    enableMipMap: 0", "  isReadable: 0", "  textureFormat: 1",
             "  maxTextureSize: 8192", "  textureSettings:", "    serializedVersion: 2",
             f"    filterMode: {0 if pixel_art else 1}", "    aniso: 1", "    mipBias: 0", "    wrapU: 1",
             "    wrapV: 1", "    wrapW: 1", "  nPOTScale: 0", "  lightmap: 0", "  compressionQuality: 50",
             f"  spriteMode: {2 if sprites else 1}", "  spriteExtrude: 1", "  spriteMeshType: 0",
             "  alignment: 7", "  spritePivot: {x: 0.5, y: 0}", f"  spritePixelsToUnits: {ppu}",
             f"  spriteBorder: {{x: {border}, y: {border}, z: {border}, w: {border}}}",
             "  alphaUsage: 1", "  alphaIsTransparency: 1", "  textureType: 8", "  textureShape: 1",
             "  platformSettings:", "  - serializedVersion: 3", "    buildTarget: DefaultTexturePlatform",
             "    maxTextureSize: 8192", "    textureFormat: -1", "    textureCompression: 0",
             "    compressionQuality: 50", "    crunchedCompression: 0", "  spriteSheet:",
             "    serializedVersion: 2"]
    if sprites:
        lines.append("    sprites:")
        for i, (name, (x, y, fw, fh)) in enumerate(sprites):
            sid = uuid.uuid5(uuid.NAMESPACE_URL, f"{path.name}:{name}").int % (2 ** 62)
            lines += ["    - serializedVersion: 2", f"      name: {name}",
                      "      rect:", "        serializedVersion: 2", f"        x: {x}", f"        y: {h - y - fh}",
                      f"        width: {fw}", f"        height: {fh}", "      alignment: 7",
                      "      pivot: {x: 0.5, y: 0}", "      border: {x: 0, y: 0, z: 0, w: 0}",
                      "      outline: []", "      physicsShape: []", "      tessellationDetail: 0",
                      "      bones: []", f"      spriteID: {uuid.uuid5(uuid.NAMESPACE_URL, name).hex}",
                      f"      internalID: {sid}", "      vertices: []", "      indices: ", "      edges: []",
                      "      weights: []"]
    else:
        lines.append("    sprites: []")
    lines += ["    outline: []", "    physicsShape: []", "  userData: ", "  assetBundleName: ",
              "  assetBundleVariant: ", ""]
    return "\n".join(lines)


def unity_plain_meta(path: Path) -> str:
    """.meta mínimo (audio, JSON, FBX): Unity completa el resto al importar, conservando el GUID."""
    return f"fileFormatVersion: 2\nguid: {_unity_guid(path)}\n"


def defold_atlas(frames_rel: dict[str, list[str]], fps: float) -> str:
    out = []
    for anim, imgs in frames_rel.items():
        out.append("animations {\n  id: \"%s\"\n" % anim + "".join(
            '  images {\n    image: "%s"\n  }\n' % i for i in imgs) +
            f"  playback: PLAYBACK_LOOP_FORWARD\n  fps: {int(round(fps))}\n  flip_horizontal: 0\n  flip_vertical: 0\n}}\n")
    return "".join(out) + "margin: 0\nextrude_borders: 1\ninner_padding: 0\n"


# ------------------------------------------------------------------ tilesets (Tiled)
def wangid(mask: int, fill_b: bool = False) -> str:
    """Tiled, terreno "mixed": arriba, arriba-dcha, dcha, abajo-dcha, abajo, abajo-izq, izq, arriba-izq.
    1 = terreno A, 2 = terreno B."""
    if fill_b:
        return ",".join(["2"] * 8)
    bits = [1 << 0, 1 << 1, 1 << 2, 1 << 3, 1 << 4, 1 << 5, 1 << 6, 1 << 7]  # N, NE, E, SE, S, SW, W, NW
    return ",".join("1" if mask & b else "2" for b in bits)


def tiled_tsx(meta: dict, image_name: str, size: tuple[int, int], name: str) -> str:
    t, cols = meta["tile"], meta["cols"]
    tiles = meta["tiles"]
    count = (size[0] // t) * (size[1] // t)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             f'<tileset version="1.10" tiledversion="1.11.0" name="{name}" tilewidth="{t}" tileheight="{t}" '
             f'tilecount="{count}" columns="{size[0] // t}">',
             f' <image source="{image_name}" width="{size[0]}" height="{size[1]}"/>',
             ' <wangsets>', f'  <wangset name="{name}" type="mixed" tile="-1">',
             f'   <wangcolor name="{meta.get("terrain_a", "A")}" color="#3c8d2f" tile="-1" probability="1"/>',
             f'   <wangcolor name="{meta.get("terrain_b", "B")}" color="#8d6a3c" tile="-1" probability="1"/>']
    for tl in tiles:
        if tl["mask"] == 0 and not tl.get("fill_b"):
            continue  # isla de A de una pieza: en Tiled sería igual que el relleno de B
        tid = tl["y"] * (size[0] // t) + tl["x"]
        lines.append(f'   <wangtile tileid="{tid}" wangid="{wangid(tl["mask"], tl.get("fill_b", False))}"/>')
    lines += ['  </wangset>', ' </wangsets>', '</tileset>', ""]
    _ = cols
    return "\n".join(lines)


# ------------------------------------------------------------------ manifiesto
def update_manifest(root_assets: Path, key: str, entry: dict) -> Path:
    mf = root_assets / "sparkloom_manifest.json"
    data = json.loads(mf.read_text(encoding="utf-8")) if mf.is_file() else {"version": 1, "assets": {}}
    data["assets"][key] = entry
    mf.parent.mkdir(parents=True, exist_ok=True)
    mf.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return mf


def ensure_helpers(project: Path, eng: Engine, assets_rel: str) -> list[str]:
    """Copia una vez los ayudantes del motor (cargar manifiesto, animaciones, importación)."""
    out = []
    for h in eng.helpers:
        src = ENGINE_FILES / h
        if not src.is_dir():
            continue
        for f in src.rglob("*"):
            if not f.is_file() or f.name.startswith("README"):
                continue
            rel = f.relative_to(src)
            dest = project / assets_rel / "_sparkloom" / rel
            text = f.read_text(encoding="utf-8").replace("__SPARKLOOM_ASSETS__", assets_rel)
            targets = [dest]
            # proyectos web con bundler (Vite...): una copia en src/ para importarla normalmente;
            # los archivos de public/ no se pueden importar desde el código
            if h == "web" and (project / "package.json").is_file() and (project / "src").is_dir():
                targets.append(project / "src" / "sparkloom" / rel)
            for t in targets:
                t.parent.mkdir(parents=True, exist_ok=True)
                if not t.is_file() or t.read_text(encoding="utf-8") != text:
                    t.write_text(text, encoding="utf-8")
                    out.append(str(t))
    return out


# ------------------------------------------------------------------ instalación
AUDIO_EXT = (".ogg", ".wav", ".m4a", ".mp3", ".flac")


def copy_basis_transcoder(proj: Path) -> str | None:
    """El navegador necesita el transcodificador Basis para leer KTX2: se copia de three.js a public/basis/."""
    src = proj / "node_modules" / "three" / "examples" / "jsm" / "libs" / "basis"
    if not src.is_dir():
        return None
    dest = proj / "public" / "basis"
    dest.mkdir(parents=True, exist_ok=True)
    for f in ("basis_transcoder.js", "basis_transcoder.wasm"):
        if (src / f).is_file() and not (dest / f).is_file():
            shutil.copy2(src / f, dest / f)
    return "/basis/"


def install(project: Path, subdir: str, kind_dir: str, name: str, files: list[Path], engine_id: str,
            convert_model=None, transcode=None, ppu: int = 32, extra: dict | None = None,
            web_model=None) -> dict:
    """Copia y adapta. `convert_model(src, dest, colliders, target) -> dict` (Blender) y
    `transcode(src, dest)` (ffmpeg) se inyectan para poder probarlo sin ellos.
    `web_model(glb) -> dict` (gltf-transform): optimiza el GLB en su sitio (meshopt, KTX2/WebP) y crea LODs."""
    eng = get(engine_id)
    dest = project / subdir / kind_dir / name
    dest.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    entry: dict = {"tipo": kind_dir.split("/")[0], "carpeta": f"{subdir}/{kind_dir}/{name}".strip("/")}
    # rutas del manifiesto relativas a la carpeta de assets (donde está sparkloom_manifest.json)
    rel = lambda p: Path(p).resolve().relative_to((project / subdir).resolve()).as_posix()  # noqa: E731

    def put(src: Path, target: Path | None = None) -> Path:
        target = target or dest / src.name
        if src.resolve() != target.resolve():
            shutil.copy2(src, target)
        copied.append(str(target))
        if "unity" in eng.atlas and target.suffix.lower() != ".png":
            meta = target.with_name(target.name + ".meta")
            if not meta.is_file():
                meta.write_text(unity_plain_meta(target), encoding="utf-8")
                copied.append(str(meta))
        return target

    for f in files:
        suf = f.suffix.lower()
        if suf in (".glb", ".gltf"):
            if eng.model == "none":
                entry.setdefault("avisos", []).append(f"{eng.label} no usa modelos 3D: {f.name} no se copia")
                continue
            target = dest / (f.stem + "." + eng.model)
            if convert_model:
                r = convert_model(f, target, eng.colliders, eng.fbx_target)
                copied.append(r["output"])
                entry["modelo"] = rel(r["output"])
                if r.get("collision"):
                    copied.append(r["collision"])
                    entry["colision"] = rel(r["collision"])
                    entry["formas"] = r.get("collision_shapes", {})
                if r.get("ucx"):
                    entry["colision"] = "UCX_ dentro del FBX"
                if r.get("animations"):
                    entry["animaciones"] = r["animations"]
                if web_model and eng.id == "web" and r["output"].lower().endswith(".glb"):
                    w = web_model(Path(r["output"]))
                    if w.get("ok"):
                        entry["texturas"] = w["texturas"]
                        if w["texturas"] == "ktx2":
                            b = copy_basis_transcoder(Path(project))
                            if b:
                                entry["transcoder"] = b
                        entry["lods"] = [{"ratio": x["ratio"], "archivo": rel(x["archivo"])} for x in w["lods"]]
                        copied += [x["archivo"] for x in w["lods"]]
                    entry.setdefault("avisos", []).extend(w.get("avisos", []) + ([w["motivo"]] if not w.get("ok") else []))
                    if not entry["avisos"]:
                        entry.pop("avisos")
                if "unity" in eng.atlas:
                    for p in (r["output"], r.get("collision")):
                        if p:
                            m = Path(p).with_name(Path(p).name + ".meta")
                            if not m.is_file():
                                m.write_text(unity_plain_meta(Path(p)), encoding="utf-8")
            else:
                entry["modelo"] = rel(put(f))
            continue
        if suf == ".png":
            meta_f = f.with_suffix(".json")
            meta = json.loads(meta_f.read_text(encoding="utf-8")) if meta_f.is_file() else {}
            img = put(f)
            size = Image.open(img).size
            if "frame_w" in meta:          # hoja de sprites animada
                entry.update(_sheet(eng, f, img, meta, size, dest, ppu, copied, rel, project))
            elif meta.get("tileset"):      # tileset de 47 piezas
                tsx = dest / f"{f.stem}.tsx"
                tsx.write_text(tiled_tsx(meta, img.name, size, meta.get("name", f.stem)), encoding="utf-8")
                copied.append(str(tsx))
                entry.update({"tileset": rel(tsx), "imagen": rel(img), "tile": meta["tile"]})
                if "unity" in eng.atlas:
                    _write(img.with_name(img.name + ".meta"),
                           unity_texture_meta(img, size, meta["tile"], None), copied)
                    _write(tsx.with_name(tsx.name + ".meta"), unity_plain_meta(tsx), copied)
            else:                          # imagen suelta (icono, carta, textura)
                entry.setdefault("imagenes", []).append(rel(img))
                m = re.search(r"_(albedo|normal|roughness|height|metallic)$", f.stem)
                if m:  # mapas PBR: el motor monta el material con ellos
                    entry.setdefault("material", {})[m.group(1)] = rel(img)
                if "unity" in eng.atlas:
                    _write(img.with_name(img.name + ".meta"), unity_texture_meta(img, size, ppu, None,
                                                                                 pixel_art=size[0] <= 512), copied)
            nrm = f.with_name(f.stem + "_n.png")
            if nrm.is_file():
                entry["normales"] = rel(put(nrm))
            continue
        if suf in AUDIO_EXT:
            outs = []
            for fmt in eng.audio:
                target = dest / f"{f.stem}.{fmt}"
                if suf == "." + fmt:
                    put(f, target)
                elif transcode:
                    transcode(f, target)
                    copied.append(str(target))
                    if "unity" in eng.atlas:
                        _write(target.with_name(target.name + ".meta"), unity_plain_meta(target), copied)
                else:
                    continue
                outs.append(rel(target))
            entry.setdefault("audio", []).append(outs)
            continue
        if suf == ".json" and f.with_suffix(".png").exists():
            continue  # ya convertido con su imagen
        if suf in (".tres", ".tscn", ".gdshader", ".gd", ".import"):
            continue  # recursos de Godot: no sirven en otros motores
        put(f)
        entry.setdefault("otros", []).append(rel(dest / f.name))
    entry.update(extra or {})
    copied += ensure_helpers(project, eng, subdir)
    mf = update_manifest(project / subdir, f"{kind_dir}/{name}", entry)
    copied.append(str(mf))
    return {"copiados": copied, "entrada": entry}


def _write(path: Path, text: str, copied: list):
    path.write_text(text, encoding="utf-8")
    copied.append(str(path))


def _sheet(eng: Engine, src: Path, img: Path, meta: dict, size, dest: Path, ppu: int, copied: list, rel,
           project: Path) -> dict:
    out = {"sprites": rel(img), "fps": meta.get("fps", 8), "frame": [meta["frame_w"], meta["frame_h"]],
           "animaciones": {a: len(r) for a, r in meta["animations"].items()}}
    tp = texturepacker_json(meta, img.name, size)
    for fmt in eng.atlas:
        if fmt == "texturepacker":
            _write(dest / f"{img.stem}.json", json.dumps(tp, indent=1), copied)
            out["atlas"] = rel(dest / f"{img.stem}.json")
        elif fmt == "paper2d":  # Paper2D importa el JSON de TexturePacker con esta extensión
            _write(dest / f"{img.stem}.paper2dsprites", json.dumps(tp, indent=1), copied)
            out["atlas"] = rel(dest / f"{img.stem}.paper2dsprites")
        elif fmt == "unity":
            sprites = [(f"{img.stem}_{fname}", r) for _, fname, r in frame_rects(meta)]
            _write(img.with_name(img.name + ".meta"), unity_texture_meta(img, size, ppu or meta["frame_h"], sprites),
                   copied)
            j = dest / f"{img.stem}.json"
            _write(j, json.dumps(tp, indent=1), copied)
            _write(j.with_name(j.name + ".meta"), unity_plain_meta(j), copied)
            out["atlas"] = rel(j)
        elif fmt == "defold":
            sheet = Image.open(img)
            frames_dir = dest / f"{img.stem}_frames"
            frames_dir.mkdir(exist_ok=True)
            anims: dict[str, list[str]] = {}
            for anim, fname, (x, y, w, h) in frame_rects(meta):
                p = frames_dir / f"{fname}.png"
                sheet.crop((x, y, x + w, y + h)).save(p)
                copied.append(str(p))
                anims.setdefault(anim, []).append("/" + p.resolve().relative_to(project.resolve()).as_posix())
            _write(dest / f"{img.stem}.atlas", defold_atlas(anims, meta.get("fps", 8)), copied)
            out["atlas"] = rel(dest / f"{img.stem}.atlas")
            _write(dest / f"{img.stem}.json", json.dumps(tp, indent=1), copied)
    return out
