"""earshot (Leon Lin, MIT): oídos y efectos de sonido hechos en código, solo con CPU.

- Hacer: efectos desde una petición en palabras (catálogo de 922 diseños; los realistas, aprendidos de grabaciones de
  dominio público). Gratis, sin modelos ni red. Los sonidos que salen se pueden vender sin dar crédito.
- Escuchar (extra `listen`, ~2 GB): describir un audio, puntuar si encaja con una descripción, repasar una banda sonora.
  Es lo que le falta a Claude, que no oye: lo usa para revisar efectos, ambientes y la mezcla de un vídeo.

Se instala aparte, en externos/earshot/.venv (su nombre en PyPI es de otro proyecto: se instala desde GitHub)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .herramientas import EXTERNOS, HerramientaError, find_uv

GIT = "https://github.com/Leonxlnx/earshot"
COMMIT = "7a7f7c5c70d4a763a1eca4b3666af7c77e313f97"  # 1.0.0, probada con Sparkloom
TORCH_CPU = ["torch", "--index-url", "https://download.pytorch.org/whl/cpu"]
LICENCIA = "MIT (Leon Lin); sonidos generados libres, también para vender, sin crédito"


def carpeta() -> Path:
    return EXTERNOS / "earshot"


def exe(base: Path | None = None) -> Path:
    v = (base or carpeta()) / ".venv"
    return v / ("Scripts/earshot.exe" if os.name == "nt" else "bin/earshot")


def instalado(base: Path | None = None) -> bool:
    return exe(base).is_file()


def puede_escuchar(base: Path | None = None) -> bool:
    py = exe(base).parent / ("python.exe" if os.name == "nt" else "python")
    if not py.is_file():
        return False
    r = subprocess.run([str(py), "-c", "import torch, transformers, librosa"], capture_output=True)
    return r.returncode == 0


def instalar(escuchar: bool = False, base: Path | None = None, commit: str = COMMIT, run=subprocess.run) -> dict:
    """Crea su entorno y lo instala fijado en una versión probada. Con escuchar=True añade los modelos de escucha
    (torch para CPU, ~2 GB): sin ellos solo hace sonidos."""
    base = base or carpeta()
    venv = base / ".venv"
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    base.mkdir(parents=True, exist_ok=True)
    uv = find_uv()
    if not py.exists():
        if uv:
            run([uv, "venv", "--python", "3.12", str(venv)], check=True)
        else:
            run([sys.executable, "-m", "venv", str(venv)], check=True)
    pip = [uv, "pip", "install", "--python", str(py)] if uv else [str(py), "-m", "pip", "install", "-q"]
    extras = "mcp,measure,images" + (",listen" if escuchar else "")
    if escuchar:
        run([*pip, *TORCH_CPU], check=True)  # la de CPU: la de CUDA pesa varios GB y earshot no la usa
    try:
        run([*pip, f"earshot[{extras}] @ git+{GIT}@{commit}"], check=True)
    except subprocess.CalledProcessError as e:
        raise HerramientaError(f"No se pudo instalar earshot: {e}") from e
    return {"earshot": str(exe(base)), "version": commit, "licencia": LICENCIA, "escucha": escuchar,
            "mcp": f'"{exe(base)}" mcp  (servidor MCP con 20 herramientas, opcional)',
            "uso": 'sparkloom oido hacer "wooden door creak" --n 3 --godot · sparkloom oido escuchar efecto.ogg "door creak"'}


def ejecutar(args: list[str], run=subprocess.run, timeout: int = 1800) -> dict:
    """Lanza earshot con --json y devuelve su resultado."""
    if not instalado():
        raise HerramientaError("earshot no está instalado: sparkloom herramienta earshot [--escuchar]")
    p = run([str(exe()), *args, "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout)
    if p.returncode != 0:
        falta = "listen" in (p.stderr or "") and "extra" in (p.stderr or "")
        raise HerramientaError(("Para escuchar hace falta: sparkloom herramienta earshot --escuchar\n" if falta else "")
                               + (p.stderr or p.stdout or "earshot falló")[-2000:])
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError as e:
        raise HerramientaError(f"earshot no devolvió JSON: {p.stdout[-500:]}") from e


def hacer(peticion: str, out_dir: Path, nombre: str, n: int = 3, formato: str = "ogg", seed: int | None = None,
          mono: bool = False, run=subprocess.run) -> dict:
    """Un efecto (n tomas) desde palabras. Devuelve el formato de los demás audios de Sparkloom (`audios`)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    args = ["make", peticion, "-o", str(out_dir / f"{nombre}.{formato}"), "--n", str(n)]
    if seed is not None:
        args += ["--seed", str(seed)]
    if mono:
        args.append("--mono")
    r = ejecutar(args, run=run)
    sin_cubrir = r.get("not_in_sound") or r.get("unknown") or []
    return {"name": nombre, "kind": "sfx", "motor": "earshot", "diseno": r.get("sound"), "parecidos": r.get("also", []),
            "audios": [{"archivo": f} for f in r.get("files", [])], "resumen": r.get("summary", ""),
            "sin_cubrir": sin_cubrir, "licencia": LICENCIA,
            "aviso": (f"El catálogo no cubre: {', '.join(map(str, sin_cubrir))}. Si importa, genéralo con "
                      "`sparkloom sfx` o búscalo en Freesound" if sin_cubrir else "")}


def conjunto(nombre: str, out_dir: Path, formato: str = "ogg", run=subprocess.run) -> dict:
    """Un conjunto ya hecho de una familia: ui, game, arcade o film."""
    r = ejecutar(["make", "--set", nombre, "-o", str(out_dir), "--format", formato], run=run)
    return {"conjunto": nombre, "archivos": r.get("files", []), "resumen": r.get("summary", ""), "licencia": LICENCIA}


def resumen_escucha(describe: dict, encaja: dict | None = None) -> dict:
    """Lo que se lee de un vistazo: a qué suena, y si encaja con lo pedido (strong, plausible, weak o no match).
    earshot devuelve además tablas de calibración de cientos de líneas que tapan el veredicto."""
    r = {"suena_a": [t["term"] for t in (describe.get("top_tags") or [])[:3]], "forma": describe.get("shape"),
         "duracion_s": describe.get("duration"), "lufs": (describe.get("measurements") or {}).get("lufs")}
    if encaja:
        r.update({"pedido": encaja.get("query"), "encaja": encaja.get("verdict"), "z": encaja.get("z"),
                  "puesto": f"{encaja.get('rank_in_vocab')} de {(encaja.get('results') or [{}])[0].get('vocab_size', '?')}"})
    return r


def escuchar(archivo: Path, descripcion: str | None = None, run=subprocess.run) -> dict:
    """Qué suena (describe) y, si hay descripción, cuánto encaja con ella (match). Necesita el extra de escucha.
    Devuelve el resumen; lo completo de earshot queda en <archivo>.escucha.json."""
    completo = {"archivo": str(archivo), "describe": ejecutar(["describe", str(archivo)], run=run)}
    if descripcion:
        completo["encaja"] = ejecutar(["match", str(archivo), descripcion], run=run)
    detalle = Path(str(archivo) + ".escucha.json")
    try:
        detalle.write_text(json.dumps(completo, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        detalle = None
    return {"archivo": str(archivo), **resumen_escucha(completo["describe"], completo.get("encaja")),
            "descripcion": (completo.get("encaja") or completo["describe"]).get("summary", ""),
            "detalle": str(detalle) if detalle else None}


def pedido_desde_nombre(archivo: Path) -> str:
    """«power_up.ogg» -> «a power up sound»: lo que debería sonar según su nombre, para revisar un conjunto."""
    return f"a {Path(archivo).stem.replace('_', ' ').replace('-', ' ')} sound"


def repasar(archivo: Path, video: Path | None = None, run=subprocess.run) -> dict:
    """Recorre una banda sonora o un vídeo: eventos, secciones, volumen, ritmo y sincronía con la imagen."""
    args = ["timeline", str(archivo)] + (["--video", str(video)] if video else [])
    return ejecutar(args, run=run)


def sistema_ok() -> str:
    if not instalado():
        return "opcional: sparkloom herramienta earshot (efectos gratis en CPU; --escuchar para que Claude revise audio)"
    return "OK (hace y escucha)" if puede_escuchar() else "OK (solo hace; para escuchar: sparkloom herramienta earshot --escuchar)"
