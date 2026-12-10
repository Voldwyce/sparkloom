"""Nano Banana 3 (imagen de Google, dic. 2026): fondo transparente, separar en capas, iconos y pegatinas.

Dos vías:
- **antigravity** (por defecto): la CLI oficial de Google Antigravity (`agy`) en su modo sin ventana, con la sesión que
  el usuario ya inició en su PC. Usa la cuota de su cuenta; no se paga aparte. Sparkloom solo lanza el programa de
  Google: nunca lee ni reutiliza su token. Se ejecuta dentro de la carpeta de salida y sin saltarse permisos, así el
  agente solo puede escribir ahí. (Google no ha aclarado aún si lanzar `agy` desde otra herramienta está permitido;
  es uso personal en la máquina del usuario y con su sesión.)
- **api**: la API de Gemini con GEMINI_API_KEY, de pago por imagen (~0,034 $ a 1K). Solo con aprobación (`--si`).
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import pago

MODELO_API = "gemini-nano-banana-3"
COSTE_1K = 0.034   # USD por imagen a 1K (precio de lanzamiento)
EXTS = (".png", ".webp", ".jpg", ".jpeg")


class NanoBananaError(RuntimeError):
    pass


def _carpetas_agy() -> list[Path]:
    """Donde lo deja el instalador de Antigravity: una consola abierta antes de instalarlo no lo tiene en el PATH."""
    base = os.environ.get("LOCALAPPDATA")
    return [Path(base) / "agy" / "bin"] if base else []


def agy_exe() -> str | None:
    en_path = shutil.which("agy") or shutil.which("agy.exe") or shutil.which("agy.cmd")
    if en_path:
        return en_path
    for d in _carpetas_agy():
        for n in ("agy.exe", "agy.cmd", "agy"):
            if (d / n).is_file():
                return str(d / n)
    return None


def uso(exe: str | None = None, run=subprocess.run) -> dict | None:
    """Cuota de la cuenta (`agy usage`): {"Gemini Models": {"Weekly Limit Remaining": "100%", ...}, ...}.
    None si no se puede leer (sin sesión, sin agy)."""
    exe = exe or agy_exe()
    if not exe:
        return None
    try:
        p = run([exe, "usage"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    res: dict = {}
    for linea in (p.stdout or "").splitlines():
        partes = [x.strip() for x in linea.split("\t")]
        if len(partes) >= 3 and partes[2].endswith("%"):
            res.setdefault(partes[0], {})[partes[1]] = partes[2]
    return res or None


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_")[:40] or "imagen"


def instrucciones(prompt: str, nombre: str, n: int, transparente: bool, capas: bool, aspecto: str,
                  referencias: list[str]) -> str:
    """El encargo para el agente de Antigravity: solo generar y guardar, nada más."""
    partes = [f'Use your built-in image generation tool with the Nano Banana 3 model to create {n} image(s) of: "{prompt}".']
    if transparente:
        partes.append("The background must be fully transparent (PNG with alpha), no shadow or floor.")
    if capas:
        partes.append("Also split the result into separate layers (one PNG per object or element).")
    partes.append(f"Aspect ratio {aspecto}.")
    if referencias:
        partes.append("Use these files in the current folder as references for style and design: "
                      + ", ".join(referencias) + ".")
    partes.append(f"Save every image in the current folder as {nombre}_1.png, {nombre}_2.png, ... "
                  "(layers as {nombre}_capa_<name>.png). Do not run any other command, do not edit other files, "
                  "do not search the web.")
    partes.append('Reply only with the list of file names you saved.')
    return " ".join(partes)


ESQUEMA = json.dumps({"type": "object", "properties": {"archivos": {"type": "array", "items": {"type": "string"}}},
                      "required": ["archivos"]})


def con_antigravity(prompt: str, out: Path, nombre: str, *, n: int = 1, transparente: bool = False,
                    capas: bool = False, aspecto: str = "1:1", referencias: list[Path] | None = None,
                    timeout: int = 900, run=subprocess.run) -> dict:
    exe = agy_exe()
    if not exe:
        raise NanoBananaError("Falta la CLI de Antigravity (agy): instálala desde antigravity.google, abre `agy` una "
                              "vez para iniciar sesión con tu cuenta de Google y vuelve a probar.")
    out.mkdir(parents=True, exist_ok=True)
    refs = []
    for r in referencias or []:   # las referencias se copian dentro de la carpeta: el agente no sale de ella
        dst = out / f"ref_{Path(r).name}"
        shutil.copy2(r, dst)
        refs.append(dst.name)
    antes = {p.name for p in out.iterdir()}
    cuota_antes = uso(exe)
    cmd = [exe, "-p", instrucciones(prompt, nombre, n, transparente, capas, aspecto, refs),
           "--output-format", "json", "--json-schema", ESQUEMA, "--print-timeout", f"{timeout}s"]
    p = run(cmd, cwd=str(out), capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout + 60)
    try:
        res = json.loads(p.stdout or "{}")
    except json.JSONDecodeError:
        res = {}
    nuevos = sorted(f for f in out.iterdir() if f.name not in antes and f.suffix.lower() in EXTS)
    if not nuevos:
        aviso = (p.stderr or "").strip()[-800:]
        raise NanoBananaError("Antigravity no dejó ninguna imagen. "
                              + (f"Estado: {res.get('status')}. " if res else "")
                              + (res.get("error") or res.get("response") or "")[:500]
                              + (f"\n{aviso}" if aviso else "")
                              + "\nSi pide permisos o se acabó la cuota, la alternativa es la API (--via api, de pago).")
    return {"via": "antigravity", "archivos": [str(f) for f in nuevos], "conversacion": res.get("conversation_id"),
            "segundos": res.get("duration_seconds"), "estado": res.get("status"),
            "cuota_gemini": {"antes": (cuota_antes or {}).get("Gemini Models"),
                             "despues": (uso(exe) or {}).get("Gemini Models")}}


def con_api(cfg, prompt: str, out: Path, nombre: str, *, n: int = 1, transparente: bool = False,
            aspecto: str = "1:1", tamano: str = "1K", referencias: list[Path] | None = None,
            modelo: str | None = None) -> dict:
    """API de Gemini (de pago). La aprobación se pide antes, en la CLI."""
    modelo = modelo or (cfg.get("pago", "gemini", "modelo") if cfg is not None else None) or MODELO_API
    http = pago.Http("gemini", pago.base_url(cfg, "gemini"), timeout=300)
    texto = prompt + (" Transparent background (PNG with alpha), no shadow or floor." if transparente else "")
    partes: list[dict] = [{"text": texto}]
    for r in referencias or []:
        mime = "image/png" if Path(r).suffix.lower() == ".png" else "image/jpeg"
        partes.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(Path(r).read_bytes()).decode()}})
    cuerpo = {"contents": [{"parts": partes}],
              "generationConfig": {"responseModalities": ["IMAGE"],
                                   "imageConfig": {"aspectRatio": aspecto, "imageSize": tamano}}}
    out.mkdir(parents=True, exist_ok=True)
    archivos = []
    for i in range(n):
        res = http.pedir("POST", f"/models/{modelo}:generateContent", cuerpo)
        for cand in res.get("candidates", []):
            for parte in cand.get("content", {}).get("parts", []):
                datos = parte.get("inlineData") or parte.get("inline_data")
                if datos and datos.get("data"):
                    ext = ".png" if "png" in datos.get("mimeType", datos.get("mime_type", "png")) else ".jpg"
                    f = out / f"{nombre}_{len(archivos) + 1}{ext}"
                    f.write_bytes(base64.b64decode(datos["data"]))
                    archivos.append(str(f))
    if not archivos:
        raise NanoBananaError("La API de Gemini no devolvió ninguna imagen (¿filtro de seguridad o modelo sin acceso?)")
    pago.apuntar_gasto("gemini", "nanobanana", round(COSTE_1K * len(archivos), 3) if tamano == "1K" else None,
                       {"unidad": "USD", "modelo": modelo, "imagenes": len(archivos), "tamano": tamano})
    return {"via": "api", "modelo": modelo, "archivos": archivos}


def limpiar_alfa(archivo: str, umbral: int = 16) -> int:
    """El fondo transparente de Nano Banana deja polvo casi invisible (alfa 1-15) por todo el lienzo: estropea
    recortes, atlas y la caja del sprite. Lo pone a 0 y devuelve cuántos píxeles tocó."""
    from PIL import Image  # noqa: PLC0415
    im = Image.open(archivo)
    if im.mode != "RGBA":
        return 0
    a = im.getchannel("A")
    n = sum(a.histogram()[1:umbral])
    if n:
        im.putalpha(a.point(lambda v: 0 if v < umbral else v))
        im.save(archivo)
    return n


def revisar(archivos: list[str], transparente: bool) -> list[str]:
    """Avisos: sin transparencia cuando se pidió, tamaño raro."""
    from PIL import Image  # noqa: PLC0415
    avisos = []
    for f in archivos:
        try:
            im = Image.open(f)
        except OSError:
            avisos.append(f"{Path(f).name}: no es una imagen válida")
            continue
        if transparente:
            if im.mode not in ("RGBA", "LA") or im.getchannel("A").getextrema()[0] == 255:
                avisos.append(f"{Path(f).name}: se pidió fondo transparente y no lo tiene: vuelve a pedirlo")
    return avisos
