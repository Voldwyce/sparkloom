"""trompe y anymove (patch.gg, Apache 2.0) con el ComfyUI local en vez de fal.ai.

- trompe: texturiza un nivel entero desde su esbozo gris. Planifica cámaras donde puede estar el jugador, pinta lo que
  ve cada una, lo proyecta y hornea una textura. La planificación, proyección y horneado ya eran locales (navegador);
  Sparkloom añade dos modelos ('local-edit' y 'local-fill') que piden cada vista a ComfyUI a través del puente
  (sparkloom/bridge.py, POST /v1/paint).
- anymove: animaciones para cualquier criatura a partir de un vídeo con dos cámaras. Lector de articulaciones, ajuste
  del esqueleto y empaquetado ya eran locales; Sparkloom añade el modelo de vídeo 'local' (Wan 2.2 en ComfyUI) en
  lugar de MiniMax H3 en fal. Experimental: los modelos de vídeo locales mantienen peor las dos vistas sincronizadas.
"""
from __future__ import annotations

import base64
import io
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

from . import comfy

REPO = Path(__file__).resolve().parent.parent
EXTERNOS = REPO / "externos"

TROMPE_GIT = "https://github.com/patch-gg/trompe"
TROMPE_COMMIT = "ba9ef76687f57eef157057c7592d26e59c805992"
ANYMOVE_GIT = "https://github.com/patch-gg/anymove"
ANYMOVE_COMMIT = "8b42c4818ea702de90edd7f2cb22195b6a34dbf0"
TORCH = ["torch==2.11.0", "--index-url", "https://download.pytorch.org/whl/cu128"]


class PatchError(RuntimeError):
    pass


# --------------------------------------------------------------------- enganches
def _apply(path: Path, anchor: str, new: str, marker: str) -> bool:
    """Sustituye anchor por new una vez. Idempotente: si marker ya está, no toca nada."""
    src = path.read_text(encoding="utf-8")
    if marker in src:
        return False
    if anchor not in src:
        raise PatchError(f"{path.name} ha cambiado en esta versión: no encuentro dónde enganchar Sparkloom")
    path.write_text(src.replace(anchor, new, 1), encoding="utf-8")
    return True


TROMPE_PROVIDER = """// Sparkloom: pinta cada vista con el ComfyUI local a través del puente de Sparkloom (sin fal ni coste).
import type { EditInput, EditModel } from './models';
import type { EditResult } from './fal';

export async function runLocal(model: EditModel, input: EditInput, signal?: AbortSignal): Promise<EditResult> {
  const t0 = performance.now();
  const body = { kind: model.endpoint.slice('sparkloom:'.length), ...model.input(input) };
  const res = await fetch('/api/sparkloom/paint', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal,
  });
  if (!res.ok) throw new Error(`Sparkloom/ComfyUI ${res.status}: ${await res.text()}`);
  const image = await createImageBitmap(await res.blob());
  return { image, seconds: (performance.now() - t0) / 1000, requestId: res.headers.get('x-sparkloom-id') ?? 'local' };
}
"""

TROMPE_MODELS = """export const MODELS: Record<string, EditModel> = {
  // Sparkloom: ComfyUI local (workflows nivel_pintar / nivel_rellenar, o edit / inpaint)
  'local-edit': {
    key: 'local-edit', label: 'Local (ComfyUI)', endpoint: 'sparkloom:edit', mask: null, price: 0,
    input: (i) => ({ prompt: prompts.caption(i.prompt), image: i.imageUrl, seed: i.seed, size: i.size }),
  },
  'local-fill': {
    key: 'local-fill', label: 'Local fill (ComfyUI)', endpoint: 'sparkloom:fill', mask: 'white', price: 0,
    input: (i) => ({ prompt: prompts.instruction(i.prompt), image: i.imageUrl, seed: i.seed, size: i.size,
      ...(i.maskUrl && i.prompt.mode !== 'first' ? { mask: i.maskUrl } : {}) }),
  },
"""

ANYMOVE_HOOK = '''"""Sparkloom: el modelo de vídeo 'local' de anymove, con ComfyUI (Wan 2.2). Generado por Sparkloom."""
import os
import sys

sys.path.insert(0, os.environ["SPARKLOOM_ROOT"])
from sparkloom import patchgg as _pg  # noqa: E402


def film(ref, prompt, out, seconds=5, seed=None):
    return _pg.film(ref, prompt, out, seconds, seed)
'''


def patch_trompe(root: Path) -> list[str]:
    done = []
    prov = root / "src" / "providers"
    ts = prov / "sparkloom.ts"
    if not ts.exists() or ts.read_text(encoding="utf-8") != TROMPE_PROVIDER:
        ts.write_text(TROMPE_PROVIDER, encoding="utf-8")
        done.append("src/providers/sparkloom.ts")
    if _apply(prov / "fal.ts", "import type { EditInput, EditModel } from './models';\n",
              "import type { EditInput, EditModel } from './models';\nimport { runLocal } from './sparkloom';\n",
              "from './sparkloom'"):
        done.append("fal.ts (import)")
    if _apply(prov / "fal.ts",
              "Promise<EditResult> {\n  const t0 = performance.now();\n",
              "Promise<EditResult> {\n  if (model.endpoint.startsWith('sparkloom:')) return runLocal(model, input, signal);\n"
              "  const t0 = performance.now();\n", "return runLocal("):
        done.append("fal.ts (runEdit)")
    if _apply(prov / "models.ts", "export const MODELS: Record<string, EditModel> = {\n", TROMPE_MODELS, "'local-edit'"):
        done.append("models.ts")
    if _apply(root / "vite.config.ts", "  server: { port: 5178, strictPort: false },",
              "  server: { port: 5178, strictPort: false, proxy: { '/api/sparkloom': { "
              "target: process.env.SPARKLOOM_BRIDGE ?? 'http://127.0.0.1:8765', changeOrigin: true, "
              "rewrite: (p) => p.replace(/^\\/api\\/sparkloom/, '/v1') } } },", "/api/sparkloom"):
        done.append("vite.config.ts")
    if _apply(root / "scripts" / "texture.mjs", "if (!process.env.FAL_KEY && !a['plan-only']) {",
              "if (!process.env.FAL_KEY && !a['plan-only'] && !(a.first.startsWith('local') && a.fill.startsWith('local'))) {",
              "a.first.startsWith('local')"):
        done.append("texture.mjs")
    return done


def patch_anymove(root: Path) -> list[str]:
    done = []
    gen = root / "mocap" / "generate.py"
    if _apply(gen, "def one(name, prompt, url, seconds, out, seed=None):\n",
              "def one(name, prompt, url, seconds, out, seed=None):\n"
              "    if name == \"local\":  # Sparkloom: Wan 2.2 en el ComfyUI local, sin fal ni coste\n"
              "        import sparkloomvideo\n"
              "        try:\n"
              "            sparkloomvideo.film(REF, prompt, out / \"local.mp4\", seconds, seed)\n"
              "        except Exception as e:  # noqa: BLE001\n"
              "            print(name, \"FAILED\", str(e)[:300], flush=True)\n"
              "            return\n"
              "        print(name, \"ok\", flush=True)\n"
              "        return\n", "sparkloomvideo"):
        done.append("generate.py (one)")
    if _apply(gen, "    url = fal.upload(ref)\n",
              "    REF = ref\n    url = fal.upload(ref) if any(n != \"local\" for n in names) else None\n", "REF = ref"):
        done.append("generate.py (subida)")
    if _apply(root / "tools" / "film.sh", "models=${3:-h3max}", "models=${3:-${ANYMOVE_VIDEO:-h3max}}",
              "ANYMOVE_VIDEO"):
        done.append("film.sh")
    hook = root / "sparkloomvideo.py"
    if not hook.exists() or hook.read_text(encoding="utf-8") != ANYMOVE_HOOK:
        hook.write_text(ANYMOVE_HOOK, encoding="utf-8")
        done.append("sparkloomvideo.py")
    return done


# --------------------------------------------------------------------- instalación
def _fetch(git: str, commit: str, dest: Path, src: Path | None) -> None:
    if src:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns(".git", "node_modules", ".venv", "runs", "video"))
        return
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", git, str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", "--", "."], check=True)  # quita enganches viejos
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", commit], check=True)


def trompe_dir() -> Path:
    return EXTERNOS / "trompe"


def anymove_dir() -> Path:
    return EXTERNOS / "anymove"


def trompe_installed(base: Path | None = None) -> bool:
    return ((base or trompe_dir()) / "src" / "providers" / "sparkloom.ts").is_file()


def anymove_installed(base: Path | None = None) -> bool:
    return ((base or anymove_dir()) / "sparkloomvideo.py").is_file()


def install_trompe(dest: Path | None = None, src: Path | None = None, deps: bool = True) -> dict:
    dest = dest or trompe_dir()
    _fetch(TROMPE_GIT, TROMPE_COMMIT, dest, src)
    done = patch_trompe(dest)
    if deps:
        npm = shutil.which("npm") or shutil.which("npm.cmd")
        npx = shutil.which("npx") or shutil.which("npx.cmd")
        if not npm:
            raise PatchError("trompe necesita Node.js: winget install OpenJS.NodeJS.LTS")
        subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=dest, check=True)
        subprocess.run([npx, "playwright", "install", "chromium"], cwd=dest, check=False)
    return {"trompe": str(dest), "version": TROMPE_COMMIT[:7], "licencia": "Apache-2.0 (patch.gg)", "enganches": done}


def install_anymove(dest: Path | None = None, src: Path | None = None, deps: bool = True) -> dict:
    dest = dest or anymove_dir()
    _fetch(ANYMOVE_GIT, ANYMOVE_COMMIT, dest, src)
    done = patch_anymove(dest)
    res = {"anymove": str(dest), "version": ANYMOVE_COMMIT[:7], "licencia": "Apache-2.0 (patch.gg)", "enganches": done}
    if deps:
        venv = dest / ".venv"
        if not venv.exists():
            py = ["py", "-3.11"] if os.name == "nt" and shutil.which("py") else [shutil.which("python3.11") or sys.executable]
            subprocess.run([*py, "-m", "venv", str(venv)], check=True)
        vpy = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run([str(vpy), "-m", "pip", "install", "-q", *TORCH], check=True)
        subprocess.run([str(vpy), "-m", "pip", "install", "-q", "-r", str(dest / "requirements.txt")], check=True)
        res["python"] = str(vpy)
    return res


# --------------------------------------------------------------------- ComfyUI
def _decode(data_url: str) -> bytes:
    if "," in data_url and data_url.startswith("data:"):
        data_url = data_url.split(",", 1)[1]
    return base64.b64decode(data_url)


def _client(cfg):
    return comfy.Comfy(cfg.get("comfy", "url"), cfg.get("comfy", "output_dir") or None,
                       int(cfg.get("comfy", "timeout_s")))


def _pick(cfg, *names: str) -> str:
    for n in names:
        if cfg.has_workflow(n):
            return n
    raise PatchError(f"Falta el workflow {names[0]}_api.json (o {names[-1]}_api.json): mira workflows/README.md")


def paint(req: dict, cfg, work: Path, client=None) -> bytes:
    """Una vista de trompe: 'edit' (sin máscara, la vista entera) o 'fill' (rellena lo blanco de la máscara)."""
    from PIL import Image  # noqa: PLC0415
    work.mkdir(parents=True, exist_ok=True)
    size = int(req.get("size") or 1024)
    tag = f"nivel_{random.randint(0, 1 << 30):x}"
    img_p = work / f"{tag}.png"
    Image.open(io.BytesIO(_decode(req["image"]))).convert("RGB").save(img_p)
    c = client or _client(cfg)
    fill = req.get("kind") == "fill" and req.get("mask")
    name = _pick(cfg, "nivel_rellenar", "inpaint") if fill else _pick(cfg, "nivel_pintar", "edit")
    wf = comfy.load_workflow(cfg.workflow(name))
    images = {}
    if fill:
        m = Image.open(io.BytesIO(_decode(req["mask"]))).convert("L").point(lambda v: 255 if v > 127 else 0)
        m_p = work / f"{tag}_mask.png"
        Image.merge("RGB", (m, m, m)).save(m_p)
        images["SPARKLOOM_MASK"] = c.upload_image(m_p)
    p = comfy.patch(wf, prompt=req.get("prompt", ""), image=c.upload_image(img_p), images=images or None,
                    seed=int(req["seed"]) if req.get("seed") is not None else None, width=size, height=size)
    outs = c.run(p, work / tag, (".png", ".jpg", ".webp"))
    if not outs:
        raise PatchError("ComfyUI no devolvió ninguna imagen")
    im = Image.open(outs[0]).convert("RGB")
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    shutil.rmtree(work / tag, ignore_errors=True)
    img_p.unlink(missing_ok=True)
    return buf.getvalue()


def video_size(w: int, h: int, width: int = 832) -> tuple[int, int]:
    """Tamaño para Wan con el aspecto del fotograma de referencia, en múltiplos de 16."""
    return width, max(16, int(round(width * h / w / 16)) * 16)


def film(ref, prompt: str, out, seconds: int = 5, seed=None, cfg=None, client=None) -> Path:
    """Un clip de dos cámaras para anymove con el workflow de vídeo local (anymove_video, o vfx_video)."""
    from PIL import Image  # noqa: PLC0415
    from . import config  # noqa: PLC0415
    cfg = cfg or config.load(os.environ.get("SPARKLOOM_CONFIG"), profile=os.environ.get("SPARKLOOM_PROFILE"))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    name = _pick(cfg, "anymove_video", "vfx_video")
    wf = comfy.load_workflow(cfg.workflow(name))
    c = client or _client(cfg)
    with Image.open(ref) as im:
        w, h = video_size(*im.size, int(cfg.get("anymove", "width") or 832))
    frames = seconds * int(cfg.get("anymove", "fps") or 16) + 1  # Wan 2.2 14B: 16 fps; la 5B: pon fps = 24
    fields = {"SPARKLOOM_FRAMES": frames} if comfy.find(wf, "SPARKLOOM_FRAMES") else None
    p = comfy.patch(wf, prompt=prompt, image=c.upload_image(Path(ref)),
                    seed=int(seed) if seed is not None else None, width=w, height=h, fields=fields)
    for nid in comfy.find(p, "SPARKLOOM_SIZE"):  # WanImageToVideo lleva ancho, alto y duración en el mismo nodo
        if "length" in p[nid]["inputs"] and not isinstance(p[nid]["inputs"]["length"], list):
            p[nid]["inputs"]["length"] = frames
    tmp = out.parent / "_sparkloom"
    vids = c.run(p, tmp, (".mp4", ".webm"))
    if not vids:
        raise PatchError("ComfyUI no devolvió ningún vídeo (el workflow debe acabar en Save Video / Video Combine)")
    shutil.move(str(vids[0]), out)
    shutil.rmtree(tmp, ignore_errors=True)
    return out
