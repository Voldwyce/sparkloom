"""Cliente mínimo de la API de ComfyUI (sin dependencias externas).

Los workflows se exportan desde ComfyUI en formato API ("Export (API)").
Sparkloom localiza los nodos a modificar por su TÍTULO (renómbralos en ComfyUI):

  SPARKLOOM_PROMPT   texto positivo        SPARKLOOM_NEG    texto negativo
  SPARKLOOM_IMAGE    LoadImage de entrada  SPARKLOOM_SEED   semilla
  SPARKLOOM_SIZE     width/height          SPARKLOOM_BATCH  batch_size
  SPARKLOOM_MESH     nodo que carga una malla 3D (rigging)
  SPARKLOOM_LORA     LoraLoader del estilo del juego (perfil > style.lora)
  SPARKLOOM_IMAGE_2  segunda imagen de referencia (edición)
  Audio: SPARKLOOM_DURATION (segundos), SPARKLOOM_LYRICS (letra / [instrumental]),
         SPARKLOOM_AUDIO (audio de referencia para clonar voz), SPARKLOOM_VOICE_DESC (descripción de la voz)
"""
from __future__ import annotations

import json
import mimetypes
import random
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

SEED_KEYS = ("seed", "noise_seed")
TEXT_KEYS = ("text", "prompt", "positive", "value", "string", "text_g", "tags")
FIELD_KEYS = {
    "SPARKLOOM_DURATION": ("seconds", "duration", "audio_length", "length", "audio_duration", "value"),
    "SPARKLOOM_LYRICS": ("lyrics", "value", "string", "text"),
    "SPARKLOOM_VOICE_DESC": ("instruct", "instruction", "voice_description", "description", "text", "value", "string"),
    "SPARKLOOM_AUDIO": ("audio", "audio_file", "file", "reference_audio", "audio_prompt"),
    "SPARKLOOM_FRAMES": ("length", "num_frames", "frames", "frame_count", "value"),
}
ABS_MESH_KEYS = ("input_model_path",)
MESH_KEYS = ("model_file", "mesh_path", "file_path", "mesh_file", "glb_path", "path", "file",
             "filename", "mesh", "model")


MODEL_EXTS = (".safetensors", ".ckpt", ".pt", ".pth", ".gguf", ".bin")  # archivos de modelo en los cargadores


class ComfyError(RuntimeError):
    pass


# --------------------------------------------------------------- workflows
def load_workflow(path: Path) -> dict:
    if not path.is_file():
        raise ComfyError(
            f"No existe {path}. Exporta el workflow desde ComfyUI con 'Export (API)' "
            "y guárdalo ahí (mira workflows/README.md)."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    if "nodes" in data and "links" in data:
        raise ComfyError(
            f"{path.name} está en formato de interfaz, no de API. En ComfyUI usa "
            "Workflow > Export (API)."
        )
    return data


def _title(node: dict) -> str:
    return str(node.get("_meta", {}).get("title", "")).strip().upper()


def find(wf: dict, marker: str) -> list[str]:
    return [nid for nid, n in wf.items() if _title(n).startswith(marker)]


MOTORES_3D = ("pixal3d", "trellis2")


def elegir_motor_3d(wf: dict, motor: str) -> str | None:
    """Plantilla «Pixal3D & TRELLIS.2: Image to Model»: un booleano elige entre los dos modelos (UNETLoader).
    Lo pone para el motor pedido y devuelve el motor elegido (None si el workflow no tiene ese interruptor).
    Pixal3D da colores fieles a la imagen; TRELLIS.2 oscurece y cambia el tono de zonas claras como la piel."""
    if motor not in MOTORES_3D:
        raise ComfyError(f"Motor 3D desconocido: {motor} (usa {' o '.join(MOTORES_3D)})")

    def unet(ref) -> str:
        if isinstance(ref, list) and ref and str(ref[0]) in wf:
            n = wf[str(ref[0])]
            if n.get("class_type") == "UNETLoader":
                return str(n["inputs"].get("unet_name", "")).lower()
        return ""

    for n in wf.values():
        ins = n.get("inputs", {})
        if n.get("class_type") != "ComfySwitchNode" or not isinstance(ins.get("switch"), list):
            continue
        t, f = unet(ins.get("on_true")), unet(ins.get("on_false"))
        if not t or not f or ("pixal" in t) == ("pixal" in f):
            continue
        sw = wf.get(str(ins["switch"][0]), {})
        if "value" not in sw.get("inputs", {}):
            continue
        sw["inputs"]["value"] = ("pixal" in t) == (motor == "pixal3d")
        return motor
    return None


def markers(wf: dict) -> set[str]:
    return {t.split()[0] for n in wf.values() if (t := _title(n)).startswith("SPARKLOOM_")}


def _set_first(inputs: dict, keys, value) -> bool:
    for k in keys:
        if k in inputs and not isinstance(inputs[k], list):  # list = enlace a otro nodo
            inputs[k] = value
            return True
    return False


def _drop_downstream(wf: dict, roots: list[str]) -> None:
    """Borra los nodos dados y todo lo que depende de ellos (su rama hasta la salida)."""
    gone = set(roots)
    changed = True
    while changed:
        changed = False
        for nid, n in wf.items():
            if nid in gone:
                continue
            if any(isinstance(v, list) and len(v) == 2 and str(v[0]) in gone for v in n.get("inputs", {}).values()):
                gone.add(nid)
                changed = True
    for nid in gone:
        wf.pop(nid, None)


def patch(wf: dict, *, prompt=None, negative=None, image=None, seed=None,
          width=None, height=None, batch=None, mesh=None, images: dict | None = None,
          lora: tuple[str, float] | None = None, fields: dict | None = None, mesh_abs: str | None = None,
          motor_3d: str | None = None) -> dict:
    """images: {"SPARKLOOM_IMAGE_SIDE": "nombre_subido.png", ...} para workflows de varias vistas.
    mesh: ruta de la malla relativa a input/ de ComfyUI; mesh_abs: la misma, absoluta (nodos que piden ruta completa)."""
    wf = json.loads(json.dumps(wf))  # copia profunda
    if motor_3d:
        elegir_motor_3d(wf, motor_3d)
    if prompt is not None:
        ids = find(wf, "SPARKLOOM_PROMPT")
        if not ids:
            raise ComfyError("El workflow no tiene ningún nodo titulado SPARKLOOM_PROMPT")
        for nid in ids:
            if not _set_first(wf[nid]["inputs"], TEXT_KEYS, prompt):
                raise ComfyError(f"El nodo {nid} (SPARKLOOM_PROMPT) no tiene campo de texto")
            bpm = re.search(r"(\d{2,3})\s*bpm", prompt, re.I)
            ins = wf[nid]["inputs"]
            if bpm and isinstance(ins.get("bpm"), int) and 30 <= int(bpm.group(1)) <= 300:
                ins["bpm"] = int(bpm.group(1))  # ACE-Step 1.5: el tempo va en su propio campo
    if negative is not None:
        neg_ids = find(wf, "SPARKLOOM_NEG")
        for nid in neg_ids:
            _set_first(wf[nid]["inputs"], TEXT_KEYS, negative)
        if not neg_ids:  # nodos con positivo y negativo juntos (MOSS-SoundEffect, algunos TTS)
            for nid in find(wf, "SPARKLOOM_PROMPT"):
                for k in ("negative_prompt", "negative"):
                    if isinstance(wf[nid]["inputs"].get(k), str):
                        wf[nid]["inputs"][k] = negative
    if image is not None:
        ids = [nid for nid, n in wf.items() if _title(n) == "SPARKLOOM_IMAGE"] or [
            nid for nid, n in wf.items() if n.get("class_type") == "LoadImage"]
        if len(ids) != 1:
            raise ComfyError("Necesito exactamente un nodo LoadImage o uno titulado SPARKLOOM_IMAGE")
        wf[ids[0]]["inputs"]["image"] = image
    if image is not None:  # referencias extra que no llegan: se repite la principal (ComfyUI no admite Load Image vacío)
        for extra in ("SPARKLOOM_IMAGE_2", "SPARKLOOM_IMAGE_3", "SPARKLOOM_IMAGE_4"):
            if extra not in (images or {}):
                for nid in find(wf, extra):
                    wf[nid]["inputs"]["image"] = image
    for marker, name in (images or {}).items():
        ids = [nid for nid, n in wf.items() if _title(n) == marker]
        if not ids and marker == "SPARKLOOM_LYRICS":  # ACE-Step: la letra va en el mismo nodo que el prompt
            ids = [nid for nid in find(wf, "SPARKLOOM_PROMPT") if "lyrics" in wf[nid]["inputs"]]
            if not ids:
                continue
        if not ids and marker == "SPARKLOOM_REF_TEXT":
            # clonar con el texto de la referencia (Qwen3-TTS Base): copia la voz mejor que solo el timbre
            clones = [nid for nid, n in wf.items() if isinstance(n.get("inputs", {}).get("ref_text"), str)]
            for nid in clones:
                wf[nid]["inputs"]["ref_text"] = value
                if value and isinstance(wf[nid]["inputs"].get("x_vector_only_mode"), bool):
                    wf[nid]["inputs"]["x_vector_only_mode"] = False
            continue
        if not ids:
            raise ComfyError(f"El workflow no tiene ningún nodo titulado {marker}")
        for nid in ids:
            wf[nid]["inputs"]["image"] = name
    for marker, value in (fields or {}).items():
        ids = [nid for nid, n in wf.items() if _title(n) == marker]
        if not ids and marker == "SPARKLOOM_LYRICS":  # ACE-Step: la letra va en el mismo nodo que el prompt
            ids = [nid for nid in find(wf, "SPARKLOOM_PROMPT") if "lyrics" in wf[nid]["inputs"]]
            if not ids:
                continue
        if not ids and marker == "SPARKLOOM_REF_TEXT":
            # clonar con el texto de la referencia (Qwen3-TTS Base): copia la voz mejor que solo el timbre
            clones = [nid for nid, n in wf.items() if isinstance(n.get("inputs", {}).get("ref_text"), str)]
            for nid in clones:
                wf[nid]["inputs"]["ref_text"] = value
                if value and isinstance(wf[nid]["inputs"].get("x_vector_only_mode"), bool):
                    wf[nid]["inputs"]["x_vector_only_mode"] = False
            continue
        if not ids:
            raise ComfyError(f"El workflow no tiene ningún nodo titulado {marker}")
        for nid in ids:
            if not _set_first(wf[nid]["inputs"], FIELD_KEYS.get(marker, ("value",)), value):
                raise ComfyError(f"El nodo {nid} ({marker}) no tiene un campo reconocible")
        if marker == "SPARKLOOM_DURATION":  # ACE-Step 1.5: el codificador de texto también lleva la duración
            for nid in find(wf, "SPARKLOOM_PROMPT"):
                ins = wf[nid]["inputs"]
                if isinstance(ins.get("duration"), (int, float)):
                    ins["duration"] = value
    # Voz con dos ramas (diseñar y clonar): se quita la que no se usa en esta llamada
    given = set(fields or {})
    for unused, used in (("SPARKLOOM_AUDIO", "SPARKLOOM_VOICE_DESC"), ("SPARKLOOM_VOICE_DESC", "SPARKLOOM_AUDIO")):
        if used in given and unused not in given and find(wf, unused):
            _drop_downstream(wf, find(wf, unused))
    for nid in find(wf, "SPARKLOOM_LORA"):
        ins = wf[nid]["inputs"]
        if lora:
            ins["lora_name"] = lora[0]
            for k in ("strength_model", "strength_clip", "strength"):
                if k in ins and not isinstance(ins[k], list):
                    ins[k] = lora[1]
        else:  # el juego no tiene LoRA propio: se desactiva sin tocar el archivo
            for k in ("strength_model", "strength_clip", "strength"):
                if k in ins and not isinstance(ins[k], list):
                    ins[k] = 0.0
    if mesh is not None:
        ids = find(wf, "SPARKLOOM_MESH")
        if not ids:
            raise ComfyError("El workflow no tiene ningún nodo titulado SPARKLOOM_MESH (el que carga la malla)")
        for nid in ids:
            ins = wf[nid]["inputs"]
            abs_key = next((k for k in ABS_MESH_KEYS if isinstance(ins.get(k), str)), None)
            if abs_key:  # p. ej. Make-It-Animatable: quiere la ruta completa del archivo
                ins[abs_key] = mesh_abs or mesh
                continue
            if not _set_first(ins, MESH_KEYS, mesh):
                raise ComfyError(f"El nodo {nid} (SPARKLOOM_MESH) no tiene un campo de ruta reconocible")
    seed = random.randint(0, 2**31 - 1) if seed is None else seed
    targets = find(wf, "SPARKLOOM_SEED") or list(wf)
    for i, nid in enumerate(targets):
        ins = wf[nid].get("inputs", {})
        _set_first(ins, SEED_KEYS + (("value",) if nid in find(wf, "SPARKLOOM_SEED") else ()), seed + i)
    for nid in find(wf, "SPARKLOOM_SIZE"):
        ins = wf[nid]["inputs"]
        if width is not None and "width" in ins:
            ins["width"] = width
        if height is not None and "height" in ins:
            ins["height"] = height
    if batch is not None:
        for nid in find(wf, "SPARKLOOM_BATCH"):
            _set_first(wf[nid]["inputs"], ("batch_size", "amount"), batch)
    return wf


# ------------------------------------------------------------------ client
class Comfy:
    def __init__(self, url: str, output_dir: str | None = None, timeout: int = 1800):
        self.url = url.rstrip("/")
        self.output_dir = Path(output_dir) if output_dir else None
        self.timeout = timeout
        self.client_id = uuid.uuid4().hex

    def _req(self, path: str, data: bytes | None = None, headers: dict | None = None) -> bytes:
        req = urllib.request.Request(self.url + path, data=data, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise ComfyError(f"ComfyUI respondió {e.code} en {path}: {e.read()[:2000]!r}") from e
        except urllib.error.URLError as e:
            raise ComfyError(f"No puedo conectar con ComfyUI en {self.url}: {e.reason}") from e

    def ping(self) -> dict:
        return json.loads(self._req("/system_stats"))

    def has_node(self, class_type: str) -> bool:
        """True si ComfyUI tiene cargado ese nodo."""
        try:
            return bool(json.loads(self._req(f"/object_info/{urllib.parse.quote(class_type)}")))
        except (ComfyError, ValueError):
            return False

    def combo_options(self, class_type: str, field: str) -> list | None:
        """Opciones de un campo desplegable de un nodo (None si el campo no es un desplegable)."""
        try:
            info = json.loads(self._req(f"/object_info/{urllib.parse.quote(class_type)}")).get(class_type, {})
        except (ComfyError, ValueError):
            return None
        for group in ("required", "optional"):
            spec = info.get("input", {}).get(group, {}).get(field)
            if isinstance(spec, list) and spec:
                if isinstance(spec[0], list):
                    return spec[0]
                if spec[0] == "COMBO" and len(spec) > 1 and isinstance(spec[1], dict):
                    return spec[1].get("options")
        return None

    def modelos_que_faltan(self, wf: dict) -> list[str]:
        """Archivos de modelo (.safetensors, .ckpt...) que pide el workflow y ComfyUI no tiene en su desplegable.
        Solo mira los cargadores (nodos con «Loader» en el tipo); si no sabe las opciones, no lo cuenta."""
        falta = []
        for n in wf.values():
            ct = str(n.get("class_type", ""))
            if "Loader" not in ct:
                continue
            for campo, valor in n.get("inputs", {}).items():
                if isinstance(valor, str) and valor.lower().endswith(MODEL_EXTS):
                    opts = self.combo_options(ct, campo)
                    if opts is not None and valor not in opts:
                        falta.append(valor)
        return falta

    def upload_image(self, path: Path, subfolder: str = "", name: str | None = None) -> str:
        """Sube a la carpeta input de ComfyUI (sirve también para .glb/.fbx). name: nombre fijo (sobrescribe)."""
        boundary = uuid.uuid4().hex
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        name = name or f"sparkloom_{uuid.uuid4().hex[:8]}_{path.name}"
        body = b"".join([
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\"\r\n"
            f"Content-Type: {mime}\r\n\r\n".encode(), path.read_bytes(), b"\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"subfolder\"\r\n\r\n{subfolder}\r\n".encode(),
            f"--{boundary}--\r\n".encode(),
        ])
        res = json.loads(self._req("/upload/image", body,
                                   {"Content-Type": f"multipart/form-data; boundary={boundary}"}))
        return (res.get("subfolder") + "/" if res.get("subfolder") else "") + res["name"]

    def queue(self, wf: dict) -> str:
        body = json.dumps({"prompt": wf, "client_id": self.client_id}).encode()
        res = json.loads(self._req("/prompt", body, {"Content-Type": "application/json"}))
        if res.get("node_errors"):
            raise ComfyError(f"Errores en nodos: {json.dumps(res['node_errors'])[:2000]}")
        return res["prompt_id"]

    def wait(self, prompt_id: str) -> dict:
        t0 = time.time()
        while time.time() - t0 < self.timeout:
            if self._pending(prompt_id):  # en cola detrás de otros: el plazo cuenta desde que empieza
                t0 = time.time()
                time.sleep(2)
                continue
            hist = json.loads(self._req(f"/history/{prompt_id}"))
            if prompt_id in hist:
                entry = hist[prompt_id]
                status = entry.get("status", {})
                if status.get("status_str") == "error":
                    msgs = [m for m in status.get("messages", []) if m[0] == "execution_error"]
                    raise ComfyError(f"La ejecución falló: {json.dumps(msgs)[:3000]}")
                if status.get("completed", True):
                    return entry
            time.sleep(2)
        raise ComfyError(f"Tiempo agotado ({self.timeout}s) esperando a ComfyUI")

    def _pending(self, prompt_id: str) -> bool:
        """True si el trabajo sigue esperando en la cola de ComfyUI (aún no ha empezado)."""
        try:
            q = json.loads(self._req("/queue"))
        except (ComfyError, ValueError):
            return False
        return any(len(item) > 1 and item[1] == prompt_id for item in q.get("queue_pending", []))

    def _download(self, filename: str, subfolder: str, kind: str, dest: Path) -> Path:
        q = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": kind})
        target = dest / Path(filename).name
        target.write_bytes(self._req(f"/view?{q}"))
        return target

    def collect(self, entry: dict, dest: Path, exts: tuple[str, ...], since: float) -> list[Path]:
        dest.mkdir(parents=True, exist_ok=True)
        got: list[Path] = []
        for node_out in entry.get("outputs", {}).values():
            for items in node_out.values():
                if not isinstance(items, list):
                    continue
                for it in items:
                    if isinstance(it, dict) and "filename" in it:
                        fn, sub, kind = it["filename"], it.get("subfolder", ""), it.get("type", "output")
                    elif isinstance(it, str) and it.lower().endswith(exts):
                        p = Path(it.replace("\\", "/"))
                        fn, sub, kind = p.name, str(p.parent).strip("."), "output"
                    else:
                        continue
                    if kind == "temp" or not fn.lower().endswith(exts):
                        continue
                    try:
                        got.append(self._download(fn, sub, kind, dest))
                    except ComfyError:
                        pass
        if not got and self.output_dir and self.output_dir.is_dir():
            # Plan B: buscar en la carpeta de salida de ComfyUI lo creado tras lanzar el job
            for f in sorted(self.output_dir.rglob("*")):
                if f.is_file() and f.suffix.lower() in exts and f.stat().st_mtime >= since - 1:
                    got.append(Path(shutil.copy2(f, dest / f.name)))
        return got

    def run(self, wf: dict, dest: Path, exts: tuple[str, ...]) -> list[Path]:
        since = time.time()
        entry = self.wait(self.queue(wf))
        files = self.collect(entry, dest, exts, since)
        if not files:
            raise ComfyError(
                f"El workflow terminó pero no encontré archivos {exts}. Revisa que tenga un nodo "
                "de guardado (SaveImage / SaveGLB) o configura comfy.output_dir en sparkloom.toml.")
        return files


def modo_arranque(stats: dict) -> str:
    """Cómo se arrancó ComfyUI según /system_stats (argv): con --fast o normal. Guía: docs/COMFYUI.md."""
    argv = (stats.get("system") or {}).get("argv")
    if not isinstance(argv, list):
        return "desconocido (este ComfyUI no dice sus argumentos)"
    fast = [a for a in argv if str(a).startswith("--fast")]
    if fast:
        i = argv.index(fast[0])
        extra = [str(a) for a in argv[i + 1:] if not str(a).startswith("-")][:3]
        return "--fast" + (f" {' '.join(extra)}" if extra else "") +             " (rápido; para reproducir una imagen exacta o si salen artefactos, arranca sin él: docs/COMFYUI.md)"
    return "normal (sin --fast: más lento en imagen, resultados exactos)"
