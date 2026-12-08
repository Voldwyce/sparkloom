"""`sparkloom ccgs actualizar`: comparar la copia de CCGS de Sparkloom (plantillas/ccgs) con una versión
publicada y, solo si el usuario lo decide, sustituirla.

Nunca se edita el original a mano (lo nuestro va en la capa plantillas/ccgs-sparkloom), así que se trae
la versión entera: mezclar archivos de dos versiones podría dejar CCGS a medias.
"""
from __future__ import annotations

import datetime
import re
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

from . import newgame

SEMVER = re.compile(r"^v?(\d+)\.(\d+)(?:\.(\d+))?$")
# lo que conviene mirar a mano si cambia: ajustes, hooks y reglas cambian cómo se comporta Claude en el juego
SENSIBLES = ("_claude/settings.json", "_claude/hooks/", "_claude/rules/", "_CLAUDE.md", "project.yaml")


def _clave(v: str) -> tuple[int, int, int]:
    m = SEMVER.match(v)
    return (int(m[1]), int(m[2]), int(m[3] or 0)) if m else (-1, -1, -1)


def _git(*args: str, cwd: Path | None = None) -> str:
    if shutil.which("git") is None:
        raise SystemExit("Hace falta git para comparar versiones de CCGS")
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args[:2])} falló: {r.stderr.strip()[:300]}")
    return r.stdout


def origen(plantilla: Path | None = None) -> dict:
    f = (plantilla or newgame.PLANTILLA_CCGS) / "ORIGEN.toml"
    return tomllib.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def versiones(url: str) -> list[str]:
    """Etiquetas de versión publicadas (vX.Y.Z), de la más vieja a la más nueva."""
    tags = [line.rsplit("refs/tags/", 1)[1] for line in _git("ls-remote", "--tags", "--refs", url).splitlines()
            if "refs/tags/" in line]
    return sorted((t for t in tags if SEMVER.match(t)), key=_clave)


def descargar(url: str, version: str, dest: Path) -> dict:
    _git("clone", "--depth", "1", "--branch", version, "-q", url, str(dest))
    return {"commit": _git("rev-parse", "--short", "HEAD", cwd=dest).strip(),
            "fecha": _git("log", "-1", "--format=%cs", cwd=dest).strip()}


def _archivos(raiz: Path, guardados: bool) -> dict[str, Path]:
    """ruta (con los nombres como se guardan en Sparkloom) -> archivo."""
    out = {}
    for f in raiz.rglob("*"):
        rel = f.relative_to(raiz)
        if not f.is_file() or rel.parts[0] == ".git" or rel.as_posix() == "ORIGEN.toml":
            continue
        out["/".join(rel.parts if guardados else [newgame.nombre_guardado(x) for x in rel.parts])] = f
    return out


def comparar(actual: Path, nueva: Path) -> dict:
    """`actual` = la copia guardada (nombres con _); `nueva` = un clon con los nombres reales."""
    a, n = _archivos(actual, True), _archivos(nueva, False)
    nuevos = sorted(set(n) - set(a))
    borrados = sorted(set(a) - set(n))
    cambiados = sorted(p for p in set(a) & set(n) if a[p].read_bytes() != n[p].read_bytes())
    skills = lambda ps: {p.split("/")[2] for p in ps if p.startswith("_claude/skills/") and p.count("/") >= 3}  # noqa: E731
    revisar = sorted({p for p in cambiados + nuevos + borrados if p.startswith(SENSIBLES)})
    return {"nuevos": nuevos, "borrados": borrados, "cambiados": cambiados,
            "skills_nuevas": sorted(skills(n) - skills(a)), "skills_quitadas": sorted(skills(a) - skills(n)),
            "revisar": revisar}


def _secciones(texto: str, cabecera: re.Pattern, desde: str, hasta: str) -> list[tuple[str, str]]:
    """Secciones `## ...` cuya versión (la del grupo 1 de la cabecera) está en (desde, hasta]."""
    partes = re.split(r"(?m)^(?=## )", texto)
    out = []
    for p in partes:
        m = cabecera.match(p)
        if m and _clave(desde) < _clave(m[1]) <= _clave(hasta):
            out.append((p.splitlines()[0].lstrip("# ").strip(), p.strip()))
    return out


def novedades(nueva: Path, desde: str, hasta: str) -> dict:
    cl = nueva / "CHANGELOG.md"
    up = nueva / "UPGRADING.md"
    log = _secciones(cl.read_text(encoding="utf-8"), re.compile(r"## \[([\d.]+)\]"), desde, hasta) if cl.is_file() else []
    guia = _secciones(up.read_text(encoding="utf-8"), re.compile(r"## v[\d.]+ → (v[\d.]+)"), desde, hasta) \
        if up.is_file() else []
    return {"changelog": log, "upgrading": guia}


def capa_encaja(nueva: Path, capa: Path | None = None) -> str | None:
    """None si nuestra capa se aplica bien sobre esa versión; si no, el motivo."""
    with tempfile.TemporaryDirectory() as tmp:
        juego = Path(tmp) / "juego"
        shutil.copytree(nueva, juego, ignore=shutil.ignore_patterns(".git"))
        try:
            newgame.aplicar_capa(juego, capa)
        except SystemExit as e:
            return str(e)
    return None


def licencia(raiz: Path) -> str:
    f = raiz / "LICENSE"
    primera = f.read_text(encoding="utf-8").strip().splitlines()[0] if f.is_file() else ""
    return "MIT" if primera.strip().upper().startswith("MIT") else (primera.strip() or "sin LICENSE")


def _resumen(seccion: str, maximo: int = 700) -> str:
    cuerpo = "\n".join(seccion.splitlines()[1:]).strip()
    primero = cuerpo.split("\n\n", 1)[0].strip()
    return primero if len(primero) <= maximo else primero[:maximo].rsplit(" ", 1)[0] + "…"


def actualizar(version: str | None = None, aplicar: bool = False, url: str | None = None,
               plantilla: Path | None = None, capa: Path | None = None, informes: Path | None = None) -> dict:
    plantilla = plantilla or newgame.PLANTILLA_CCGS
    org = origen(plantilla)
    url = url or org.get("url") or newgame.CCGS_URL
    actual = org.get("version", "?")
    if version is None:
        todas = versiones(url)
        if not todas:
            raise SystemExit(f"{url} no tiene versiones publicadas (etiquetas vX.Y.Z)")
        version = todas[-1]
        if version == actual and not aplicar:
            return {"actual": actual, "ultima": version, "al_dia": True,
                    "mensaje": f"Ya tienes la última versión de CCGS ({actual})."}
    with tempfile.TemporaryDirectory() as tmp:
        nueva = Path(tmp) / "ccgs"
        meta = descargar(url, version, nueva)
        cambios = comparar(plantilla, nueva)
        nov = novedades(nueva, actual, version)
        problema_capa = capa_encaja(nueva, capa)
        lic = licencia(nueva)
        informe = None
        if informes:
            informes.mkdir(parents=True, exist_ok=True)
            informe = informes / f"ccgs-{actual}-a-{version}.md"
            texto = [f"# CCGS {actual} → {version}\n"]
            texto += [s for _, s in nov["changelog"]] + ["\n---\n# Guía de actualización\n"] + [s for _, s in nov["upgrading"]]
            texto += ["\n---\n# Archivos\n", *(f"- nuevo: {p}" for p in cambios["nuevos"]),
                      *(f"- borrado: {p}" for p in cambios["borrados"]), *(f"- cambiado: {p}" for p in cambios["cambiados"])]
            informe.write_text("\n".join(texto) + "\n", encoding="utf-8")
        res = {"actual": actual, "nueva": version, "commit": meta["commit"], "fecha": meta["fecha"],
               "novedades": [{"version": t, "resumen": _resumen(s)} for t, s in nov["changelog"]],
               "guia_actualizacion": [t for t, _ in nov["upgrading"]],
               "archivos": {"nuevos": len(cambios["nuevos"]), "borrados": len(cambios["borrados"]),
                            "cambiados": len(cambios["cambiados"])},
               "skills_nuevas": cambios["skills_nuevas"], "skills_quitadas": cambios["skills_quitadas"],
               "revisar": cambios["revisar"],
               "licencia": lic if lic == "MIT" else f"CAMBIADA: {lic} (antes MIT): revisa si deja vender el juego",
               "capa": "encaja" if problema_capa is None else f"NO encaja: {problema_capa}",
               "informe": str(informe) if informe else None, "aplicado": False}
        if _clave(version) < _clave(actual):
            res["aviso"] = f"{version} es más antigua que la que tienes ({actual}): sería volver atrás"
        if not aplicar:
            res["siguiente"] = (f"si te convence: sparkloom ccgs actualizar --version {version} --aplicar"
                                if problema_capa is None else "ajusta plantillas/ccgs-sparkloom/anexos.toml y vuelve a mirarlo")
            return res
        if lic != "MIT":
            raise SystemExit(f"No aplico {version}: su licencia ya no es MIT ({lic}). Revísala antes.")
        if problema_capa is not None:
            raise SystemExit(f"No aplico {version}: la capa de Sparkloom no encaja ({problema_capa}). "
                             "Ajusta plantillas/ccgs-sparkloom/anexos.toml primero.")
        viejo = plantilla.with_name(plantilla.name + ".viejo")
        shutil.rmtree(viejo, ignore_errors=True)
        plantilla.rename(viejo)
        try:
            newgame.guardar_plantilla(nueva, plantilla)
        except Exception:
            shutil.rmtree(plantilla, ignore_errors=True)
            viejo.rename(plantilla)
            raise
        cabecera = [line for line in (viejo / "ORIGEN.toml").read_text(encoding="utf-8").splitlines()
                    if line.startswith("#")] if (viejo / "ORIGEN.toml").is_file() else []
        shutil.rmtree(viejo)
        (plantilla / "ORIGEN.toml").write_text("\n".join(cabecera + [
            f'url = "{url}"', f'version = "{version}"', f'commit = "{meta["commit"]}"', f'fecha = "{meta["fecha"]}"',
            f'copiado = "{datetime.date.today().isoformat()}"', f'licencia = "{org.get("licencia", "MIT")}"']) + "\n",
            encoding="utf-8")
        res["aplicado"] = True
        res["siguiente"] = "crea un juego de prueba con `sparkloom new` y revisa lo de `revisar`"
        return res
