"""Playtest automático y grabación dentro de Godot (sin trucos de ventanas: funciona en cualquier SO).

Instala un autoload inofensivo (solo actúa con --forja-playtest), lanza el juego con un escenario
de pasos, recoge capturas, fallos y los errores del motor, y opcionalmente graba vídeo con el
Movie Maker de Godot (--write-movie) para tráilers.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "godot_files" / "playtest"
ADDON = "addons/forja_playtest"
AUTOLOAD = 'ForjaPlaytest="*res://addons/forja_playtest/forja_playtest.gd"'

ERROR_RE = re.compile(r"^(?:USER )?(?:SCRIPT )?(ERROR|WARNING):\s*(.*)$")


def install(project: Path) -> Path:
    dest = project / ADDON
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(HERE / "forja_playtest.gd", dest / "forja_playtest.gd")
    register_autoload(project / "project.godot")
    return dest


def register_autoload(project_file: Path) -> bool:
    """Añade el autoload a project.godot sin tocar lo demás. Devuelve True si cambió algo."""
    text = project_file.read_text(encoding="utf-8") if project_file.is_file() else ""
    if "ForjaPlaytest=" in text:
        return False
    if re.search(r"^\[autoload\]\s*$", text, re.M):
        text = re.sub(r"^(\[autoload\]\s*\n)", lambda m: m.group(1) + "\n" + AUTOLOAD + "\n", text, count=1, flags=re.M)
    else:
        text = text.rstrip("\n") + "\n\n[autoload]\n\n" + AUTOLOAD + "\n"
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


def parse_log(text: str) -> dict:
    errors, warnings = [], []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = ERROR_RE.match(line.strip())
        if not m:
            continue
        where = lines[i + 1].strip() if i + 1 < len(lines) and lines[i + 1].strip().startswith("at:") else ""
        item = (m.group(2) + (" " + where if where else "")).strip()
        (errors if m.group(1) == "ERROR" else warnings).append(item)
    uniq = lambda xs: list(dict.fromkeys(xs))  # noqa: E731
    return {"errores": uniq(errors)[:50], "avisos": uniq(warnings)[:50],
            "terminado": "FORJA_PLAYTEST done" in text}


def command(exe: str, project: Path, scenario_file: Path, movie: Path | None = None, fps: int = 30,
            resolution: str = "1280x720") -> list[str]:
    cmd = [exe, "--path", str(project), "--resolution", resolution]
    if movie:
        cmd += ["--write-movie", str(movie), "--fixed-fps", str(fps)]
    return cmd + ["--", f"--forja-playtest={scenario_file}"]


def run(exe: str, project: Path, scenario: dict, out: Path, movie: Path | None = None,
        timeout: float = 300, fps: int = 30, resolution: str = "1280x720") -> dict:
    if not shutil.which(exe) and not Path(exe).is_file():
        raise SystemExit(f"No encuentro Godot ('{exe}'): pon la ruta en [godot] exe")
    out.mkdir(parents=True, exist_ok=True)
    install(project)
    scenario = {**scenario, "out_dir": str(out.resolve())}
    sf = out / "escenario.json"
    sf.write_text(json.dumps(scenario, indent=2, ensure_ascii=False), encoding="utf-8")
    cmd = command(exe, project, sf.resolve(), movie, fps, resolution)
    try:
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
    ok = code == 0 and not parsed["errores"] and not rep.get("failures") and not timed_out
    return {"ok": ok, "codigo": code, "tiempo_agotado": timed_out, "fallos": rep.get("failures", []),
            "errores_motor": parsed["errores"], "avisos_motor": parsed["avisos"],
            "capturas": rep.get("screenshots", []), "fps": rep.get("fps", []),
            "log": str(out / "godot.log"), "comando": cmd}
