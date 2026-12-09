"""Estudiar cómo están hechos otros juegos para aprender de sus sistemas, sin copiar su código ni sus assets.

Se apoya en Universal Modder (rehan-remade, MIT): su `um scan` reconoce el motor de un juego instalado (Steam, Epic,
Xbox o una carpeta), el anti-cheat, las partidas guardadas y la ruta de trabajo, y sus guías por motor y su base de
notas explican cómo está montado cada tipo de juego. Sparkloom añade la extracción automática donde es sencilla y
segura (solo lectura de archivos, nada se inyecta en el juego) y la carpeta de estudio.

Reglas (las repite la skill sparkloom-estudiar):
- Las ideas, mecánicas, reglas y fórmulas se pueden estudiar y reimplementar. El código, los modelos, las texturas,
  los sonidos y los textos de otro juego NO se copian al nuestro: se rehacen desde cero.
- Lo extraído vive en estudio/<juego>/ (fuera de git) y no se reparte.
- Juegos con anti-cheat o solo online: solo lectura de archivos; nada de inyectar, leer memoria ni conectarse."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

from .herramientas import EXTERNOS, REPO, HerramientaError, find_uv

UM_GIT = "https://github.com/rehan-remade/universal-modder"
UM_COMMIT = "a34eae75732d7fd5e7810abde188063e72829525"  # 0.2.0, probada con Sparkloom
GDRE_REPO = "GDRETools/gdsdecomp"
ESTUDIO = REPO / "estudio"
AVISO = ("Material de estudio de un juego ajeno: no se sube a git, no se reparte y no se copia al juego. "
         "Lo que se aprenda se reimplementa con código y assets propios.")


# ------------------------------------------------------------------ Universal Modder
def um_carpeta() -> Path:
    return EXTERNOS / "universal-modder"


def um_exe(base: Path | None = None) -> Path:
    v = (base or um_carpeta()) / ".venv"
    return v / ("Scripts/um.exe" if os.name == "nt" else "bin/um")


def um_instalado(base: Path | None = None) -> bool:
    return um_exe(base).is_file()


def instalar_um(base: Path | None = None, commit: str = UM_COMMIT, run=subprocess.run) -> dict:
    """Clona Universal Modder fijado en una versión probada (sus guías y notas quedan a mano) y crea su entorno."""
    base = base or um_carpeta()
    if not (base / "pyproject.toml").is_file():
        if base.exists():
            shutil.rmtree(base)
        base.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "-q", "--filter=blob:none", UM_GIT, str(base)], check=True)
    run(["git", "-C", str(base), "checkout", "-q", commit], check=True)
    venv = base / ".venv"
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    uv = find_uv()
    if not py.exists():
        run([uv, "venv", "--python", "3.12", str(venv)] if uv else [sys.executable, "-m", "venv", str(venv)],
            check=True)
    pip = [uv, "pip", "install", "--python", str(py)] if uv else [str(py), "-m", "pip", "install", "-q"]
    run([*pip, "-e", str(base)], check=True)
    return {"universal_modder": str(base), "version": commit, "licencia": "MIT (rehan-remade y colaboradores)",
            "um": str(um_exe(base)), "guias": str(base / "skills" / "mod-any-game" / "references" / "engines"),
            "notas": str(base / "knowledge"), "uso": "sparkloom estudiar escanear <juego o carpeta>"}


def _um(args: list[str], run=subprocess.run, timeout: int = 600) -> str:
    if not um_instalado():
        raise HerramientaError("Falta Universal Modder: sparkloom herramienta universal-modder")
    p = run([str(um_exe()), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, cwd=str(um_carpeta()))
    if p.returncode != 0:
        raise HerramientaError((p.stderr or p.stdout or "um falló")[-1500:])
    return p.stdout


def escanear(objetivo: str, run=subprocess.run) -> dict:
    """Motor, anti-cheat, partidas guardadas y ruta de trabajo de un juego instalado (nombre aproximado o carpeta)."""
    r = json.loads(_um(["scan", objetivo, "--json"], run=run))
    if r.get("playbook"):
        r["guia"] = str(um_carpeta() / r["playbook"])
    r["solo_lectura"] = bool(r.get("anti_cheat"))
    if r["solo_lectura"]:
        r.setdefault("warnings", []).append("tiene anti-cheat: solo se leen archivos; nada de inyectar ni leer memoria")
    return r


def listar(run=subprocess.run) -> list:
    return json.loads(_um(["scan", "--list", "--json"], run=run))


def notas(texto: str, run=subprocess.run) -> str:
    """Notas de la comunidad sobre ese juego o técnica (su base de conocimiento)."""
    return _um(["kb", "search", texto], run=run)


# ------------------------------------------------------------------ extracción
def slug(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", texto.lower()).strip("-")[:60] or "juego"


def preparar(nombre: str, escaneo: dict, base: Path | None = None, vault_dir: Path | None = None) -> Path:
    """Carpeta del material extraído (fuera de git). La nota del estudio va al vault de Obsidian si está configurado
    (30 Aprendizajes/Estudios); sin vault, a NOTAS.md junto al material."""
    dest = (base or ESTUDIO) / slug(nombre)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "ESTUDIO.json").write_text(json.dumps({
        "juego": nombre, "ruta": escaneo.get("path"), "motor": escaneo.get("engine", {}).get("label"),
        "fecha": time.strftime("%Y-%m-%d"), "aviso": AVISO}, ensure_ascii=False, indent=2), encoding="utf-8")
    if vault_dir:
        from . import vault  # noqa: PLC0415
        vault.nota_estudio(vault_dir, nombre, escaneo.get("engine", {}).get("label", ""), str(dest))
        return dest
    notas_f = dest / "NOTAS.md"
    if not notas_f.is_file():
        notas_f.write_text(f"# {nombre}: cómo está hecho\n\n> {AVISO}\n\n"
                           "## Qué queremos aprender\n\n## Sistemas encontrados\n(para cada uno: dónde está, qué datos "
                           "usa, fórmulas, estados y flujo; cita el archivo y la línea)\n\n"
                           "## Cómo lo haríamos nosotros\n(diseño propio, sin copiar código ni assets)\n",
                           encoding="utf-8")
    return dest


def _zip_dentro(archivo: Path) -> bool:
    try:
        with zipfile.ZipFile(archivo) as z:
            return any(n.endswith(".lua") for n in z.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def extraer_love(carpeta: Path, dest: Path) -> dict:
    """LÖVE: el .exe (o el .love) es un zip con el código Lua pegado al final; zipfile lo abre tal cual."""
    candidatos = sorted(list(carpeta.glob("*.love")) + list(carpeta.glob("*.exe")), key=lambda f: -f.stat().st_size)
    for f in candidatos:
        if _zip_dentro(f):
            with zipfile.ZipFile(f) as z:
                z.extractall(dest / "codigo")
                n = len(z.namelist())
            return {"metodo": "zip dentro del ejecutable", "origen": str(f), "archivos": n,
                    "codigo": str(dest / "codigo")}
    raise HerramientaError("No encuentro el zip de LÖVE en el .exe ni un .love")


def extraer_rpgmaker(carpeta: Path, dest: Path) -> dict:
    raiz = carpeta / "www" if (carpeta / "www").is_dir() else carpeta
    n = 0
    for sub in ("js", "data"):
        if (raiz / sub).is_dir():
            shutil.copytree(raiz / sub, dest / "codigo" / sub, dirs_exist_ok=True)
            n += sum(1 for _ in (raiz / sub).rglob("*") if _.is_file())
    if not n:
        raise HerramientaError("No hay js/ ni data/ en la carpeta del juego")
    return {"metodo": "copia de js/ (plugins) y data/ (base de datos JSON)", "archivos": n, "codigo": str(dest / "codigo")}


def extraer_electron(carpeta: Path, dest: Path, run=subprocess.run) -> dict:
    asar = next(iter(carpeta.rglob("app.asar")), None)
    if asar is None:
        nw = next(iter(carpeta.rglob("package.nw")), None)
        if nw and nw.is_file():
            with zipfile.ZipFile(nw) as z:
                z.extractall(dest / "codigo")
            return {"metodo": "package.nw (zip)", "codigo": str(dest / "codigo")}
        raise HerramientaError("No encuentro app.asar ni package.nw")
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx:
        raise HerramientaError("Hace falta Node (npx) para abrir app.asar")
    run([npx, "--yes", "@electron/asar", "extract", str(asar), str(dest / "codigo")], check=True)
    return {"metodo": "app.asar con @electron/asar (MIT)", "codigo": str(dest / "codigo")}


def gdre_exe() -> Path | None:
    base = EXTERNOS / "gdre"
    for nombre in ("gdre_tools.exe", "gdre_tools.x86_64", "gdre_tools"):
        hit = next(iter(base.rglob(nombre)), None) if base.is_dir() else None
        if hit:
            return hit
    w = shutil.which("gdre_tools")
    return Path(w) if w else None


def instalar_gdre(get=None) -> dict:
    """Baja la última versión de GDRE Tools (MIT) para este sistema desde sus releases de GitHub."""
    get = get or (lambda url: urllib.request.urlopen(urllib.request.Request(  # noqa: S310
        url, headers={"User-Agent": "sparkloom", "Accept": "application/vnd.github+json"}), timeout=300).read())
    info = json.loads(get(f"https://api.github.com/repos/{GDRE_REPO}/releases/latest"))
    clave = "windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else "linux")
    zips = [a for a in info.get("assets", []) if clave in a["name"].lower() and a["name"].lower().endswith(".zip")]
    if not zips:
        raise HerramientaError(f"La versión {info.get('tag_name')} de GDRE Tools no trae zip para {clave}")
    dest = EXTERNOS / "gdre"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    z = dest / zips[0]["name"]
    z.write_bytes(get(zips[0]["browser_download_url"]))
    with zipfile.ZipFile(z) as zz:
        zz.extractall(dest)
    z.unlink()
    exe = gdre_exe()
    if exe and os.name != "nt":
        exe.chmod(0o755)
    return {"gdre_tools": str(exe), "version": info.get("tag_name"), "licencia": "MIT (GDRE Tools)"}


def extraer_godot(carpeta: Path, dest: Path, run=subprocess.run) -> dict:
    exe = gdre_exe()
    if exe is None:
        raise HerramientaError("Falta GDRE Tools: sparkloom herramienta gdre")
    pck = sorted(carpeta.glob("*.pck"), key=lambda f: -f.stat().st_size) or \
        sorted(carpeta.glob("*.exe"), key=lambda f: -f.stat().st_size)
    if not pck:
        raise HerramientaError("No hay .pck ni .exe con el juego")
    out = dest / "proyecto"
    p = run([str(exe), "--headless", f"--recover={pck[0]}", f"--output={out}"], capture_output=True, text=True,
            errors="replace", timeout=3600)
    if not out.is_dir():
        raise HerramientaError(f"GDRE Tools no recuperó nada:\n{(p.stdout + p.stderr)[-1500:]}")
    return {"metodo": "GDRE Tools (proyecto de Godot recuperado)", "origen": str(pck[0]), "proyecto": str(out)}


def extraer_dotnet(carpeta: Path, dest: Path, run=subprocess.run) -> dict:
    """Unity Mono, XNA/FNA/MonoGame y .NET: el código C# se lee con ilspycmd (ILSpy, MIT)."""
    ilspy = shutil.which("ilspycmd")
    if not ilspy:
        raise HerramientaError("Falta ilspycmd: instala el SDK de .NET y `dotnet tool install -g ilspycmd`")
    dlls = list(carpeta.rglob("Assembly-CSharp.dll")) or \
        sorted([f for f in carpeta.glob("*.exe")] + [f for f in carpeta.glob("*.dll") if "game" in f.name.lower()],
               key=lambda f: -f.stat().st_size)[:1]
    if not dlls:
        raise HerramientaError("No encuentro el ensamblado del juego (Assembly-CSharp.dll o el .exe)")
    out = dest / "codigo"
    run([ilspy, "-p", "-o", str(out), str(dlls[0])], check=True, capture_output=True, text=True, errors="replace")
    return {"metodo": "ilspycmd (C# decompilado como proyecto)", "origen": str(dlls[0]), "codigo": str(out),
            "assets": "escenas y prefabs de Unity: AssetRipper (GUI) si hacen falta"}


# ------------------------------------------------------------------ REA (Reverse Engineer Anything, MIT)
REA = "rea-agents@7.0.0"   # versión revisada; su MCP se registra una vez con `npx rea-agents setup`


def rea_analizar(objetivo: Path, dest: Path, run=subprocess.run) -> dict:
    """Análisis de solo lectura de un juego web, Electron o JavaScript con REA: estructura, módulos y pruebas
    (Evidence) con su origen. Para nativos (Ghidra) y lo demás, se usa su MCP desde la sesión."""
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx:
        raise HerramientaError("Hace falta Node.js 22+ (npx) para REA")
    p = run([npx, "-y", REA, "analyze-javascript-application", str(objetivo), "--json"], capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=1800)
    if p.returncode != 0:
        raise HerramientaError(f"REA falló: {(p.stderr or p.stdout)[-1500:]}")
    dest.mkdir(parents=True, exist_ok=True)
    f = dest / "rea_analisis.json"
    f.write_text(p.stdout, encoding="utf-8")
    return {"metodo": "REA analyze-javascript-application (MIT)", "analisis": str(f)}


EXTRACTORES = {"love2d": extraer_love, "rpgmaker-mvmz": extraer_rpgmaker, "electron": extraer_electron,
               "godot": extraer_godot, "unity-mono": extraer_dotnet, "xna-fna": extraer_dotnet, "dotnet": extraer_dotnet}


def extraer(objetivo: str, run=subprocess.run, escaneo: dict | None = None, base: Path | None = None,
            vault_dir: Path | None = None) -> dict:
    esc = escaneo or escanear(objetivo, run=run)
    carpeta = Path(esc["path"])
    motor = esc.get("engine", {}).get("key", "native")
    nombre = esc.get("name") or carpeta.name
    dest = preparar(nombre, esc, base, vault_dir)
    if vault_dir:
        limpio = re.sub(r'[\\/:*?"<>|]', "", nombre).strip() or "Juego"
        notas_f = vault_dir / "30 Aprendizajes" / "Estudios" / f"Estudio - {limpio}.md"
    else:
        notas_f = dest / "NOTAS.md"
    res = {"juego": esc.get("name"), "motor": esc.get("engine", {}).get("label"), "estudio": str(dest),
           "notas": str(notas_f), "aviso": AVISO, "guia": esc.get("guia"),
           "anti_cheat": esc.get("anti_cheat", [])}
    fn = EXTRACTORES.get(motor)
    if fn is extraer_electron or motor in ("html", "web", "html5"):
        try:   # además del código, el análisis de REA cuando se puede (no es imprescindible)
            res["rea"] = rea_analizar(carpeta, dest, run=run)
        except (HerramientaError, OSError, subprocess.TimeoutExpired) as e:
            res["rea"] = {"aviso": f"sin análisis de REA: {e}"[:300]}
        if fn is None:
            return res
    if fn is None:
        rutas = [r["route"] for r in esc.get("routes", [])]
        res["manual"] = ("Este motor no tiene extracción automática en Sparkloom. Herramientas según su guía: "
                         + (rutas[0] if rutas else "Ghidra/RenderDoc"))
        return res
    try:
        res.update(fn(carpeta, dest, run=run) if fn in (extraer_electron, extraer_godot, extraer_dotnet)
                   else fn(carpeta, dest))
    except HerramientaError as e:
        res["error"] = str(e)
    return res
