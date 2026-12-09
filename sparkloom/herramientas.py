"""Herramientas gratis que Sparkloom instala o compila por ti, en externos/ (ignorado por git).

- QRemeshify (GPL-3): retopología en quads con QuadWild Bi-MDF. Alternativa gratis a Quad Remesher.
- Aseprite: se compila desde su código oficial con su propio build.sh --auto. Su EULA permite
  compilarlo para uso propio y vender lo que hagas con él; prohíbe repartir el binario,
  así que Sparkloom nunca lo sube ni lo empaqueta: queda solo en tu máquina.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _externos(repo: Path = REPO) -> Path:
    """externos/ está fuera de git: en un worktree (p. ej. .claude/worktrees/<x>) no existe y se usa la del checkout
    principal, que se saca del archivo .git del worktree (gitdir: <principal>/.git/worktrees/<x>)."""
    propio = repo / "externos"
    git = repo / ".git"
    if propio.is_dir() or not git.is_file():
        return propio
    m = re.match(r"gitdir:\s*(.+)", git.read_text(encoding="utf-8", errors="replace").strip())
    if m:
        principal = Path(m.group(1).strip())
        if not principal.is_absolute():
            principal = (repo / principal).resolve()
        if principal.parent.name == "worktrees" and (principal.parents[2] / "externos").is_dir():
            return principal.parents[2] / "externos"
    return propio


EXTERNOS = _externos()

QR_VERSION = "1.1.0"
QR_URL = "https://github.com/ksami/QRemeshify/releases/download/{v}/QRemeshify-{v}-{os}.zip"
ASE_GIT = "https://github.com/aseprite/aseprite"
TAG_RE = re.compile(r"^v\d+(\.\d+)+$")

WINGET_DEPS = [
    ["winget", "install", "-e", "--id", "Git.Git"],
    ["winget", "install", "-e", "--id", "Kitware.CMake"],
    ["winget", "install", "-e", "--id", "Ninja-build.Ninja"],
    ["winget", "install", "-e", "--id", "Microsoft.VisualStudio.2022.BuildTools", "--override",
     "--passive --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"],
]
APT_DEPS = ("sudo apt-get install -y g++ clang cmake ninja-build unzip libx11-dev libxcursor-dev libxi-dev "
            "libxrandr-dev libgl1-mesa-dev libfontconfig1-dev")


class HerramientaError(RuntimeError):
    pass


# --------------------------------------------------------------------- nodos de ComfyUI propios
COMFY_NODES = REPO / "comfy_nodes"


def comfy_custom_nodes(cfg) -> Path | None:
    """Carpeta custom_nodes de ComfyUI: [comfy] custom_nodes o, si no, junto a [comfy] output_dir."""
    d = cfg.get("comfy", "custom_nodes") or ""
    if d:
        return Path(d)
    out = cfg.get("comfy", "output_dir") or ""
    cand = Path(out).parent / "custom_nodes" if out else None
    return cand if cand and cand.is_dir() else None


NODE_TORCH = ["torch==2.9.0", "torchaudio==2.9.0", "--index-url", "https://download.pytorch.org/whl/cu128"]
NODE_NO_DEPS = {"sparkloom-qwen3tts": ["qwen-tts==0.1.1"]}  # su requires_dist arrastra gradio: va sin dependencias


def find_uv() -> str | None:
    """uv en el PATH o donde lo deja winget (que no siempre lo añade al PATH)."""
    found = shutil.which("uv")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA")
    if local:
        for p in sorted(Path(local, "Microsoft", "WinGet", "Packages").glob("astral-sh.uv_*/uv.exe")):
            return str(p)
    home = Path.home() / ".local" / "bin" / ("uv.exe" if os.name == "nt" else "uv")
    return str(home) if home.is_file() else None


def node_venv_python(node: Path) -> Path:
    return node / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def setup_node_venv(node: Path, run=subprocess.run) -> str:
    """Crea el .venv de un nodo que lleva requirements-venv.txt (Python 3.12, torch con CUDA). Sin uv usa venv+pip."""
    req = node / "requirements-venv.txt"
    py = node_venv_python(node)
    if py.exists():
        return "ya estaba"
    uv = find_uv()
    if uv:
        run([uv, "venv", "--python", "3.12", str(node / ".venv")], check=True)
        pip = [uv, "pip", "install", "--python", str(py)]
    else:
        run([sys.executable, "-m", "venv", str(node / ".venv")], check=True)
        pip = [str(py), "-m", "pip", "install", "-q"]
    run([*pip, *NODE_TORCH], check=True)
    run([*pip, "-r", str(req)], check=True)
    if node.name in NODE_NO_DEPS:
        run([*pip, "--no-deps", *NODE_NO_DEPS[node.name]], check=True)
    return "creado"


def install_comfy_nodes(dest: Path, deps: bool = True, run=subprocess.run) -> dict:
    """Copia los nodos de comfy_nodes/ a custom_nodes de ComfyUI (sobrescribe sus archivos, no borra otros) y crea
    el entorno aparte de los que lo piden (requirements-venv.txt), como Qwen3-TTS, que necesita transformers 4.57."""
    if not dest or not dest.is_dir():
        raise HerramientaError("No encuentro custom_nodes de ComfyUI: pon [comfy] custom_nodes en sparkloom.toml")
    done, envs = [], {}
    for src in sorted(p for p in COMFY_NODES.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
        shutil.copytree(src, dest / src.name, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", ".venv"))
        done.append(src.name)
        if (src / "requirements-venv.txt").is_file():
            envs[src.name] = setup_node_venv(dest / src.name, run) if deps else "sin crear (--sin-deps)"
    res = {"nodos": done, "destino": str(dest), "siguiente": "Reinicia ComfyUI para cargarlos."}
    if envs:
        res["entornos"] = envs
    if "sparkloom-qwen3tts" in done:
        res["modelos_voz"] = ("models/tts/Qwen3TTS/: Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign (describir) y "
                              "Qwen/Qwen3-TTS-12Hz-1.7B-Base (clonar), Apache-2.0, de Hugging Face")
    return res


def _os_name(system: str | None = None) -> str:
    s = (system or platform.system()).lower()
    return {"windows": "windows", "darwin": "macos"}.get(s, "linux")


# ------------------------------------------------------------------ QRemeshify
def qremeshify_dir() -> Path:
    return EXTERNOS / "qremeshify"


def qremeshify_installed(base: Path | None = None) -> bool:
    return ((base or qremeshify_dir()) / "QRemeshify" / "__init__.py").is_file()


def qremeshify_url(system: str | None = None, version: str = QR_VERSION) -> str:
    return QR_URL.format(v=version, os=_os_name(system))


def install_qremeshify(blender_exe: str | None = None, zip_path: Path | None = None,
                       dest: Path | None = None, en_blender: bool = False) -> dict:
    """Descarga (o usa zip_path) y lo deja en externos/qremeshify. Sparkloom lo carga desde ahí
    en modo batch; con en_blender también lo instala como extensión para usarlo a mano."""
    dest = dest or qremeshify_dir()
    dest.mkdir(parents=True, exist_ok=True)
    if zip_path is None:
        zip_path = dest / Path(qremeshify_url()).name
        if not zip_path.exists():
            urllib.request.urlretrieve(qremeshify_url(), zip_path)  # noqa: S310 (URL fija de GitHub)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest)
    if not qremeshify_installed(dest):
        raise HerramientaError(f"El zip no trae QRemeshify/__init__.py: {zip_path}")
    res = {"qremeshify": str(dest), "version": QR_VERSION, "licencia": "GPL-3.0-or-later"}
    if en_blender:
        cmd = [blender_exe or "blender", "--command", "extension", "install-file", "-r", "user_default",
               "-e", str(zip_path)]
        p = subprocess.run(cmd, capture_output=True, text=True)
        res["extension_blender"] = "instalada" if p.returncode == 0 else (p.stderr or p.stdout)[-400:]
    return res


# -------------------------------------------------------------------- SpriteCast
SC_GIT = "https://github.com/Sunghwan0112/spritecast"
SC_COMMIT = "e07fe2082d59af3dfa3c1006c4b4011378efc634"  # 0.38.1, probada con el enganche de Sparkloom


def spritecast_dir() -> Path:
    return EXTERNOS / "spritecast"


def spritecast_installed(base: Path | None = None) -> bool:
    from .spritecast import scripts_dir  # noqa: PLC0415
    return (scripts_dir(base or spritecast_dir()) / "sparkloomdraw.py").is_file()


def install_spritecast(dest: Path | None = None, commit: str | None = SC_COMMIT, src: Path | None = None) -> dict:
    """Clona SpriteCast (o copia src), lo fija en una versión probada y engancha el dibujo al ComfyUI local."""
    from . import spritecast  # noqa: PLC0415
    dest = dest or spritecast_dir()
    if src:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns(".git", "docs"))
    elif not (dest / "skills" / "spritecast").is_dir():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", SC_GIT, str(dest)], check=True)
    if commit and (dest / ".git").exists():
        subprocess.run(["git", "-C", str(dest), "checkout", "-q", "--", "."], check=True)  # quita el enganche viejo
        subprocess.run(["git", "-C", str(dest), "checkout", "-q", commit], check=True)
    spritecast.apply_patch(dest)
    return {"spritecast": str(dest), "version": commit or "local", "licencia": "MIT (Sunghwan Baek)",
            "scripts": str(spritecast.scripts_dir(dest)),
            "dependencias": "pip install scipy onnxruntime  (el resto ya lo usa Sparkloom)",
            "plugin_opcional": [f'claude plugin marketplace add "{dest}"', "claude plugin install spritecast@spritecast"]}


# --------------------------------------------------------------------- Rokoko (retarget)
RK_GIT = "https://github.com/Rokoko/rokoko-studio-live-blender.git"
RK_COMMIT = "a0741767d1be631dec889c7bf4e164e64b3cd9b6"  # 1.4.4, LGPL-3.0, probado sin ventana


def rokoko_dir() -> Path:
    return EXTERNOS / "rokoko"


def rokoko_zip() -> Path:
    return EXTERNOS / "rokoko_studio_live.zip"


def install_rokoko(blender_exe: str, dest: Path | None = None, commit: str | None = RK_COMMIT, src: Path | None = None) -> dict:
    """Clona el plugin de Rokoko (LGPL), lo empaqueta como addon y lo instala en tu Blender.
    Sparkloom lo usa para pasar animaciones entre esqueletos que no se llaman igual (UE, Rigify, Meshy...)."""
    import zipfile as _zf  # noqa: PLC0415
    from . import blender  # noqa: PLC0415
    dest = dest or rokoko_dir()
    if src:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns(".git"))
    elif not (dest / "__init__.py").is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", RK_GIT, str(dest)], check=True)
    if commit and (dest / ".git").exists():
        subprocess.run(["git", "-C", str(dest), "checkout", "-q", commit], check=True)
    z = rokoko_zip()
    with _zf.ZipFile(z, "w", _zf.ZIP_DEFLATED) as out:
        for f in dest.rglob("*"):
            if f.is_file() and ".git" not in f.parts and "tests" not in f.parts:
                out.write(f, Path("rokoko_studio_live") / f.relative_to(dest))
    r = blender.run(blender_exe, "instalar_addons.py",
                    {"items": [{"instalar": str(z), "como": "addon", "nombre": "Rokoko Studio Live"}], "blends": []})
    return {"rokoko": str(dest), "version": commit or "local", "licencia": "LGPL-3.0 (Rokoko)",
            "blender": r["addons"][0]}


def rokoko_installed() -> bool:
    return rokoko_zip().is_file()


# --------------------------------------------------------------------- Aseprite
def aseprite_dir() -> Path:
    return EXTERNOS / "aseprite"


def aseprite_exe(base: Path | None = None, system: str | None = None) -> Path:
    name = "aseprite.exe" if _os_name(system) == "windows" else "aseprite"
    return (base or aseprite_dir()) / "build" / "bin" / name


def latest_tag(tags: list[str]) -> str:
    """Última versión estable (sin beta) de una lista de etiquetas git."""
    ok = [t for t in tags if TAG_RE.match(t)]
    if not ok:
        raise HerramientaError("No encuentro ninguna versión estable de Aseprite")
    return max(ok, key=lambda t: tuple(int(x) for x in t[1:].split(".")))


def remote_tags(url: str = ASE_GIT) -> list[str]:
    out = subprocess.run(["git", "ls-remote", "--tags", "--refs", url], capture_output=True, text=True,
                         check=True).stdout
    return [ln.rsplit("/", 1)[-1] for ln in out.splitlines() if "/" in ln]


def find_vcvars() -> str | None:
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / \
        "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.exists():
        return None
    p = subprocess.run([str(vswhere), "-latest", "-products", "*", "-requires",
                        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-find",
                        r"VC\Auxiliary\Build\vcvars64.bat"], capture_output=True, text=True)
    first = p.stdout.strip().splitlines()
    return first[0] if first else None


def find_git_sh() -> str | None:
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        sh = Path(base) / "Git" / "bin" / "sh.exe"
        if sh.exists():
            return str(sh)
    return shutil.which("sh")


def missing_deps(system: str | None = None) -> list[str]:
    osn = _os_name(system)
    need = ["git", "cmake", "ninja"] + (["clang"] if osn == "linux" else [])
    falta = [t for t in need if not shutil.which(t)]
    if osn == "windows":
        if not find_vcvars():
            falta.append("Visual Studio 2022 Build Tools (C++)")
        if not find_git_sh():
            falta.append("Git Bash (sh.exe)")
    return falta


def build_command(src: Path, system: str | None = None, vcvars: str | None = None,
                  git_sh: str | None = None, incremental: bool = False) -> list[str]:
    """Orden que lanza el build.sh oficial sin preguntas (descarga Skia precompilada).
    Si ya hay una compilación, build.sh --auto se para a preguntar: entonces se usa ninja directo."""
    if incremental:
        if _os_name(system) == "windows":
            return ["cmd", "/d", "/s", "/c", f'call "{vcvars}" && ninja -C build aseprite']
        return ["ninja", "-C", "build", "aseprite"]
    if _os_name(system) == "windows":
        # El build.cmd oficial (añade '.;' al PATH y lanza build.ps1, que pone Git\bin delante y llama a sh.exe):
        # llamar a sh.exe por ruta absoluta hacía que Git Bash perdiera el PATH de cl.exe
        # '.\' explícito: con NoDefaultCurrentDirectoryInExePath, cmd no busca en la carpeta actual
        inner = f'call "{vcvars}" && .\\build.cmd --auto --norun'
        return ["cmd", "/d", "/s", "/c", inner]
    return ["bash", "build.sh", "--auto", "--norun"]


def to_cmdline(cmd: list[str]) -> list[str] | str:
    """`cmd /c` con comillas dentro: subprocess las escaparía como \\" y cmd.exe no lo entiende.
    Se pasa como cadena: con /s, cmd quita las comillas de fuera y ejecuta el interior tal cual."""
    if cmd[:4] == ["cmd", "/d", "/s", "/c"]:
        return 'cmd /d /s /c "' + cmd[4] + '"'
    return cmd


def compile_aseprite(dest: Path | None = None, tag: str | None = None, instalar_deps: bool = False,
                     log=print) -> dict:
    dest = dest or aseprite_dir()
    osn = _os_name()
    falta = missing_deps()
    if falta and instalar_deps and osn == "windows":
        for cmd in WINGET_DEPS:
            log("$ " + " ".join(cmd))
            subprocess.run(cmd)
        falta = missing_deps()
    if falta:
        como = ("sparkloom herramienta aseprite --deps   (usa winget)" if osn == "windows" else APT_DEPS)
        raise HerramientaError(f"Faltan: {', '.join(falta)}. Instálalas con: {como}")

    tag = tag or latest_tag(remote_tags())
    if not (dest / "EULA.txt").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--recursive", "--depth", "1", "--shallow-submodules", "--branch", tag,
                        ASE_GIT, str(dest)], check=True)
    else:
        log(f"Ya hay código en {dest}; actualizo a {tag}")
        subprocess.run(["git", "-C", str(dest), "fetch", "--depth", "1", "origin", "tag", tag], check=True)
        subprocess.run(["git", "-C", str(dest), "checkout", "-q", tag], check=True)
        subprocess.run(["git", "-C", str(dest), "submodule", "update", "--init", "--recursive", "--depth", "1"],
                       check=True)
    env = dict(os.environ)
    if osn == "linux":
        env.setdefault("CC", "clang")
        env.setdefault("CXX", "clang++")
    cmd = build_command(dest, vcvars=find_vcvars(), git_sh=find_git_sh(),
                        incremental=(dest / "build" / "CMakeCache.txt").exists())
    log("Compilando Aseprite (la primera vez tarda 10-30 min)...")
    # stdin vacío: build.cmd termina con `pause`
    p = subprocess.run(to_cmdline(cmd), cwd=dest, env=env, stdin=subprocess.DEVNULL)
    exe = aseprite_exe(dest)
    if p.returncode != 0 or not exe.exists():
        raise HerramientaError(f"La compilación falló (código {p.returncode}). Mira la salida de arriba.")
    return {"aseprite": str(exe), "version": tag,
            "nota": "Compilado para tu uso. La EULA no permite pasar este ejecutable a nadie."}
