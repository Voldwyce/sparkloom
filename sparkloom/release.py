"""Lanzamiento: builds por motor, subida a itch.io (butler), scripts de Steam (SteamPipe), imágenes de tienda
en los tamaños exactos y kit de prensa.

Nada de esto guarda contraseñas ni claves: butler usa su propio inicio de sesión (`butler login`) o la
variable BUTLER_API_KEY; Steam se sube con steamcmd y tu cuenta (Sparkloom solo escribe los .vdf).
"""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Tamaños de Steam (doc. de Steamworks, vigentes desde agosto de 2024) y de itch.io
STORE_SIZES = {
    "steam_header_capsule": (920, 430, True),
    "steam_small_capsule": (462, 174, True),
    "steam_main_capsule": (1232, 706, True),
    "steam_vertical_capsule": (748, 896, True),
    "steam_library_capsule": (600, 900, True),
    "steam_library_header": (920, 430, True),
    "steam_library_hero": (3840, 1240, False),     # sin logo: Steam lo pone encima
    "steam_app_icon": (184, 184, False),
    "itch_cover": (630, 500, True),
}


# ------------------------------------------------------------------ builds
def godot_presets(project: Path) -> list[dict]:
    f = project / "export_presets.cfg"
    if not f.is_file():
        return []
    out, cur = [], None
    for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
        if re.match(r"^\[preset\.\d+\]$", line):
            cur = {}
            out.append(cur)
        elif cur is not None and "=" in line and not line.startswith("["):
            k, v = line.split("=", 1)
            if k in ("name", "platform", "export_path"):
                cur[k] = v.strip().strip('"')
        elif line.startswith("[preset.") and line.endswith(".options]"):
            cur = None
    return out


def build_commands(engine: str, project: Path, out: Path, godot_exe: str = "godot",
                   presets: list[str] | None = None) -> list[dict]:
    """Comandos de build según el motor. No los ejecuta: los devuelve para ejecutarlos o enseñarlos."""
    cmds = []
    if engine == "godot":
        ps = godot_presets(project)
        if not ps:
            raise SystemExit("No hay export_presets.cfg: crea los presets en Godot (Proyecto > Exportar) una vez")
        for p in ps:
            if presets and p["name"] not in presets:
                continue
            ext = Path(p.get("export_path", "")).suffix or {"Web": ".html", "Windows Desktop": ".exe"}.get(
                p.get("platform", ""), "")
            dest = out / re.sub(r"[^a-z0-9]+", "-", p["name"].lower()).strip("-") / (project.name + ext)
            cmds.append({"nombre": p["name"], "salida": str(dest.parent),
                         "cmd": [godot_exe, "--headless", "--path", str(project), "--export-release", p["name"],
                                 str(dest)]})
    elif engine == "web":
        cmds.append({"nombre": "web", "salida": str(project / "dist"), "cmd": [shutil.which("npm") or "npm", "run", "build"],
                     "cwd": str(project)})
    elif engine == "unity":
        unity = shutil.which("Unity") or "Unity"
        for target, method in (("windows", "SparkloomBuild.Windows"), ("web", "SparkloomBuild.WebGL")):
            cmds.append({"nombre": target, "salida": str(out / target),
                         "cmd": [unity, "-batchmode", "-quit", "-projectPath", str(project), "-executeMethod", method,
                                 "-sparkloomOut", str(out / target), "-logFile", str(out / f"unity_{target}.log")]})
    elif engine == "unreal":
        uproject = next(project.glob("*.uproject"), None)
        uat = "RunUAT.bat"
        cmds.append({"nombre": "windows", "salida": str(out / "windows"),
                     "cmd": [uat, "BuildCookRun", f"-project={uproject}", "-noP4", "-platform=Win64",
                             "-clientconfig=Shipping", "-build", "-cook", "-stage", "-pak", "-archive",
                             f"-archivedirectory={out / 'windows'}"]})
    else:
        raise SystemExit(f"Build automático no disponible para '{engine}': usa el comando de tu motor y luego "
                         "`sparkloom publish-itch <carpeta>`")
    return cmds


def run_commands(cmds: list[dict], timeout: float = 3600) -> list[dict]:
    res = []
    for c in cmds:
        Path(c["salida"]).mkdir(parents=True, exist_ok=True)
        try:
            p = subprocess.run(c["cmd"], cwd=c.get("cwd"), capture_output=True, text=True, errors="replace",
                               timeout=timeout)
            ok = p.returncode == 0
            res.append({"nombre": c["nombre"], "ok": ok, "salida": c["salida"],
                        "log": (p.stdout + p.stderr)[-1500:] if not ok else ""})
        except FileNotFoundError as e:
            res.append({"nombre": c["nombre"], "ok": False, "salida": c["salida"], "log": f"no encontrado: {e}"})
    return res


def folder_size(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else 0


# ------------------------------------------------------------------ itch.io y Steam
def butler_command(folder: Path, target: str, channel: str, version: str | None = None) -> list[str]:
    """target = usuario/juego en itch.io; channel = windows, linux, mac, html5..."""
    cmd = ["butler", "push", str(folder), f"{target}:{channel}"]
    if version:
        cmd += ["--userversion", version]
    return cmd


def steam_scripts(out: Path, app_id: str, depots: dict[str, str], desc: str = "Sparkloom build",
                  branch: str = "") -> dict:
    """app_build y depot_build (.vdf) para SteamPipe. depots = {id_depot: carpeta_del_build}."""
    out.mkdir(parents=True, exist_ok=True)
    depot_lines = []
    files = []
    for depot_id, folder in depots.items():
        d = out / f"depot_build_{depot_id}.vdf"
        d.write_text(f'"DepotBuildConfig"\n{{\n\t"DepotID" "{depot_id}"\n\t"ContentRoot" "{Path(folder).resolve()}"\n'
                     f'\t"FileMapping"\n\t{{\n\t\t"LocalPath" "*"\n\t\t"DepotPath" "."\n\t\t"recursive" "1"\n\t}}\n'
                     f'\t"FileExclusion" "*.pdb"\n}}\n', encoding="utf-8")
        files.append(str(d))
        depot_lines.append(f'\t\t"{depot_id}" "{d.name}"')
    app = out / f"app_build_{app_id}.vdf"
    app.write_text(f'"AppBuild"\n{{\n\t"AppID" "{app_id}"\n\t"Desc" "{desc}"\n\t"BuildOutput" "{(out / "salida").resolve()}"\n'
                   f'\t"ContentRoot" ""\n\t"SetLive" "{branch}"\n\t"Depots"\n\t{{\n' + "\n".join(depot_lines) +
                   "\n\t}\n}\n", encoding="utf-8")
    files.append(str(app))
    return {"archivos": files,
            "comando": f'steamcmd +login <tu_usuario> +run_app_build "{app.resolve()}" +quit',
            "nota": "Ejecútalo tú: steamcmd pide tu contraseña y Steam Guard. SetLive vacío = no publica la build."}


# ------------------------------------------------------------------ imágenes de tienda
def interest_center(img: Image.Image) -> tuple[float, float]:
    """Centro de interés (bordes y saturación) para recortar sin cortar lo importante."""
    small = img.convert("RGB").resize((96, 96))
    a = np.asarray(small, np.float32) / 255
    g = a.mean(2)
    edges = np.abs(np.diff(g, axis=0, prepend=g[:1])) + np.abs(np.diff(g, axis=1, prepend=g[:, :1]))
    sat = a.max(2) - a.min(2)
    w = edges * 2 + sat
    w = np.maximum(w - np.median(w), 0) ** 2 + 1e-9   # lo que destaca sobre el fondo
    ys, xs = np.mgrid[0:96, 0:96]
    return float((xs * w).sum() / w.sum() / 96), float((ys * w).sum() / w.sum() / 96)


def smart_crop(img: Image.Image, w: int, h: int) -> Image.Image:
    sw, sh = img.size
    scale = max(w / sw, h / sh)
    big = img.resize((max(w, round(sw * scale)), max(h, round(sh * scale))), Image.Resampling.LANCZOS)
    cx, cy = interest_center(img)
    x = int(min(max(cx * big.width - w / 2, 0), big.width - w))
    y = int(min(max(cy * big.height - h / 2, 0), big.height - h))
    return big.crop((x, y, x + w, y + h))


def text_logo(title: str, font_path: Path | None, w: int = 1280, h: int = 720, color=(255, 255, 255),
              outline=(20, 18, 26)) -> Image.Image:
    """Logo de texto con contorno y sombra (si no tienes uno propio)."""
    size = h // 2
    while size > 10:
        try:
            font = ImageFont.truetype(str(font_path), size) if font_path else ImageFont.truetype("DejaVuSans-Bold.ttf", size)
        except OSError:
            font = ImageFont.load_default(size)
        bbox = ImageDraw.Draw(Image.new("L", (1, 1))).multiline_textbbox((0, 0), title, font=font, align="center")
        if bbox[2] - bbox[0] <= w * 0.92 and bbox[3] - bbox[1] <= h * 0.85:
            break
        size -= 4
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pos = ((w - tw) / 2 - bbox[0], (h - th) / 2 - bbox[1])
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).multiline_text((pos[0] + size * 0.04, pos[1] + size * 0.06), title, font=font,
                                          fill=(0, 0, 0, 160), align="center")
    im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(size * 0.03)))
    d.multiline_text(pos, title, font=font, fill=color, align="center", stroke_width=max(2, size // 14),
                     stroke_fill=outline)
    return im


def store_art(key_art: Path, title: str, out: Path, logo: Path | None = None, font: Path | None = None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    art = Image.open(key_art).convert("RGB")
    lg = Image.open(logo).convert("RGBA") if logo else text_logo(title, font)
    lg_bbox = lg.getbbox() or (0, 0, lg.width, lg.height)
    lg = lg.crop(lg_bbox)
    made = {}
    for name, (w, h, with_logo) in STORE_SIZES.items():
        im = smart_crop(art, w, h).convert("RGBA")
        if with_logo:
            vertical = h > w
            box_w, box_h = (w * 0.86, h * 0.3) if vertical else (w * 0.62, h * 0.5)
            s = min(box_w / lg.width, box_h / lg.height)
            L = lg.resize((max(1, int(lg.width * s)), max(1, int(lg.height * s))), Image.Resampling.LANCZOS)
            # degradado para que el logo se lea sobre cualquier arte
            grad = Image.new("L", (w, h), 0)
            gd = ImageDraw.Draw(grad)
            for y in range(h):
                k = max(0.0, (y / h - (0.55 if vertical else 0.45)) / 0.55)
                gd.line([(0, y), (w, y)], fill=int(170 * min(1, k)))
            im.alpha_composite(Image.merge("RGBA", (Image.new("L", (w, h), 0),) * 3 + (grad,)))
            x = (w - L.width) // 2 if vertical or name == "steam_small_capsule" else int(w * 0.05)
            y = int(h * 0.62) if vertical else (h - L.height) // 2 if name == "steam_small_capsule" else int(
                h - L.height - h * 0.08)
            im.alpha_composite(L, (x, max(0, y)))
        p = out / (f"{name}.jpg" if name == "steam_app_icon" else f"{name}.png")
        (im.convert("RGB") if p.suffix == ".jpg" else im).save(p, quality=92)
        made[name] = str(p)
    logo_png = out / "steam_library_logo.png"
    s = min(1280 / lg.width, 720 / lg.height, 1.0) if lg.width > 1280 or lg.height > 720 else 1.0
    lg.resize((int(lg.width * s), int(lg.height * s)), Image.Resampling.LANCZOS).save(logo_png)
    made["steam_library_logo"] = str(logo_png)
    return made


def pick_screenshots(paths: list[Path], n: int = 6) -> list[Path]:
    """Elige capturas nítidas y distintas entre sí (para la tienda)."""
    feats = []
    for p in paths:
        a = np.asarray(Image.open(p).convert("RGB").resize((64, 36)), np.float32)
        g = a.mean(2)
        sharp = float(np.abs(np.diff(g, axis=0)).mean() + np.abs(np.diff(g, axis=1)).mean())
        feats.append((p, sharp, a.reshape(-1) / 255))
    feats = [f for f in feats if f[1] > 1.0] or feats
    chosen = []
    for p, sharp, v in sorted(feats, key=lambda t: -t[1]):
        if all(np.abs(v - c[2]).mean() > 0.08 for c in chosen):
            chosen.append((p, sharp, v))
        if len(chosen) == n:
            break
    return [c[0] for c in chosen]


def screenshots_1080(paths: list[Path], out: Path) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for i, p in enumerate(paths):
        im = Image.open(p).convert("RGB")
        im = smart_crop(im, 1920, 1080) if im.size != (1920, 1080) else im
        q = out / f"captura_{i + 1:02d}.png"
        im.save(q)
        res.append(str(q))
    return res


# ------------------------------------------------------------------ kit de prensa
def presskit(out: Path, info: dict, images: list[str], trailer: str | None = None) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    copied = []
    for p in images:
        q = out / Path(p).name
        if Path(p).resolve() != q.resolve():
            shutil.copy2(p, q)
        copied.append(q.name)
    if trailer and Path(trailer).is_file():
        shutil.copy2(trailer, out / Path(trailer).name)
        trailer = Path(trailer).name
    e = lambda s: html.escape(str(s or ""))  # noqa: E731
    feats = "".join(f"<li>{e(f)}</li>" for f in info.get("caracteristicas", []))
    facts = "".join(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in info.get("datos", {}).items())
    links = "".join(f'<li><a href="{e(u)}">{e(n)}</a></li>' for n, u in info.get("enlaces", {}).items())
    gallery = "".join(f'<a href="{e(c)}"><img src="{e(c)}" loading="lazy"></a>' for c in copied)
    video = f'<video controls src="{e(trailer)}"></video>' if trailer else ""
    page = f"""<!doctype html><html lang="{e(info.get('idioma', 'es'))}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(info.get('titulo'))} · kit de prensa</title>
<style>body{{font-family:system-ui,sans-serif;max-width:960px;margin:auto;padding:24px;background:#111;color:#eee;line-height:1.5}}
img,video{{max-width:100%;border-radius:8px}}.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px}}
th{{text-align:left;padding-right:16px;color:#aaa}}a{{color:#8cf}}</style>
<h1>{e(info.get('titulo'))}</h1><p><b>{e(info.get('lema'))}</b></p>{video}
<h2>Descripción</h2><p>{e(info.get('descripcion'))}</p>
<h2>Características</h2><ul>{feats}</ul>
<h2>Datos</h2><table>{facts}</table>
<h2>Imágenes</h2><div class="g">{gallery}</div>
<h2>Enlaces</h2><ul>{links}</ul>
<h2>Contacto</h2><p>{e(info.get('contacto'))}</p></html>"""
    (out / "index.html").write_text(page, encoding="utf-8")
    (out / "datos.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    return out / "index.html"
