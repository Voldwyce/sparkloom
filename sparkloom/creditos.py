"""Créditos de los servicios de pago, cuándo se renuevan y la cola de mejoras.

- `estado()` pregunta el saldo a cada servicio configurado (consultar es gratis).
- La cola de mejoras guarda assets que "quedarían mejor" con un servicio de pago.
- `propuesta()` mira qué créditos caducan pronto y qué cabe de la cola: así no se pierden.
- `modo()` dice si vamos sobrados, normal o justos, y con eso la regla de buscar o crear
  decide cuánto se apoya en pago (ver la skill sparkloom).
"""
from __future__ import annotations

import datetime as dt
import json
import uuid

from . import pago

COLA = pago.REGISTRO / "cola.json"

# Coste aproximado por acción, en la unidad de cada servicio (créditos Meshy, USD PixelLab,
# caracteres ElevenLabs). Solo para planificar: el gasto real lo dice cada servicio.
COSTE = {
    "meshy": {"imagen3d": 30, "imagen3d_sin_textura": 20, "retextura": 10, "rig": 5, "animacion": 3},
    "pixellab": {"imagen": 0.01, "personaje8": 0.02, "animacion": 0.015, "rotar": 0.011, "inpaint": 0.01},
    "elevenlabs": {"efecto": 200, "musica": 2000, "voz": 300},
}
UNIDAD = {"meshy": "créditos", "pixellab": "USD", "elevenlabs": "créditos"}


def coste_meshy_3d(*, textura: bool = True, topologia: str | None = None, ultra: str | None = None,
                   low_poly: bool = False, textura_res: str | None = None, modelo: str | None = None) -> int:
    """Créditos de imagen→3D según la tabla de precios de Meshy (dic. 2026)."""
    if topologia:
        base = (10, 20) if (modelo or ("meshy-t3-preview" if topologia == "quad" else "meshy-t2.5")) == "meshy-t3-preview" else (5, 15)
    elif modelo == "meshy-6-lite":
        base = (5, 15)
    else:
        base = (20, 30)
    c = base[1] if textura else base[0]
    if textura and textura_res == "8k":
        c += 5
    if ultra and not topologia:
        c += 5
    if low_poly:
        c += 10
    return c


def _hoy() -> dt.date:
    return dt.date.today()


def proxima_renovacion(dia: int, hoy: dt.date | None = None) -> dt.date:
    hoy = hoy or _hoy()
    dia = max(1, min(28, int(dia)))
    f = hoy.replace(day=dia)
    if f <= hoy:
        y, m = (hoy.year + 1, 1) if hoy.month == 12 else (hoy.year, hoy.month + 1)
        f = dt.date(y, m, dia)
    return f


def estado(cfg, hoy: dt.date | None = None) -> list[dict]:
    hoy = hoy or _hoy()
    out = []
    for s in ("meshy", "pixellab", "elevenlabs"):
        fila = {"servicio": s, "configurado": pago.configurado(s), "unidad": UNIDAD[s]}
        if not fila["configurado"]:
            out.append(fila)
            continue
        try:
            if s == "meshy":
                b = pago.Meshy(cfg).saldo()
                fila.update(saldo=b.get("balance"), caduca=b.get("monthly_credits", 0),
                            permanentes=b.get("permanent_credits", 0))
                if b.get("monthly_resets_at"):
                    fila["renueva"] = dt.datetime.fromtimestamp(b["monthly_resets_at"] / 1000).date()
            elif s == "pixellab":
                b = pago.PixelLab(cfg).saldo()
                usd = (b.get("credits") or {}).get("usd")
                sub = b.get("subscription") or {}
                if sub.get("status") == "active":
                    # con suscripción se gastan generaciones del mes (caducan al renovar); los USD son aparte
                    fila.update(saldo=sub.get("generations"), caduca=sub.get("generations"), unidad="generaciones",
                                plan=sub.get("plan"), total=sub.get("total"), usd=usd)
                else:
                    fila.update(saldo=usd, caduca=None)
            else:
                b = pago.ElevenLabs(cfg).suscripcion()
                lim, usado = b.get("character_limit") or 0, b.get("character_count") or 0
                fila.update(saldo=max(0, lim - usado), caduca=max(0, lim - usado), plan=b.get("tier"))
                if b.get("next_character_count_reset_unix"):
                    fila["renueva"] = dt.datetime.fromtimestamp(b["next_character_count_reset_unix"]).date()
        except pago.PagoError as e:
            fila["error"] = str(e)
        if "renueva" not in fila and cfg is not None and cfg.get("creditos", f"{s}_renueva"):
            fila["renueva"] = proxima_renovacion(cfg.get("creditos", f"{s}_renueva"), hoy)
        if fila.get("renueva"):
            fila["dias"] = (fila["renueva"] - hoy).days
        out.append(fila)
    return out


def modo(fila: dict, cfg=None) -> str:
    """sobrado: caducan créditos pronto o queda mucho; justo: queda poco. Umbrales en [creditos]."""
    saldo = fila.get("saldo")
    if saldo is None:
        return "sin_datos"
    dias = fila.get("dias")
    aviso = (cfg.get("creditos", "dias_aviso") if cfg is not None else None) or 5
    minimo = {"meshy": 60, "pixellab": 1.0, "elevenlabs": 3000}[fila["servicio"]]
    if fila.get("unidad") == "generaciones":
        minimo = 50
    if cfg is not None and cfg.get("creditos", f"{fila['servicio']}_minimo") is not None:
        minimo = cfg.get("creditos", f"{fila['servicio']}_minimo")
    if saldo < minimo:
        return "justo"
    if dias is not None and dias <= aviso and (fila.get("caduca") or 0) > 0:
        return "sobrado"
    return "normal"


# ------------------------------------------------------------------ cola de mejoras
def _leer() -> list[dict]:
    return json.loads(COLA.read_text(encoding="utf-8")) if COLA.is_file() else []


def _escribir(filas: list[dict]) -> None:
    pago.REGISTRO.mkdir(exist_ok=True)
    COLA.write_text(json.dumps(filas, indent=2, ensure_ascii=False), encoding="utf-8")


def cola_añadir(asset: str, servicio: str, accion: str, *, importancia: str = "media", nota: str = "",
                proyecto: str = "", origen: str = "") -> dict:
    if servicio not in COSTE or accion not in COSTE[servicio]:
        raise ValueError(f"Acción desconocida {servicio}/{accion}. Opciones: "
                         + ", ".join(f"{s}/{a}" for s in COSTE for a in COSTE[s]))
    fila = {"id": uuid.uuid4().hex[:8], "asset": asset, "servicio": servicio, "accion": accion,
            "importancia": importancia, "nota": nota, "proyecto": proyecto, "origen": origen,
            "estado": "pendiente", "añadido": _hoy().isoformat()}
    filas = _leer()
    filas.append(fila)
    _escribir(filas)
    return fila


def cola(pendientes: bool = True) -> list[dict]:
    return [f for f in _leer() if not pendientes or f["estado"] == "pendiente"]


def cola_marcar(ident: str, estado: str = "hecho") -> dict:
    filas = _leer()
    for f in filas:
        if f["id"] == ident:
            f["estado"] = estado
            _escribir(filas)
            return f
    raise KeyError(ident)


_PESO = {"alta": 0, "media": 1, "baja": 2}


def propuesta(est: list[dict], cfg=None) -> list[dict]:
    """Para cada servicio con créditos a punto de caducar, qué entradas de la cola caben."""
    res = []
    for fila in est:
        if modo(fila, cfg) != "sobrado":
            continue
        s = fila["servicio"]
        hueco = fila.get("caduca") or 0
        elegidas = []
        for c in sorted(cola(), key=lambda c: (_PESO.get(c["importancia"], 1), c["añadido"])):
            if c["servicio"] != s:
                continue
            coste = COSTE[s][c["accion"]]
            if coste <= hueco:
                elegidas.append({**c, "coste": coste})
                hueco -= coste
        if elegidas:
            res.append({"servicio": s, "caducan": fila.get("caduca"), "dias": fila.get("dias"),
                        "renueva": str(fila.get("renueva")), "lote": elegidas,
                        "gasto": round(sum(e["coste"] for e in elegidas), 3)})
    return res


def texto_estado(est: list[dict], cfg=None) -> str:
    lin = []
    for f in est:
        if not f["configurado"]:
            lin.append(f"- {f['servicio']}: sin clave ({pago.SERVICIOS[f['servicio']]['env']})")
            continue
        if f.get("error"):
            lin.append(f"- {f['servicio']}: {f['error']}")
            continue
        t = f"- {f['servicio']}: {f.get('saldo')} {f['unidad']}"
        if f.get("total"):
            t += f" de {f['total']}"
        if f.get("plan"):
            t += f" [{f['plan']}]"
        if f.get("usd"):
            t += f" + {f['usd']} USD"
        if f.get("caduca"):
            t += f" ({f['caduca']} caducan"
            t += f" el {f['renueva']}, en {f['dias']} días)" if f.get("renueva") else ")"
        elif f.get("renueva"):
            t += f" · renueva el {f['renueva']} ({f['dias']} días)"
        t += f" · modo {modo(f, cfg)}"
        lin.append(t)
    return "\n".join(lin)
