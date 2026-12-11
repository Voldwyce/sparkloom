"""Playtest automático y grabación dentro de Godot (sin trucos de ventanas: funciona en cualquier SO).

Instala un autoload inofensivo (solo actúa con --sparkloom-playtest), lanza el juego con un escenario
de pasos, recoge capturas, fallos y los errores del motor, y opcionalmente graba vídeo con el
Movie Maker de Godot (--write-movie) para tráilers.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "godot_files" / "playtest"
ADDON = "addons/sparkloom_playtest"
AUTOLOAD = 'SparkloomPlaytest="*res://addons/sparkloom_playtest/sparkloom_playtest.gd"'

ERROR_RE = re.compile(r"^(?:USER )?(?:SCRIPT )?(ERROR|WARNING):\s*(.*)$")


def install(project: Path) -> Path:
    dest = project / ADDON
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(HERE / "sparkloom_playtest.gd", dest / "sparkloom_playtest.gd")
    register_autoload(project / "project.godot")
    return dest


def register_autoload(project_file: Path) -> bool:
    """Añade el autoload a project.godot sin tocar lo demás. Devuelve True si cambió algo."""
    text = project_file.read_text(encoding="utf-8") if project_file.is_file() else ""
    if "SparkloomPlaytest=" in text:
        return False
    if re.search(r"^\[autoload\]\s*$", text, re.M):
        text = re.sub(r"^(\[autoload\]\s*\n)", lambda m: m.group(1) + "\n" + AUTOLOAD + "\n", text, count=1, flags=re.M)
    else:
        text = text.rstrip("\n") + "\n\n[autoload]\n\n" + AUTOLOAD + "\n"
    project_file.write_text(text, encoding="utf-8")
    return True


def add_autoload(project_file: Path, name: str, res_path: str) -> bool:
    """Registra cualquier autoload (`name="*res://..."`) en project.godot si no está."""
    text = project_file.read_text(encoding="utf-8") if project_file.is_file() else ""
    if re.search(rf"^{re.escape(name)}=", text, re.M):
        return False
    line = f'{name}="*{res_path}"'
    if re.search(r"^\[autoload\]\s*$", text, re.M):
        text = re.sub(r"^(\[autoload\]\s*\n)", lambda m: m.group(1) + "\n" + line + "\n", text, count=1, flags=re.M)
    else:
        text = text.rstrip("\n") + "\n\n[autoload]\n\n" + line + "\n"
    project_file.write_text(text, encoding="utf-8")
    return True


def load_scenario(path: Path | None, scene: str | None = None, seconds: float = 6) -> dict:
    """TOML o JSON. Sin escenario: humo básico (arrancar, esperar y capturar cada segundo)."""
    if path:
        raw = path.read_text(encoding="utf-8")
        data = tomllib.loads(raw) if path.suffix.lower() == ".toml" else json.loads(raw)
        steps = data.get("steps") or data.get("paso") or []
    else:
        data, steps = {}, []
        n = max(1, int(seconds))
        for i in range(n):
            steps += [{"wait": 1.0}, {"screenshot": f"t{i + 1:02d}"}]
    if scene:
        steps = [{"scene": scene}] + steps
    return {**{k: v for k, v in data.items() if k not in ("steps", "paso")}, "steps": steps}


def presupuesto(rend: dict, pres: dict) -> list[str]:
    """Compara el rendimiento medido con [presupuesto] del guion (fps_min, fps_medio_min, tirones_max, peor_ms_max)."""
    if not pres or not rend or not rend.get("fotogramas"):
        return []
    fallos = []
    if "fps_min" in pres and rend.get("fps_min") is not None and rend["fps_min"] < pres["fps_min"]:
        fallos.append(f"FPS mínimo {rend['fps_min']} (presupuesto {pres['fps_min']})")
    if "fps_medio_min" in pres and rend.get("fps_medio", 0) < pres["fps_medio_min"]:
        fallos.append(f"FPS medio {rend['fps_medio']} (presupuesto {pres['fps_medio_min']})")
    if "tirones_max" in pres and rend.get("tirones", 0) > pres["tirones_max"]:
        donde = "; ".join(f"{x['t']} s ({x['ms']} ms) en {x['paso']}" for x in rend.get("lista_tirones", [])[:5])
        fallos.append(f"{rend['tirones']} tirones de más de 33 ms (presupuesto {pres['tirones_max']}): {donde}")
    if "peor_ms_max" in pres and rend.get("peor_ms", 0) > pres["peor_ms_max"]:
        fallos.append(f"peor fotograma {rend['peor_ms']} ms (presupuesto {pres['peor_ms_max']})")
    return fallos


def comfy_ocupada(url: str) -> bool | None:
    """True si ComfyUI está generando (la GPU va cargada y los FPS saldrían falseados); None si no responde."""
    import urllib.request
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/queue", timeout=3) as r:
            return bool(json.loads(r.read()).get("queue_running"))
    except Exception:  # noqa: BLE001
        return None


# Errores del equipo, no del juego: Godot cae a OpenGL o al audio mudo y la partida sigue igual
# (pasa en servidores sin GPU ni tarjeta de sonido, como el CI). Se cuentan como avisos.
# También los del renderizador vacío de --headless (servers/rendering/dummy, RendererDummy): de vez en cuando avisa
# de una textura nula al importar o de una textura «perdida» al salir, y eso hacía fallar `verify` una vez de cada
# 10-20 sin que el proyecto tuviera nada.
ENTORNO_RE = re.compile(r"\(drivers/(vulkan|alsa|pulseaudio|wasapi|xaudio2|coreaudio|d3d12)/|servers/rendering/dummy/"
                        r"|RendererDummy")


def parse_log(text: str) -> dict:
    errors, warnings = [], []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = ERROR_RE.match(line.strip())
        if not m:
            continue
        where = lines[i + 1].strip() if i + 1 < len(lines) and lines[i + 1].strip().startswith("at:") else ""
        item = (m.group(2) + (" " + where if where else "")).strip()
        (errors if m.group(1) == "ERROR" and not ENTORNO_RE.search(item) else warnings).append(item)
    uniq = lambda xs: list(dict.fromkeys(xs))  # noqa: E731
    return {"errores": uniq(errors)[:50], "avisos": uniq(warnings)[:50],
            "terminado": "SPARKLOOM_PLAYTEST done" in text}


def sin_informe(log: str, n: int = 3) -> str:
    """Las últimas líneas con texto del registro: lo que Godot dijo antes de salir sin informe."""
    lineas = [x.strip() for x in log.splitlines() if x.strip()]
    return " | ".join(lineas[-n:])[:400] or "sin salida (mira godot.log)"


IMPORTABLES = {".glb", ".gltf", ".fbx", ".png", ".jpg", ".jpeg", ".webp", ".wav", ".ogg", ".mp3", ".svg", ".ttf"}


def necesita_importar(project: Path) -> str:
    """Motivo por el que Godot tiene que importar antes de jugar, o "" si está al día. Un proyecto que nunca se ha
    abierto no tiene la caché de clases (los `class_name` no existen: «Identifier not declared»), y un modelo o
    un script recién copiado por Sparkloom tampoco está importado todavía."""
    cache = project / ".godot" / "global_script_class_cache.cfg"
    if not cache.is_file():
        return "el proyecto no se ha importado nunca"
    t = cache.stat().st_mtime
    for f in project.rglob("*"):
        if ".godot" in f.parts or not f.is_file():
            continue
        ext = f.suffix.lower()
        if ext == ".gd" and f.stat().st_mtime > t:
            return f"script nuevo: {f.name}"
        if ext in IMPORTABLES and not f.with_name(f.name + ".import").is_file():
            return f"sin importar: {f.name}"
    return ""


def importar(exe: str, project: Path, timeout: float = 600) -> None:
    subprocess.run([exe, "--headless", "--path", str(project), "--import"], capture_output=True, text=True,
                   timeout=timeout, errors="replace")


# ------------------------------------------------------------------ ventana que no molesta
# Al abrir Godot con ventana, Windows le da el foco (te quita el teclado) y los juegos en 1ª persona
# capturan el ratón. Para no quitarle el PC a quien lo está usando, por defecto la ventana:
# - no se puede enfocar (display/window/size/no_focus, puesto con un override.cfg temporal);
# - sale en la esquina de abajo a la derecha;
# - y el autoload deja el ratón libre (raton_libre) aunque el juego lo capture.
# Los pasos del playtest no notan nada: entran con Input.parse_input_event, no por el sistema.
MARCA_OVERRIDE = "; sparkloom-playtest: archivo temporal, se quita solo al acabar la prueba"


def _monitores() -> list[tuple[int, int, int, int, bool]]:
    """Pantallas del escritorio: (izquierda, arriba, derecha, abajo, principal), en píxeles reales."""
    if os.name != "nt":
        return []
    try:
        import ctypes
        import ctypes.wintypes as wt
        u = ctypes.windll.user32
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:  # noqa: BLE001
            pass

        class MI(ctypes.Structure):
            _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]
        res: list[tuple[int, int, int, int, bool]] = []

        def una(h, _dc, _r, _l):
            mi = MI()
            mi.cbSize = ctypes.sizeof(MI)
            u.GetMonitorInfoW(h, ctypes.byref(mi))
            r = mi.rcWork
            res.append((r.left, r.top, r.right, r.bottom, bool(mi.dwFlags & 1)))
            return 1
        cb = ctypes.WINFUNCTYPE(ctypes.c_int, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)(una)
        u.EnumDisplayMonitors(None, None, cb, 0)
        return res
    except Exception:  # noqa: BLE001
        return []


def elegir_monitor(monitores: list, preferencia: str | None = None):
    """La pantalla donde sale la ventana de prueba. SPARKLOOM_PANTALLA: "vertical" (por defecto: la primera
    pantalla en vertical que no sea la principal, si la hay), "principal" o el número de la pantalla (0, 1...)."""
    if not monitores:
        return None
    pref = (preferencia if preferencia is not None else os.environ.get("SPARKLOOM_PANTALLA", "vertical")).strip()
    principal = next((m for m in monitores if m[4]), monitores[0])
    if pref.isdigit():
        return monitores[int(pref)] if int(pref) < len(monitores) else principal
    if pref == "vertical":
        return next((m for m in monitores if not m[4] and (m[3] - m[1]) > (m[2] - m[0])), principal)
    return principal


def args_ventana(sin_foco: bool = True, preferencia: str | None = None) -> tuple[list[str], list[str]]:
    """Argumentos para que la ventana salga en la pantalla elegida (la vertical si hay): (--screen para Godot,
    --sparkloom-pantalla para el autoload). Godot no deja abrir la ventana con coordenadas negativas ni más ancha que
    la pantalla, así que el autoload la mueve después a la esquina de abajo a la derecha de esa pantalla."""
    if not sin_foco:
        return [], []
    pref = (preferencia if preferencia is not None else os.environ.get("SPARKLOOM_PANTALLA", "vertical")).strip()
    mons = _monitores()
    m = elegir_monitor(mons, pref)
    return (["--screen", str(mons.index(m))] if m else []), [f"--sparkloom-pantalla={pref}"]


def restaurar_override(project: Path) -> None:
    """Quita el override.cfg temporal (y devuelve el del juego si había uno). Seguro de llamar siempre."""
    f, copia = project / "override.cfg", project / "override.cfg.sparkloom"
    if f.is_file() and f.read_text(encoding="utf-8", errors="replace").startswith(MARCA_OVERRIDE):
        if copia.is_file():
            os.replace(copia, f)
        else:
            f.unlink()


def poner_override(project: Path) -> None:
    restaurar_override(project)   # por si una prueba anterior se cortó a medias
    f, copia = project / "override.cfg", project / "override.cfg.sparkloom"
    previo = f.read_text(encoding="utf-8") if f.is_file() else ""
    if previo:
        shutil.copy2(f, copia)
    f.write_text(f"{MARCA_OVERRIDE}\n{previo}\n[display]\n\nwindow/size/no_focus=true\n", encoding="utf-8")


@contextlib.contextmanager
def ventana_sin_foco(project: Path, activo: bool = True):
    if not activo:
        yield
        return
    poner_override(project)
    try:
        yield
    finally:
        restaurar_override(project)


def command(exe: str, project: Path, scenario_file: Path, movie: Path | None = None, fps: int = 30,
            resolution: str = "1280x720", sin_foco: bool = True) -> list[str]:
    cmd = [exe, "--path", str(project), "--resolution", resolution]
    godot_args, user_args = args_ventana(sin_foco)
    cmd += godot_args
    if movie:
        cmd += ["--write-movie", str(movie), "--fixed-fps", str(fps)]
    return cmd + ["--", *user_args, f"--sparkloom-playtest={scenario_file}"]


def run(exe: str, project: Path, scenario: dict, out: Path, movie: Path | None = None,
        timeout: float = 300, fps: int = 30, resolution: str = "1280x720", sin_foco: bool = True) -> dict:
    if not shutil.which(exe) and not Path(exe).is_file():
        raise SystemExit(f"No encuentro Godot ('{exe}'): pon la ruta en [godot] exe")
    out.mkdir(parents=True, exist_ok=True)
    install(project)
    motivo = necesita_importar(project)
    if motivo:
        importar(exe, project)
    scenario = {"raton_libre": sin_foco, **scenario, "out_dir": str(out.resolve())}
    sf = out / "escenario.json"
    sf.write_text(json.dumps(scenario, indent=2, ensure_ascii=False), encoding="utf-8")
    cmd = command(exe, project, sf.resolve(), movie, fps, resolution, sin_foco)
    try:
        with ventana_sin_foco(project, sin_foco):
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")
        log, code, timed_out = p.stdout + "\n" + p.stderr, p.returncode, False
    except subprocess.TimeoutExpired as e:
        dec = lambda b: b.decode(errors="replace") if isinstance(b, bytes) else (b or "")  # noqa: E731
        log = dec(e.stdout) + "\n" + dec(e.stderr)
        code, timed_out = -1, True
    (out / "godot.log").write_text(log, encoding="utf-8")
    rep_f = out / "report.json"
    rep = json.loads(rep_f.read_text(encoding="utf-8")) if rep_f.is_file() else {}
    parsed = parse_log(log)
    rend = rep.get("rendimiento", {})
    # grabando vídeo los fotogramas van a ritmo fijo: no tiene sentido medir el rendimiento
    fuera = [] if movie else presupuesto(rend, scenario.get("presupuesto", {}))
    fallos_todos = rep.get("failures", []) + [{"msg": f, "presupuesto": True} for f in fuera]
    if not rep_f.is_file() and not timed_out:   # Godot salió sin jugar (p. ej. proyecto sin escena principal)
        fallos_todos.insert(0, {"msg": "Godot no llegó a ejecutar el escenario: " + sin_informe(log)})
    ok = code == 0 and not parsed["errores"] and not fallos_todos and not timed_out
    return {"ok": ok, "codigo": code, "tiempo_agotado": timed_out, "fallos": fallos_todos,
            "errores_motor": parsed["errores"], "avisos_motor": parsed["avisos"],
            **({"importado_antes": motivo} if motivo else {}),
            "rendimiento": {k: v for k, v in rend.items() if k != "lista_tirones"} | (
                {"tirones_primeros": rend.get("lista_tirones", [])[:10]} if rend.get("lista_tirones") else {}),
            "sonidos": rep.get("sonidos", [])[:40],
            "capturas": rep.get("screenshots", []), "fps": rep.get("fps", []),
            "log": str(out / "godot.log"), "comando": cmd}


def player_scenario(scenario: dict, index: int) -> dict:
    """Pasos de un jugador (1, 2...): los que no llevan "jugador" son para todos."""
    steps = [{k: v for k, v in s.items() if k != "jugador"} for s in scenario.get("steps", [])
             if s.get("jugador", index) == index]
    return {**scenario, "steps": steps}


def run_multi(exe: str, project: Path, scenario: dict, out: Path, players: int = 2, port: int = 7777,
              timeout: float = 300, resolution: str = "960x540", sin_foco: bool = True) -> dict:
    """Varias copias del juego a la vez: la 1 hospeda (--sparkloom-net=host) y el resto se une (autoload Red)."""
    with ventana_sin_foco(project, sin_foco):
        return _run_multi(exe, project, scenario, out, players, port, timeout, resolution, sin_foco)


def _run_multi(exe: str, project: Path, scenario: dict, out: Path, players: int, port: int,
               timeout: float, resolution: str, sin_foco: bool) -> dict:
    import concurrent.futures as cf
    import time as _t
    install(project)
    results = {}

    def one(i: int) -> dict:
        net = f"host:{port}" if i == 1 else f"join:127.0.0.1:{port}"
        pdir = out / f"jugador{i}"
        pdir.mkdir(parents=True, exist_ok=True)
        sc = {"raton_libre": sin_foco, **player_scenario(scenario, i), "out_dir": str(pdir.resolve())}
        sf = pdir / "escenario.json"
        sf.write_text(json.dumps(sc, indent=2, ensure_ascii=False), encoding="utf-8")
        cmd = command(exe, project, sf.resolve(), None, 30, resolution, sin_foco) + [f"--sparkloom-net={net}"]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")
            log, code = p.stdout + "\n" + p.stderr, p.returncode
        except subprocess.TimeoutExpired:
            log, code = "", -1
        (pdir / "godot.log").write_text(log, encoding="utf-8")
        rep_f = pdir / "report.json"
        rep = json.loads(rep_f.read_text(encoding="utf-8")) if rep_f.is_file() else {}
        parsed = parse_log(log)
        return {"jugador": i, "ok": code == 0 and not parsed["errores"] and not rep.get("failures"),
                "fallos": rep.get("failures", []), "errores_motor": parsed["errores"],
                "capturas": rep.get("screenshots", []), "log": str(pdir / "godot.log")}

    with cf.ThreadPoolExecutor(players) as ex:
        futs = []
        for i in range(1, players + 1):
            futs.append(ex.submit(one, i))
            _t.sleep(1.5 if i == 1 else 0.3)  # el anfitrión primero
        for f in futs:
            r = f.result()
            results[r["jugador"]] = r
    return {"ok": all(r["ok"] for r in results.values()), "jugadores": players,
            "por_jugador": [results[i] for i in sorted(results)]}
