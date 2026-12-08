"""Personajes modulares: cuerpo base (MPFB2 / MakeHuman, assets CC0) o un personaje ya riggeado, partido en zonas,
y prendas o peinados que se cambian en el juego (`godot_files/sparkloom_personaje.gd`).

- `sparkloom herramienta mpfb [--paquete zip ...]` instala MPFB2 en tu Blender y sus paquetes de assets.
- `sparkloom personaje base --nombre heroe --genero 0 --musculo 0.6 [--pelo long01 --ropa ...]`
- `sparkloom personaje kit personaje_riggeado.glb` (Meshy, Mixamo... el cuerpo es la malla más grande)
- `sparkloom personaje vestir heroe chaqueta.glb [--ranura torso]` (prenda generada sin rig -> al kit)
Por qué MPFB2 y no Humanizer: Humanizer (addon de Godot) es hoy AGPL-3.0 en su repositorio; meterlo en un juego
obligaría a publicar el código del juego. MPFB2 solo corre en Blender (GPL) y lo que sale es CC0."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .herramientas import EXTERNOS, HerramientaError

GIT = "https://github.com/makehumancommunity/mpfb2.git"
COMMIT = "3dd4b202ab5c2f1ac47e391d89302e0258ca3803"  # 2.0.18, probada sin ventana con Blender 5.3
LICENCIA = "MPFB2: código GPL-3.0 (solo en Blender, no va en el juego); cuerpo, ropa, pelo y pieles: CC0"
SISTEMA = "https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html"
RANURAS = ("pelo", "torso", "piernas", "cuerpo_entero", "calzado", "manos", "cabeza", "accesorio")


def carpeta() -> Path:
    return EXTERNOS / "mpfb2"


def zip_extension(base: Path | None = None, commit: str = COMMIT, run=subprocess.run) -> Path:
    """Clona MPFB2 fijado en una versión probada y empaqueta src/mpfb como extensión de Blender."""
    base = base or carpeta()
    if not (base / "src" / "mpfb" / "blender_manifest.toml").is_file():
        if base.exists():
            shutil.rmtree(base)
        base.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "-q", "--filter=blob:none", GIT, str(base)], check=True)
    run(["git", "-C", str(base), "checkout", "-q", commit], check=True)
    z = base.parent / "mpfb2_extension.zip"
    tmp = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(base / "src" / "mpfb", tmp / "mpfb", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.make_archive(str(z.with_suffix("")), "zip", tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return z


def instalar(blender_exe: str, paquetes: list[Path] | None = None, solo_paquetes: bool = False) -> dict:
    from . import blender  # noqa: PLC0415
    args = {"paquetes": [str(p.resolve()) for p in (paquetes or [])]}
    if not solo_paquetes:
        args["zip"] = str(zip_extension())
    for p in paquetes or []:
        if not p.is_file():
            raise HerramientaError(f"No existe el paquete {p}")
    r = blender.run(blender_exe, "instalar_mpfb.py", args)
    r.update({"licencia": LICENCIA, "version": COMMIT})
    if not r.get("assets_de_sistema"):
        r["siguiente"] = (f"Para ropa, pelo, ojos y pieles baja 'MakeHuman system assets' (CC0) de {SISTEMA} y: "
                          "sparkloom herramienta mpfb --paquete <zip> (otros paquetes CC0 de ropa también valen)")
    return r


def args_base(a) -> dict:
    d = {"modo": "base", "nombre": a.nombre}
    for k in ("genero", "edad", "peso", "musculo", "altura", "proporciones"):
        v = getattr(a, k, None)
        if v is not None:
            d[k] = v
    assets = [["eyes", "low-poly.mhclo"], ["eyebrows", "eyebrow001.mhclo"], ["eyelashes", "eyelashes01.mhclo"]]
    if not a.sin_cara:
        d["assets"] = assets
    else:
        d["assets"] = []
    for pelo in a.pelo or []:
        d["assets"].append(["hair", pelo if pelo.endswith(".mhclo") else f"{pelo}.mhclo"])
    for ropa in a.ropa or []:
        d["assets"].append(["clothes", ropa if ropa.endswith(".mhclo") else f"{ropa}.mhclo"])
    if a.piel:
        d["piel"] = a.piel if a.piel.endswith(".mhmat") else f"{a.piel}.mhmat"
    return d
