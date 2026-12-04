"""Playtest y grabación de juegos web (Three.js, Babylon, Phaser, PixiJS...) con un navegador real
(Playwright + Chrome/Chromium), con los mismos escenarios que el playtest de Godot.

Pasos: scene/url (ruta o URL), wait, key (+hold), action (tecla según [keys] del escenario),
click [x, y], move [x, y], screenshot, expect (selector CSS o "js:expresión"), call/eval (JS), log.
Se recogen errores de la consola y excepciones de la página, y los FPS reales del navegador.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import time
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlparse

WEBGL_ARGS = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
              "--autoplay-policy=no-user-gesture-required"]
KEY_NAMES = {"space": "Space", "enter": "Enter", "esc": "Escape", "escape": "Escape", "up": "ArrowUp",
             "down": "ArrowDown", "left": "ArrowLeft", "right": "ArrowRight", "shift": "Shift", "ctrl": "Control",
             "tab": "Tab"}
FPS_JS = """() => new Promise(r => { let n = 0; const t0 = performance.now();
  function f(){ n++; if (performance.now() - t0 < 1000) requestAnimationFrame(f); else r(n * 1000 / (performance.now() - t0)); }
  requestAnimationFrame(f); })"""


PERF_JS = """async (target) => {
  const g = window.__game || {};
  const measure = () => new Promise(r => { let n = 0; const t0 = performance.now();
    function f(){ n++; if (performance.now() - t0 < 1500) requestAnimationFrame(f); else r(n * 1000 / (performance.now() - t0)); }
    requestAnimationFrame(f); });
  const wait = (ms) => new Promise(r => setTimeout(r, ms));
  const info = { backend: g.graphics?.renderer?.backend?.isWebGPUBackend ? 'WebGPU'
    : (g.graphics ? 'WebGL2' : null), niveles: [] };
  if (typeof g.setQuality !== 'function') { info.niveles.push({ calidad: null, fps: await measure() }); return info; }
  const start = g.quality;
  for (let q = 3; q >= 0; q--) {
    g.setQuality(q); await wait(700);
    info.niveles.push({ calidad: q, fps: await measure() });
  }
  const ok = info.niveles.filter(n => n.fps >= target);
  info.recomendada = ok.length ? ok[0].calidad : 0;
  g.setQuality(info.recomendada ?? start);
  return info;
}"""


def key_name(k: str) -> str:
    k = str(k)
    if len(k) == 1:
        return f"Key{k.upper()}" if k.isalpha() else k
    return KEY_NAMES.get(k.lower(), k)


def _port_open(url: str) -> bool:
    u = urlparse(url)
    try:
        with socket.create_connection((u.hostname or "127.0.0.1", u.port or (443 if u.scheme == "https" else 80)), 1):
            return True
    except OSError:
        return False


def wait_url(url: str, timeout: float = 60) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if _port_open(url):
            try:
                urllib.request.urlopen(url, timeout=3)
                return True
            except Exception:  # noqa: BLE001 - aún arrancando
                pass
        time.sleep(0.5)
    return False


def start_server(project: Path, start: str | None, url: str | None, port: int = 0) -> tuple:
    """Devuelve (url, proceso o None). Sin comando ni URL: sirve la carpeta (o dist/) con un servidor estático."""
    if url and _port_open(url):
        return url, None
    if start:
        proc = subprocess.Popen(start, shell=True, cwd=project, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                **_new_group())
        target = url or "http://localhost:5173"
        if not wait_url(target, 90):
            stop(proc)
            raise SystemExit(f"El servidor ('{start}') no respondió en {target}. Pon [web] url con la dirección buena")
        return target, proc
    root = project / "dist" if (project / "dist" / "index.html").is_file() else project
    if not (root / "index.html").is_file():
        raise SystemExit("No sé cómo arrancar el juego: pon [web] url (si ya está arrancado) o [web] start "
                         "(p. ej. \"npm run dev\") en el perfil")
    port = port or _free_port()
    import sys
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=root,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_new_group())
    target = f"http://127.0.0.1:{port}/"
    if not wait_url(target, 20):
        proc.terminate()
        raise SystemExit("No pude servir la carpeta del juego")
    return target, proc


def _new_group() -> dict:
    return ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
            else {"start_new_session": True})


def stop(proc) -> None:
    """Para el servidor y sus hijos (npm lanza node/vite por debajo)."""
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        elif os.getpgid(proc.pid) != os.getpgrp():   # nunca nuestro propio grupo
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        else:
            proc.terminate()
        proc.wait(timeout=10)
    except Exception:  # noqa: BLE001
        proc.kill()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _browser(p, headless: bool = True):
    try:
        return p.chromium.launch(headless=headless, args=WEBGL_ARGS)
    except Exception:  # noqa: BLE001 - sin el Chromium de Playwright: Chrome o Edge instalados
        for channel in ("chrome", "msedge"):
            try:
                return p.chromium.launch(headless=headless, channel=channel, args=WEBGL_ARGS)
            except Exception:  # noqa: BLE001
                continue
        exe = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
        if exe:
            return p.chromium.launch(headless=headless, executable_path=exe, args=WEBGL_ARGS)
        raise SystemExit("No hay navegador: `python -m playwright install chromium` o instala Chrome")


def do_step(page, step: dict, base: str, keys: dict, out: Path, shots: list, fps: list) -> dict:
    """Ejecuta un paso en la página. Lo usan el playtest, el explorador y el modo de control."""
    try:
        if "scene" in step or "url" in step:
            target = step.get("url") or step["scene"]
            if str(target).startswith("res://"):
                return {"ok": True, "msg": "escena de Godot ignorada en web"}
            page.goto(urljoin(base, target), wait_until="load")
            return {"ok": True}
        if "wait" in step:
            page.wait_for_timeout(float(step["wait"]) * 1000)
            return {"ok": True}
        if "key" in step or "action" in step:
            k = step.get("key") or keys.get(step["action"])
            if not k:
                return {"ok": False, "msg": f"acción '{step.get('action')}' sin tecla: añade [keys] al escenario"}
            page.keyboard.down(key_name(k))
            page.wait_for_timeout(float(step.get("hold", 0.1)) * 1000)
            page.keyboard.up(key_name(k))
            return {"ok": True}
        if "click" in step:
            x, y = step["click"]
            page.mouse.click(x, y, button="right" if step.get("button") == "right" else "left")
            return {"ok": True}
        if "move" in step:
            page.mouse.move(*step["move"])
            return {"ok": True}
        if "screenshot" in step:
            path = out / f"{len(shots):02d}_{step['screenshot']}.png"
            page.screenshot(path=str(path))
            shots.append(str(path))
            fps.append({"t": round(time.time(), 2), "fps": round(page.evaluate(FPS_JS), 1)})
            return {"ok": True, "msg": str(path), "path": str(path)}
        if "tune" in step:  # cambia valores de tuning.json en vivo (ajuste en vivo de Sparkloom u OhMyGame)
            vals = step["tune"]
            ok = page.evaluate("""(v) => { const t = window.__SPARKLOOM_TUNING__ || window.__OHMYGAME_TUNING__;
                if (!t) return false; for (const [k, x] of Object.entries(v)) t.set(k, x); return true; }""", vals)
            return {"ok": bool(ok), "msg": "" if ok else "el juego no carga tune.js (loadTuning)"}
        if "perf" in step:  # rendimiento por nivel de calidad (plantilla three-aaa: window.__game.setQuality)
            target = float((step["perf"] or {}).get("target", 55)) if isinstance(step["perf"], dict) else 55.0
            info = page.evaluate(PERF_JS, target)
            for n in info["niveles"]:
                n["fps"] = round(n["fps"], 1)
            fps.append({"t": round(time.time(), 2), "rendimiento": info})
            return {"ok": True, "msg": json.dumps(info, ensure_ascii=False)}
        if "expect" in step:
            exp = str(step["expect"])
            if exp.startswith("/root"):
                return {"ok": True, "msg": "ruta de nodo de Godot ignorada en web"}
            ok = bool(page.evaluate(exp[3:])) if exp.startswith("js:") else page.locator(exp).count() > 0
            return {"ok": ok, "msg": "" if ok else f"no se cumple: {exp}"}
        if "call" in step or "eval" in step or "get" in step:
            val = page.evaluate(step.get("eval") or step.get("call") or step["get"])
            return {"ok": True, "value": val}
        if "actions" in step:
            return {"ok": True, "value": sorted(keys) or ["(web: sin Input Map; usa key)"]}
        if "log" in step:
            return {"ok": True, "msg": str(step["log"])}
        return {"ok": False, "msg": "paso desconocido"}
    except Exception as e:  # noqa: BLE001 - un paso fallido no para la prueba
        return {"ok": False, "msg": str(e)[:300]}


def run(project: Path, scenario: dict, out: Path, url: str | None = None, start: str | None = None,
        record: bool = False, resolution: str = "1280x720", timeout: float = 300, headless: bool = True) -> dict:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise SystemExit("Falta Playwright: pip install playwright (y `python -m playwright install chromium`)") from e
    out.mkdir(parents=True, exist_ok=True)
    w, h = (int(x) for x in resolution.lower().split("x"))
    base, proc = start_server(project, start, url)
    keys = {k: v for k, v in (scenario.get("keys") or {}).items()}
    errors, warnings, failures, shots, fps, steps_log = [], [], [], [], [], []
    t0 = time.time()
    video = None
    try:
        with sync_playwright() as p:
            browser = _browser(p, headless)
            ctx_args = {"viewport": {"width": w, "height": h}}
            if record:
                ctx_args.update(record_video_dir=str(out / "_video"), record_video_size={"width": w, "height": h})
            ctx = browser.new_context(**ctx_args)
            page = ctx.new_page()
            def on_console(m):
                if m.type == "error":
                    errors.append(m.text[:400])
                elif m.type == "warning":
                    warnings.append(m.text[:400])
            page.on("console", on_console)
            page.on("pageerror", lambda e: errors.append(f"{e}"[:400]))
            page.goto(base, wait_until="load", timeout=60000)
            page.mouse.move(w / 2, h / 2)

            def note(step, ok, msg=""):
                steps_log.append({"t": round(time.time() - t0, 2), "step": step, "ok": ok, "msg": msg})
                if not ok:
                    failures.append({"step": step, "msg": msg})

            for step in scenario.get("steps", []):
                if time.time() - t0 > timeout:
                    failures.append({"step": step, "msg": "tiempo agotado"})
                    break
                if "quit" in step:
                    break
                r = do_step(page, step, base, keys, out, shots, fps)
                note(step, r["ok"], r.get("msg", ""))
            ctx.close()
            if record and page.video:
                video = Path(page.video.path())
            browser.close()
    finally:
        stop(proc)
    report = {"screenshots": shots, "failures": failures, "fps": fps, "steps": steps_log,
              "seconds": round(time.time() - t0, 1)}
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    uniq = lambda xs: list(dict.fromkeys(xs))[:50]  # noqa: E731
    return {"ok": not errors and not failures, "url": base, "fallos": failures, "errores_motor": uniq(errors),
            "avisos_motor": uniq(warnings), "capturas": shots, "fps": fps, "video_bruto": str(video) if video else None,
            "log": str(out / "report.json")}


# ------------------------------------------------------------------ multijugador
SYNC_JS = "() => window.__SPARKLOOM_RED__ ? window.__SPARKLOOM_RED__.snapshot() : null"


def compare_snapshots(snaps: list, tol: float = 2.0) -> list[str]:
    """Todos los jugadores ven lo mismo: mismos jugadores, misma fase y posiciones casi iguales."""
    problems = []
    if any(s is None for s in snaps):
        return ["algún jugador no está conectado (sin window.__SPARKLOOM_RED__: usa conectar() de sparkloom/net.js)"]
    ref = snaps[0]
    for i, s in enumerate(snaps[1:], start=2):
        if s.get("fase") != ref.get("fase"):
            problems.append(f"jugador {i} ve la fase '{s.get('fase')}' y el 1 '{ref.get('fase')}'")
        a, b = ref.get("jugadores", {}), s.get("jugadores", {})
        if set(a) != set(b):
            problems.append(f"jugador {i} ve {len(b)} jugadores y el 1 ve {len(a)}")
            continue
        for k in a:
            for c in ("x", "y"):
                if c in a[k] and abs(float(a[k][c]) - float(b[k].get(c, 0))) > tol:
                    problems.append(f"{k}.{c}: {a[k][c]} (jugador 1) frente a {b[k].get(c)} (jugador {i})")
    return problems


def start_game_server(project: Path):
    """Arranca server/ (Colyseus) en un puerto libre; devuelve (proceso, puerto) o (None, None) si no hay."""
    srv = Path(project) / "server"
    if not (srv / "index.mjs").is_file():
        return None, None
    import os
    import subprocess
    port = _free_port()
    proc = subprocess.Popen(["node", "index.mjs"], cwd=srv, env={**os.environ, "PORT": str(port)},
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **_new_group())
    deadline = time.time() + 30
    while time.time() < deadline and not _port_open(f"http://127.0.0.1:{port}"):
        if proc.poll() is not None:
            raise SystemExit("El servidor multijugador no arranca: " + (proc.stderr.read() or b"").decode()[-600:])
        time.sleep(0.3)
    return proc, port


def run_multi(project: Path, scenario: dict, out: Path, players: int = 2, url: str | None = None,
              start: str | None = None, resolution: str = "960x540", timeout: float = 300,
              headless: bool = True) -> dict:
    """Varios jugadores a la vez, cada uno en su propio contexto de navegador (identidad separada).
    Un paso con "jugador": n va a ese jugador; sin él, a todos. {"sincronizado": 2} comprueba que todos ven lo mismo."""
    import os
    from playwright.sync_api import sync_playwright
    out.mkdir(parents=True, exist_ok=True)
    w, h = (int(x) for x in resolution.lower().split("x"))
    sproc, sport = start_game_server(project)
    old_env = os.environ.get("VITE_SERVIDOR")
    if sport:
        os.environ["VITE_SERVIDOR"] = f"ws://localhost:{sport}"
    base, proc = start_server(project, start, url)
    keys = dict(scenario.get("keys") or {})
    errors, failures, steps_log, shots, fps = [], [], [], [], []
    t0 = time.time()
    try:
        with sync_playwright() as p:
            browser = _browser(p, headless)
            pages = []
            for i in range(players):
                ctx = browser.new_context(viewport={"width": w, "height": h})
                pg = ctx.new_page()
                pg.on("pageerror", lambda e, i=i: errors.append(f"[jugador {i + 1}] {e}"[:400]))
                pg.on("console", lambda m, i=i: errors.append(f"[jugador {i + 1}] {m.text}"[:400])
                      if m.type == "error" else None)
                pg.goto(base, wait_until="load", timeout=60000)
                pages.append(pg)
            for step in scenario.get("steps", []):
                if time.time() - t0 > timeout:
                    failures.append({"step": step, "msg": "tiempo agotado"})
                    break
                if "sincronizado" in step:
                    time.sleep(0.25)  # deja llegar el último parche del servidor
                    probs = compare_snapshots([pg.evaluate(SYNC_JS) for pg in pages], float(step["sincronizado"]))
                    steps_log.append({"step": step, "ok": not probs, "msg": "; ".join(probs)})
                    if probs:
                        failures.append({"step": step, "msg": "; ".join(probs[:5])})
                    continue
                targets = [step["jugador"] - 1] if "jugador" in step else range(players)
                inner = {k: v for k, v in step.items() if k != "jugador"}
                for i in targets:
                    pdir = out / f"jugador{i + 1}"
                    pdir.mkdir(exist_ok=True)
                    r = do_step(pages[i], inner, base, keys, pdir, shots, fps)
                    steps_log.append({"jugador": i + 1, "step": inner, "ok": r["ok"], "msg": r.get("msg", "")})
                    if not r["ok"]:
                        failures.append({"jugador": i + 1, "step": inner, "msg": r.get("msg", "")})
            browser.close()
    finally:
        stop(proc)
        if sproc:
            stop(sproc)
        if old_env is None:
            os.environ.pop("VITE_SERVIDOR", None)
        else:
            os.environ["VITE_SERVIDOR"] = old_env
    report = {"jugadores": players, "failures": failures, "steps": steps_log, "screenshots": shots,
              "seconds": round(time.time() - t0, 1)}
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": not errors and not failures, "jugadores": players, "fallos": failures,
            "errores_motor": list(dict.fromkeys(errors))[:50], "capturas": shots,
            "servidor": f"ws://localhost:{sport}" if sport else None, "log": str(out / "report.json")}
