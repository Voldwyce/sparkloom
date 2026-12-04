"""Aseprite por línea de comandos (modo batch + scripts Lua)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

LUA = Path(__file__).resolve().parent.parent / "aseprite_scripts"


class AsepriteError(RuntimeError):
    pass


def find_exe(configured: str) -> str:
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which(configured or "aseprite")
    if found:
        return found
    from .herramientas import aseprite_exe  # compilado por `sparkloom herramienta aseprite`
    if aseprite_exe().is_file():
        return str(aseprite_exe())
    raise AsepriteError(
        "No encuentro Aseprite. Compílalo gratis con `sparkloom herramienta aseprite`, o pon la ruta "
        "a Aseprite.exe en sparkloom.toml > [aseprite] exe "
        "(en Steam suele ser C:/Program Files (x86)/Steam/steamapps/common/Aseprite/Aseprite.exe).")


def run_script(exe: str, script: str, params: dict, timeout: int = 600) -> dict:
    cmd = [find_exe(exe), "-b"]
    for k, v in params.items():
        cmd += ["--script-param", f"{k}={v}"]
    cmd += ["--script", str(LUA / script)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          encoding="utf-8", errors="replace")
    for line in (proc.stdout + "\n" + proc.stderr).splitlines():
        if line.startswith("SPARKLOOM_RESULT "):
            return json.loads(line[len("SPARKLOOM_RESULT "):])
    raise AsepriteError(f"Aseprite falló ({script}):\n{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}")


def pack(exe: str, frames_dir: Path, out: Path) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    res = run_script(exe, "pack_frames.lua", {"dir": frames_dir.resolve(), "out": out.resolve()})
    return {"aseprite": str(out), **res}


def unpack(exe: str, file: Path, out_dir: Path) -> dict:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    res = run_script(exe, "unpack_tags.lua", {"file": file.resolve(), "out": out_dir.resolve()})
    return {"frames_dir": str(out_dir), **res}
