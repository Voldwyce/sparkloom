"""Registro vivo de fallos: firma del error → causa → arreglo comprobado, que aprende entre proyectos.

Idea del Debug Skill de OpenGame (CUHK MMLab, Apache 2.0): cada fallo resuelto se apunta con su firma; si la
misma firma aparece en 2 proyectos distintos pasa a ser una REGLA que se revisa antes de programar.
Las entradas de semilla web están traducidas de su seed-protocol; las de Godot y three.js son de Sparkloom.

El registro es personal (fallos/registro.json, ignorado por git) y empieza con la semilla.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FILE = REPO / "fallos" / "registro.json"
REGLA_PROYECTOS = 2

SEMILLA = [
    # --- web / TypeScript / Phaser (de OpenGame, traducidas)
    {"id": "web-modulo", "motor": "web", "patron": r"Cannot find module '(.+)'|Failed to resolve import \"(.+)\"",
     "causa": "Ruta de import mal: niveles ../ de más o de menos, o el archivo se movió.",
     "arreglo": "Cuenta los ../ desde el archivo que importa hasta el destino y corrige la ruta; comprueba que el archivo existe."},
    {"id": "web-propiedad", "motor": "web", "patron": r"Property '(.+)' does not exist on type '(.+)'",
     "causa": "Se usa una propiedad o método que la clase no define (errata o API inventada).",
     "arreglo": "Mira la clase o la API real y usa el nombre exacto; si falta, decláralo."},
    {"id": "web-undefined", "motor": "web", "patron": r"Cannot read propert(y|ies) of (undefined|null)",
     "causa": "Se usa un objeto antes de crearlo (típico en create() o al cambiar de escena).",
     "arreglo": "Crea el objeto antes de usarlo o protege el acceso; revisa el orden de inicialización."},
    {"id": "web-textura", "motor": "web", "patron": r"Texture '(.+)' not found|Failed to load texture|404.*\.(png|webp|ktx2)",
     "causa": "La clave o ruta de la textura del código no coincide con la registrada o instalada.",
     "arreglo": "Usa la misma clave que el registro de assets (sparkloom assets check) o reinstala el asset."},
    {"id": "web-animacion", "motor": "web", "patron": r"Animation '(.+)' (doesn't exist|not found)",
     "causa": "Se reproduce una animación con una clave que no existe (renombrada o no creada).",
     "arreglo": "Crea la animación antes de usarla o corrige la clave con la del sprite instalado."},
    {"id": "web-escena", "motor": "web", "patron": r"Scene '(.+)' not found|Scene key .+ not registered",
     "causa": "Se arranca una escena que no está registrada en la configuración del juego.",
     "arreglo": "Añade la clase de la escena a la lista de escenas de la config principal."},
    {"id": "web-recursion", "motor": "web", "patron": r"Maximum call stack size exceeded",
     "causa": "Recursión infinita: un método que se llama a sí mismo, o un evento que se dispara a sí mismo.",
     "arreglo": "Añade el caso base o evita volver a emitir el evento dentro de su propio manejador."},
    # --- three.js / Vite (Sparkloom)
    {"id": "three-contexto", "motor": "web", "patron": r"WebGL(Renderer)?: Context Lost|CONTEXT_LOST_WEBGL",
     "causa": "La GPU perdió el contexto: demasiada memoria (texturas grandes) o pestaña en segundo plano.",
     "arreglo": "Usa texturas KTX2 y LODs (sparkloom install --web-model) y escucha webglcontextrestored para recrear."},
    {"id": "vite-import-dinamico", "motor": "web", "patron": r"Failed to fetch dynamically imported module",
     "causa": "import() dinámico de un paquete que no está instalado o de una ruta que Vite no sirve.",
     "arreglo": "Importa estáticamente y pasa el módulo como parámetro (como hacen los helpers de sparkloom.js)."},
    # --- Godot (Sparkloom)
    {"id": "godot-null", "motor": "godot", "patron": r"(Attempt to call function|Invalid (get|set) index|Invalid access).*(null instance|Nil|previously freed)",
     "causa": "Se usa un nodo que es null o ya se liberó: ruta de nodo mal o se accede antes de _ready.",
     "arreglo": "Comprueba la ruta con get_node_or_null, usa @onready y is_instance_valid antes de usarlo."},
    {"id": "godot-nodo", "motor": "godot", "patron": r"Node not found: \"?(.+?)\"?",
     "causa": "La ruta del nodo no coincide con el árbol de la escena (renombrado o movido).",
     "arreglo": "Abre la escena y copia la ruta real; mejor exporta la referencia (@export var x: Node)."},
    {"id": "godot-parser", "motor": "godot", "patron": r"Parse Error|Parser Error|Identifier \"(.+)\" not declared",
     "causa": "Error de sintaxis o identificador sin declarar (errata, falta preload o class_name).",
     "arreglo": "Lanza godot --headless --check-only sobre el script y corrige la línea; declara o precarga el recurso."},
    {"id": "godot-recurso", "motor": "godot", "patron": r"(Cannot load|Failed loading) resource|No loader found for resource",
     "causa": "Recurso que no existe o sin importar (.import ausente, ruta res:// mal).",
     "arreglo": "Reimporta (godot --headless --import) y corrige la ruta res://; sparkloom install deja las rutas bien."},
    {"id": "godot-señal", "motor": "godot", "patron": r"Signal '(.+)' is already connected|Nonexistent signal",
     "causa": "Señal conectada dos veces (en el editor y en código) o con nombre mal escrito.",
     "arreglo": "Conecta en un solo sitio y usa is_connected antes; revisa el nombre de la señal."},
]


def _now() -> str:
    return time.strftime("%Y-%m-%d")


def load(path: Path | None = None) -> dict:
    path = path or FILE
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"version": 1, "entradas": [dict(e, proyectos=[], veces=0, origen="semilla") for e in SEMILLA]}


def save(data: dict, path: Path | None = None) -> None:
    path = path or FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def is_rule(e: dict) -> bool:
    return len(set(e.get("proyectos", []))) >= REGLA_PROYECTOS


def match(errors: list[str], data: dict | None = None, motor: str | None = None) -> list[dict]:
    data = data or load()
    found = []
    for e in data["entradas"]:
        if motor and e.get("motor") not in (motor, "todos"):
            continue
        rx = re.compile(e["patron"], re.I)
        hits = [x for x in errors if rx.search(x)]
        if hits:
            found.append({"id": e["id"], "causa": e["causa"], "arreglo": e["arreglo"], "ejemplo": hits[0][:200],
                          "regla": is_rule(e)})
    return found


def seen(ids: list[str], project: str, data: dict | None = None, path: Path | None = None) -> dict:
    """Apunta que estas firmas salieron en `project`; las que llegan a 2 proyectos pasan a regla."""
    own = data is None
    data = data or load(path)
    for e in data["entradas"]:
        if e["id"] in ids:
            e["veces"] = e.get("veces", 0) + 1
            if project and project not in e.setdefault("proyectos", []):
                e["proyectos"].append(project)
            e["ultima"] = _now()
    if own:
        save(data, path)
    return data


def add(id_: str, patron: str, causa: str, arreglo: str, motor: str = "todos", project: str | None = None,
        path: Path | None = None) -> dict:
    re.compile(patron)  # que sea una expresión válida
    data = load(path)
    if any(e["id"] == id_ for e in data["entradas"]):
        raise ValueError(f"Ya existe una entrada '{id_}'")
    data["entradas"].append({"id": id_, "motor": motor, "patron": patron, "causa": causa, "arreglo": arreglo,
                             "proyectos": [project] if project else [], "veces": 1 if project else 0,
                             "origen": "aprendido", "creada": _now()})
    save(data, path)
    return data["entradas"][-1]


def rules(data: dict | None = None, motor: str | None = None) -> list[dict]:
    data = data or load()
    return [e for e in data["entradas"] if is_rule(e) and (not motor or e.get("motor") in (motor, "todos"))]


def annotate(res: dict, project: str, motor: str | None = None, path: Path | None = None) -> dict:
    """Añade a un resultado de playtest/play las causas y arreglos conocidos de sus errores, y los apunta."""
    errs = [str(x) for x in (res.get("errores_motor") or []) + [f.get("detalle", f) if isinstance(f, dict) else f
                                                                for f in (res.get("fallos") or [])]]
    if not errs:
        return res
    data = load(path)
    m = match(errs, data, motor)
    if m:
        res["fallos_conocidos"] = m
        seen([x["id"] for x in m], project, data)
        save(data, path)
    else:
        res["fallos_conocidos"] = ("Ninguno conocido. Cuando lo arregles, apúntalo: "
                                   "sparkloom fallos anotar <id> --patron ... --causa ... --arreglo ...")
    return res
