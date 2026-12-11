"""Servicios de pago con API: Meshy (3D), PixelLab (pixel art) y ElevenLabs (audio).

Reglas que cumple todo este módulo:
- Las claves salen solo de variables de entorno (MESHY_API_KEY, PIXELLAB_API_KEY,
  ELEVENLABS_API_KEY). Nunca se guardan en el repo ni se imprimen.
- Nada que gaste créditos se lanza sin aprobación: `--si` en la orden (Claude solo lo pone
  después de que el usuario diga que sí) o SPARKLOOM_SI=1. Sin eso, se para y dice qué costaría.
- Cada gasto queda apuntado en registro/gastos.jsonl (gitignored) con servicio, acción y coste.
- No se envía ningún dato personal: solo prompts, imágenes y parámetros.
"""
from __future__ import annotations

import base64
import io
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .config import REPO, checkout_principal

# Un solo registro para todas las sesiones: en un worktree, el del checkout principal (ahí escribe también el hook
# de gasto por MCP).
REGISTRO = checkout_principal(REPO) / "registro"

SERVICIOS = {
    "meshy": {"env": "MESHY_API_KEY", "url": "https://api.meshy.ai/openapi/v2", "auth": "bearer"},
    "pixellab": {"env": "PIXELLAB_API_KEY", "url": "https://api.pixellab.ai/v1", "auth": "bearer",
                 "url_v2": "https://api.pixellab.ai/v2"},
    "elevenlabs": {"env": "ELEVENLABS_API_KEY", "url": "https://api.elevenlabs.io", "auth": "xi"},
    "gemini": {"env": "GEMINI_API_KEY", "url": "https://generativelanguage.googleapis.com/v1beta", "auth": "goog"},
}


class PagoError(RuntimeError):
    pass


class SinAprobacion(SystemExit):
    pass


# ------------------------------------------------------------------ utilidades
def clave(servicio: str) -> str:
    env = SERVICIOS[servicio]["env"]
    k = os.environ.get(env, "").strip()
    if not k:
        raise PagoError(f"Falta la clave de {servicio}: define la variable de entorno {env} en tu PC "
                        f"(PowerShell: setx {env} \"tu-clave\") y abre una terminal nueva.")
    return k


def configurado(servicio: str) -> bool:
    return bool(os.environ.get(SERVICIOS[servicio]["env"], "").strip())


def base_url(cfg, servicio: str, v2: bool = False) -> str:
    key = "url_v2" if v2 else "url"
    over = cfg.get("pago", servicio, key) if cfg is not None else None
    return (over or SERVICIOS[servicio][key]).rstrip("/")


def aprobar(servicio: str, accion: str, coste: str, si: bool = False) -> None:
    """Para antes de gastar si nadie ha dicho que sí."""
    if si or os.environ.get("SPARKLOOM_SI") == "1":
        return
    msg = f"{servicio}: {accion} gastará {coste}."
    if sys.stdin is not None and sys.stdin.isatty():
        r = input(msg + " ¿Seguimos? [s/N] ").strip().lower()
        if r in ("s", "si", "sí", "y", "yes"):
            return
        raise SinAprobacion("Cancelado: no se ha gastado nada.")
    raise SinAprobacion(f"{msg} No se ha lanzado. Pide permiso al usuario y repite la orden con --si.")


def apuntar_gasto(servicio: str, accion: str, coste, detalle: dict | None = None) -> None:
    REGISTRO.mkdir(exist_ok=True)
    fila = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "servicio": servicio, "accion": accion,
            "coste": coste, **(detalle or {})}
    with open(REGISTRO / "gastos.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(fila, ensure_ascii=False) + "\n")


def coste_pixellab(res: dict) -> dict:
    """`usage` de PixelLab: USD con saldo de créditos, generaciones con suscripción."""
    u = res.get("usage") or {}
    if not isinstance(u, dict) or not u:
        return {"coste": None}
    if u.get("generations") is not None or u.get("type") == "generations":
        return {"coste": u.get("generations", u.get("amount")), "unidad": "generaciones", "usage": u}
    return {"coste": u.get("usd"), "unidad": "USD", "usage": u}


def coste_eleven(cabeceras: dict) -> dict:
    """ElevenLabs dice lo que ha costado en la cabecera `character-cost`."""
    h = {k.lower(): v for k, v in (cabeceras or {}).items()}
    try:
        return {"coste": int(h["character-cost"]), "unidad": "créditos"}
    except (KeyError, ValueError, TypeError):
        return {"coste": None}


def gastos(desde: str | None = None) -> list[dict]:
    f = REGISTRO / "gastos.jsonl"
    if not f.is_file():
        return []
    filas = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [g for g in filas if not desde or g["t"] >= desde]


def data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if path.suffix.lower() == ".glb":
        mime = "model/gltf-binary"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def b64img(path: Path) -> dict:
    return {"type": "base64", "base64": base64.b64encode(path.read_bytes()).decode(), "format": "png"}


@dataclass
class Http:
    servicio: str
    url: str
    timeout: int = 120

    def _headers(self, extra: dict | None = None) -> dict:
        k = clave(self.servicio)
        auth = SERVICIOS[self.servicio]["auth"]
        h = {"xi-api-key": k} if auth == "xi" else {"x-goog-api-key": k} if auth == "goog" else \
            {"Authorization": f"Bearer {k}"}
        h["User-Agent"] = "sparkloom"
        return {**h, **(extra or {})}

    def pedir(self, metodo: str, ruta: str, cuerpo: dict | None = None, crudo: bool = False):
        data = json.dumps(cuerpo).encode() if cuerpo is not None else None
        h = self._headers({"Content-Type": "application/json"} if data else None)
        req = urllib.request.Request(self.url + ruta, data=data, headers=h, method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                body = r.read()
                if crudo:
                    return body, dict(r.headers)
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            detalle = e.read()[:1500].decode("utf-8", "replace")
            if e.code in (401, 403):
                raise PagoError(f"{self.servicio}: la clave no vale o no tiene permiso ({e.code}). {detalle}")
            if e.code == 402:
                raise PagoError(f"{self.servicio}: sin créditos suficientes. {detalle}")
            raise PagoError(f"{self.servicio} respondió {e.code} en {ruta}: {detalle}")
        except urllib.error.URLError as e:
            raise PagoError(f"No puedo conectar con {self.servicio} ({self.url}): {e.reason}")


def descargar(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "sparkloom"})
    with urllib.request.urlopen(req, timeout=300) as r:
        dest.write_bytes(r.read())
    return dest


def _imagenes(obj) -> list[str]:
    """Saca todas las imágenes base64 de una respuesta, tenga la forma que tenga."""
    out = []
    if isinstance(obj, dict):
        if obj.get("type") == "base64" and isinstance(obj.get("base64"), str):
            return [obj["base64"]]
        for v in obj.values():
            out += _imagenes(v)
    elif isinstance(obj, list):
        for v in obj:
            out += _imagenes(v)
    return out


def _guardar_imgs(res, dest: Path, nombre: str) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    rutas = []
    imgs = _imagenes(res)
    for i, b in enumerate(imgs):
        p = dest / (f"{nombre}.png" if len(imgs) == 1 else f"{nombre}_{i:02d}.png")
        p.write_bytes(base64.b64decode(b.split(",", 1)[1] if b.startswith("data:") else b))
        rutas.append(p)
    return rutas


# ------------------------------------------------------------------ Meshy
class Meshy:
    """3D: imagen→3D, varias vistas→3D, retexturizado, rig y animaciones. Créditos de tu plan."""

    def __init__(self, cfg=None, espera: float = 5.0):
        self.http = Http("meshy", base_url(cfg, "meshy"))
        self.espera = espera
        self.cfg = cfg

    def saldo(self) -> dict:
        return self.http.pedir("GET", "/balance")

    def _crear(self, ruta: str, cuerpo: dict) -> str:
        res = self.http.pedir("POST", ruta, cuerpo)
        tid = res.get("result") or res.get("id")
        if not tid:
            raise PagoError(f"Meshy no devolvió id de tarea: {res}")
        return tid

    def esperar(self, tid: str, max_s: int = 1800) -> dict:
        t0 = time.time()
        while True:
            t = self.http.pedir("GET", f"/tasks/{tid}")
            st = t.get("status")
            if st == "SUCCEEDED":
                return t
            if st in ("FAILED", "CANCELED"):
                err = t.get("task_error") or {}
                raise PagoError(f"Meshy: la tarea {tid} acabó en {st}: {err.get('message') or err}")
            if time.time() - t0 > max_s:
                raise PagoError(f"Meshy: la tarea {tid} sigue en {st} tras {max_s}s")
            time.sleep(self.espera)

    def imagen_a_3d(self, imagenes: list[Path], *, textura: bool = True, pbr: bool = True,
                    poligonos: int | None = None, pose: str | None = None, modelo: str | None = None,
                    textura_modelo: str = "meshy-7", low_poly: bool = False, topologia: str | None = None,
                    ultra: str | None = None, textura_res: str | None = None, realce: bool = True) -> str:
        """topologia: None = malla densa (Meshy 7.5); "quad"/"triangle" = smart topology, malla limpia
        para juego sin retopología (meshy-t3-preview / meshy-t2.5). ultra: "2k"/"4k" de geometría."""
        cuerpo: dict = {"should_texture": textura, "target_formats": ["glb"]}
        if topologia:
            if topologia == "quad":   # el GLB siempre va triangulado: los quads solo llegan en FBX
                cuerpo["target_formats"] = ["glb", "fbx"]
            cuerpo.update(topology=topologia,   # la API v2 elige smart topology solo con ai_model
                          ai_model=modelo or ("meshy-t3-preview" if topologia == "quad" else "meshy-t2.5"))
            if poligonos:
                cuerpo["target_polycount"] = poligonos
        else:
            cuerpo["ai_model"] = modelo or "latest"
            if poligonos:
                cuerpo.update(should_remesh=True, target_polycount=poligonos)
            if ultra:
                cuerpo["geometry_resolution"] = ultra
            if not realce:   # respeta la imagen tal cual (no vale con smart topology)
                cuerpo["image_enhancement"] = False
        if textura:
            cuerpo["texture_model"] = textura_modelo
            cuerpo["enable_pbr"] = pbr and textura_modelo != "meshy-n1"
            if textura_res:
                cuerpo["texture_resolution"] = textura_res
        if pose:
            cuerpo["pose_mode"] = pose
        if low_poly:
            cuerpo["add_low_poly"] = True
        if len(imagenes) == 1:
            cuerpo["image_url"] = data_uri(imagenes[0])
            return self._crear("/image-to-3d", cuerpo)
        cuerpo["image_urls"] = [data_uri(p) for p in imagenes[:4]]
        return self._crear("/multi-image-to-3d", cuerpo)

    def retexturizar(self, modelo_glb: Path, *, prompt: str | None = None, imagen: Path | None = None,
                     textura_modelo: str = "meshy-7", pbr: bool = True) -> str:
        cuerpo = {"model_url": data_uri(modelo_glb), "texture_model": textura_modelo,
                  "enable_pbr": pbr and textura_modelo != "meshy-n1", "uv_mode": "preserve"}
        if imagen:
            cuerpo["texture_image_url"] = data_uri(imagen)
        elif prompt:
            cuerpo["texture_prompt"] = prompt[:800]
        return self._crear("/retexture", cuerpo)

    ESQUELETOS = ("meshyrig", "mixamo", "ue5_mannequin", "unity_humanoid", "blender_rigify_basic_human",
                  "max_biped", "maya_human_ik", "cc5_hd_neutral_base", "daz_genesis9")

    def rig(self, modelo_glb: Path | None = None, tarea: str | None = None, *, altura: float = 0,
            tipo: str = "biped", esqueleto: str | None = None) -> str:
        """esqueleto: skeleton_template de Meshy (solo bípedos). Sin él decide Meshy; si Meshy rechaza su plantilla
        (p. ej. mixamo con una malla quad de T3, que solo admite meshyrig), se repite con la que pide: un 400 no
        crea tarea ni cobra."""
        cuerpo: dict = {"animation_type": tipo}
        if tarea:
            cuerpo["input_task_id"] = tarea
        else:
            cuerpo["model_url"] = data_uri(modelo_glb)
        if altura:
            cuerpo["height_meters"] = altura
        if esqueleto and tipo == "biped":
            cuerpo["skeleton_template"] = esqueleto
        try:
            return self._crear("/rigging", cuerpo)
        except PagoError as e:
            if esqueleto or tipo != "biped" or "input_task_unsupported" not in str(e) or "meshyrig" not in str(e):
                raise
            print("Meshy: esa malla solo se riggea con el esqueleto meshyrig; repito con él.", file=sys.stderr)
            return self._crear("/rigging", {**cuerpo, "skeleton_template": "meshyrig"})

    def animar(self, rig_tarea: str, acciones: list[int], movimiento: str | None = None) -> str:
        """Acciones de la librería de Meshy (1-10 en un archivo) o un movimiento generado con texto (movimiento:
        id de la tarea de text-to-motion; solo bípedos y en los 3 días siguientes)."""
        cuerpo: dict = {"rig_task_id": rig_tarea}
        if movimiento:
            cuerpo["motion_task_id"] = movimiento
        else:
            cuerpo["action_ids" if len(acciones) > 1 else "action_id"] = acciones if len(acciones) > 1 else acciones[0]
        return self._crear("/animations", cuerpo)

    def movimiento(self, prompt: str, duracion: float = 3.0, modo: str = "prime") -> str:
        """Movimiento nuevo desde texto (text-to-motion): un clip de esqueleto de 2 a 10 s, para cuando la librería
        de acciones no tiene lo que hace falta. prime devuelve FBX; swift, BVH."""
        duracion = min(10.0, max(2.0, round(duracion * 2) / 2))
        return self._crear("/text-to-motion", {"prompt": prompt[:400], "mode": modo, "duration": duracion})

    def bajar(self, tarea: dict, dest: Path, nombre: str) -> list[Path]:
        """Baja todos los .glb/.fbx/.png que devuelva la tarea (los enlaces caducan)."""
        out = []

        def recorre(o, pref):
            if isinstance(o, dict):
                for k, v in o.items():
                    recorre(v, f"{pref}_{k}" if pref else k)
            elif isinstance(o, str) and o.startswith("http"):
                ext = Path(o.split("?")[0]).suffix or ".bin"
                out.append(descargar(o, dest / f"{nombre}_{pref}{ext}"))
        recorre(tarea.get("output") or {}, "")
        return out


# ------------------------------------------------------------------ PixelLab
class PixelLab:
    """Pixel art: imagen, animación desde texto, rotar a otra dirección, inpainting.
    Usa la API v1 documentada en el SDK oficial; los personajes por direcciones (v2) pasan
    por `llamar_v2`, que acepta cualquier endpoint y espera los trabajos en segundo plano."""

    DIRECCIONES = ["south", "south-east", "east", "north-east", "north", "north-west", "west", "south-west"]

    def __init__(self, cfg=None, espera: float = 3.0):
        self.http = Http("pixellab", base_url(cfg, "pixellab"))
        self.http2 = Http("pixellab", base_url(cfg, "pixellab", v2=True))
        self.espera = espera

    def saldo(self) -> dict:
        """v2 trae créditos en USD y la suscripción (generaciones del mes); v1 solo los USD."""
        try:
            return self.http2.pedir("GET", "/balance")
        except PagoError:
            return {"credits": self.http.pedir("GET", "/balance")}

    def imagen(self, descripcion: str, ancho: int, alto: int, dest: Path, nombre: str, *,
               sin_fondo: bool = True, vista: str | None = None, direccion: str | None = None,
               contorno: str | None = None, sombreado: str | None = None, detalle: str | None = None,
               paleta: Path | None = None, semilla: int = 0) -> list[Path]:
        cuerpo = {"description": descripcion, "image_size": {"width": ancho, "height": alto},
                  "no_background": sin_fondo, "view": vista, "direction": direccion, "outline": contorno,
                  "shading": sombreado, "detail": detalle, "seed": semilla,
                  "color_image": b64img(paleta) if paleta else None}
        res = self.http.pedir("POST", "/generate-image-pixflux", cuerpo)
        _gasto_pl("imagen", res, {"nombre": nombre})
        return _guardar_imgs(res.get("image"), dest, nombre)

    def animar(self, referencia: Path, accion: str, descripcion: str, dest: Path, nombre: str, *,
               direccion: str = "south", vista: str = "side", fotogramas: int = 4, lado: int = 64) -> list[Path]:
        cuerpo = {"image_size": {"width": lado, "height": lado}, "description": descripcion, "action": accion,
                  "n_frames": fotogramas, "view": vista, "direction": direccion,
                  "reference_image": b64img(referencia)}
        res = self.http.pedir("POST", "/animate-with-text", cuerpo)
        _gasto_pl("animar", res, {"nombre": nombre})
        return _guardar_imgs(res.get("images"), dest, nombre)

    def rotar(self, imagen: Path, de: str, a: str, dest: Path, nombre: str, lado: int = 64) -> list[Path]:
        cuerpo = {"image_size": {"width": lado, "height": lado}, "from_direction": de, "to_direction": a,
                  "from_image": b64img(imagen)}
        res = self.http.pedir("POST", "/rotate", cuerpo)
        _gasto_pl("rotar", res, {"nombre": nombre})
        return _guardar_imgs(res.get("image"), dest, nombre)

    def inpaint(self, imagen: Path, mascara: Path, descripcion: str, dest: Path, nombre: str,
                lado: int = 64) -> list[Path]:
        cuerpo = {"description": descripcion, "image_size": {"width": lado, "height": lado},
                  "inpainting_image": b64img(imagen), "mask_image": b64img(mascara), "no_background": True}
        res = self.http.pedir("POST", "/inpaint", cuerpo)
        _gasto_pl("inpaint", res, {"nombre": nombre})
        return _guardar_imgs(res.get("image"), dest, nombre)

    # ---------------------------------------------------------------- v2: personajes (modelos buenos)
    def _esperar(self, job: str, max_s: int = 1200) -> dict:
        t0 = time.time()
        while True:
            r = self.http2.pedir("GET", f"/background-jobs/{job}")
            st = str(r.get("status", "")).lower()
            if st == "completed":
                return r
            if st in ("failed", "error", "canceled", "cancelled"):
                lr = r.get("last_response") or {}
                raise PagoError(f"PixelLab: el trabajo {job} acabó en {st}: {lr.get('detail') or lr.get('error') or r}")
            if time.time() - t0 > max_s:
                raise PagoError(f"PixelLab: el trabajo {job} no ha terminado en {max_s}s")
            time.sleep(self.espera)

    def _consumo(self) -> tuple:
        """(cantidad, unidad) del saldo: generaciones con suscripción, si no USD."""
        try:
            b = self.saldo()
        except PagoError:
            return None, None
        sub = b.get("subscription") or {}
        if sub.get("status") == "active":
            return sub.get("generations"), "generaciones"
        return (b.get("credits") or {}).get("usd"), "USD"

    def _apuntar_diferencia(self, accion: str, antes: tuple, detalle: dict) -> None:
        # los trabajos en segundo plano no dicen lo que cuestan: se mide el saldo antes y después
        despues = self._consumo()
        coste = None
        if antes[0] is not None and despues[0] is not None and antes[1] == despues[1]:
            coste = round(antes[0] - despues[0], 4)
        apuntar_gasto("pixellab", accion, coste, {**detalle, "unidad": antes[1]})

    def _zip(self, character_id: str, max_s: int = 600) -> zipfile.ZipFile:
        t0 = time.time()
        while True:
            try:
                body, _ = self.http2.pedir("GET", f"/characters/{character_id}/zip", crudo=True)
                return zipfile.ZipFile(io.BytesIO(body))
            except PagoError as e:
                if " 423 " not in str(e) or time.time() - t0 > max_s:
                    raise
                time.sleep(self.espera)

    def _orden(self, d: str) -> int:
        return self.DIRECCIONES.index(d) if d in self.DIRECCIONES else 99

    def personaje(self, descripcion: str, lado: int, dest: Path, nombre: str, *, modo: str = "v3",
                  vista: str = "low top-down", referencia: Path | None = None, semilla: int | None = None) -> dict:
        """Personaje en 8 direcciones guardado en PixelLab (se puede animar después).
        v3: ~1 + ceil(lado²·8/65536) generaciones. pro: 10-25 generaciones, más calidad."""
        antes = self._consumo()
        cuerpo: dict = {"description": descripcion, "view": vista, "no_background": True}
        if semilla is not None:
            cuerpo["seed"] = semilla
        if modo == "pro":
            cuerpo["image_size"] = {"width": lado, "height": lado}
            if referencia:
                cuerpo.update(method="rotate_character", reference_image=b64img(referencia))
            res = self.http2.pedir("POST", "/create-character-pro", cuerpo)
        elif modo == "v3":
            if referencia:
                cuerpo["reference_image"] = b64img(referencia)
            else:
                cuerpo["image_size"] = {"width": lado, "height": lado}
            res = self.http2.pedir("POST", "/create-character-v3", cuerpo)
        else:
            raise ValueError(f"modo {modo}: usa v3 o pro")
        cid = res["character_id"]
        self._esperar(res["background_job_id"])
        z = self._zip(cid)
        dest.mkdir(parents=True, exist_ok=True)
        rutas = []
        for n in z.namelist():
            if "/rotations/" in "/" + n and n.lower().endswith(".png"):
                f = dest / f"{nombre}_{Path(n).stem}.png"
                f.write_bytes(z.read(n))
                rutas.append(f)
        rutas.sort(key=lambda f: self._orden(f.stem[len(nombre) + 1:]))
        self._apuntar_diferencia(f"personaje-{modo}", antes, {"nombre": nombre, "character_id": cid})
        return {"character_id": cid, "archivos": rutas}

    @staticmethod
    def _animaciones(z: zipfile.ZipFile) -> dict:
        """{(animación, dirección): [frames ordenados]} de un zip de personaje."""
        out: dict = {}
        for n in sorted(z.namelist()):
            partes = n.split("/")
            if "animations" in partes and n.lower().endswith(".png"):
                i = partes.index("animations")
                if len(partes) >= i + 4:
                    out.setdefault((partes[i + 1], partes[i + 2]), []).append(n)
        return out

    def animar_personaje(self, character_id: str, accion: str, dest: Path, nombre: str, *,
                         direcciones: list[str] | None = None, fotogramas: int = 8, modo: str = "v3",
                         plantilla: str | None = None) -> list[Path]:
        """Anima un personaje de PixelLab. v3: ~1 generación por dirección; pixminimax (beta) hasta 40
        fotogramas; `plantilla` usa los movimientos de la web (walking, running, punch...)."""
        antes = self._consumo()
        previas = set(self._animaciones(self._zip(character_id)))
        cuerpo: dict = {"character_id": character_id, "animation_name": nombre, "mode": modo,
                        "directions": direcciones or ["south"]}
        if plantilla:
            cuerpo["template_action"] = plantilla
        else:
            cuerpo.update(action_description=accion, frame_count=fotogramas, keep_first_frame=False)
        res = self.http2.pedir("POST", "/characters/animations", cuerpo)
        for job in res.get("background_job_ids") or []:
            self._esperar(job)
        z = self._zip(character_id)
        nuevas = {k: v for k, v in self._animaciones(z).items() if k not in previas}
        dest.mkdir(parents=True, exist_ok=True)
        rutas = []
        for (_, d), frames in sorted(nuevas.items(), key=lambda kv: self._orden(kv[0][1])):
            for i, n in enumerate(frames):
                f = dest / f"{nombre}_{d}_{i:02d}.png"
                f.write_bytes(z.read(n))
                rutas.append(f)
        if not rutas:
            raise PagoError(f"PixelLab: la animación terminó pero no aparece en el zip del personaje {character_id}")
        self._apuntar_diferencia(f"animar-{modo}", antes, {"nombre": nombre, "character_id": character_id})
        return rutas

    def animar_imagen_v3(self, referencia: Path, accion: str, dest: Path, nombre: str,
                         fotogramas: int = 8) -> list[Path]:
        """Animación v3 desde una imagen suelta (sin personaje guardado)."""
        antes = self._consumo()
        res = self.http2.pedir("POST", "/animate-with-text-v3",
                               {"first_frame": b64img(referencia), "action": accion, "frame_count": fotogramas,
                                "no_background": True})
        r = self._esperar(res["background_job_id"])
        rutas = _guardar_imgs((r.get("last_response") or {}).get("images"), dest, nombre)
        self._apuntar_diferencia("animar-v3-imagen", antes, {"nombre": nombre})
        return rutas

    def llamar_v2(self, endpoint: str, cuerpo: dict, dest: Path, nombre: str, max_s: int = 900) -> list[Path]:
        """Endpoints v2 (create-character-with-8-directions, animate-character...). Si devuelven un
        trabajo en segundo plano, lo espera en /background-jobs/{id} y guarda todas las imágenes."""
        res = self.http2.pedir("POST", "/" + endpoint.lstrip("/"), cuerpo)
        job = res.get("background_job_id") or res.get("job_id") or (res.get("data") or {}).get("background_job_id")
        t0 = time.time()
        while job and not _imagenes(res):
            time.sleep(self.espera)
            res = self.http2.pedir("GET", f"/background-jobs/{job}")
            st = str(res.get("status", "")).lower()
            if st in ("failed", "error", "canceled", "cancelled"):
                raise PagoError(f"PixelLab: el trabajo {job} acabó en {st}: {res.get('error') or res}")
            if time.time() - t0 > max_s:
                raise PagoError(f"PixelLab: el trabajo {job} no ha terminado en {max_s}s")
        _gasto_pl(endpoint, res, {"nombre": nombre})
        rutas = _guardar_imgs(res, dest, nombre)
        (dest / f"{nombre}.json").write_text(json.dumps(_sin_imagenes(res), indent=2, ensure_ascii=False), encoding="utf-8")
        return rutas


def _gasto_pl(accion: str, res: dict, detalle: dict) -> None:
    c = coste_pixellab(res)
    apuntar_gasto("pixellab", accion, c.pop("coste"), {**detalle, **c})


def _sin_imagenes(o):
    if isinstance(o, dict):
        if o.get("type") == "base64":
            return "<imagen>"
        return {k: _sin_imagenes(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_sin_imagenes(v) for v in o]
    return o


# ------------------------------------------------------------------ ElevenLabs
class ElevenLabs:
    """Audio: efectos de sonido, música (Eleven Music) y voces. Gasta créditos de tu plan."""

    def __init__(self, cfg=None):
        self.http = Http("elevenlabs", base_url(cfg, "elevenlabs"), timeout=600)

    def suscripcion(self) -> dict:
        return self.http.pedir("GET", "/v1/user/subscription")

    def efecto(self, texto: str, dest: Path, *, segundos: float | None = None, bucle: bool = False,
               fidelidad: float | None = None) -> Path:
        cuerpo: dict = {"text": texto, "loop": bucle}
        if segundos:
            cuerpo["duration_seconds"] = segundos
        if fidelidad is not None:
            cuerpo["prompt_influence"] = fidelidad
        audio, h = self.http.pedir("POST", "/v1/sound-generation?output_format=mp3_44100_128", cuerpo, crudo=True)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(audio)
        c = coste_eleven(h)
        apuntar_gasto("elevenlabs", "efecto", c.pop("coste"), {"archivo": dest.name, **c})
        return dest

    def musica(self, prompt: str, dest: Path, *, segundos: float = 60, instrumental: bool = True) -> Path:
        cuerpo = {"prompt": prompt, "music_length_ms": int(max(3, min(600, segundos)) * 1000),
                  "force_instrumental": instrumental}
        audio, h = self.http.pedir("POST", "/v1/music?output_format=mp3_44100_128", cuerpo, crudo=True)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(audio)
        c = coste_eleven(h)
        apuntar_gasto("elevenlabs", "musica", c.pop("coste"), {"archivo": dest.name, "segundos": segundos, **c})
        return dest

    def voz(self, texto: str, voz_id: str, dest: Path, *, modelo: str = "eleven_multilingual_v2",
            idioma: str | None = None) -> Path:
        cuerpo = {"text": texto, "model_id": modelo}
        if idioma and modelo not in ("eleven_multilingual_v2", "eleven_monolingual_v1"):
            cuerpo["language_code"] = idioma
        audio, h = self.http.pedir("POST", f"/v1/text-to-speech/{voz_id}?output_format=mp3_44100_128",
                                   cuerpo, crudo=True)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(audio)
        c = coste_eleven(h)
        apuntar_gasto("elevenlabs", "voz", c.pop("coste") or len(texto), {"archivo": dest.name, "unidad": "créditos"})
        return dest

    def voces(self) -> list[dict]:
        return self.http.pedir("GET", "/v1/voices").get("voices", [])

    def creditos_usados(self) -> int | None:
        """Créditos gastados en el periodo (para medir lo que cuesta algo cuando no hay cabecera)."""
        try:
            return int(self.suscripcion().get("character_count"))
        except (PagoError, TypeError, ValueError):
            return None

    def diseñar_voz(self, descripcion: str, dest: Path, nombre: str, *, texto: str | None = None,
                    modelo: str = "eleven_multilingual_ttv_v2") -> list[dict]:
        """Voice Design: 3 voces nuevas desde una descripción. Guarda las muestras y devuelve sus ids
        provisionales (`generated_voice_id`); `crear_voz` guarda la elegida en la cuenta."""
        cuerpo: dict = {"voice_description": descripcion, "model_id": modelo}
        if texto:
            cuerpo["text"] = texto
        else:
            cuerpo["auto_generate_text"] = True
        res = self.http.pedir("POST", "/v1/text-to-voice/design?output_format=mp3_44100_128", cuerpo)
        dest.mkdir(parents=True, exist_ok=True)
        out = []
        for i, p in enumerate(res.get("previews") or [], 1):
            f = dest / f"{nombre}_muestra{i}.mp3"
            f.write_bytes(base64.b64decode(p.get("audio_base_64") or ""))
            out.append({"generated_voice_id": p.get("generated_voice_id"), "archivo": f,
                        "segundos": p.get("duration_secs")})
        apuntar_gasto("elevenlabs", "diseñar-voz", len(res.get("text") or texto or ""),
                      {"nombre": nombre, "unidad": "créditos (aprox.: caracteres del texto)"})
        return out

    def crear_voz(self, nombre: str, descripcion: str, generated_voice_id: str) -> str:
        res = self.http.pedir("POST", "/v1/text-to-voice", {"voice_name": nombre, "voice_description": descripcion,
                                                            "generated_voice_id": generated_voice_id})
        return res.get("voice_id", "")
