"""Partida controlada paso a paso: Claude mira la pantalla, decide y vuelve a mirar.

  sparkloom play start            arranca el juego (Godot o web) y deja una sesión abierta en segundo plano
  sparkloom play do '<paso JSON>' ejecuta pasos y devuelve una captura nueva, errores nuevos y FPS
  sparkloom play look             solo captura
  sparkloom play stop             cierra el juego

La sesión es un proceso aparte (python -m sparkloom.play serve ...) con un pequeño servidor HTTP local.
Godot: el autoload de Sparkloom escucha en TCP (--sparkloom-control). Web: Playwright con el navegador abierto.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SESSION = "session.json"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ------------------------------------------------------------------ backends
class WebBackend:
    def __init__(self, cfg: dict, out: Path):
        from playwright.sync_api import sync_playwright
        from . import webplay
        self.webplay = webplay
        self.base, self.proc = webplay.start_server(Path(cfg["project"]), cfg.get("start"), cfg.get("url"))
        self.pw = sync_playwright().start()
        self.browser = webplay._browser(self.pw, headless=cfg.get("headless", True))
        w, h = (int(x) for x in cfg.get("resolution", "1280x720").split("x"))
        self.page = self.browser.new_page(viewport={"width": w, "height": h})
        self.errors: list[str] = []
        self.page.on("console", lambda m: self.errors.append(m.text[:300]) if m.type == "error" else None)
        self.page.on("pageerror", lambda e: self.errors.append(str(e)[:300]))
        self.page.goto(self.base, wait_until="load")
        self.keys = cfg.get("keys", {})
        self.out, self.shots, self.fps = out, [], []

    def step(self, step: dict) -> dict:
        return self.webplay.do_step(self.page, step, self.base, self.keys, self.out, self.shots, self.fps)

    def close(self):
        try:
            self.browser.close()
            self.pw.stop()
        finally:
            self.webplay.stop(self.proc)


class GodotBackend:
    def __init__(self, cfg: dict, out: Path):
        from . import playtest
        project = Path(cfg["project"])
        playtest.install(project)
        port = _free_port()
        res = cfg.get("resolution", "1280x720")
        # sin foco, en una esquina y con el ratón libre (ver playtest.ventana_sin_foco), salvo "con_foco"
        self.project, self.sin_foco = project, not cfg.get("con_foco", False)
        pos = playtest.posicion_esquina(res) if self.sin_foco else None
        if self.sin_foco:
            playtest.poner_override(project)
        self.proc = subprocess.Popen([cfg.get("exe", "godot"), "--path", str(project), "--resolution", res,
                                      *(["--position", pos] if pos else []),
                                      "--", f"--sparkloom-control={port}", f"--sparkloom-out={out}",
                                      *(["--sparkloom-raton-libre"] if self.sin_foco else [])],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        self.log: list[str] = []
        threading.Thread(target=self._read, daemon=True).start()
        self.sock = None
        t0 = time.time()
        while time.time() - t0 < 60:
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), 2)
                break
            except OSError:
                if self.proc.poll() is not None:
                    raise SystemExit("Godot se cerró al arrancar: " + "".join(self.log[-20:]))
                time.sleep(0.5)
        if self.sock is None:
            raise SystemExit("Godot no abrió el puerto de control (¿está el autoload SparkloomPlaytest?)")
        self.file = self.sock.makefile("rwb")
        self.seen = 0

    def _read(self):
        for line in self.proc.stdout:
            self.log.append(line)

    @property
    def errors(self) -> list[str]:
        from .playtest import parse_log
        return parse_log("".join(self.log))["errores"]

    def step(self, step: dict) -> dict:
        self.file.write((json.dumps(step) + "\n").encode())
        self.file.flush()
        line = self.file.readline()
        return json.loads(line) if line else {"ok": False, "msg": "Godot no respondió (¿se ha cerrado?)"}

    def close(self):
        try:
            self.step({"quit": True})
        except Exception:  # noqa: BLE001
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        if self.sin_foco:
            from . import playtest
            playtest.restaurar_override(self.project)


# ------------------------------------------------------------------ servidor de la sesión
def serve(cfg_path: str):
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    out = Path(cfg["out"])
    out.mkdir(parents=True, exist_ok=True)
    backend = WebBackend(cfg, out) if cfg["engine"] == "web" else GodotBackend(cfg, out)
    state = {"n": 0, "errors_seen": 0, "running": True}

    def snapshot(tag: str) -> dict:
        state["n"] += 1
        return backend.step({"screenshot": f"{state['n']:03d}_{tag}"})

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0)
            req = json.loads(body or b"{}")
            if self.path == "/stop":
                state["running"] = False
                self._send({"ok": True})
                return
            results = [backend.step(s) for s in req.get("steps", [])]
            shot = snapshot(req.get("tag", "vista")) if req.get("shot", True) else {}
            errs = list(backend.errors)
            new = errs[state["errors_seen"]:]
            state["errors_seen"] = len(errs)
            self._send({"resultados": results, "captura": shot.get("path") or shot.get("msg"),
                        "fps": shot.get("fps") or (backend.fps[-1]["fps"] if getattr(backend, "fps", None) else None),
                        "errores_nuevos": new})

        def _send(self, data):
            raw = json.dumps(data, ensure_ascii=False, default=str).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(raw)

    srv = HTTPServer(("127.0.0.1", cfg["port"]), H)   # un hilo: Playwright exige el mismo hilo
    (out / "listo").write_text("1", encoding="utf-8")
    try:
        while state["running"]:
            srv.handle_request()
    finally:
        backend.close()
        (out / "listo").unlink(missing_ok=True)


# ------------------------------------------------------------------ cliente (lo usa la CLI)
def start(engine: str, project: Path, out: Path, **opts) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    sess = out / SESSION
    if sess.is_file():
        stop(out)
    port = _free_port()
    cfg = {"engine": engine, "project": str(project), "out": str(out), "port": port, **opts}
    (out / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    log = open(out / "servidor.log", "w", encoding="utf-8")
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parent.parent) + os.pathsep +
           os.environ.get("PYTHONPATH", "")}
    proc = subprocess.Popen([sys.executable, "-m", "sparkloom.play", "serve", str(out / "config.json")], stdout=log,
                            stderr=subprocess.STDOUT, env=env, **kw)
    t0 = time.time()
    while not (out / "listo").is_file():
        if proc.poll() is not None or time.time() - t0 > 120:
            raise SystemExit("La sesión no arrancó: " + (out / "servidor.log").read_text(encoding="utf-8")[-800:])
        time.sleep(0.3)
    sess.write_text(json.dumps({"port": port, "pid": proc.pid, "engine": engine}), encoding="utf-8")
    first = request(out, {"steps": [{"wait": 1.0}], "tag": "inicio"})
    return {"sesion": str(sess), "motor": engine, **first}


def request(out: Path, body: dict, path: str = "/do", timeout: float = 300) -> dict:
    sess = out / SESSION
    if not sess.is_file():
        raise SystemExit("No hay partida abierta: `sparkloom play start`")
    port = json.loads(sess.read_text(encoding="utf-8"))["port"]
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def stop(out: Path) -> dict:
    sess = out / SESSION
    if not sess.is_file():
        return {"ok": True, "msg": "no había partida abierta"}
    try:
        request(out, {}, "/stop", timeout=30)
    except Exception:  # noqa: BLE001 - ya estaba cerrada
        pass
    sess.unlink(missing_ok=True)
    return {"ok": True}


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "serve":
        serve(sys.argv[2])
