"""Vault de Obsidian de Sparkloom (plan A, A6.2): Sparkloom escribe solo lo que se puede generar.

Ruta del vault en sparkloom.toml: [vault] ruta = "C:/Users/<tú>/Desktop/Sparkloom Vault". Sin ruta, no hace nada.

Qué genera (y nada más; lo de mano se respeta):
- 10 Sparkloom/CLI/        una nota por comando + "Comandos de la CLI"
- 10 Sparkloom/Skills/     una nota por skill + "Skills de Sparkloom"
- 30 Aprendizajes/Errores/Registro de fallos.md   (sparkloom fallos)
- 30 Aprendizajes/Estudios/  nota "Estudio - <Juego>" de `sparkloom estudiar extraer` (solo si no existe)
- 30 Aprendizajes/Bandeja/ notas de `sparkloom notes` que aún no están en el vault (para clasificar a mano)
- 40 Juegos/<juego>/       ficha de juego nuevo (sparkloom new) y "<juego> - ESTADO del repo" (copia de docs/ESTADO.md)
- 10 Sparkloom/Estado del plan.md                  (copia de docs/ESTADO.md de Sparkloom)

En las notas generadas, lo que escribas bajo "## Notas propias" se conserva al regenerar. La ficha de un juego solo se
crea si no existe: después es de mano.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PROPIAS = "## Notas propias"

GRUPOS = {
    "3D": "concept refine views model3d process make3d rig animate character kit material fix-texture retarget "
          "meshy apilar nivel anymove hdri lightmap splat generar render vista-material normales estilo",
    "2D y pixel art": "pixel pixelize icons sprites3d tileset cards aseprite sheet limpiar spritecast pixellab "
                      "recolor ui font vfx juice anim lamina",
    "Sonido": "sfx ambience music music-layers cast voice lipsync subs eleven",
    "Jugar y grabar": "playtest record trailer play explore sim tune multi",
    "Proyecto y assets": "new link ccgs assets status level install godot demo verify catalog find reuse biblioteca",
    "Lotes, revisión y pago": "batch review train-style cola creditos gastos",
    "Publicar": "publish-check build publish-itch steam store-art presskit i18n a11y optimize radar",
    "Sistema y conocimiento": "doctor selftest herramienta addons servir notes fallos motion vault",
}
GRUPO_DE = {c: g for g, cs in GRUPOS.items() for c in cs.split()}


def ruta(cfg) -> Path | None:
    """El vault configurado, si existe; si no, None (y Sparkloom sigue sin escribir nada)."""
    if os.environ.get("SPARKLOOM_SIN_VAULT"):   # los tests nunca escriben en el vault de verdad
        return None
    r = cfg.get("vault", "ruta") if cfg else None
    if not r:
        return None
    p = Path(r).expanduser()
    return p if p.is_dir() else None


def hoy() -> str:
    return date.today().isoformat()


def slug_tag(s: str) -> str:
    s = s.lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n"), (",", "")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def propias(path: Path) -> str:
    """Lo escrito a mano bajo el último encabezado "## Notas propias" (una línea entera, no una cita en el texto)."""
    if path.exists():
        t = path.read_text(encoding="utf-8")
        cortes = list(re.finditer(rf"(?m)^{re.escape(PROPIAS)}[ \t]*$", t))
        if cortes:
            return t[cortes[-1].end():].strip("\n")
    return ""


def escribir(path: Path, cuerpo: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    viejo = propias(path)
    path.write_text(cuerpo.rstrip() + f"\n\n{PROPIAS}\n\n{viejo}\n", encoding="utf-8")


def md(s: str | None) -> str:
    return (s or "").replace("|", "\\|").replace("[[", "\\[\\[").replace("%%", "%").strip()


def frontmatter(t: str) -> tuple[dict, str]:
    if not t.startswith("---"):
        return {}, t
    cab, cuerpo = t[3:].split("\n---", 1)
    d = {}
    for linea in cab.strip().splitlines():
        if ":" in linea and not linea.startswith(" "):
            k, v = linea.split(":", 1)
            d[k.strip()] = v.strip().strip('"')
    return d, cuerpo


# ---------------------------------------------------------------- CLI
def _subacciones(p: argparse.ArgumentParser):
    return [a for a in p._actions if isinstance(a, argparse._SubParsersAction)]


def _opciones(p: argparse.ArgumentParser) -> list[str]:
    filas = []
    for a in p._actions:
        if isinstance(a, (argparse._HelpAction, argparse._SubParsersAction)):
            continue
        filas.append(f"| `{md(', '.join(a.option_strings) or a.dest)}` | {md(a.help)} |")
    return filas


def cli_notas(vault: Path) -> int:
    from . import cli
    sp = _subacciones(cli.build_parser())[0]
    ayuda = {a.dest: a.help for a in sp._choices_actions}
    vistos: dict[int, str] = {}
    por_grupo: dict[str, list[str]] = {}
    for nombre, sub in sp.choices.items():
        if id(sub) in vistos:  # alias (godot = install)
            continue
        alias = [n for n, s in sp.choices.items() if s is sub and n != nombre]
        vistos[id(sub)] = nombre
        grupo = GRUPO_DE.get(nombre, "Otros")
        por_grupo.setdefault(grupo, []).append(nombre)
        partes = ["---", f"tags: [sparkloom/cli, cli/{slug_tag(grupo)}]", "generado: true", f"actualizado: {hoy()}",
                  "---", f"# sparkloom {nombre}", "", f"> {md(ayuda.get(nombre) or sub.description or '')}", "",
                  f"Grupo: [[Comandos de la CLI#{grupo}|{grupo}]]" + (f" · alias: `{'`, `'.join(alias)}`" if alias else ""),
                  "", "```", sub.format_usage().strip(), "```"]
        filas = _opciones(sub)
        if filas:
            partes += ["", "## Opciones", "", "| opción | qué hace |", "|---|---|", *filas]
        for ss in _subacciones(sub):
            ah = {a.dest: a.help for a in ss._choices_actions}
            partes += ["", "## Subcomandos", ""]
            for n2, s2 in ss.choices.items():
                partes.append(f"### {n2}")
                if ah.get(n2):
                    partes.append(md(ah[n2]))
                partes += ["```", s2.format_usage().strip(), "```"]
        partes += ["", f"Más: `sparkloom {nombre} --help`."]
        escribir(vault / "10 Sparkloom" / "CLI" / f"sparkloom {nombre}.md", "\n".join(partes))
    idx = ["---", "tags: [sparkloom/cli, moc]", "generado: true", f"actualizado: {hoy()}", "---",
           "# Comandos de la CLI", "",
           "Todo devuelve JSON con rutas. Opciones globales: `--profile <juego>` y `--config <toml>`. "
           "Lanzador: `sparkloom <comando>` (o `python -m sparkloom` desde el repo).", "",
           "Vuelve a [[MOC Sparkloom]].", ""]
    for grupo in list(GRUPOS) + ["Otros"]:
        if grupo in por_grupo:
            idx += [f"## {grupo}", "", *[f"- [[sparkloom {n}]] — {md(ayuda.get(n))}" for n in sorted(por_grupo[grupo])], ""]
    escribir(vault / "10 Sparkloom" / "CLI" / "Comandos de la CLI.md", "\n".join(idx))
    return len(vistos)


# ---------------------------------------------------------------- skills
def skills_notas(vault: Path, repo: Path = REPO) -> int:
    filas = []
    for f in sorted(list((repo / ".claude" / "skills").glob("*/SKILL.md"))
                    + list((repo / "extras" / "skills").glob("*/SKILL.md"))):   # extras: plugin sparkloom-extras
        fm, cuerpo = frontmatter(f.read_text(encoding="utf-8"))
        nombre = fm.get("name", f.parent.name)
        titulos = [x.lstrip("#").strip() for x in cuerpo.splitlines() if x.startswith("## ")]
        propia = nombre.startswith("sparkloom")
        n = ["---", f"tags: [sparkloom/skill{'' if propia else ', skill/externa'}]", "generado: true",
             f"actualizado: {hoy()}", "---", f"# Skill {nombre}", "", f"> {md(fm.get('description'))}", "",
             f"Archivo: `{f.parent.parent.parent.name if f.parent.parent.parent.name == 'extras' else '.claude'}/skills/{f.parent.name}/SKILL.md` en el repo de Sparkloom.", "",
             "Índice: [[Skills de Sparkloom]].", ""]
        if titulos:
            n += ["## Apartados de la skill", "", *[f"- {t}" for t in titulos]]
        escribir(vault / "10 Sparkloom" / "Skills" / f"Skill {nombre}.md", "\n".join(n))
        filas.append((propia, nombre, fm.get("description", "")))
    idx = ["---", "tags: [sparkloom/skill, moc]", "generado: true", f"actualizado: {hoy()}", "---",
           "# Skills de Sparkloom", "",
           "Se empieza siempre por [[Skill sparkloom]]: entiende la petición, pregunta con opciones y pasa a la "
           "skill que toca. Vuelve a [[MOC Sparkloom]].", "", "## Propias", "",
           *[f"- [[Skill {n}]] — {md(d)[:160]}" for p, n, d in filas if p],
           "", "## Externas (copiadas con su licencia)", "",
           *[f"- [[Skill {n}]] — {md(d)[:160]}" for p, n, d in filas if not p]]
    escribir(vault / "10 Sparkloom" / "Skills" / "Skills de Sparkloom.md", "\n".join(idx))
    return len(filas)


# ---------------------------------------------------------------- fallos y notas de campo
def fallos_nota(vault: Path, repo: Path = REPO) -> int:
    f = repo / "fallos" / "registro.json"
    ent = json.loads(f.read_text(encoding="utf-8")).get("entradas", []) if f.is_file() else []
    n = ["---", "tags: [aprendizaje/error, sparkloom/fallos]", "generado: true", f"actualizado: {hoy()}", "---",
         "# Registro de fallos", "",
         "Copia de `fallos/registro.json` (`sparkloom fallos`): firmas de error de motor con causa y arreglo. "
         "Cuando una firma sale en 2 proyectos pasa a regla (`sparkloom fallos reglas`). Antes de investigar un "
         "error: `sparkloom fallos buscar \"<texto del error>\"`; al arreglar uno nuevo: `sparkloom fallos anotar`.",
         "", "Vuelve a [[MOC Aprendizajes]].", "",
         "| id | motor | veces | causa | arreglo |", "|---|---|---|---|---|"]
    n += [f"| {md(e.get('id'))} | {md(e.get('motor'))} | {e.get('veces', 0)} | {md(e.get('causa'))} | "
          f"{md(e.get('arreglo'))} |" for e in ent]
    escribir(vault / "30 Aprendizajes" / "Errores" / "Registro de fallos.md", "\n".join(n))
    return len(ent)


def bandeja(vault: Path, repo: Path = REPO) -> int:
    """Pasa a 30 Aprendizajes/Bandeja/ las notas de `sparkloom notes` que aún no están en el vault."""
    ya = set()
    for f in vault.rglob("*.md"):
        for m in re.finditer(r"^fuente: (notas/\S+\.md)", f.read_text(encoding="utf-8"), re.M):
            ya.add(m.group(1))
    nuevas = 0
    for f in sorted((repo / "notas").rglob("*.md")):
        rel = f.relative_to(repo).as_posix()
        if f.name == "README.md" or rel in ya:
            continue
        fm, cuerpo = frontmatter(f.read_text(encoding="utf-8"))
        titulo = fm.get("titulo", f.stem)
        etiquetas = [slug_tag(e) for e in re.findall(r"[^\[\],\s][^\[\],]*", fm.get("etiquetas", ""))]
        tags = ", ".join(["aprendizaje/bandeja"] + [f"tema/{e}" for e in etiquetas])
        n = ["---", f"tags: [{tags}]", f"fuente: {rel}", f"fecha: {fm.get('fecha', hoy())}", "---",
             f"# {titulo}", "", cuerpo.strip(), "",
             "Pendiente de clasificar: muévela a [[MOC Aprendizajes|Errores o Descubrimientos]], usa la plantilla "
             "que toque y enlázala con su juego o herramienta."]
        limpio = re.sub(r'[\\/:*?"<>|]', "", titulo).strip() or f.stem
        destino = vault / "30 Aprendizajes" / "Bandeja" / f"{limpio}.md"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text("\n".join(n) + "\n", encoding="utf-8")
        nuevas += 1
    return nuevas


def nota_bandeja(vault: Path, titulo: str, texto: str, etiquetas: list[str] | None = None) -> Path:
    """Una nota nueva de `sparkloom notes add`, directa a la bandeja del vault (sin pasar por notas/ del repo).
    Si ya hay una con ese título (en la bandeja o ya clasificada), se le añade el texto con la fecha."""
    limpio = re.sub(r'[\\/:*?"<>|]', "", titulo).strip() or "Nota"
    for f in (vault / "30 Aprendizajes").rglob(f"{limpio}.md"):
        f.write_text(f.read_text(encoding="utf-8").rstrip() + f"\n\n**{hoy()}:** {texto}\n", encoding="utf-8")
        return f
    tags = ", ".join(["aprendizaje/bandeja"] + [f"tema/{slug_tag(e)}" for e in etiquetas or []])
    destino = vault / "30 Aprendizajes" / "Bandeja" / f"{limpio}.md"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(["---", f"tags: [{tags}]", f"fecha: {hoy()}", "---", f"# {titulo}", "", texto.strip(),
                                  "", "Pendiente de clasificar: muévela a [[MOC Aprendizajes|Errores o Descubrimientos]], "
                                  "usa la plantilla que toque y enlázala con su juego o herramienta."]) + "\n",
                       encoding="utf-8")
    return destino


def nota_estudio(vault: Path, juego: str, motor: str = "", material: str = "") -> Path:
    """La nota de un estudio de juego ajeno (30 Aprendizajes/Estudios/Estudio - <Juego>.md). Solo se crea si no existe."""
    limpio = re.sub(r'[\\/:*?"<>|]', "", juego).strip() or "Juego"
    destino = vault / "30 Aprendizajes" / "Estudios" / f"Estudio - {limpio}.md"
    if destino.exists():
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join([
        "---", f"tags: [aprendizaje/estudio, tema/{slug_tag(limpio)}]", f"fecha: {hoy()}", f"motor: {motor}",
        f"material: {material}", "---", f"# Estudio - {limpio}", "",
        "Ideas y arquitectura, nunca código ni assets ([[Estudios en Obsidian, nunca en git]]). "
        "Añadir a [[MOC Aprendizajes]].", "", "## Qué queremos aprender", "", "## Sistemas encontrados",
        "Para cada uno: dónde está (archivo y línea), qué datos usa, fórmulas, estados y flujo.", "",
        "## Cómo lo haríamos nosotros", "Diseño propio, sin copiar código ni assets.", ""]), encoding="utf-8")
    return destino


# ---------------------------------------------------------------- juegos y estado
def juego_nuevo(vault: Path, nombre: str, motor: str = "", carpeta: str = "", perfil: str = "") -> Path | None:
    """Ficha del juego desde la plantilla (solo si no existe: después es de mano) y fila en el MOC de juegos."""
    nombre = re.sub(r'[\\/:*?"<>|]', "", nombre).strip()
    ficha = vault / "40 Juegos" / nombre / f"{nombre}.md"
    if ficha.exists():
        return None
    plantilla = vault / "90 Plantillas" / "Plantilla - Juego nuevo.md"
    t = plantilla.read_text(encoding="utf-8") if plantilla.is_file() else (
        "---\ntags: [juego/NOMBRE, ficha]\nmotor:\ncarpeta:\nperfil:\nestado: idea\ncreado: {{date:YYYY-MM-DD}}\n---\n"
        "# {{title}}\n\nAñadir a [[MOC Juegos]].\n")
    t = (t.replace("juego/NOMBRE", f"juego/{slug_tag(nombre)}").replace("{{title}}", nombre)
          .replace("{{date:YYYY-MM-DD}}", hoy()))
    for clave, valor in (("motor", motor), ("carpeta", carpeta), ("perfil", perfil)):   # rutas con \: sin re en el valor
        t = re.sub(rf"(?m)^{clave}:\s*$", lambda _m, c=clave, v=valor: f"{c}: {v}", t)
    ficha.parent.mkdir(parents=True, exist_ok=True)
    ficha.write_text(t, encoding="utf-8")
    moc = vault / "40 Juegos" / "MOC Juegos.md"
    if moc.is_file():
        texto = moc.read_text(encoding="utf-8")
        if f"[[{nombre}]]" not in texto:
            fila = f"| [[{nombre}]] | {motor} | nuevo ({hoy()}) | [[{nombre} - ESTADO del repo]] |"
            lineas = texto.splitlines()
            ultima_tabla = max((i for i, x in enumerate(lineas) if x.startswith("| [[")), default=None)
            if ultima_tabla is None:
                lineas += ["", fila]
            else:
                lineas.insert(ultima_tabla + 1, fila)
            moc.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return ficha


PLANTILLA_ESTUDIO = """---
tags: [aprendizaje/estudio]
juego_estudiado: {juego}
fecha: {fecha}
---
# {titulo}

> Estudio de ideas y arquitectura de un juego que el usuario tiene, hecho con `sparkloom estudiar` en solo lectura.
> **No se copia código ni assets**: solo descripciones con nuestras palabras y diseños propios.
> Lo extraído vive en `{local}` (fuera de git, no se reparte).

## Ficha técnica

| | |
|---|---|
| Motor | {motor} |

## Qué queremos aprender

## Sistemas encontrados
(para cada uno: dónde está, qué datos usa, fórmulas, estados y flujo; cita el archivo)

## Cómo lo haríamos nosotros
(diseño propio, sin copiar código ni assets)

## Notas de herramienta
"""


def estudio(vault: Path, juego: str, motor: str = "", carpeta_local: str = "") -> Path:
    """Nota del estudio de un juego ajeno (solo si no existe: después es de mano) y enlace en MOC Aprendizajes.
    Los estudios viven en el vault, nunca en git; lo extraído sigue en estudio/<juego>/ (fuera de git)."""
    juego = re.sub(r'[\\/:*?"<>|]', "", juego).strip()
    titulo = f"Estudio - {juego}"
    nota = vault / "30 Aprendizajes" / "Estudios" / f"{titulo}.md"
    if not nota.exists():
        nota.parent.mkdir(parents=True, exist_ok=True)
        nota.write_text(PLANTILLA_ESTUDIO.format(juego=juego, titulo=titulo, fecha=hoy(), motor=motor,
                                                 local=carpeta_local or "estudio/<juego>/"), encoding="utf-8")
    moc = vault / "30 Aprendizajes" / "MOC Aprendizajes.md"
    if moc.is_file():
        texto = moc.read_text(encoding="utf-8")
        if f"[[{titulo}]]" not in texto:
            fila = f"- [[{titulo}]] — ({hoy()})"
            lineas = texto.splitlines()
            try:
                i = next(k for k, x in enumerate(lineas) if x.startswith("## Estudios de juegos ajenos"))
                j = i + 1
                while j < len(lineas) and not lineas[j].startswith("## "):
                    j += 1
                while j > i + 1 and not lineas[j - 1].strip():
                    j -= 1
                lineas.insert(j, fila)
            except StopIteration:
                lineas += ["", "## Estudios de juegos ajenos", fila]
            moc.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return nota


def estado(vault: Path, estado_md: Path, juego: str | None = None) -> Path:
    """Copia docs/ESTADO.md a una nota generada: del juego (40 Juegos/<juego>/) o de Sparkloom (10 Sparkloom/)."""
    texto = estado_md.read_text(encoding="utf-8")
    if juego:
        titulo, destino = f"{juego} - ESTADO del repo", vault / "40 Juegos" / juego / f"{juego} - ESTADO del repo.md"
        tags, vuelve = f"[juego/{slug_tag(juego)}, estado]", f"[[{juego}]]"
    else:
        titulo, destino = "Estado del plan", vault / "10 Sparkloom" / "Estado del plan.md"
        tags, vuelve = "[sparkloom/estado, estado]", "[[MOC Sparkloom]]"
    cuerpo = re.sub(r"(?m)^# ", "## ", texto)   # el título de la nota es el de arriba
    n = ["---", f"tags: {tags}", "generado: true", f"actualizado: {hoy()}", f"fuente: {estado_md.as_posix()}", "---",
         f"# {titulo}", "", f"Copia de `{estado_md.name}` del repo (no editar aquí). Vuelve a {vuelve}.", "", cuerpo]
    escribir(destino, "\n".join(n))
    return destino


def actualizar(vault: Path, repo: Path = REPO) -> dict:
    res = {"cli": cli_notas(vault), "skills": skills_notas(vault, repo), "fallos": fallos_nota(vault, repo),
           "bandeja_nuevas": bandeja(vault, repo)}
    if (repo / "docs" / "ESTADO.md").is_file():
        res["estado"] = str(estado(vault, repo / "docs" / "ESTADO.md"))
    return res
