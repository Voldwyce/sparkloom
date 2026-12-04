"""Puente local (127.0.0.1) para que otras apps generen con Sparkloom: imágenes, pixel art, sonido, música y 3D con tus
modelos locales. Lo usa el plugin de OhMyGame (integrations/ohmygame), pero sirve a cualquier cliente HTTP.

  POST /v1/jobs   {"kind": "image"|"audio"|"3d", "model": "...", "prompt": "...", ...}  -> {"id"}
  GET  /v1/jobs/<id>                                   -> {"status": "running"|"done"|"error", "outputs": [...]}
  GET  /v1/files/<id>/<archivo>                        -> el archivo
  GET  /v1/models                                      -> lo que ofrece

Solo escucha en 127.0.0.1 y solo lanza comandos de Sparkloom con argumentos fijos: nada del cliente llega a una shell.
"""
from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import comfy

PORT = 8765
MODELS = {
    "image": {
        "sparkloom-concepto": {"cmd": ["concept"], "ext": (".png", ".webp", ".jpg"), "title": "Sparkloom · concepto"},
        "sparkloom-pixel": {"cmd": ["pixel"], "ext": (".png",), "title": "Sparkloom · pixel art"},
    },
    "audio": {
        "sparkloom-sfx": {"cmd": ["sfx"], "ext": (".ogg", ".wav"), "kinds": ["sound-effect"], "title": "Sparkloom · efectos"},
        "sparkloom-musica": {"cmd": ["music"], "ext": (".ogg", ".wav"), "kinds": ["music"], "title": "Sparkloom · música"},
    },
    "3d": {
        "sparkloom-3d": {"cmd": ["make3d", "--auto"], "ext": (".glb",), "title": "Sparkloom · 3D (TRELLIS.2 + Blender)"},
    },
}
SAFE = re.compile(r"[^\w\s.,;:!?¿¡()'\"/+%-]", re.U)


def clean_prompt(text: str, limit: int = 600) -> str:
    return SAFE.sub(" ", str(text or ""))[:limit].strip()


def build_command(job: dict, workdir: Path) -> list[str]:
    """Argumentos de Sparkloom para una petición (lista, sin shell). Lanza SystemExit si la petición no vale."""
    kind, model = job.get("kind"), job.get("model")
    spec = MODELS.get(kind, {}).get(model)
    if not spec:
        raise SystemExit(f"modelo desconocido: {kind}/{model}")
    prompt = clean_prompt(job.get("prompt"))
    name = "puente-" + job["id"][:8]
    cmd = [sys.executable, "-m", "sparkloom", *spec["cmd"]]
    refs = []
    for i, r in enumerate(job.get("references") or []):
        ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(r.get("mediaType"), ".png")
        p = workdir / f"ref{i}{ext}"
        p.write_bytes(base64.b64decode(r["base64"]))
        refs.append(str(p))
    if kind == "3d":
        if job.get("operation") == "image":
            if not refs:
                raise SystemExit("image-to-3D sin imagen")
            cmd += ["--image", refs[0]]
        elif not prompt:
            raise SystemExit("text-to-3D sin descripción")
        else:
            cmd += [prompt]
        if job.get("targetPolycount"):
            cmd += ["--tris", str(int(job["targetPolycount"]))]
        return cmd + ["--name", name]
    if not prompt:
        raise SystemExit("falta la descripción")
    cmd += [prompt, "--n", "1", "--name", name]
    if kind == "image" and refs and model == "sparkloom-concepto":
        cmd += ["--ref", *refs[:4]]
    if kind == "audio" and job.get("durationSeconds"):
        cmd += ["--seconds", str(max(0.5, min(240.0, float(job["durationSeconds"]))))]
    if kind == "audio" and job.get("loop") and model == "sparkloom-musica":
        cmd += ["--loop"]
    return cmd


def find_outputs(stdout: str, exts: tuple) -> list[Path]:
    """Las rutas de resultado que Sparkloom imprime (JSON); la primera con la extensión pedida."""
    found = []
    for m in re.finditer(r'"([^"]+\.(?:png|webp|jpg|ogg|wav|glb))"', stdout):
        p = Path(json.loads('"' + m.group(1) + '"'))
        if p.suffix.lower() in exts and p.is_file() and p not in found:
            found.append(p)
    return found


class Jobs:
    def __init__(self, root: Path, runner=subprocess.run, config: str | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.sem = threading.Semaphore(1)  # una generación a la vez: la GPU es una
        self.runner = runner
        self.config = config
        self.cfg = None      # pruebas: configuración y cliente de ComfyUI ya hechos
        self.client = None

    def submit(self, req: dict) -> dict:
        jid = uuid.uuid4().hex
        job = {**req, "id": jid, "status": "queued", "outputs": []}
        with self.lock:
            self.jobs[jid] = job
        threading.Thread(target=self._run, args=(jid,), daemon=True).start()
        return {"id": jid}

    def _run(self, jid: str) -> None:
        job = self.jobs[jid]
        wd = self.root / jid
        wd.mkdir(parents=True, exist_ok=True)
        try:
            cmd = build_command(job, wd)
            if self.config:
                cmd[3:3] = ["--config", self.config]
            with self.sem:
                job["status"] = "running"
                p = self.runner(cmd, capture_output=True, text=True, errors="replace", timeout=7200)
            spec = MODELS[job["kind"]][job["model"]]
            outs = find_outputs(p.stdout or "", spec["ext"])
            if p.returncode != 0 or not outs:
                raise SystemExit(((p.stderr or "") + (p.stdout or ""))[-600:] or "Sparkloom no devolvió resultado")
            res = []
            for o in outs[:1] if job["kind"] != "image" else outs[:4]:
                dest = wd / o.name
                if o.suffix.lower() == ".ogg" and job["kind"] == "audio":  # OhMyGame pide WAV, MP3 u Ogg Opus
                    dest = wd / (o.stem + ".wav")
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(o), str(dest)], check=True)
                elif o != dest:
                    dest.write_bytes(o.read_bytes())
                res.append(dest.name)
            job.update(status="done", outputs=res)
        except SystemExit as e:
            job.update(status="error", error=str(e))
        except Exception as e:  # noqa: BLE001
            job.update(status="error", error=f"{type(e).__name__}: {e}")

    def get(self, jid: str) -> dict | None:
        return self.jobs.get(jid)


def make_handler(jobs: Jobs):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # silencioso
            pass

        def _json(self, code: int, data: dict) -> None:
            body = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            parts = [p for p in self.path.split("?")[0].split("/") if p]
            if parts == ["v1", "models"]:
                return self._json(200, {k: {m: {"title": v["title"], **({"kinds": v["kinds"]} if "kinds" in v else {})}
                                            for m, v in ms.items()} for k, ms in MODELS.items()})
            if len(parts) == 3 and parts[:2] == ["v1", "jobs"]:
                j = jobs.get(parts[2])
                if not j:
                    return self._json(404, {"error": "no existe"})
                return self._json(200, {"status": j["status"], "error": j.get("error"),
                                        "outputs": [f"/v1/files/{j['id']}/{n}" for n in j["outputs"]]})
            if len(parts) == 4 and parts[:2] == ["v1", "files"] and re.fullmatch(r"[0-9a-f]{32}", parts[2]):
                f = (jobs.root / parts[2] / Path(parts[3]).name)
                if not f.is_file():
                    return self._json(404, {"error": "no existe"})
                data = f.read_bytes()
                ctype = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp", ".wav": "audio/wav",
                         ".glb": "model/gltf-binary"}.get(f.suffix.lower(), "application/octet-stream")
                self.send_response(200)
                self.send_header("content-type", ctype)
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return None
            return self._json(404, {"error": "ruta desconocida"})

        def do_POST(self):  # noqa: N802
            route = self.path.split("?")[0].rstrip("/")
            if route == "/v1/paint":
                return self._paint()
            if route != "/v1/jobs":
                return self._json(404, {"error": "ruta desconocida"})
            n = int(self.headers.get("content-length") or 0)
            if n > 60_000_000:
                return self._json(413, {"error": "demasiado grande"})
            try:
                req = json.loads(self.rfile.read(n) or b"{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "JSON no válido"})
            if req.get("model") not in MODELS.get(req.get("kind"), {}):
                return self._json(400, {"error": f"modelo desconocido: {req.get('kind')}/{req.get('model')}"})
            return self._json(200, jobs.submit(req))

        def _paint(self):
            """trompe: una vista del nivel, síncrona (trompe espera la imagen para seguir con la siguiente)."""
            from . import config, patchgg  # noqa: PLC0415
            n = int(self.headers.get("content-length") or 0)
            if n > 60_000_000:
                return self._json(413, {"error": "demasiado grande"})
            try:
                req = json.loads(self.rfile.read(n) or b"{}")
                if not req.get("image"):
                    return self._json(400, {"error": "falta la imagen"})
                cfg = jobs.cfg or config.load(jobs.config)
                with jobs.sem:
                    png = patchgg.paint(req, cfg, jobs.root / "nivel", client=jobs.client)
            except (patchgg.PatchError, comfy.ComfyError) as e:
                return self._json(502, {"error": str(e)})
            except (ValueError, KeyError) as e:
                return self._json(400, {"error": f"{type(e).__name__}: {e}"})
            self.send_response(200)
            self.send_header("content-type", "image/png")
            self.send_header("content-length", str(len(png)))
            self.end_headers()
            self.wfile.write(png)
            return None
    return H


def serve(port: int = PORT, root: Path | None = None, config: str | None = None) -> ThreadingHTTPServer:
    jobs = Jobs(root or Path(tempfile.gettempdir()) / "sparkloom-puente", config=config)
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(jobs))
    return srv
