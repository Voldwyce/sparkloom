"""Biblioteca compartida entre juegos y proyectos: todo asset que pasa por Sparkloom queda
guardado con su origen, su licencia y lo que costó, para reutilizarlo antes de pagar o generar.

- Vive fuera del repo (por defecto ~/SparkloomBiblioteca, configurable en [biblioteca] ruta).
- `buscar()` antes de crear; `usar()` copia al proyecto y apunta que ese proyecto lo usa.
- `creditos_md()` escribe los créditos del juego con todo lo que pide atribución.
- Poly Haven (CC0, con API pública) se puede buscar e importar directamente.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

TIPOS = ("modelo3d", "sprite", "animacion", "tile", "textura", "hdri", "sonido", "musica", "voz", "imagen",
         "render", "otro")
# Licencias que no piden nada / que piden crédito / que no valen para vender
LIBRES = {"CC0", "CC0-1.0", "PUBLIC-DOMAIN", "PROPIA", "MESHY-PRO", "PIXELLAB", "ELEVENLABS", "SPARKLOOM-LOCAL",
          "RETRO-DIFFUSION"}
CON_CREDITO = {"CC-BY", "CC-BY-4.0", "CC-BY-3.0", "MIT", "OFL"}
NO_COMERCIAL = {"CC-BY-NC", "CC-BY-NC-4.0", "CC-BY-NC-SA", "MESHY-FREE", "NC"}

POLYHAVEN = "https://api.polyhaven.com"


def raiz(cfg=None) -> Path:
    r = (cfg.get("biblioteca", "ruta") if cfg is not None else None) or "~/SparkloomBiblioteca"
    p = Path(r).expanduser()
    p.mkdir(parents=True, exist_ok=True)
    return p


def _indice_path(cfg) -> Path:
    return raiz(cfg) / "indice.json"


def cargar(cfg=None) -> list[dict]:
    f = _indice_path(cfg)
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []


def _guardar(cfg, filas: list[dict]) -> None:
    _indice_path(cfg).write_text(json.dumps(filas, indent=2, ensure_ascii=False), encoding="utf-8")


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:40] or "asset"


def norm_licencia(l: str) -> str:
    return (l or "").strip().upper().replace(" ", "-")


def comercial_ok(lic: str) -> bool:
    l = norm_licencia(lic)
    return not (l in NO_COMERCIAL or "-NC" in l)


def añadir(cfg, archivos: list[Path], *, nombre: str, tipo: str, licencia: str, origen: str,
           autor: str = "", url: str = "", tags: list[str] | None = None, estilo: str = "",
           coste: str = "", nota: str = "", proyecto: str = "") -> dict:
    if tipo not in TIPOS:
        raise ValueError(f"tipo debe ser uno de {', '.join(TIPOS)}")
    ident = f"{_slug(nombre)}-{uuid.uuid4().hex[:6]}"
    dest = raiz(cfg) / tipo / ident
    dest.mkdir(parents=True, exist_ok=True)
    guardados = []
    for a in archivos:
        a = Path(a)
        if a.is_dir():
            shutil.copytree(a, dest / a.name, dirs_exist_ok=True)
        else:
            shutil.copy2(a, dest / a.name)
        guardados.append(a.name)
    fila = {"id": ident, "nombre": nombre, "tipo": tipo, "archivos": guardados, "licencia": norm_licencia(licencia),
            "origen": origen, "autor": autor, "url": url, "tags": sorted({t.lower() for t in (tags or [])}),
            "estilo": estilo, "coste": coste, "nota": nota, "fecha": dt.date.today().isoformat(),
            "proyectos": [proyecto] if proyecto else []}
    filas = cargar(cfg)
    filas.append(fila)
    _guardar(cfg, filas)
    return fila


def buscar(cfg, texto: str = "", *, tipo: str | None = None, estilo: str | None = None,
           solo_comercial: bool = True) -> list[dict]:
    palabras = [w for w in re.split(r"\W+", texto.lower()) if w]
    res = []
    for f in cargar(cfg):
        if tipo and f["tipo"] != tipo:
            continue
        if estilo and estilo.lower() not in (f.get("estilo") or "").lower():
            continue
        if solo_comercial and not comercial_ok(f["licencia"]):
            continue
        hay = " ".join([f["nombre"], " ".join(f["tags"]), f.get("estilo", ""), f.get("nota", "")]).lower()
        puntos = sum(1 for w in palabras if w in hay)
        if palabras and not puntos:
            continue
        res.append((puntos, len(f["proyectos"]), f))
    res.sort(key=lambda t: (-t[0], -t[1]))
    return [f for *_, f in res]


def carpeta(cfg, f: dict) -> Path:
    return raiz(cfg) / f["tipo"] / f["id"]


def usar(cfg, ident: str, proyecto: str, dest: Path) -> list[Path]:
    filas = cargar(cfg)
    f = next((x for x in filas if x["id"] == ident), None)
    if not f:
        raise KeyError(f"No hay ningún asset {ident} en la biblioteca")
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for a in f["archivos"]:
        src = carpeta(cfg, f) / a
        d = dest / a
        if src.is_dir():
            shutil.copytree(src, d, dirs_exist_ok=True)
        else:
            shutil.copy2(src, d)
        out.append(d)
    if proyecto and proyecto not in f["proyectos"]:
        f["proyectos"].append(proyecto)
        _guardar(cfg, filas)
    return out


def creditos_md(cfg, proyecto: str) -> str:
    usados = [f for f in cargar(cfg) if proyecto in f["proyectos"]]
    lin = [f"# Créditos de assets — {proyecto}", ""]
    con = [f for f in usados if norm_licencia(f["licencia"]) in CON_CREDITO]
    resto = [f for f in usados if f not in con]
    if con:
        lin += ["## Requieren atribución", ""]
        for f in con:
            lin.append(f"- **{f['nombre']}** de {f['autor'] or 'autor desconocido'} — {f['licencia']}"
                       + (f" — {f['url']}" if f["url"] else ""))
        lin.append("")
    if resto:
        lin += ["## Otros (sin atribución obligatoria, se agradecen)", ""]
        for f in resto:
            quien = f" de {f['autor']}" if f["autor"] else ""
            lin.append(f"- {f['nombre']}{quien} — {f['origen']} ({f['licencia']})")
    malas = [f for f in usados if not comercial_ok(f["licencia"])]
    if malas:
        lin += ["", "## ⚠️ No valen para vender", ""] + [f"- {f['nombre']} ({f['licencia']})" for f in malas]
    return "\n".join(lin) + "\n"


# ------------------------------------------------------------------ Poly Haven (CC0)
def _ph(ruta: str, base: str = POLYHAVEN):
    req = urllib.request.Request(base + ruta, headers={"User-Agent": "sparkloom-biblioteca"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def polyhaven_buscar(texto: str, tipo: str = "models", base: str = POLYHAVEN, limite: int = 12) -> list[dict]:
    """tipo: models, textures o hdris."""
    datos = _ph(f"/assets?t={urllib.parse.quote(tipo)}", base)
    palabras = [w for w in re.split(r"\W+", texto.lower()) if w]
    res = []
    for ident, info in datos.items():
        hay = " ".join([ident, info.get("name", ""), " ".join(info.get("tags", [])),
                        " ".join(info.get("categories", []))]).lower()
        p = sum(1 for w in palabras if w in hay)
        if p or not palabras:
            res.append((p, info.get("download_count", 0), {"id": ident, "nombre": info.get("name", ident),
                                                           "tags": info.get("tags", []),
                                                           "autores": list((info.get("authors") or {}).keys()),
                                                           "miniatura": info.get("thumbnail_url")}))
    res.sort(key=lambda t: (-t[0], -t[1]))
    return [r for *_, r in res[:limite]]


def _bajar(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "sparkloom-biblioteca"})
    with urllib.request.urlopen(req, timeout=300) as r:
        dest.write_bytes(r.read())


def polyhaven_importar(cfg, ident: str, tipo: str = "models", resolucion: str = "1k",
                       base: str = POLYHAVEN, tmp: Path | None = None, proyecto: str = "") -> dict:
    info = _ph(f"/info/{ident}", base)
    files = _ph(f"/files/{ident}", base)
    tmp = tmp or (raiz(cfg) / "_descargas" / ident)
    bajados = []
    if tipo == "hdris":
        u = files["hdri"][resolucion]["hdr"]["url"]
        _bajar(u, tmp / Path(u).name)
        bajados.append(tmp / Path(u).name)
        btipo = "hdri"
    elif tipo == "models":
        g = files["gltf"][resolucion]["gltf"]
        _bajar(g["url"], tmp / Path(g["url"]).name)
        for rel, inc in (g.get("include") or {}).items():
            _bajar(inc["url"], tmp / rel)
        bajados.append(tmp)
        btipo = "modelo3d"
    else:
        for mapa, porres in files.items():
            if isinstance(porres, dict) and resolucion in porres:
                fmt = porres[resolucion].get("png") or porres[resolucion].get("jpg")
                if fmt and fmt.get("url"):
                    _bajar(fmt["url"], tmp / f"{ident}_{mapa}{Path(fmt['url']).suffix}")
        bajados.append(tmp)
        btipo = "textura"
    fila = añadir(cfg, bajados, nombre=info.get("name", ident), tipo=btipo, licencia="CC0", origen="polyhaven",
                  autor=", ".join((info.get("authors") or {}).keys()), url=f"https://polyhaven.com/a/{ident}",
                  tags=list(info.get("tags", [])) + list(info.get("categories", [])), proyecto=proyecto)
    shutil.rmtree(tmp, ignore_errors=True)
    return fila
