"""Tarjetas de personaje: un PNG normal (el retrato, se ve en cualquier visor y en el móvil) que lleva dentro, en un
chunk iTXt con clave "sparkloom", el estado del personaje en JSON por bloques versionados.

Bloques (cada uno con su "version"; los que no conocemos se conservan tal cual al reescribir):
- "kit":     {"nombre"}                      de qué kit es
- "ropa":    {"puestas": {ranura: id}}        qué lleva puesto
- "colores": {"tintes": {ranura|"piel": "#rrggbb"}}

- "vrm":     {"modelo": ruta del .vrm, "sha256", "expresion": preset de VRM 1.0}   (ver `bloque_vrm`)
  Solo apunta al modelo: la miniatura, los autores y la licencia viven en el .vrm (VRMC_vrm.meta) y se leen de ahí,
  nunca se copian (VRoid exporta por defecto con permisos restrictivos: personalNonProfit, sin modificación).

Al leer se valida contra el kit: ranuras e ids que no existen se descartan y los colores mal escritos también, con una
lista de avisos; así una tarjeta vieja o de otro kit nunca rompe la carga. Godot lee y escribe lo mismo
(`SparkloomPersonaje.guardar_tarjeta()` / `cargar_tarjeta()` en godot_files/sparkloom_personaje.gd).
Idea estudiada en Koikatsu (tarjetas PNG con bloques versionados); el formato y el código son propios."""
from __future__ import annotations

import json
import re
import struct
import zlib
from pathlib import Path

FIRMA = b"\x89PNG\r\n\x1a\n"
CLAVE = "sparkloom"
FORMATO = "sparkloom-personaje"
VERSION = 1
BLOQUES = {"kit": 1, "ropa": 1, "colores": 1}
_COLOR = re.compile(r"^#?([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


class TarjetaError(ValueError):
    pass


def _chunks(png: bytes) -> list[tuple[bytes, bytes]]:
    if not png.startswith(FIRMA):
        raise TarjetaError("no es un PNG")
    out, i = [], len(FIRMA)
    while i + 8 <= len(png):
        n, tipo = struct.unpack(">I4s", png[i:i + 8])
        out.append((tipo, png[i + 8:i + 8 + n]))
        i += 12 + n
        if tipo == b"IEND":
            break
    if not out or out[-1][0] != b"IEND":
        raise TarjetaError("PNG cortado (sin IEND)")
    return out


def _chunk(tipo: bytes, datos: bytes) -> bytes:
    return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos) & 0xFFFFFFFF)


def _itxt(texto: str) -> bytes:
    # clave \0, sin comprimir (0), método 0, idioma vacío \0, clave traducida vacía \0, texto UTF-8
    return CLAVE.encode("latin-1") + b"\x00\x00\x00\x00\x00" + texto.encode("utf-8")


def _de_itxt(datos: bytes) -> str | None:
    clave, _, resto = datos.partition(b"\x00")
    if clave != CLAVE.encode("latin-1") or len(resto) < 2:
        return None
    comprimido, resto = resto[0], resto[2:]
    _idioma, _, resto = resto.partition(b"\x00")
    _trad, _, texto = resto.partition(b"\x00")
    return (zlib.decompress(texto) if comprimido else texto).decode("utf-8")


def escribir_bytes(png: bytes, datos: dict) -> bytes:
    """El mismo PNG con la tarjeta dentro (sustituye a una anterior, antes de IEND)."""
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    partes = [FIRMA]
    for tipo, d in _chunks(png):
        if tipo == b"iTXt" and _de_itxt(d) is not None:
            continue
        if tipo == b"IEND":
            partes.append(_chunk(b"iTXt", _itxt(texto)))
        partes.append(_chunk(tipo, d))
    return b"".join(partes)


def leer_bytes(png: bytes) -> dict | None:
    for tipo, d in _chunks(png):
        if tipo == b"iTXt":
            t = _de_itxt(d)
            if t is not None:
                try:
                    datos = json.loads(t)
                except json.JSONDecodeError as e:
                    raise TarjetaError(f"la tarjeta tiene el JSON roto: {e}") from e
                return datos if isinstance(datos, dict) else None
    return None


def escribir(png: Path, datos: dict, salida: Path | None = None) -> Path:
    salida = salida or png
    salida.write_bytes(escribir_bytes(Path(png).read_bytes(), datos))
    return salida


def leer(png: Path) -> dict | None:
    return leer_bytes(Path(png).read_bytes())


def desde_estado(estado: dict, kit_nombre: str) -> dict:
    """Del estado de SparkloomPersonaje ({"puestas", "tintes"}) a una tarjeta."""
    return {"formato": FORMATO, "version": VERSION, "bloques": {
        "kit": {"version": BLOQUES["kit"], "nombre": kit_nombre},
        "ropa": {"version": BLOQUES["ropa"], "puestas": dict(estado.get("puestas", {}))},
        "colores": {"version": BLOQUES["colores"], "tintes": dict(estado.get("tintes", {}))}}}


def a_estado(datos: dict) -> dict:
    b = datos.get("bloques", {})
    return {"puestas": dict(b.get("ropa", {}).get("puestas", {})),
            "tintes": dict(b.get("colores", {}).get("tintes", {}))}


def _migrar(datos: dict) -> dict:
    """Sube tarjetas viejas a la versión actual. De momento solo existe la 1."""
    return datos


def validar(datos: dict, kit: dict | None = None) -> tuple[dict, list[str]]:
    """Tarjeta limpia + avisos. Con el kit, descarta ranuras e ids que no existen en él."""
    avisos: list[str] = []
    if not isinstance(datos, dict) or datos.get("formato") != FORMATO:
        raise TarjetaError("no es una tarjeta de personaje de Sparkloom")
    if int(datos.get("version", 0)) > VERSION:
        avisos.append(f"tarjeta de una versión más nueva ({datos.get('version')}); se lee lo que se entiende")
    datos = _migrar(json.loads(json.dumps(datos)))
    b = datos.setdefault("bloques", {})
    for nombre, v in BLOQUES.items():
        blq = b.setdefault(nombre, {"version": v})
        if int(blq.get("version", 0)) > v:
            avisos.append(f"bloque '{nombre}' de una versión más nueva")
    if kit is not None:
        k = b["kit"].get("nombre")
        if k and k != kit.get("nombre"):
            avisos.append(f"la tarjeta es del kit '{k}', se carga en '{kit.get('nombre')}'")
        por_id = {p["id"]: p["ranura"] for p in kit.get("prendas", [])}
        puestas = {}
        for ranura, pid in b["ropa"].get("puestas", {}).items():
            if pid not in por_id:
                avisos.append(f"prenda '{pid}' ({ranura}) no está en el kit: se quita")
            elif por_id[pid] != ranura:
                avisos.append(f"prenda '{pid}' va en '{por_id[pid]}', no en '{ranura}': se corrige")
                puestas[por_id[pid]] = pid
            else:
                puestas[ranura] = pid
        b["ropa"]["puestas"] = puestas
    tintes = {}
    for ranura, c in b["colores"].get("tintes", {}).items():
        if isinstance(c, str) and _COLOR.match(c):
            tintes[ranura] = c if c.startswith("#") else "#" + c
        else:
            avisos.append(f"color de '{ranura}' no válido ({c!r}): se quita")
    b["colores"]["tintes"] = tintes
    return datos, avisos


# Expresiones con nombre estable entre modelos (presets de VRM 1.0); nunca índices de blendshape
VRM_EXPRESIONES = ("happy", "angry", "sad", "relaxed", "surprised", "neutral", "aa", "ih", "ou", "ee", "oh",
                   "blink", "blinkLeft", "blinkRight", "lookUp", "lookDown", "lookLeft", "lookRight")


def bloque_vrm(modelo: Path, expresion: str | None = None) -> dict:
    """Bloque "vrm" de una tarjeta: ruta y huella del modelo, y una expresión por su preset de VRM 1.0."""
    import hashlib  # noqa: PLC0415
    modelo = Path(modelo)
    if expresion is not None and expresion not in VRM_EXPRESIONES:
        raise TarjetaError(f"expresión '{expresion}' no es un preset de VRM 1.0 ({', '.join(VRM_EXPRESIONES)})")
    b = {"version": 1, "modelo": modelo.as_posix(), "sha256": hashlib.sha256(modelo.read_bytes()).hexdigest()}
    if expresion:
        b["expresion"] = expresion
    return b


def parse_tintes(pares: list[str] | None) -> dict:
    """["pelo=#aa3311", "piel=ffe0cc"] -> {"pelo": "#aa3311", "piel": "#ffe0cc"}"""
    out = {}
    for p in pares or []:
        ranura, _, c = p.partition("=")
        if not _COLOR.match(c.strip()):
            raise TarjetaError(f"color no válido en '{p}' (usa ranura=#rrggbb)")
        out[ranura.strip()] = c.strip() if c.strip().startswith("#") else "#" + c.strip()
    return out
