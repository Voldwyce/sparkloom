"""Lanza scripts de Blender en segundo plano y recoge su resultado JSON."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "blender_scripts"
MARK = "SPARKLOOM_RESULT "


class BlenderError(RuntimeError):
    pass


def find_exe(configured: str) -> str:
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which(configured or "blender")
    if found:
        return found
    raise BlenderError(
        f"No encuentro Blender ('{configured}'). Pon la ruta completa a blender.exe en "
        "sparkloom.toml > [blender] exe.")


def run(exe: str, script: str, args: dict, timeout: int = 3600) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        json.dump(args, fh)
        argfile = fh.name
    # Sin --factory-startup a propósito: así cargan los addons del usuario (Quad Remesher, etc.)
    cmd = [find_exe(exe), "-b", "--python-exit-code", "1",
           "--python", str(SCRIPTS / script), "--", argfile]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          encoding="utf-8", errors="replace")
    result = None
    for line in proc.stdout.splitlines():
        if line.startswith(MARK):
            result = json.loads(line[len(MARK):])
    Path(argfile).unlink(missing_ok=True)
    if proc.returncode != 0 or result is None:
        tail = "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-40:])
        raise BlenderError(f"Blender falló ({script}, código {proc.returncode}):\n{tail}")
    if result.get("error"):
        raise BlenderError(result["error"])
    return result


def version(exe: str) -> str:
    out = subprocess.run([find_exe(exe), "-b", "--version"], capture_output=True, text=True,
                         timeout=120).stdout
    return out.splitlines()[0] if out else "?"
