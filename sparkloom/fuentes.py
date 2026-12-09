"""Bibliotecas gratis de fuera para la regla de "buscar antes de crear".

- ambientCG: CC0, materiales PBR, HDRIs y modelos. API pública, sin clave.
- Poly Pizza: modelos low poly CC0 y CC-BY. Clave gratis en POLYPIZZA_API_KEY (3.000 peticiones al mes).
  Sus condiciones solo piden pagar el uso comercial de la API a quien gana más de 50.000 $ al año.
- Freesound: efectos de sonido. Solo CC0 y CC BY (las NC no sirven para vender). Clave gratis en
  FREESOUND_API_KEY. Se baja la previsualización de calidad alta (el original pide OAuth2).
- Paquetes CC0 (Kenney, Quaternius, KayKit...): sin API; se cataloga el zip o la carpeta una vez.

Todo lo importado pasa por biblioteca.añadir() con su origen, autor, URL y licencia.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from PIL import Image

from . import biblioteca

AMBIENTCG = "https://ambientcg.com/api/v2"
POLYPIZZA = "https://api.poly.pizza/v1"
FREESOUND = "https://freesound.org/apiv2"
SKETCHFAB = "https://api.sketchfab.com/v3"
CLAVES = {"polypizza": "POLYPIZZA_API_KEY", "freesound": "FREESOUND_API_KEY", "sketchfab": "SKETCHFAB_API_TOKEN"}


class FuenteError(RuntimeError):
    pass


def _clave(fuente: str) -> str:
    k = os.environ.get(CLAVES[fuente], "").strip()
    if not k:
        raise FuenteError(f"Falta la clave gratis de {fuente}: crea una en su web y en PowerShell "
                          f"`setx {CLAVES[fuente]} \"tu-clave\"`, luego abre una terminal nueva.")
    return k


def _get(url: str, headers: dict | None = None, crudo: bool = False):
    req = urllib.request.Request(url, headers={"User-Agent": "sparkloom-biblioteca", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        raise FuenteError(f"{url.split('?')[0]} respondió {e.code}: {e.read()[:300]!r}")
    except urllib.error.URLError as e:
        raise FuenteError(f"No puedo conectar con {url.split('/')[2]}: {e.reason}")
    return data if crudo else json.loads(data)


def _bajar(url: str, dest: Path, headers: dict | None = None) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(_get(url, headers, crudo=True))
    return dest


def _tmp(cfg, nombre: str) -> Path:
    d = biblioteca.raiz(cfg) / "_descargas" / nombre
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    return d


# ------------------------------------------------------------------ ambientCG
_ACG_TIPO = {"textura": "Material", "hdri": "HDRI", "modelo3d": "3DModel", "decal": "Decal"}


def ambientcg_buscar(texto: str, tipo: str = "textura", limite: int = 12, base: str = AMBIENTCG) -> list[dict]:
    q = urllib.parse.urlencode({"q": texto, "type": _ACG_TIPO.get(tipo, tipo), "limit": limite,
                                "sort": "Popular", "include": "tagData,imageData"})
    d = _get(f"{base}/full_json?{q}")
    out = []
    for a in d.get("foundAssets", []):
        out.append({"id": a["assetId"], "nombre": a.get("displayName", a["assetId"]),
                    "tags": a.get("tags", []), "licencia": "CC0", "fuente": "ambientcg",
                    "miniatura": (a.get("previewImage") or {}).get("256-PNG")})
    return out


def resolucion_ambientcg(r: str) -> str:
    """"2k", "2K", "2K-JPG" -> la etiqueta de descarga de ambientCG ("2K-PNG" si no dice formato)."""
    r = (r or "1K").strip().upper()
    return r if "-" in r else f"{r}-PNG"


def ambientcg_importar(cfg, ident: str, resolucion: str = "1K-PNG", base: str = AMBIENTCG, proyecto: str = "") -> dict:
    q = urllib.parse.urlencode({"id": ident, "include": "downloadData,tagData"})
    d = _get(f"{base}/full_json?{q}")
    if not d.get("foundAssets"):
        raise FuenteError(f"ambientCG no tiene {ident}")
    a = d["foundAssets"][0]
    descargas = [x for f in (a.get("downloadFolders") or {}).values()
                 for c in (f.get("downloadFiletypeCategories") or {}).values() for x in c.get("downloads", [])]
    if not descargas:
        raise FuenteError(f"{ident} no trae descargas")
    resolucion = resolucion_ambientcg(resolucion)
    elegido = next((x for x in descargas if x.get("attribute") == resolucion), None)
    if elegido is None:
        hay = sorted({x.get("attribute") for x in descargas if x.get("attribute")})
        raise FuenteError(f"{ident} no tiene {resolucion}; hay: {', '.join(hay)}")
    tmp = _tmp(cfg, ident)
    url = elegido.get("fullDownloadPath") or elegido.get("downloadLink")
    arch = _bajar(url, tmp / (elegido.get("fileName") or f"{ident}.zip"))
    if arch.suffix.lower() == ".zip":
        with zipfile.ZipFile(arch) as z:
            z.extractall(tmp / ident)
        arch.unlink()
    tipo = {"Material": "textura", "HDRI": "hdri", "3DModel": "modelo3d", "Decal": "textura"}.get(a.get("dataType"), "textura")
    fila = biblioteca.añadir(cfg, [p for p in tmp.iterdir()], nombre=a.get("displayName", ident), tipo=tipo,
                             licencia="CC0", origen="ambientcg", autor="ambientCG",
                             url=f"https://ambientcg.com/view?id={ident}", tags=a.get("tags", []), proyecto=proyecto,
                             nota=f"resolución {elegido.get('attribute')}")
    shutil.rmtree(tmp, ignore_errors=True)
    return fila


# ------------------------------------------------------------------ Poly Pizza
def _licencia_pp(txt: str) -> str:
    t = (txt or "").upper()
    if "CC0" in t or "PUBLIC" in t:
        return "CC0"
    if "NC" in t:
        return "CC-BY-NC"
    if "BY" in t:
        return "CC-BY-4.0" if "4" in t else "CC-BY"
    return t or "DESCONOCIDA"


def polypizza_buscar(texto: str, limite: int = 12, animado: bool | None = None, max_tris: int | None = None,
                     base: str = POLYPIZZA) -> list[dict]:
    params = {"limit": limite}
    if animado is not None:
        params["animated"] = str(animado).lower()
    if max_tris:
        params["tricount"] = f"0-{max_tris}"
    d = _get(f"{base}/search/{urllib.parse.quote(texto)}?{urllib.parse.urlencode(params)}",
             {"X-Auth-Token": _clave("polypizza")})
    out = []
    for m in d.get("results", d if isinstance(d, list) else []):
        out.append({"id": m["ID"], "nombre": m.get("Title"), "autor": (m.get("Creator") or {}).get("Username"),
                    "licencia": _licencia_pp(m.get("Licence")), "tris": m.get("TriangleCount"),
                    "animado": m.get("Animated"), "tags": m.get("Tags", []), "fuente": "polypizza",
                    "miniatura": m.get("Thumbnail"),
                    "comercial": biblioteca.comercial_ok(_licencia_pp(m.get("Licence")))})
    return out


def polypizza_importar(cfg, ident: str, base: str = POLYPIZZA, proyecto: str = "") -> dict:
    h = {"X-Auth-Token": _clave("polypizza")}
    m = _get(f"{base}/model/{urllib.parse.quote(ident)}", h)
    lic = _licencia_pp(m.get("Licence"))
    tmp = _tmp(cfg, ident)
    archivos = [_bajar(m["Download"], tmp / f"{re.sub(r'[^A-Za-z0-9_-]+', '_', m.get('Title', ident))}.glb")]
    if m.get("Thumbnail"):
        archivos.append(_bajar(m["Thumbnail"], tmp / "miniatura.jpg"))
    cre = m.get("Creator") or {}
    fila = biblioteca.añadir(cfg, archivos, nombre=m.get("Title", ident), tipo="modelo3d", licencia=lic,
                             origen="polypizza", autor=cre.get("Username", ""),
                             url=f"https://poly.pizza/m/{ident}", tags=m.get("Tags", []), proyecto=proyecto,
                             nota=f"{m.get('TriangleCount')} triángulos" + (", animado" if m.get("Animated") else ""))
    shutil.rmtree(tmp, ignore_errors=True)
    return fila


# ------------------------------------------------------------------ Sketchfab
# Solo CC0 y CC-BY: las "NonCommercial" no dejan vender, las "NoDerivs" no dejan adaptar el modelo (y siempre se
# adapta al estilo del juego), las "ShareAlike" obligarían a repartir el modelo cambiado con la misma licencia, y
# "Standard"/"Editorial" son de la tienda de Sketchfab.
_SF_LIC = {"cc0": "CC0", "by": "CC-BY-4.0"}
_SF_LABEL = {"CC0 Public Domain": "CC0", "CC Attribution": "CC-BY-4.0"}


def _sf_miniatura(m: dict) -> str | None:
    imgs = sorted((m.get("thumbnails") or {}).get("images", []), key=lambda i: abs(i.get("width", 0) - 256))
    return imgs[0]["url"] if imgs else None


def sketchfab_buscar(texto: str, limite: int = 12, max_tris: int | None = None, base: str = SKETCHFAB) -> list[dict]:
    """Modelos descargables de Sketchfab con licencia que deja vender y adaptar (CC0, CC-BY). Buscar no pide token."""
    out = []
    for slug, lic in _SF_LIC.items():
        q = {"type": "models", "q": texto, "downloadable": "true", "license": slug, "count": limite}
        if max_tris:
            q["max_face_count"] = max_tris
        for m in _get(f"{base}/search?{urllib.parse.urlencode(q)}").get("results", []):
            if _SF_LABEL.get((m.get("license") or {}).get("label")) != lic:   # por si el filtro de la API cambia
                continue
            out.append({"id": m["uid"], "nombre": m.get("name"), "autor": (m.get("user") or {}).get("username"),
                        "licencia": lic, "tris": m.get("faceCount"), "animado": bool(m.get("animationCount")),
                        "likes": m.get("likeCount", 0), "url": m.get("viewerUrl"), "fuente": "sketchfab",
                        "miniatura": _sf_miniatura(m), "comercial": True})
    out.sort(key=lambda x: -x["likes"])
    return out[:limite]


def sketchfab_importar(cfg, ident: str, base: str = SKETCHFAB, proyecto: str = "") -> dict:
    m = _get(f"{base}/models/{urllib.parse.quote(ident)}")
    lic = _SF_LABEL.get((m.get("license") or {}).get("label"))
    if not lic:
        raise FuenteError(f"{m.get('name', ident)} tiene licencia {(m.get('license') or {}).get('label')!r}: "
                          "solo se importan CC0 y CC-BY (vender y adaptar)")
    d = _get(f"{base}/models/{urllib.parse.quote(ident)}/download", {"Authorization": f"Token {_clave('sketchfab')}"})
    tmp = _tmp(cfg, ident)
    nombre = re.sub(r"[^A-Za-z0-9_-]+", "_", m.get("name", ident)).strip("_") or ident
    if (d.get("glb") or {}).get("url"):
        archivos = [_bajar(d["glb"]["url"], tmp / f"{nombre}.glb")]
    elif (d.get("gltf") or {}).get("url"):
        z = _bajar(d["gltf"]["url"], tmp / f"{nombre}.zip")
        with zipfile.ZipFile(z) as zf:
            zf.extractall(tmp / nombre)
        z.unlink()
        archivos = [tmp / nombre]
    else:
        raise FuenteError(f"Sketchfab no da glb ni gltf para {ident}")
    if _sf_miniatura(m):
        archivos.append(_bajar(_sf_miniatura(m), tmp / "miniatura.jpg"))
    autor = (m.get("user") or {}).get("username", "")
    fila = biblioteca.añadir(cfg, archivos, nombre=m.get("name", ident), tipo="modelo3d", licencia=lic,
                             origen="sketchfab", autor=autor, url=m.get("viewerUrl") or f"https://sketchfab.com/3d-models/{ident}",
                             tags=[t.get("name") for t in m.get("tags", []) if isinstance(t, dict)], proyecto=proyecto,
                             nota=f"{m.get('faceCount')} caras")
    shutil.rmtree(tmp, ignore_errors=True)
    return fila


# ------------------------------------------------------------------ Freesound
_FS_LIC = {"Creative Commons 0": "CC0", "Attribution": "CC-BY-4.0", "Attribution NonCommercial": "CC-BY-NC"}


def _lic_fs(url_o_nombre: str) -> str:
    t = url_o_nombre or ""
    if t in _FS_LIC:
        return _FS_LIC[t]
    if "publicdomain/zero" in t:
        return "CC0"
    if "/by-nc" in t:
        return "CC-BY-NC"
    if "/by/" in t:
        return "CC-BY-4.0" if "4.0" in t else "CC-BY-3.0"
    return "DESCONOCIDA"


def freesound_buscar(texto: str, limite: int = 15, max_segundos: float | None = None, solo_cc0: bool = False,
                     base: str = FREESOUND) -> list[dict]:
    filtro = 'license:"Creative Commons 0"' if solo_cc0 else '(license:"Creative Commons 0" OR license:"Attribution")'
    if max_segundos:
        filtro += f" duration:[0 TO {max_segundos}]"
    q = urllib.parse.urlencode({"query": texto, "filter": filtro, "page_size": min(limite, 150),
                                "fields": "id,name,username,license,duration,previews,url,tags",
                                "sort": "score", "token": _clave("freesound")})
    d = _get(f"{base}/search/?{q}")
    return [{"id": s["id"], "nombre": s["name"], "autor": s["username"], "licencia": _lic_fs(s["license"]),
             "segundos": round(s.get("duration", 0), 2), "url": s.get("url"), "tags": s.get("tags", [])[:8],
             "fuente": "freesound"} for s in d.get("results", [])]


def freesound_importar(cfg, ident: int | str, base: str = FREESOUND, proyecto: str = "") -> dict:
    s = _get(f"{base}/sounds/{ident}/?{urllib.parse.urlencode({'token': _clave('freesound'), 'fields': 'id,name,username,license,duration,previews,url,tags'})}")
    lic = _lic_fs(s["license"])
    if not biblioteca.comercial_ok(lic):
        raise FuenteError(f"{s['name']} es {lic}: no vale para vender; no lo importo")
    prev = s["previews"]
    url = prev.get("preview-hq-ogg") or prev.get("preview-hq-mp3")
    tmp = _tmp(cfg, f"fs{ident}")
    ext = Path(urllib.parse.urlparse(url).path).suffix or ".ogg"
    a = _bajar(url, tmp / f"{re.sub(r'[^A-Za-z0-9_-]+', '_', Path(s['name']).stem)[:40]}{ext}")
    fila = biblioteca.añadir(cfg, [a], nombre=s["name"], tipo="sonido", licencia=lic, origen="freesound",
                             autor=s["username"], url=s.get("url", ""), tags=s.get("tags", []), proyecto=proyecto,
                             nota=f"{round(s.get('duration', 0), 2)} s, previsualización HQ")
    shutil.rmtree(tmp, ignore_errors=True)
    return fila


# ------------------------------------------------------------------ paquetes CC0
_TIPOS_EXT = {".glb": "modelo3d", ".gltf": "modelo3d", ".fbx": "modelo3d", ".obj": "modelo3d", ".blend": "modelo3d",
              ".ogg": "sonido", ".wav": "sonido", ".mp3": "sonido", ".png": "sprite", ".hdr": "hdri", ".exr": "hdri"}


def importar_paquete(cfg, ruta: Path, *, autor: str, licencia: str = "CC0", url: str = "", estilo: str = "",
                     tipos: tuple[str, ...] = ("modelo3d", "sonido"), formato_preferido: str = ".glb") -> dict:
    """Cataloga un paquete (zip o carpeta) archivo por archivo. Por defecto solo modelos y sonidos:
    los PNG de un paquete suelen ser texturas u hojas, mejor añadirlos a mano con su tipo."""
    tmp = None
    if ruta.suffix.lower() == ".zip":
        tmp = _tmp(cfg, ruta.stem)
        with zipfile.ZipFile(ruta) as z:
            z.extractall(tmp)
        base = tmp
    else:
        base = ruta
    paquete = ruta.stem
    vistos: dict[str, Path] = {}
    for f in sorted(base.rglob("*")):
        t = _TIPOS_EXT.get(f.suffix.lower())
        if not f.is_file() or t not in tipos:
            continue
        clave = f"{t}:{f.stem.lower()}"
        # mismo modelo en varios formatos: quédate con el preferido
        if clave in vistos and not (f.suffix.lower() == formato_preferido and vistos[clave].suffix.lower() != formato_preferido):
            continue
        vistos[clave] = f
    añadidos = []
    for clave, f in vistos.items():
        t = clave.split(":")[0]
        archivos = [f.parent] if f.suffix.lower() == ".gltf" else [f]
        tags = [p.lower() for p in f.relative_to(base).parts[:-1]] + re.split(r"[_\-\s]+", f.stem.lower())
        fila = biblioteca.añadir(cfg, archivos, nombre=f"{f.stem} ({paquete})", tipo=t, licencia=licencia,
                                 origen=f"paquete:{paquete}", autor=autor, url=url, tags=[x for x in tags if x],
                                 estilo=estilo)
        añadidos.append(fila["id"])
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"paquete": paquete, "añadidos": len(añadidos), "ids": añadidos[:20]}


# ------------------------------------------------------------------ todo junto
def lamina_resultados(res: dict, carpeta: Path) -> dict:
    """Descarga las miniaturas de una búsqueda web y monta una lámina numerada (n: fuente id) para elegir viendo.
    Devuelve la lámina y qué es cada número; lo que no trae miniatura (sonidos) se queda fuera."""
    from . import pixel
    if carpeta.exists():
        shutil.rmtree(carpeta)
    carpeta.mkdir(parents=True)
    fotos, numeros = [], {}
    for fuente, lista in res.items():
        if not isinstance(lista, list):
            continue
        for x in lista:
            if not x.get("miniatura"):
                continue
            n = len(fotos)
            dest = carpeta / f"{n:02d}_{fuente}_{re.sub(r'[^A-Za-z0-9_-]+', '_', str(x['id']))}.png"
            try:
                crudo = carpeta / "_crudo"
                _bajar(x["miniatura"], crudo)
                Image.open(crudo).convert("RGBA").save(dest)
                crudo.unlink()
            except Exception:  # noqa: BLE001 — una miniatura que falla no para la lámina
                continue
            fotos.append(dest)
            numeros[n] = {"fuente": fuente, "id": x["id"], "nombre": x.get("nombre"), "licencia": x.get("licencia")}
    if not fotos:
        return {"lamina": None, "numeros": {}, "nota": "ningún resultado trae miniatura"}
    lam = pixel.contact_sheet(fotos, carpeta / "lamina.png", cols=4, cell=256, checker=False)
    return {"lamina": str(lam), "numeros": numeros,
            "siguiente": "mira la lámina con Read; importa la elegida con biblioteca importar <id> --fuente <fuente>"}


def buscar_web(texto: str, tipo: str = "modelo3d", limite: int = 6) -> dict:
    """Busca en todas las fuentes que sirven para ese tipo, con las claves que haya puestas."""
    res: dict = {}
    fuentes = {"modelo3d": ["polyhaven", "polypizza", "sketchfab", "ambientcg"], "textura": ["ambientcg", "polyhaven"],
               "hdri": ["polyhaven", "ambientcg"], "sonido": ["freesound"]}.get(tipo, [])
    for f in fuentes:
        try:
            if f == "polyhaven":
                t = {"modelo3d": "models", "textura": "textures", "hdri": "hdris"}[tipo]
                res[f] = [{**x, "licencia": "CC0"} for x in biblioteca.polyhaven_buscar(texto, t, limite=limite)]
            elif f == "ambientcg":
                res[f] = ambientcg_buscar(texto, tipo, limite)
            elif f == "polypizza":
                res[f] = polypizza_buscar(texto, limite)
            elif f == "sketchfab":
                res[f] = sketchfab_buscar(texto, limite)
            elif f == "freesound":
                res[f] = freesound_buscar(texto, limite)
        except FuenteError as e:
            res[f] = {"error": str(e)}
        except Exception as e:  # noqa: BLE001
            res[f] = {"error": f"{type(e).__name__}: {e}"}
    return res
