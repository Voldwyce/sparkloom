"""`sparkloom verify`: comprueba que lo instalado en el proyecto se puede abrir de verdad.

Siempre (sin motor): GLB/FBX bien formados, imágenes, audio decodificable, atlas dentro de su imagen,
Tiled .tsx, .meta de Unity (GUID únicos, cortes dentro de la imagen), recursos de Godot (rutas res://
que existen, sub-recursos definidos) y el manifiesto.
Con Godot instalado: importa el proyecto sin ventana y carga cada recurso con el propio motor.
"""
from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

GODOT_VERIFY = Path(__file__).resolve().parent.parent / "godot_files" / "verify" / "sparkloom_verify.gd"


def check_glb(p: Path) -> str | None:
    data = p.read_bytes()
    if len(data) < 20:
        return "archivo demasiado corto"
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2:
        return "no es glTF 2 binario"
    if length != len(data):
        return f"longitud declarada {length} ≠ real {len(data)}"
    clen, ctype = struct.unpack_from("<I4s", data, 12)
    if ctype != b"JSON":
        return "falta el bloque JSON"
    try:
        js = json.loads(data[20:20 + clen])
    except json.JSONDecodeError as e:
        return f"JSON interno roto: {e}"
    if not js.get("meshes") and not js.get("animations"):
        return "sin mallas ni animaciones"
    for i, acc in enumerate(js.get("accessors", [])):
        bv = acc.get("bufferView")
        if bv is not None and bv >= len(js.get("bufferViews", [])):
            return f"accessor {i} apunta a un bufferView que no existe"
    return None


def check_fbx(p: Path) -> str | None:
    head = p.read_bytes()[:23]
    if head.startswith(b"Kaydara FBX Binary"):
        return None
    if b"FBXHeaderExtension" in p.read_bytes()[:4096]:
        return None   # FBX ASCII
    return "no parece un FBX"


def check_image(p: Path) -> str | None:
    try:
        with Image.open(p) as im:
            im.verify()
        return None
    except Exception as e:  # noqa: BLE001
        return f"imagen ilegible: {e}"


def check_audio(p: Path) -> str | None:
    from . import audio
    try:
        x = audio.read(p)
    except Exception as e:  # noqa: BLE001
        return f"audio ilegible: {str(e)[:120]}"
    return None if len(x) > 100 else "audio vacío"


def check_atlas(p: Path) -> str | None:
    try:
        js = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return f"JSON roto: {e}"
    if "frames" not in js or "meta" not in js:
        return None   # otro JSON (manifiesto, diálogos...)
    img = p.parent / js["meta"].get("image", "")
    if not img.is_file():
        return f"falta la imagen {img.name}"
    w, h = Image.open(img).size
    for name, fr in js["frames"].items():
        f = fr["frame"]
        if f["x"] < 0 or f["y"] < 0 or f["x"] + f["w"] > w or f["y"] + f["h"] > h:
            return f"el frame {name} se sale de la imagen"
    for anim, names in js.get("animations", {}).items():
        missing = [n for n in names if n not in js["frames"]]
        if missing:
            return f"la animación {anim} usa frames que no existen: {missing[:3]}"
    return None


def check_tsx(p: Path) -> str | None:
    try:
        root = ET.parse(p).getroot()
    except ET.ParseError as e:
        return f"XML roto: {e}"
    img = root.find("image")
    if img is None or not (p.parent / img.get("source", "")).is_file():
        return "falta la imagen del tileset"
    count = int(root.get("tilecount", "0"))
    for wt in root.iter("wangtile"):
        if int(wt.get("tileid", "-1")) >= count:
            return f"wangtile fuera de rango: {wt.get('tileid')}"
    return None


GODOT_EXT_RE = re.compile(r'\[ext_resource[^\]]*path="([^"]+)"[^\]]*id="([^"]+)"')


def check_godot_resource(p: Path, project: Path) -> str | None:
    text = p.read_text(encoding="utf-8", errors="replace")
    if not text.startswith(("[gd_resource", "[gd_scene")):
        return "cabecera de recurso de Godot no válida"
    ext_ids = set()
    for path, rid in GODOT_EXT_RE.findall(text):
        ext_ids.add(rid)
        if path.startswith("res://") and not (project / path[6:]).exists():
            return f"ruta que no existe: {path}"
    sub_ids = set(re.findall(r'\[sub_resource[^\]]*id="([^"]+)"', text))
    for used in re.findall(r'ExtResource\("([^"]+)"\)', text):
        if used not in ext_ids:
            return f"ExtResource sin declarar: {used}"
    for used in re.findall(r'SubResource\("([^"]+)"\)', text):
        if used not in sub_ids:
            return f"SubResource sin declarar: {used}"
    if text.count("[") != text.count("]"):
        return "corchetes desequilibrados"
    return None


def check_unity_meta(p: Path, guids: dict) -> str | None:
    text = p.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^guid:\s*([0-9a-f]{32})\s*$", text, re.M)
    if not m:
        return "sin GUID válido"
    other = guids.setdefault(m.group(1), p)
    if other != p:
        return f"GUID repetido con {other.name}"
    asset = p.with_name(p.name[:-5])
    if not asset.exists():
        return "meta huérfano (no existe el archivo)"
    if asset.suffix.lower() == ".png" and "spriteSheet" in text:
        w, h = Image.open(asset).size
        for x, y, rw, rh in re.findall(r"x: (\d+)\n\s+y: (\d+)\n\s+width: (\d+)\n\s+height: (\d+)", text):
            if int(x) + int(rw) > w or int(y) + int(rh) > h:
                return "un sprite cortado se sale de la imagen"
    return None


CHECKS = {".glb": check_glb, ".fbx": check_fbx, ".png": check_image, ".jpg": check_image, ".webp": check_image,
          ".ogg": check_audio, ".wav": check_audio, ".m4a": check_audio, ".mp3": check_audio,
          ".json": check_atlas, ".paper2dsprites": check_atlas, ".tsx": check_tsx}


def static_checks(project: Path, assets: Path) -> dict:
    errors, ok = [], 0
    guids: dict = {}
    for p in sorted(assets.rglob("*")):
        if not p.is_file() or "/_sparkloom/" in p.as_posix():
            continue
        ext = p.suffix.lower()
        err = None
        if ext in CHECKS:
            err = CHECKS[ext](p)
        elif ext in (".tres", ".tscn"):
            err = check_godot_resource(p, project)
        elif ext == ".meta":
            err = check_unity_meta(p, guids)
        else:
            continue
        if err:
            errors.append({"archivo": p.relative_to(project).as_posix(), "error": err})
        else:
            ok += 1
    mf = assets / "sparkloom_manifest.json"
    if mf.is_file():
        data = json.loads(mf.read_text(encoding="utf-8"))
        for key, e in data.get("assets", {}).items():
            for k in ("modelo", "colision", "sprites", "atlas", "tileset", "imagen"):
                v = e.get(k)
                if isinstance(v, str) and v.endswith((".glb", ".fbx", ".png", ".json", ".tsx", ".paper2dsprites")) \
                        and not (assets / v).is_file():
                    errors.append({"archivo": f"sparkloom_manifest.json ({key})", "error": f"falta {v}"})
            for group in e.get("audio", []):
                for v in group:
                    if not (assets / v).is_file():
                        errors.append({"archivo": f"sparkloom_manifest.json ({key})", "error": f"falta {v}"})
    return {"revisados": ok, "errores": errors}


def godot_checks(exe: str, project: Path, subdir: str, timeout: float = 600) -> dict:
    """Importa el proyecto sin ventana y carga cada recurso con Godot."""
    if not (shutil.which(exe) or Path(exe).is_file()):
        return {"estado": "saltado", "motivo": f"no encuentro Godot ('{exe}')"}
    dest = project / "addons" / "sparkloom_playtest"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(GODOT_VERIFY, dest / "sparkloom_verify.gd")
    imp = subprocess.run([exe, "--headless", "--path", str(project), "--import"], capture_output=True, text=True,
                         errors="replace", timeout=timeout)
    run = subprocess.run([exe, "--headless", "--path", str(project), "-s",
                          "res://addons/sparkloom_playtest/sparkloom_verify.gd", "--", f"--root=res://{subdir}"],
                         capture_output=True, text=True, errors="replace", timeout=timeout)
    log = imp.stdout + imp.stderr + run.stdout + run.stderr
    m = re.search(r"SPARKLOOM_VERIFY (\{.*\})", log)
    res = json.loads(m.group(1)) if m else {"ok": 0, "errores": ["el script de verificación no terminó"]}
    from .playtest import parse_log
    pl = parse_log(log)
    res["errores_motor"] = pl["errores"]
    res["estado"] = "ok" if not res.get("errores") and not pl["errores"] else "FALLO"
    return res


def verify(project: Path, subdir: str, engine: str, godot_exe: str | None = None) -> dict:
    assets = project / subdir
    if not assets.is_dir():
        raise SystemExit(f"No hay assets de Sparkloom en {assets}")
    res = {"proyecto": str(project), "motor": engine, "estatico": static_checks(project, assets)}
    if engine == "godot":
        res["godot"] = godot_checks(godot_exe or "godot", project, subdir)
    ok = not res["estatico"]["errores"] and res.get("godot", {}).get("estado") in (None, "ok", "saltado")
    res["ok"] = ok
    return res
