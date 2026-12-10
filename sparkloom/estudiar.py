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
    """Motor, anti-cheat, datos legibles, empaquetados y ensamblado de un juego instalado (nombre aproximado o carpeta).
    Universal Modder es opcional: si está, añade sus guías, partidas guardadas y rutas de modding; si no está o falla,
    Sparkloom detecta el motor por su cuenta. El inventario de archivos es siempre propio."""
    r, aviso = None, None
    try:
        r = json.loads(_um(["scan", objetivo, "--json"], run=run))
    except (HerramientaError, ValueError, OSError, subprocess.TimeoutExpired) as e:
        aviso = f"sin Universal Modder ({str(e)[:200]}): detección propia, sin guías ni partidas guardadas"
    carpeta = Path(r["path"]) if r and r.get("path") else resolver(objetivo)
    if r is None:
        if carpeta is None:
            raise HerramientaError(f"No encuentro el juego «{objetivo}»: pasa la carpeta donde está instalado "
                                   f"(busqué en {', '.join(str(b) for b in carpetas_de_juegos()) or 'ninguna'})")
        r = {"name": carpeta.name, "path": str(carpeta), "engine": detectar_motor(carpeta),
             "anti_cheat": detectar_anticheat(carpeta), "warnings": [aviso], "fuente": "sparkloom"}
    elif carpeta is not None and carpeta.is_dir() and r.get("engine", {}).get("key", "native") == "native":
        propio = detectar_motor(carpeta)
        if propio["key"] != "native":
            r["engine"] = propio
    if carpeta is not None and carpeta.is_dir():
        r.update(inventario(carpeta, r.get("engine", {}).get("key", "native")))
        r["executables"] = ejecutables(carpeta, r.get("executables"))
        pcks = sorted(carpeta.glob("*.pck"), key=lambda f: -f.stat().st_size)
        if pcks:   # un juego de Godot exportado es un .exe y un .pck: no está «casi vacío»
            r["warnings"] = [w for w in r.get("warnings") or [] if "(nearly) empty" not in w]
            try:
                r["pck"] = resumen_pck(leer_pck(pcks[0]))
                if r["pck"]["cifrado"]:
                    r["warnings"].append("el .pck va cifrado: protección del autor, no se estudia")
            except (HerramientaError, OSError, ValueError) as e:
                r["warnings"].append(f"no pude leer {pcks[0].name}: {str(e)[:120]}")
    if r.get("playbook"):
        r["guia"] = str(um_carpeta() / r["playbook"])
    # estudiar nunca escribe, ejecuta ni inyecta nada en la carpeta del juego: siempre es de solo lectura
    r["solo_lectura"] = True
    if r.get("anti_cheat"):
        r.setdefault("warnings", []).append("tiene anti-cheat: solo se leen archivos; nada de inyectar ni leer memoria")
    return r


def es_managed(f: Path) -> bool:
    """Si un .exe/.dll lleva código .NET: la cabecera PE tiene el directorio CLR (el 15.º) con datos."""
    try:
        with f.open("rb") as h:
            d = h.read(4096)
        pe = int.from_bytes(d[0x3C:0x40], "little")
        if d[:2] != b"MZ" or d[pe:pe + 4] != b"PE\0\0":
            return False
        opt = pe + 24
        magic = int.from_bytes(d[opt:opt + 2], "little")
        dirs = opt + (96 if magic == 0x10B else 112)   # PE32 o PE32+
        clr = dirs + 14 * 8
        return int.from_bytes(d[clr:clr + 4], "little") != 0 and int.from_bytes(d[clr + 4:clr + 8], "little") != 0
    except (OSError, ValueError):
        return False


def ejecutables(carpeta: Path, de_um: dict | None = None) -> dict:
    """Los .exe de la carpeta del juego con si llevan código .NET. En .NET moderno (Stardew, MonoGame) el .exe es un
    lanzador nativo y el código está en el .dll que se llama igual: entonces cuenta como managed, con ese ensamblado."""
    out = {k: dict(v) for k, v in (de_um or {}).items()}
    for e in carpeta.glob("*.exe"):
        out.setdefault(e.name.lower(), {})
    for clave, info in out.items():
        exe = carpeta / clave
        if not exe.is_file():
            hit = next((x for x in carpeta.glob("*.exe") if x.name.lower() == clave.lower()), None)
            if hit is None:
                continue
            exe = hit
        if es_managed(exe):
            info["managed"] = True
            continue
        par = exe.with_suffix(".dll")
        if par.is_file():   # con las mayúsculas reales (las claves de Universal Modder van en minúsculas)
            par = next((x for x in par.parent.glob("*.dll") if x.name.lower() == par.name.lower()), par)
        if par.is_file() and es_managed(par):
            info.update({"managed": True, "lanzador_nativo": True, "ensamblado": par.name})
        else:
            info.setdefault("managed", False)
    return out


# ------------------------------------------------------------------ detección propia (sin Universal Modder)
MOTORES = {"unity-mono": "Unity (Mono)", "unity-il2cpp": "Unity (IL2CPP)", "xna-fna": "XNA/FNA/MonoGame (.NET)",
           "godot": "Godot", "love2d": "LÖVE", "rpgmaker-mvmz": "RPG Maker MV/MZ", "electron": "Electron",
           "unreal": "Unreal Engine", "renpy": "Ren'Py", "gamemaker": "GameMaker", "dotnet": ".NET",
           "native": "nativo o desconocido"}
TEXTO = {".xml", ".json", ".csv", ".tsv", ".txt", ".ini", ".cfg", ".yaml", ".yml", ".lua", ".js", ".toml", ".tmx",
         ".tsx", ".ldtk", ".ink", ".po", ".rpy", ".gd", ".tres", ".tscn"}
EMPAQUETADOS = {".xnb": ("XNB de XNA/MonoGame", "StardewXnbHack (Stardew, MIT) o xnbcli"),
                ".assets": ("Unity (assets)", "UnityPy (MIT)"),
                ".bundle": ("Unity (AssetBundle)", "UnityPy (MIT)"),
                ".unity3d": ("Unity (web/paquete)", "UnityPy (MIT)"),
                ".ress": ("Unity (texturas en streaming)", "UnityPy (MIT)"),
                ".resource": ("Unity (audio y vídeo en streaming)", "UnityPy (MIT)"),
                ".pak": ("paquete .pak (Unreal u otros)", "FModel o repak"),
                ".pck": ("Godot", "GDRE Tools: sparkloom herramienta gdre"),
                ".rpa": ("Ren'Py", "unrpa"), ".asar": ("Electron", "npx @electron/asar extract"),
                ".wad": ("paquete .wad", "según el juego")}
IGNORAR = {"monobleedingedge", "_redist", "redist", "__installer", "directx", "vcredist", "_commonredist",
           "dotnet", "il2cpp_data", "smapi-internal"}
MAX_ARCHIVOS = 80000
EXT_REAL = {".ress": ".resS"}   # se comparan en minúsculas; se enseñan como las escribe el motor


def carpetas_de_juegos() -> list[Path]:
    """Dónde suelen estar los juegos: bibliotecas de Steam (libraryfolders.vdf), GOG, Epic y carpetas Games."""
    bases: list[Path] = []
    for steam in (Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam",
                  Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Steam",
                  Path.home() / ".steam" / "steam", Path.home() / ".local" / "share" / "Steam"):
        vdf = steam / "steamapps" / "libraryfolders.vdf"
        libs = [steam]
        if vdf.is_file():
            libs += [Path(p.replace("\\\\", "\\")) for p in
                     re.findall(r'"path"\s+"([^"]+)"', vdf.read_text(encoding="utf-8", errors="replace"))]
        bases += [lib / "steamapps" / "common" for lib in libs]
    for unidad in ("C:/", "D:/", "E:/"):
        bases += [Path(unidad) / x for x in ("GOG Games", "Games", "Juegos", "Program Files/Epic Games",
                                            "Program Files (x86)/GOG Galaxy/Games", "XboxGames")]
    vistas, salida = set(), []
    for b in bases:
        k = str(b).lower().replace("\\", "/")
        if k not in vistas and b.is_dir():
            vistas.add(k)
            salida.append(b)
    return salida


def _clave(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", texto.lower())


def resolver(objetivo: str, bases: list[Path] | None = None) -> Path | None:
    """La carpeta del juego: una ruta (carpeta o su .exe) o un nombre aproximado en las carpetas de juegos."""
    p = Path(objetivo.strip().strip('"'))
    if p.is_dir():
        return p
    if p.is_file():
        return p.parent
    buscado = _clave(objetivo)
    if not buscado:
        return None
    candidatas = []
    for base in bases if bases is not None else carpetas_de_juegos():
        try:
            candidatas += [d for d in base.iterdir() if d.is_dir()]
        except OSError:
            continue
    for d in candidatas:
        if _clave(d.name) == buscado:
            return d
    parecidas = [d for d in candidatas if buscado in _clave(d.name) or _clave(d.name) in buscado and _clave(d.name)]
    return min(parecidas, key=lambda d: abs(len(_clave(d.name)) - len(buscado))) if parecidas else None


def _datos_unity(carpeta: Path) -> Path | None:
    for d in carpeta.glob("*_Data"):
        if d.is_dir() and ((d / "globalgamemanagers").exists() or (d / "data.unity3d").exists()
                           or (d / "Managed").is_dir() or (d / "il2cpp_data").is_dir()):
            return d
    return None


def detectar_motor(carpeta: Path) -> dict:
    """Motor por las huellas que deja en la carpeta (solo mira nombres de archivo, no abre nada del juego)."""
    def hay(*patrones: str) -> list[str]:
        return [str(f.relative_to(carpeta)) for pat in patrones for f in list(carpeta.glob(pat))[:1]]

    datos = _datos_unity(carpeta)
    if datos or hay("UnityPlayer.dll"):
        if hay("GameAssembly.dll") or (datos and (datos / "il2cpp_data").is_dir()):
            key, ev = "unity-il2cpp", hay("GameAssembly.dll", "*_Data/il2cpp_data/Metadata/global-metadata.dat")
        else:
            key, ev = "unity-mono", hay("*_Data/Managed/Assembly-CSharp.dll", "UnityPlayer.dll")
        r = {"key": key, "evidence": ev}
        if datos:
            r["data_dir"] = datos.name
        return {**r, "label": MOTORES[key]}
    reglas = [("xna-fna", ("MonoGame.Framework.dll", "FNA.dll", "Microsoft.Xna.Framework*.dll")),
              ("rpgmaker-mvmz", ("www/js/rpg_core.js", "js/rmmz_core.js", "js/rpg_core.js")),
              ("renpy", ("renpy", "game/*.rpa", "game/*.rpyc")),
              ("electron", ("resources/app.asar", "resources/app/package.json")),
              ("unreal", ("Engine/Binaries", "*/Content/Paks/*.pak")),
              ("godot", ("*.pck",)),
              ("love2d", ("*.love", "love.dll")),
              ("gamemaker", ("data.win",)),
              ("dotnet", ("*.runtimeconfig.json",))]
    for key, patrones in reglas:
        ev = hay(*patrones)
        if ev:
            return {"key": key, "label": MOTORES[key], "evidence": ev}
    return {"key": "native", "label": MOTORES["native"], "evidence": []}


def detectar_anticheat(carpeta: Path) -> list[str]:
    nombres = {"easyanticheat": "EasyAntiCheat", "battleye": "BattlEye", "vanguard": "Vanguard", "xigncode": "XIGNCODE"}
    hallados = set()
    for f in list(carpeta.iterdir())[:500] if carpeta.is_dir() else []:
        n = f.name.lower()
        for k, v in nombres.items():
            if k in n or (k == "battleye" and n.endswith("_be.exe")):
                hallados.add(v)
    return sorted(hallados)


def ensamblado_principal(carpeta: Path, motor: str = "") -> Path | None:
    """El ensamblado con el código del juego: Assembly-CSharp.dll (Unity Mono), GameAssembly.dll (IL2CPP) o, en
    .NET moderno (XNA/MonoGame/FNA), el .dll que se llama como el .exe (el .exe solo es el lanzador)."""
    if motor == "unity-il2cpp" or (not motor and (carpeta / "GameAssembly.dll").is_file()):
        f = carpeta / "GameAssembly.dll"
        return f if f.is_file() else None
    acs = next(iter(carpeta.glob("*_Data/Managed/Assembly-CSharp.dll")), None) or \
        next(iter(carpeta.rglob("Assembly-CSharp.dll")), None)
    if acs:
        return acs
    exes = sorted([e for e in carpeta.glob("*.exe")
                   if not re.search(r"crash|unins|setup|redist|launcher|smapi|moddingapi|loader", e.name, re.I)],
                  key=lambda e: (_clave(e.stem) != _clave(carpeta.name), -e.stat().st_size))  # el que se llama como el juego
    for e in exes:
        par = e.with_suffix(".dll")
        if par.is_file():
            return par
    juego = sorted([f for f in carpeta.glob("*.dll") if "game" in f.name.lower()], key=lambda f: -f.stat().st_size)
    return (juego or exes or [None])[0]


def inventario(carpeta: Path, motor: str = "") -> dict:
    """Qué se puede leer ya (datos en texto, por carpeta) y qué está empaquetado (y con qué se abre), sin abrir nada."""
    texto: dict[str, list] = {}
    paquetes: dict[str, list] = {}
    mods: dict[str, int] = {}
    total, truncado = 0, False
    for raiz, dirs, archivos in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d.lower() not in IGNORAR and not d.lower().endswith("_donotship")]
        rel = Path(raiz).relative_to(carpeta)
        grupo = str(Path(*rel.parts[:3])) if rel.parts else "."
        de_mod = bool(rel.parts) and rel.parts[0].lower() in ("mods", "workshop")   # de terceros: aparte
        for a in archivos:
            total += 1
            if total > MAX_ARCHIVOS:
                truncado = True
                break
            ext = Path(a).suffix.lower()
            if ext in TEXTO and not a.lower().endswith((".deps.json", ".runtimeconfig.json")):
                if de_mod:
                    mod = str(Path(*rel.parts[:2]))
                    mods[mod] = mods.get(mod, 0) + 1
                    continue
                e = texto.setdefault(grupo, [0, set(), a])
                e[0] += 1
                e[1].add(ext)
            elif ext in EMPAQUETADOS or (ext == "" and a.startswith(("sharedassets", "level", "resources"))
                                         and "_Data" in raiz):
                clave = ext or ".assets"
                paquetes.setdefault(clave, [0, grupo])[0] += 1
        if truncado:
            break
    datos = sorted(({"carpeta": g, "archivos": n, "tipos": sorted(t), "ejemplo": ej} for g, (n, t, ej) in texto.items()),
                   key=lambda d: -d["archivos"])[:15]
    emp = [{"tipo": EMPAQUETADOS[k][0], "extension": EXT_REAL.get(k, k), "archivos": n, "ejemplo_carpeta": g,
            "herramienta": EMPAQUETADOS[k][1]} for k, (n, g) in sorted(paquetes.items(), key=lambda x: -x[1][0])]
    asm = ensamblado_principal(carpeta, motor)
    r = {"datos_texto": datos, "empaquetados": emp, "archivos_vistos": min(total, MAX_ARCHIVOS),
         "ensamblado": str(asm) if asm else None}
    r["herramientas"] = herramientas_para(carpeta, motor, emp)
    if mods:
        r["mods_instalados"] = {"mods": len(mods), "archivos_texto": sum(mods.values()),
                                "aviso": "son de terceros: no cuentan como datos del juego"}
    if truncado:
        r["inventario_truncado"] = True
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
    datos = get(zips[0]["browser_download_url"])
    esperado = (zips[0].get("digest") or "").removeprefix("sha256:").lower()
    if esperado:   # GitHub publica el sha256 de cada archivo de la release: si no coincide, no se instala
        import hashlib  # noqa: PLC0415
        real = hashlib.sha256(datos).hexdigest()
        if real != esperado:
            shutil.rmtree(dest, ignore_errors=True)
            raise HerramientaError(f"GDRE Tools: el sha256 no coincide con el de la release ({real} ≠ {esperado})")
    z.write_bytes(datos)
    with zipfile.ZipFile(z) as zz:
        zz.extractall(dest)
    z.unlink()
    exe = gdre_exe()
    if exe and os.name != "nt":
        exe.chmod(0o755)
    return {"gdre_tools": str(exe), "version": info.get("tag_name"), "licencia": "MIT (GDRE Tools)",
            "sha256": "comprobado" if esperado else "la release no publica sha256"}


PCK_CIFRADO, PCK_BASE_RELATIVA = 1, 2     # flags del paquete (Godot 4)
TEXTO_PCK = {".gdshader", ".shader", ".txt", ".json", ".csv", ".cfg", ".gd", ".tscn", ".tres", ".md", ".ini", ".xml",
             ".yaml", ".yml", ".po", ".dialogue", ".ink"}


def leer_pck(ruta: Path) -> dict:
    """Directorio de un .pck de Godot 4 (formatos 2 y 3) sin herramientas externas: versión, si va cifrado y la lista
    de archivos con su posición. Si el directorio va cifrado no se intenta abrir: es una protección del autor."""
    import struct  # noqa: PLC0415
    with open(ruta, "rb") as f:
        if f.read(4) != b"GDPC":
            raise HerramientaError(f"{ruta.name} no es un paquete de Godot (sin cabecera GDPC)")
        fmt, ma, mi, pa = struct.unpack("<4I", f.read(16))
        flags, base = (0, 0)
        if fmt >= 2:
            flags, base = struct.unpack("<IQ", f.read(12))
        info = {"formato": fmt, "godot": f"{ma}.{mi}.{pa}", "cifrado": bool(flags & PCK_CIFRADO), "archivos": []}
        if info["cifrado"]:
            return info
        if fmt >= 3:
            f.seek(struct.unpack("<Q", f.read(8))[0])
        else:
            f.read(64)   # 16 enteros reservados
        rel = base if flags & PCK_BASE_RELATIVA else 0
        for _ in range(struct.unpack("<I", f.read(4))[0]):
            n = struct.unpack("<I", f.read(4))[0]
            nombre = f.read(n).rstrip(b"\0").decode("utf-8", "replace")
            ofs, tam = struct.unpack("<QQ", f.read(16))
            f.read(16)   # md5
            fl = struct.unpack("<I", f.read(4))[0] if fmt >= 2 else 0
            info["archivos"].append({"ruta": nombre, "ofs": ofs + rel, "tam": tam, "cifrado": bool(fl & 1)})
    return info


def resumen_pck(info: dict) -> dict:
    """Qué hay dentro por tipo: lo que se lee ya (texto) y lo que pide GDRE Tools (scripts .gdc, escenas .scn...)."""
    from collections import Counter  # noqa: PLC0415
    tipos = Counter(Path(a["ruta"]).suffix.lower() or "(sin extensión)" for a in info.get("archivos", []))
    return {"godot": info["godot"], "cifrado": info["cifrado"], "archivos": len(info.get("archivos", [])),
            "por_tipo": dict(tipos.most_common(15)),
            "scripts_compilados": tipos.get(".gdc", 0), "texto_legible": sum(tipos.get(e, 0) for e in TEXTO_PCK)}


def extraer_texto_pck(ruta: Path, info: dict, dest: Path) -> list[str]:
    """Copia a dest los archivos que ya son texto (shaders, listas, datos, scripts sin compilar)."""
    out = []
    with open(ruta, "rb") as f:
        for a in info["archivos"]:
            if a["cifrado"] or Path(a["ruta"]).suffix.lower() not in TEXTO_PCK:
                continue
            f.seek(a["ofs"])
            datos = f.read(a["tam"])
            d = dest / a["ruta"].replace("res://", "").lstrip("/")
            d.parent.mkdir(parents=True, exist_ok=True)
            d.write_bytes(datos)
            out.append(str(d.relative_to(dest)))
    return out


def extraer_godot(carpeta: Path, dest: Path, run=subprocess.run) -> dict:
    pck = sorted(carpeta.glob("*.pck"), key=lambda f: -f.stat().st_size) or \
        sorted(carpeta.glob("*.exe"), key=lambda f: -f.stat().st_size)
    if not pck:
        raise HerramientaError("No hay .pck ni .exe con el juego")
    exe = gdre_exe()
    info = None
    if pck[0].suffix.lower() == ".pck":
        try:
            info = leer_pck(pck[0])
        except HerramientaError:
            info = None
    if info and info["cifrado"]:
        raise HerramientaError(f"{pck[0].name} va cifrado (Godot {info['godot']}): es una protección del autor y no "
                               "se estudia; elige otro juego")
    if exe is None:
        if info is None:
            raise HerramientaError("Falta GDRE Tools: sparkloom herramienta gdre")
        texto = extraer_texto_pck(pck[0], info, dest / "texto")
        (dest / "contenido_pck.json").write_text(json.dumps(info["archivos"], ensure_ascii=False, indent=1),
                                                 encoding="utf-8")
        return {"metodo": "lector propio de .pck (sin GDRE Tools): lista y archivos de texto", "origen": str(pck[0]),
                "pck": resumen_pck(info), "texto": str(dest / "texto"), "archivos_texto": len(texto),
                "lista": str(dest / "contenido_pck.json"),
                "aviso": "los scripts (.gdc) y escenas binarias necesitan GDRE Tools: sparkloom herramienta gdre"}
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
    asm = ensamblado_principal(carpeta)
    if asm is None or asm.name == "GameAssembly.dll":
        raise HerramientaError("No encuentro el ensamblado .NET del juego (Assembly-CSharp.dll o el .dll del .exe)")
    out = dest / "codigo"
    run([ilspy, "-p", "-o", str(out), str(asm)], check=True, capture_output=True, text=True, errors="replace")
    return {"metodo": "ilspycmd (C# decompilado como proyecto)", "origen": str(asm), "codigo": str(out),
            "assets": "texturas, textos y audio de Unity: UnityPy (sparkloom herramienta unitypy)"}


# ------------------------------------------------------------------ XNB, Unity e IL2CPP (todas MIT)
# Versiones revisadas el 2026-12-09 en su GitHub oficial (licencia MIT, releases oficiales).
XNBHACK_REPO, XNBHACK_TAG = "Pathoschild/StardewXnbHack", "1.1.2"
IL2CPP_REPO, IL2CPP_TAG = "Perfare/Il2CppDumper", "v6.7.46"
UNITYPY = "UnityPy==1.25.4"


def _get_github(url: str) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(  # noqa: S310
        url, headers={"User-Agent": "sparkloom", "Accept": "application/vnd.github+json"}), timeout=300).read()


def _release_mit(repo: str, tag: str, elegir, dest: Path, get=None) -> dict:
    """Baja un asset de una release oficial fijada, solo si el repo sigue siendo MIT, y lo descomprime en dest."""
    get = get or _get_github
    licencia = (json.loads(get(f"https://api.github.com/repos/{repo}")).get("license") or {}).get("spdx_id")
    if licencia != "MIT":
        raise HerramientaError(f"{repo} ya no dice MIT (dice {licencia}): no se instala sin revisarlo")
    info = json.loads(get(f"https://api.github.com/repos/{repo}/releases/tags/{tag}"))
    asset = elegir([a["name"] for a in info.get("assets", [])])
    if not asset:
        raise HerramientaError(f"La release {tag} de {repo} no trae un zip para este sistema")
    url = next(a["browser_download_url"] for a in info["assets"] if a["name"] == asset)
    if not url.startswith(f"https://github.com/{repo}/releases/download/"):
        raise HerramientaError(f"El enlace de descarga no es el oficial de {repo}: {url}")
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    z = dest / asset
    z.write_bytes(get(url))
    with zipfile.ZipFile(z) as zz:
        zz.extractall(dest)
    z.unlink()
    return {"repo": f"https://github.com/{repo}", "version": tag, "licencia": "MIT", "asset": asset, "en": str(dest)}


def _so() -> str:
    return "windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else "linux")


def xnbhack_exe() -> Path | None:
    base = EXTERNOS / "stardewxnbhack"
    nombre = "StardewXnbHack.exe" if os.name == "nt" else "StardewXnbHack"
    return next(iter(base.rglob(nombre)), None) if base.is_dir() else None


def instalar_xnbhack(get=None) -> dict:
    """StardewXnbHack (Pathoschild, MIT): desempaqueta el Content de Stardew Valley a PNG, TMX y JSON."""
    so = {"windows": "for-windows", "macos": "for-macos", "linux": "for-linux"}[_so()]
    res = _release_mit(XNBHACK_REPO, XNBHACK_TAG, lambda ns: next((n for n in ns if so in n.lower()), None),
                       EXTERNOS / "stardewxnbhack", get)
    res["exe"] = str(xnbhack_exe())
    res["uso"] = ("solo Stardew Valley: sparkloom estudiar extraer \"Stardew Valley\" lo lanza desde una copia "
                  "temporal y deja PNG/TMX/JSON en estudio/ (no toca la instalación del juego)")
    return res


def desempaquetar_stardew(carpeta: Path, salida: Path, run=subprocess.run, temporal: Path | None = None) -> dict:
    """XNB de Stardew a PNG/TMX/JSON con StardewXnbHack SIN tocar la instalación: se monta una copia mínima del juego
    en una carpeta temporal (sus DLL con el .NET que trae, smapi-internal y una COPIA de Content) y se lanza ahí;
    StardewXnbHack toma su propia carpeta como la del juego y escribe 'Content (unpacked)' en ella. Del juego solo se
    lee. El resultado se mueve a `salida` y la carpeta temporal se borra."""
    import tempfile  # noqa: PLC0415
    exe = xnbhack_exe()
    if exe is None:
        raise HerramientaError("Falta StardewXnbHack: sparkloom herramienta stardewxnbhack")
    if not (carpeta / "Stardew Valley.dll").is_file() or not (carpeta / "Content").is_dir():
        raise HerramientaError("Eso no es la carpeta de Stardew Valley (falta Stardew Valley.dll o Content)")
    salida = Path(salida)
    if salida.exists() and any(salida.iterdir()):
        raise HerramientaError(f"{salida} ya tiene archivos: elige una carpeta vacía")
    raiz = Path(temporal or tempfile.gettempdir()).resolve()
    if carpeta.resolve() in (raiz, *raiz.parents) or salida.resolve().is_relative_to(carpeta.resolve()):
        raise HerramientaError("La carpeta temporal y la de salida no pueden estar dentro del juego")
    base = Path(tempfile.mkdtemp(prefix="sparkloom_xnb_", dir=temporal))
    try:
        for f in carpeta.iterdir():
            if f.is_file() and f.suffix.lower() in (".dll", ".json"):
                shutil.copy2(f, base / f.name)
        if (carpeta / "smapi-internal").is_dir():
            shutil.copytree(carpeta / "smapi-internal", base / "smapi-internal")
        shutil.copytree(carpeta / "Content", base / "Content")
        shutil.copy2(exe, base / exe.name)
        hecho = base / "Content (unpacked)"
        total = sum(1 for _ in (base / "Content").rglob("*.xnb"))
        if os.name == "nt" and run is subprocess.run:
            salida_txt = _xnbhack_en_consola(base / exe.name, hecho, total)
        else:
            p = run([str(base / exe.name)], cwd=str(base), capture_output=True, text=True, errors="replace",
                    input="\n", timeout=3600)
            salida_txt = (p.stdout or "") + (p.stderr or "")
        archivos = _contar(hecho)
        if not archivos:
            raise HerramientaError(f"StardewXnbHack no desempaquetó nada:\n{salida_txt[:2500]}")
        salida.parent.mkdir(parents=True, exist_ok=True)
        if salida.exists():
            salida.rmdir()
        shutil.move(str(hecho), str(salida))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    r = {"metodo": "StardewXnbHack (MIT) desde una copia temporal, sin tocar la instalación",
         "contenido": str(salida), "archivos": archivos, "xnb": total}
    if archivos < total:
        r["aviso"] = f"desempaquetó {archivos} de {total} XNB"
    return r


def _contar(carpeta: Path) -> int:
    return sum(1 for x in carpeta.rglob("*") if x.is_file()) if carpeta.is_dir() else 0


def _xnbhack_en_consola(exe: Path, hecho: Path, total: int, limite: int = 3600) -> str:
    """En Windows, StardewXnbHack necesita una consola de verdad (su barra de progreso mueve el cursor y al final
    espera una tecla): se lanza en una consola propia y oculta, se mira cómo crece la carpeta de salida y, cuando
    están todos los XNB y deja de crecer, se cierra (ya solo esperaba la tecla)."""
    import time  # noqa: PLC0415
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0   # SW_HIDE
    proc = subprocess.Popen([str(exe)], cwd=str(exe.parent), creationflags=subprocess.CREATE_NEW_CONSOLE,
                            startupinfo=si)
    fin, antes, quieto = time.time() + limite, -1, 0
    try:
        while time.time() < fin and proc.poll() is None:
            n = _contar(hecho)
            quieto = quieto + 1 if n == antes and n > 0 else 0
            if quieto >= (3 if n >= total else 60):   # todo hecho, o sin avanzar un minuto (se colgó o falló)
                break
            antes = n
            time.sleep(1)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    return "" if _contar(hecho) else "no escribió nada (lánzalo a mano en una copia para ver el error)"


def il2cppdumper_exe() -> Path | None:
    base = EXTERNOS / "il2cppdumper"
    for nombre in ("Il2CppDumper.exe", "Il2CppDumper.dll"):
        hit = next(iter(base.rglob(nombre)), None) if base.is_dir() else None
        if hit:
            return hit
    return None


def _il2cpp_sin_tecla() -> None:
    """Il2CppDumper espera una tecla al final si RequireAnyKey está activo (y sin consola se cae): se desactiva."""
    exe = il2cppdumper_exe()
    cfg = exe.parent / "config.json" if exe else None
    if cfg and cfg.is_file():
        d = json.loads(cfg.read_text(encoding="utf-8-sig"))
        if d.get("RequireAnyKey", True):
            d["RequireAnyKey"] = False
            cfg.write_text(json.dumps(d, indent=2), encoding="utf-8")


def instalar_il2cppdumper(get=None) -> dict:
    """Il2CppDumper (Perfare, MIT): de GameAssembly.dll + global-metadata.dat saca dump.cs (clases, campos y métodos)
    y DLL de muestra que ilspycmd lee. En Windows, la versión de .NET Framework (viene con Windows)."""
    def elegir(ns):
        if _so() == "windows":
            return next((n for n in ns if n.lower().startswith("il2cppdumper-win-")), None)
        return next((n for n in ns if n.lower().startswith("il2cppdumper-net6-v")), None)
    res = _release_mit(IL2CPP_REPO, IL2CPP_TAG, elegir, EXTERNOS / "il2cppdumper", get)
    _il2cpp_sin_tecla()
    res["exe"] = str(il2cppdumper_exe())
    res["uso"] = "sparkloom estudiar extraer <juego IL2CPP> (Unity IL2CPP: dump.cs y DLL de muestra en estudio/)"
    return res


def unitypy_instalado() -> bool:
    import importlib.util  # noqa: PLC0415
    return importlib.util.find_spec("UnityPy") is not None


def instalar_unitypy(run=subprocess.run) -> dict:
    """UnityPy (K0lb3, MIT) en el Python de Sparkloom (.venv): lee .assets y bundles de Unity sin abrir el juego."""
    uv = find_uv()
    cmd = [uv, "pip", "install", "--python", sys.executable, UNITYPY] if uv else \
        [sys.executable, "-m", "pip", "install", "-q", UNITYPY]
    p = run(cmd, capture_output=True, text=True, errors="replace")
    if p.returncode != 0:
        raise HerramientaError(f"No se pudo instalar {UNITYPY}:\n{(p.stderr or p.stdout)[-1500:]}")
    return {"paquete": UNITYPY, "repo": "https://github.com/K0lb3/UnityPy", "licencia": "MIT",
            "python": sys.executable, "uso": "leer texturas, textos, audio y datos de .assets y bundles de Unity"}


def herramientas_para(carpeta: Path, motor: str, empaquetados: list) -> list:
    """Qué herramienta abre cada parte de este juego y si ya está instalada."""
    exts = {e["extension"] for e in empaquetados}
    out = []
    if motor in ("unity-mono", "xna-fna", "dotnet"):
        out.append({"herramienta": "ilspycmd (ILSpy, MIT)", "para": "código C#", "instalada": bool(
            shutil.which("ilspycmd")), "como": "dotnet tool install -g ilspycmd"})
    if motor == "unity-il2cpp":
        out.append({"herramienta": "Il2CppDumper (MIT)", "para": "clases y métodos (GameAssembly + metadata)",
                    "instalada": il2cppdumper_exe() is not None, "como": "sparkloom herramienta il2cppdumper"})
    if motor.startswith("unity") or exts & {".assets", ".bundle", ".unity3d", ".resS", ".resource"}:
        out.append({"herramienta": "UnityPy (MIT)", "para": "assets y bundles de Unity (texturas, textos, audio)",
                    "instalada": unitypy_instalado(), "como": "sparkloom herramienta unitypy"})
    if ".xnb" in exts:
        stardew = (carpeta / "Stardew Valley.dll").is_file()
        out.append({"herramienta": "StardewXnbHack (MIT)", "para": "XNB de Stardew Valley (PNG, TMX, JSON)",
                    "instalada": xnbhack_exe() is not None, "como": "sparkloom herramienta stardewxnbhack",
                    **({} if stardew else {"aviso": "solo sirve para Stardew Valley"})})
    return out


def extraer_il2cpp(carpeta: Path, dest: Path, run=subprocess.run) -> dict:
    """Unity IL2CPP: Il2CppDumper saca dump.cs y DLL de muestra (sin cuerpos de métodos) en estudio/<juego>/."""
    exe = il2cppdumper_exe()
    if exe is None:
        raise HerramientaError("Falta Il2CppDumper: sparkloom herramienta il2cppdumper")
    ga = carpeta / "GameAssembly.dll"
    meta = next(iter(carpeta.glob("*_Data/il2cpp_data/Metadata/global-metadata.dat")), None)
    if not ga.is_file() or meta is None:
        raise HerramientaError("No encuentro GameAssembly.dll y global-metadata.dat")
    out = (dest / "il2cpp").resolve()   # siempre una carpeta que existe: si no, escribe junto a su .exe
    out.mkdir(parents=True, exist_ok=True)
    _il2cpp_sin_tecla()
    cmd = [str(exe), str(ga), str(meta), str(out)] if exe.suffix == ".exe" else ["dotnet", str(exe), str(ga),
                                                                                 str(meta), str(out)]
    p = run(cmd, capture_output=True, text=True, errors="replace", timeout=3600, input="\n", cwd=str(out))
    if not (out / "dump.cs").is_file():
        raise HerramientaError(f"Il2CppDumper no sacó dump.cs:\n{(p.stdout + p.stderr)[-1500:]}")
    return {"metodo": "Il2CppDumper (MIT): firmas de clases y métodos, sin su código", "origen": str(ga),
            "dump": str(out / "dump.cs"), "dll_muestra": str(out / "DummyDll"),
            "siguiente": "ilspycmd sobre DummyDll/Assembly-CSharp.dll para navegar las clases"}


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
               "godot": extraer_godot, "unity-mono": extraer_dotnet, "xna-fna": extraer_dotnet, "dotnet": extraer_dotnet,
               "unity-il2cpp": extraer_il2cpp}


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
        res.update(fn(carpeta, dest, run=run) if fn in (extraer_electron, extraer_godot, extraer_dotnet,
                                                         extraer_il2cpp) else fn(carpeta, dest))
    except HerramientaError as e:
        res["error"] = str(e)
    if motor == "xna-fna" and (carpeta / "Stardew Valley.dll").is_file():
        if xnbhack_exe() is None:
            res["contenido"] = {"aviso": "los XNB se abren con: sparkloom herramienta stardewxnbhack"}
        else:   # desde una copia temporal: la instalación del juego no se toca
            try:
                res["contenido"] = desempaquetar_stardew(carpeta, dest / "contenido", run=run)
            except (HerramientaError, OSError, subprocess.TimeoutExpired) as e:
                res["contenido"] = {"error": str(e)[:1500]}
    return res
