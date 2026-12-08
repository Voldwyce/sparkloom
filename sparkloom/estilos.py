"""Recetas de estilo (`sparkloom estilo`): cómo se ve el juego en el motor (shader, contorno), elegidas en el arranque.

Cada receta vive en recetas/<id>/receta.toml. Aplicarla a un juego de Godot copia lo que se puede redistribuir
(addons MIT), instala desde su zip lo que no (cada usuario lo descarga gratis) y escribe un autoload que convierte
los materiales de los modelos al shader de la receta. No toca lo que se genera ni los archivos de los modelos:
se puede cambiar o quitar cuando se quiera.
"""
from __future__ import annotations

import shutil
import tomllib
import zipfile
from pathlib import Path

RECETAS = Path(__file__).resolve().parent.parent / "recetas"
PLANTILLA = RECETAS / "estilo.gd.plantilla"
ADDON = "addons/sparkloom_estilo"
AUTOLOAD = "SparkloomEstilo"


def cargar(ident: str, raiz: Path | None = None) -> dict:
    f = (raiz or RECETAS) / ident / "receta.toml"
    if not f.is_file():
        raise SystemExit(f"No hay ninguna receta '{ident}'. Mira `sparkloom estilo lista`.")
    return {"id": ident, **tomllib.loads(f.read_text(encoding="utf-8"))}


def lista(raiz: Path | None = None) -> list[dict]:
    raiz = raiz or RECETAS
    out = []
    for d in sorted(p for p in raiz.iterdir() if (p / "receta.toml").is_file()):
        r = cargar(d.name, raiz)
        out.append({"id": r["id"], "nombre": r["nombre"], "cuando": r["cuando"], "modelos": r.get("modelos", ""),
                    "variantes": {k: v.get("descripcion", "") for k, v in r.get("variantes", {}).items()},
                    "solo_documentacion": bool(r.get("solo_documentacion"))})
    return out


def _gd(v) -> str:
    """Valor de receta.toml -> literal de GDScript (las cadenas ya vienen escritas en GDScript: Color(...), Vector3(...))."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return "[" + ", ".join(_gd(x) for x in v) + "]"
    raise ValueError(f"No sé pasar {v!r} a GDScript")


def _dict_gd(d: dict) -> str:
    if not d:
        return "{}"
    return "{\n" + "".join(f'\t"{k}": {_gd(v)},\n' for k, v in d.items()) + "}"


def _autoload(proyecto: Path, poner: bool) -> None:
    f = proyecto / "project.godot"
    lineas = f.read_text(encoding="utf-8").splitlines()
    lineas = [x for x in lineas if not x.startswith(f"{AUTOLOAD}=")]
    if poner:
        entrada = f'{AUTOLOAD}="*res://{ADDON}/estilo.gd"'
        if "[autoload]" in lineas:
            lineas.insert(lineas.index("[autoload]") + 1, entrada)
        else:
            lineas += ["", "[autoload]", "", entrada]
    f.write_text("\n".join(lineas) + "\n", encoding="utf-8")


def _instalar_externo(proyecto: Path, ext: dict, desde: Path | None) -> str:
    dest = proyecto / ext["carpeta"]
    if dest.is_dir() and any(dest.iterdir()):
        return "ya estaba"
    if desde is None:
        raise SystemExit(
            f"Esta variante necesita {ext['nombre']}, que no se puede redistribuir ({ext['licencia']}).\n"
            f"Descárgalo gratis: {ext['url']} ({ext['descarga']}) y vuelve a lanzar con --desde <ese zip>.")
    with zipfile.ZipFile(desde) as z:
        prefijo = ext["en_zip"].rstrip("/") + "/"
        nombres = [n for n in z.namelist() if n.startswith(prefijo) and not n.endswith("/")]
        if not nombres:
            raise SystemExit(f"{desde} no contiene {ext['en_zip']}: ¿es el zip de {ext['nombre']}?")
        for n in nombres:
            destino = dest / n[len(prefijo):]
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(z.read(n))
    return f"instalado desde {desde.name}"


def aplicar(proyecto: Path, ident: str, variante: str | None = None, desde: Path | None = None,
            raiz: Path | None = None) -> dict:
    proyecto = Path(proyecto)
    if not (proyecto / "project.godot").is_file():
        raise SystemExit(f"{proyecto} no es un proyecto de Godot (falta project.godot)")
    r = cargar(ident, raiz)
    if r.get("solo_documentacion"):
        return {"receta": ident, "aplicado": False, "nota": r["modelos"]}
    if r.get("sin_shader"):
        res = quitar(proyecto)
        return {"receta": ident, "aplicado": True, "nota": "sin shader de estilo: materiales originales", **res}
    variante = variante or r.get("variante_por_defecto")
    if variante not in r.get("variantes", {}):
        raise SystemExit(f"La receta {ident} no tiene la variante '{variante}'. Tiene: {', '.join(r.get('variantes', {}))}")
    v = r["variantes"][variante]
    externos = {e["id"]: e for e in r.get("externos", [])}
    hecho = []
    if v.get("externo"):   # primero lo que puede fallar: si falta, no se copia nada
        hecho.append(f"{v['externo']}: {_instalar_externo(proyecto, externos[v['externo']], desde)}")
    for rel in r.get("incluidos", []):
        src = (raiz or RECETAS) / ident / rel
        shutil.copytree(src, proyecto / rel, dirs_exist_ok=True)
        hecho.append(f"{rel}: copiado")
    c = r.get("contorno", {})
    pj = r.get("personajes", {})   # shader anime propio para los personajes (los escenarios usan la variante)
    gd = PLANTILLA.read_text(encoding="utf-8")
    for k, val in {"receta": ident, "variante": variante, "shader": v["shader"], "color_param": v["color_param"],
                   "textura_param": v["textura_param"], "params": _dict_gd(v.get("params", {})),
                   "contorno_shader": c.get("shader", ""), "contorno_params": _dict_gd(c.get("params", {})),
                   "personaje_shader": pj.get("shader", ""), "personaje_contorno": pj.get("contorno", ""),
                   "personaje_globales": _dict_gd(pj.get("globales", {})),
                   "rampa": _gd(pj.get("rampa", [[0.0, 0.0], [0.5, 1.0]]))}.items():
        gd = gd.replace("{" + k + "}", str(val))
    (proyecto / ADDON).mkdir(parents=True, exist_ok=True)
    (proyecto / ADDON / "estilo.gd").write_text(gd, encoding="utf-8")
    _autoload(proyecto, True)
    hecho.append(f"autoload {AUTOLOAD} ({ADDON}/estilo.gd)")
    return {"receta": ident, "variante": variante, "aplicado": True, "hecho": hecho,
            "recomendaciones": {"modelos": r.get("modelos", ""), "luz": r.get("luz", "")},
            "siguiente": "abre el juego (o reimporta en Godot): todos los modelos salen con el estilo. "
                         "Grupo 'sin_estilo' para excluir un nodo, 'sin_contorno' para quitarle la línea."}


def quitar(proyecto: Path) -> dict:
    """Quita el autoload del estilo (los modelos vuelven a sus materiales). Los addons de terceros se quedan."""
    proyecto = Path(proyecto)
    _autoload(proyecto, False)
    shutil.rmtree(proyecto / ADDON, ignore_errors=True)
    return {"quitado": f"autoload {AUTOLOAD} y {ADDON}"}
