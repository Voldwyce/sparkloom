"""Gráficos de alto nivel para juegos 3D: entornos HDR 360°, modelos web con KTX2 y LOD, lightmaps
horneados y Gaussian splats.

Lo pesado lo hacen herramientas que ya existen (ComfyUI, Blender, gltf-transform); aquí se preparan las
entradas, se arreglan los resultados (costura del panorama, rango HDR) y se dejan listos para cada motor.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

# ------------------------------------------------------------------ HDRI 360°
HDRI_PROMPT = ("equirectangular 360 degree panorama, {desc}, seamless, full spherical environment, "
               "horizon at the middle, high dynamic range lighting, no people, no text")


def seam_error(img: np.ndarray) -> float:
    """Diferencia media entre la columna izquierda y la derecha (0 = sin costura)."""
    a = img[:, :1].astype(np.float32)
    b = img[:, -1:].astype(np.float32)
    return float(np.abs(a - b).mean() / 255.0)


def fix_seam(img: np.ndarray, band: float = 0.04) -> np.ndarray:
    """Funde los bordes izquierdo y derecho para que el panorama cierre al girar 360°."""
    h, w = img.shape[:2]
    n = max(4, int(w * band))
    out = img.astype(np.float32).copy()
    left = out[:, :n].copy()
    right = out[:, w - n:].copy()
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)[None, :, None]
    # en la costura los dos lados valen su media; hacia dentro vuelven a su valor
    mid = (left[:, :1] + right[:, -1:]) / 2
    out[:, :n] = mid * (1 - t) + left * t
    tr = t[:, ::-1]
    out[:, w - n:] = right * tr + mid * (1 - tr)
    return np.clip(out, 0, 255).astype(img.dtype)


def fix_poles(img: np.ndarray, band: float = 0.03) -> np.ndarray:
    """Los polos de un equirectangular son un punto: se promedia cada fila extrema para evitar el 'pellizco'."""
    h = img.shape[0]
    n = max(2, int(h * band))
    out = img.astype(np.float32).copy()
    for rows in (range(n), range(h - n, h)):
        for i, r in enumerate(rows):
            k = (i + 1) / n if rows.start == 0 else (n - i) / n
            mean = out[r].mean(axis=0, keepdims=True)
            out[r] = out[r] * k + mean * (1 - k)
    return np.clip(out, 0, 255).astype(img.dtype)


def to_hdr(img: np.ndarray, peak: float = 16.0, knee: float = 0.8) -> np.ndarray:
    """Imagen LDR (0-255) -> radiancia lineal. Las zonas muy claras (sol, lámparas) se expanden hasta `peak`
    para que iluminen y reflejen como un HDR de verdad; el resto conserva su valor."""
    x = (img[..., :3].astype(np.float32) / 255.0) ** 2.2
    lum = x.max(axis=-1, keepdims=True)
    boost = np.where(lum > knee, 1 + (peak - 1) * ((lum - knee) / (1 - knee)) ** 2, 1.0)
    return x * boost


def write_hdr(path: Path, rgb: np.ndarray) -> Path:
    """Escribe Radiance .hdr (RGBE sin RLE): lo abren three.js (HDRLoader), Godot, Unity, Unreal y Blender."""
    h, w = rgb.shape[:2]
    v = rgb.max(axis=-1)
    m, e = np.frexp(v)
    scale = np.where(v > 1e-32, m * 256.0 / np.maximum(v, 1e-32), 0)
    rgbe = np.zeros((h, w, 4), np.uint8)
    rgbe[..., :3] = np.clip(rgb * scale[..., None], 0, 255).astype(np.uint8)
    rgbe[..., 3] = np.where(v > 1e-32, e + 128, 0).astype(np.uint8)
    path = Path(path)
    with open(path, "wb") as f:
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n" + f"-Y {h} +X {w}\n".encode())
        f.write(rgbe.tobytes())
    return path


def read_hdr(path: Path) -> np.ndarray:
    data = Path(path).read_bytes()
    head, _, rest = data.partition(b"\n\n")
    dims, _, pix = rest.partition(b"\n")
    _, h, _, w = dims.split()
    a = np.frombuffer(pix, np.uint8)[: int(h) * int(w) * 4].reshape(int(h), int(w), 4).astype(np.float32)
    f = np.where(a[..., 3] > 0, np.ldexp(1.0, a[..., 3].astype(np.int32) - 136), 0)
    return a[..., :3] * f[..., None]


def godot_environment(hdr_res: str, energy: float = 1.0) -> str:
    return f"""[gd_resource type="Environment" load_steps=4 format=3]

[ext_resource type="Texture2D" path="{hdr_res}" id="1_sky"]

[sub_resource type="PanoramaSkyMaterial" id="PanoramaSkyMaterial_1"]
panorama = ExtResource("1_sky")
energy_multiplier = {energy}

[sub_resource type="Sky" id="Sky_1"]
sky_material = SubResource("PanoramaSkyMaterial_1")

[resource]
background_mode = 2
sky = SubResource("Sky_1")
ambient_light_source = 3
reflected_light_source = 2
tonemap_mode = 4
ssao_enabled = true
glow_enabled = true
"""


def process_hdri(src: Path, out_dir: Path, name: str, peak: float = 16.0, width: int | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    src = Path(src)
    if src.suffix.lower() == ".hdr":
        lin = read_hdr(src)
        ldr = (np.clip(lin / (1 + lin), 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)
    else:
        im = Image.open(src).convert("RGB")
        if im.width != im.height * 2:  # equirectangular = 2:1
            im = im.resize((im.width, im.width // 2), Image.Resampling.LANCZOS)
        if width and im.width != width:
            im = im.resize((width, width // 2), Image.Resampling.LANCZOS)
        ldr = np.asarray(im)
        lin = None
    before = seam_error(ldr)
    ldr = fix_poles(fix_seam(ldr))
    if lin is None:
        lin = to_hdr(ldr, peak)
    hdr = write_hdr(out_dir / f"{name}.hdr", lin)
    png = out_dir / f"{name}_ldr.png"
    Image.fromarray(ldr).save(png)
    prev = out_dir / f"{name}_preview.jpg"
    Image.fromarray(ldr).resize((1024, 512)).save(prev, quality=85)
    return {"hdr": str(hdr), "ldr": str(png), "preview": str(prev), "costura_antes": round(before, 4),
            "costura_despues": round(seam_error(ldr), 4), "pico": float(lin.max().round(2)),
            "tam": [int(ldr.shape[1]), int(ldr.shape[0])]}


# ------------------------------------------------------------------ modelos web: KTX2 + LOD
def _gltf_transform() -> list[str] | None:
    exe = shutil.which("gltf-transform")
    if exe:
        return [exe]
    npx = shutil.which("npx")
    return [npx, "-y", "@gltf-transform/cli@4"] if npx else None


def ktx_available() -> bool:
    return bool(shutil.which("ktx") or shutil.which("toktx"))


def web_model(src: Path, dest: Path, lods: tuple[float, ...] = (0.5, 0.2), textures: str = "auto",
              max_texture: int = 2048, run=subprocess.run) -> dict:
    """GLB listo para web: meshopt, texturas KTX2 (si está KTX-Software) o WebP, y versiones LOD simplificadas.
    Devuelve el reparto que se apunta en el manifiesto: {modelo, lods: [{ratio, archivo}], texturas}."""
    gt = _gltf_transform()
    if not gt:
        return {"ok": False, "motivo": "sin Node/npx: instala Node.js (gltf-transform optimiza los modelos)"}
    fmt = textures
    if fmt == "auto":
        fmt = "ktx2" if ktx_available() else "webp"
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)

    def opt(inp: Path, outp: Path, ratio: float | None) -> str | None:
        cmd = gt + ["optimize", str(inp), str(outp), "--compress", "meshopt", "--texture-compress", fmt,
                    "--texture-size", str(max_texture),
               "--prune-attributes", "false"]  # conserva TEXCOORD_1 (lightmaps)
        if ratio is not None:
            cmd += ["--simplify", "true", "--simplify-ratio", str(ratio), "--simplify-error", "0.01"]
        else:
            cmd += ["--simplify", "false"]
        p = run(cmd, capture_output=True, text=True, errors="replace", timeout=900)
        if p.returncode != 0 or not outp.is_file():
            return (p.stderr or p.stdout or "falló gltf-transform")[-400:]
        return None

    err = opt(Path(src), dest, None)
    if err:
        return {"ok": False, "motivo": err}
    out = {"ok": True, "modelo": str(dest), "texturas": fmt, "lods": [],
           "antes_kb": round(Path(src).stat().st_size / 1024, 1), "despues_kb": round(dest.stat().st_size / 1024, 1)}
    for r in lods:
        lp = dest.with_name(f"{dest.stem}_lod{int(round(r * 100))}{dest.suffix}")
        e = opt(Path(src), lp, r)
        if e:
            out.setdefault("avisos", []).append(f"LOD {r}: {e[-160:]}")
        else:
            out["lods"].append({"ratio": r, "archivo": str(lp), "kb": round(lp.stat().st_size / 1024, 1)})
    if fmt == "webp" and textures == "auto":
        out.setdefault("avisos", []).append("texturas en WebP: instala KTX-Software (comando ktx) para KTX2, "
                                            "que ocupa mucha menos memoria de vídeo")
    return out


# ------------------------------------------------------------------ Gaussian splats
SPLAT_EXTS = (".spz", ".ply", ".splat", ".ksplat", ".sog")


def splat_info(path: Path) -> dict:
    """Número de gaussianas de un .ply (cabecera) y tamaño; para el resto, solo tamaño."""
    p = Path(path)
    info = {"archivo": str(p), "mb": round(p.stat().st_size / 1048576, 2)}
    if p.suffix.lower() == ".ply":
        with open(p, "rb") as f:
            head = f.read(4096).split(b"end_header")[0].decode("ascii", "replace")
        for line in head.splitlines():
            if line.startswith("element vertex"):
                info["gaussianas"] = int(line.split()[-1])
    return info


# ------------------------------------------------------------------ lightmaps
def lightmap_plan(meshes: int, texels: int) -> dict:
    """Resolución del lightmap según cuántas mallas comparten el atlas."""
    size = 512 if texels * meshes <= 512 * 8 else 1024 if texels * meshes <= 1024 * 8 else 2048
    return {"tam": size, "margen": 4 if size <= 1024 else 8}


def save_json(p: Path, data: dict) -> Path:
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return p
