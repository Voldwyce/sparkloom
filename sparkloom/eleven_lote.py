"""Lotes de ElevenLabs: muchos efectos, músicas y voces de una vez, sin pagar dos veces.

Un lote es un TOML con `[lote]` (nombre, nota de licencia, sufijo de estilo) y `[[pieza]]`:
tipo (efecto | musica | voz), nombre, texto, y según el tipo segundos, bucle, n (variaciones),
voz (id), modelo, idioma, tags y juegos. Cada archivo ya generado se salta al repetir, así que
un lote cortado se reanuda sin volver a cobrar lo hecho. Si una llamada falla por red o tiempo,
se mira el saldo para saber si se cobró y no se repite sola.
"""
from __future__ import annotations

import json
import os
import time
import tomllib
from pathlib import Path

from PIL import Image

from . import audio, biblioteca, pago

TIPO_BIBLIO = {"efecto": "sonido", "musica": "musica", "voz": "voz"}


def cargar(path: Path) -> tuple[dict, list[dict]]:
    d = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    piezas = d.get("pieza", [])
    vistos = set()
    for p in piezas:
        if p.get("tipo") not in TIPO_BIBLIO:
            raise SystemExit(f"pieza '{p.get('nombre')}': tipo debe ser efecto, musica o voz")
        if not p.get("nombre") or not p.get("texto"):
            raise SystemExit("cada pieza necesita nombre y texto")
        if p["nombre"] in vistos:
            raise SystemExit(f"nombre repetido en el lote: {p['nombre']}")
        if p["tipo"] == "voz" and not p.get("voz"):
            raise SystemExit(f"pieza '{p['nombre']}': falta voz (id)")
        vistos.add(p["nombre"])
    return d.get("lote", {}), piezas


def estimar(p: dict) -> int:
    """Créditos aproximados, con lo medido en diciembre de 2026: efecto 10/s (100 si elige la duración),
    música ~750/min, voz ~0,5/carácter. Lo real queda en el informe."""
    n = int(p.get("n", 1))
    if p["tipo"] == "efecto":
        s = p.get("segundos")
        return n * (int(round(10 * s)) if s else 100)
    if p["tipo"] == "musica":
        return n * int(round(p.get("segundos", 60) / 60 * 750))
    return int(n * len(p["texto"]) * 0.5)


def _archivos(d: Path, p: dict) -> list[Path]:
    n = int(p.get("n", 1))
    return [d / f"{p['nombre']}.mp3"] if n == 1 else [d / f"{p['nombre']}_{i}.mp3" for i in range(1, n + 1)]


def _llamar(e: "pago.ElevenLabs", p: dict, f: Path, sufijo: str) -> None:
    if p["tipo"] == "efecto":
        texto = p["texto"] + (f", {sufijo}" if sufijo and p.get("con_sufijo", True) else "")
        e.efecto(texto, f, segundos=p.get("segundos"), bucle=bool(p.get("bucle")),
                 fidelidad=p.get("fidelidad"))
    elif p["tipo"] == "musica":
        e.musica(p["texto"], f, segundos=p.get("segundos", 60), instrumental=not p.get("con_voz"))
    else:
        e.voz(p["texto"], p["voz"], f, modelo=p.get("modelo", "eleven_multilingual_v2"), idioma=p.get("idioma"))


def _ultimo_coste() -> int | None:
    g = pago.gastos()
    try:
        return int(g[-1]["coste"]) if g and g[-1].get("servicio") == "elevenlabs" else None
    except (TypeError, ValueError):
        return None


def ondas(filas: list[dict], dest: Path) -> Path | None:
    imgs = [Image.open(f["ondas"]) for f in filas if f.get("ondas") and Path(f["ondas"]).is_file()]
    if not imgs:
        return None
    w = max(i.width for i in imgs)
    hoja = Image.new("RGB", (w, sum(i.height for i in imgs)), (24, 23, 30))
    y = 0
    for i in imgs:
        hoja.paste(i, (0, y))
        y += i.height
    hoja.save(dest)
    return dest


def _clase(p: dict) -> str:
    """Tipo de audio para `audio.process` (recorte, fundidos y volumen objetivo)."""
    if p["tipo"] == "musica":
        return "music"
    if p["tipo"] == "voz":
        return "voice"
    if p.get("bucle"):
        return "ambience"
    return "ui" if {"interfaz", "ui"} & set(p.get("tags", [])) else "sfx"


def _preparar(f: Path, p: dict, d: Path, coste) -> dict:
    """OGG listo para el juego (recortado, con fundidos y a volumen; bucle si se pidió) y su onda."""
    fila: dict = {}
    try:
        ogg = d / "ogg" / f"{f.stem}.ogg"
        bucle = bool(p.get("bucle"))
        info = audio.process(f, ogg, _clase(p), loop=bucle, crossfade_s=0.5 if p["tipo"] == "efecto" else 1.5)
        fila.update(info)
        fila["ogg"] = str(ogg)
        fila["ondas"] = str(audio.waveform_png(audio.read(ogg), d / "_ondas" / f"{f.stem}.png",
                                               title=f"{f.stem} ({coste} cr)"))
    except Exception as ex:  # sin ffmpeg, silencio o archivo raro: el MP3 se queda igual
        fila["avisos"] = [f"no se pudo preparar: {ex}"[:200]]
    return fila


def correr(cfg, lote_toml: Path, out: Path, *, tope: int | None = None, biblio: bool = True,
           solo: list[str] | None = None, e: "pago.ElevenLabs | None" = None, procesar: bool = True,
           espera_saldo: int = 4, espera_429: float = 10) -> dict:
    meta, piezas = cargar(lote_toml)
    nombre_lote = meta.get("nombre") or Path(lote_toml).stem
    d = out / nombre_lote
    d.mkdir(parents=True, exist_ok=True)
    inf_path = d / "_informe.json"
    cerrojo = _cerrar(d)
    try:
        return _correr(cfg, meta, piezas, nombre_lote, d, inf_path, out, tope=tope, biblio=biblio, solo=solo, e=e,
                       procesar=procesar, espera_saldo=espera_saldo, espera_429=espera_429)
    finally:
        cerrojo.unlink(missing_ok=True)


def _vivo(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        codigo = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(codigo))
        ctypes.windll.kernel32.CloseHandle(h)
        return codigo.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _cerrar(d: Path) -> Path:
    """Un lote a la vez: dos copias generarían (y cobrarían) los mismos archivos dos veces."""
    c = d / "_lote.lock"
    if c.is_file():
        try:
            pid = int(c.read_text().strip() or 0)
        except ValueError:
            pid = 0
        if _vivo(pid) and pid != os.getpid():
            raise SystemExit(f"Este lote ya se está generando (proceso {pid}). No lo lances otra vez: "
                             f"cobraría dos veces. Si ese proceso ya no existe, borra {c}.")
    c.write_text(str(os.getpid()))
    return c


def _correr(cfg, meta, piezas, nombre_lote, d, inf_path, out, *, tope, biblio, solo, e, procesar, espera_saldo,
            espera_429) -> dict:
    informe = json.loads(inf_path.read_text(encoding="utf-8")) if inf_path.is_file() else {"piezas": {}}
    e = e or pago.ElevenLabs(cfg)
    usados0 = e.creditos_usados()
    ultimo_saldo = usados0
    gastado = gastado_desde = 0
    parado = None
    for p in piezas:
        if solo and p["nombre"] not in solo:
            continue
        reg = informe["piezas"].setdefault(p["nombre"], {"tipo": p["tipo"], "estimado": estimar(p), "coste": 0,
                                                         "archivos": [], "fallos": []})
        for f in _archivos(d, p):
            if f.is_file():
                continue
            if tope is not None and gastado >= tope:
                parado = f"tope de {tope} créditos alcanzado"
                break
            # el saldo solo se consulta cuando hace falta (música sin cabecera de coste, o un fallo):
            # consultarlo en cada archivo hace que ElevenLabs corte con 429
            antes = e.creditos_usados() if p["tipo"] == "musica" else None
            if antes is not None:
                ultimo_saldo, gastado_desde = antes, gastado
            try:
                for intento in range(4):
                    try:
                        _llamar(e, p, f, meta.get("sufijo", ""))
                        break
                    except pago.PagoError as ex:  # 429 = rechazada sin cobrar: esperar y repetir
                        if " 429 " not in str(ex) or intento == 3:
                            raise
                        time.sleep(espera_429 * (intento + 1))
                c = _ultimo_coste()
            except Exception as ex:  # red, tiempo, 4xx/5xx: mirar si cobró y no repetir
                despues = e.creditos_usados()
                base = antes if antes is not None else (
                    ultimo_saldo + gastado - gastado_desde if ultimo_saldo is not None else None)
                cobrado = max(0, despues - base) if (despues is not None and base is not None) else None
                if despues is not None:
                    ultimo_saldo, gastado_desde = despues, gastado + max(0, despues - base) if base is not None else gastado
                reg["fallos"].append({"archivo": f.name, "error": str(ex)[:300], "cobrado": cobrado})
                gastado += cobrado or 0
                reg["coste"] += cobrado or 0
                if isinstance(ex, pago.PagoError) and "sin créditos" in str(ex):
                    parado = "sin créditos"
                    break
                continue
            if c is None:  # sin cabecera (música): el saldo tarda unos segundos en moverse
                despues = e.creditos_usados()
                for _ in range(espera_saldo):
                    if despues is None or antes is None or despues != antes:
                        break
                    time.sleep(3)
                    despues = e.creditos_usados()
                c = (despues - antes) if (despues is not None and antes is not None) else 0
            gastado += c
            reg["coste"] += c
            fila = {"archivo": f.name, "coste": c}
            fila.update(_preparar(f, p, d, c))
            reg["archivos"] = [a for a in reg["archivos"] if a["archivo"] != f.name] + [fila]
            inf_path.write_text(json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8")
        for a in reg["archivos"]:  # lotes anteriores a la versión que prepara el OGG
            if procesar and not a.get("ogg") and (d / a["archivo"]).is_file():
                a.update(_preparar(d / a["archivo"], p, d, a.get("coste", 0)))
        if parado:
            break
        # una toma en silencio (pasa con efectos muy cortos) no va a la biblioteca
        buenas = [a for a in reg["archivos"] if not any("silencio:" in w for w in a.get("avisos", []))]
        reg["silenciosas"] = [a["archivo"] for a in reg["archivos"] if a not in buenas]
        hechos = [d / a["archivo"] for a in buenas if (d / a["archivo"]).is_file()]
        hechos += [Path(a["ogg"]) for a in buenas if a.get("ogg") and Path(a["ogg"]).is_file()]
        if biblio and hechos and not reg.get("biblioteca") and len(reg["archivos"]) == len(_archivos(d, p)):
            tags = list(p.get("tags", [])) + [f"juego:{j}" for j in p.get("juegos", [])] + [p["tipo"], "elevenlabs"]
            reg["biblioteca"] = biblioteca.añadir(
                cfg, hechos, nombre=p["nombre"], tipo=TIPO_BIBLIO[p["tipo"]], licencia="ELEVENLABS",
                origen=f"elevenlabs:{p['tipo']}", tags=tags, estilo=meta.get("estilo", ""),
                coste=f"{reg['coste']} créditos ElevenLabs", nota=(p.get("nota") or meta.get("licencia_nota", "")),
                proyecto=cfg.profile)["id"]
        inf_path.write_text(json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8")
    usados1 = e.creditos_usados()
    filas = [a for r in informe["piezas"].values() for a in r["archivos"]]
    hoja = ondas(filas, d / "_ondas.png")
    res = {"lote": nombre_lote, "carpeta": d, "gastado_ahora": gastado,
           "saldo_dice": (usados1 - usados0) if (usados0 is not None and usados1 is not None) else None,
           "estimado_total": sum(r["estimado"] for r in informe["piezas"].values()),
           "coste_total": sum(r["coste"] for r in informe["piezas"].values()),
           "piezas": {k: {"coste": r["coste"], "estimado": r["estimado"], "archivos": len(r["archivos"]),
                          "fallos": len(r["fallos"]), "biblioteca": r.get("biblioteca"),
                          "silenciosas": r.get("silenciosas", []),
                          "avisos": sorted({w for a in r["archivos"] for w in a.get("avisos", [])})}
                      for k, r in informe["piezas"].items()},
           "ondas": hoja, "parado": parado}
    informe["resumen"] = {k: v for k, v in res.items() if k != "piezas"}
    inf_path.write_text(json.dumps(informe, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return res
