"""Órdenes de Sparkloom 4.2: servicios de pago, créditos, biblioteca, normales y limpieza de pixel art."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import biblioteca, creditos, fuentes, limpiar, normales, pago


def say(d):
    print(json.dumps(d, indent=2, ensure_ascii=False, default=str))


def _out(cfg, a, sub: str) -> Path:
    d = Path(a.out) if getattr(a, "out", None) else cfg.out_dir / sub
    d.mkdir(parents=True, exist_ok=True)
    return d


def _guardar_en_biblioteca(cfg, a, archivos, *, nombre, tipo, licencia, origen, coste=""):
    if getattr(a, "sin_biblioteca", False):
        return None
    return biblioteca.añadir(cfg, archivos, nombre=nombre, tipo=tipo, licencia=licencia, origen=origen,
                             tags=(a.tags or "").split(",") if getattr(a, "tags", None) else [],
                             estilo=getattr(a, "estilo", "") or "", coste=coste, proyecto=cfg.profile)["id"]


# ------------------------------------------------------------------ créditos
def cmd_creditos(cfg, a):
    est = creditos.estado(cfg)
    if a.json:
        say({"estado": est, "propuesta": creditos.propuesta(est, cfg)})
        return 0
    print(creditos.texto_estado(est, cfg))
    for p in creditos.propuesta(est, cfg):
        print(f"\n⚡ {p['servicio']}: {p['caducan']} créditos caducan el {p['renueva']} (en {p['dias']} días). "
              f"Con ellos se puede hacer este lote de la cola ({p['gasto']}):")
        for e in p["lote"]:
            print(f"   - [{e['id']}] {e['asset']} ({e['accion']}, {e['importancia']}) {e['nota']}")
    return 0


def cmd_cola(cfg, a):
    if a.accion == "añadir":
        say(creditos.cola_añadir(a.asset, a.servicio, a.tipo, importancia=a.importancia, nota=a.nota or "",
                                 proyecto=cfg.profile, origen=a.origen or ""))
    elif a.accion in ("hecho", "descartar"):
        say(creditos.cola_marcar(a.asset, "hecho" if a.accion == "hecho" else "descartado"))
    else:
        say(creditos.cola(pendientes=not a.todo))
    return 0


def cmd_gastos(cfg, a):
    g = pago.gastos(a.desde)
    tot = {}
    for f in g:
        if isinstance(f.get("coste"), (int, float)):
            u = f.get("unidad") or {"meshy": "créditos", "elevenlabs": "créditos", "pixellab": "USD"}.get(f["servicio"], "")
            k = f"{f['servicio']} ({u})" if u else f["servicio"]
            tot[k] = round(tot.get(k, 0) + f["coste"], 4)
    say({"gastos": g[-a.ultimos:], "totales": tot})
    return 0


# ------------------------------------------------------------------ Meshy
def parece_pixel_art(f: Path) -> str | None:
    """Meshy necesita una ilustración: con un sprite ampliado reproduce los escalones de los píxeles."""
    from PIL import Image
    im = Image.open(f).convert("RGBA")
    if max(im.size) < 256:
        return f"solo {im.width}x{im.height} px"
    opaco = [c for c in im.getdata() if c[3] > 0]
    colores = len(set(opaco))
    if colores <= 96:
        return f"solo {colores} colores"
    # ampliado por vecino más cercano: casi todos los píxeles repiten el de al lado
    import numpy as np
    a = np.asarray(im.convert("RGB")).astype(np.int16)
    iguales = ((a[:, 1:] == a[:, :-1]).all(-1).mean() + (a[1:] == a[:-1]).all(-1).mean()) / 2
    if iguales > 0.9:
        return "bloques de píxeles repetidos (sprite ampliado)"
    return None


def cmd_nanobanana(cfg, a):
    from . import nanobanana as nb  # noqa: PLC0415
    nombre = a.nombre or nb._slug(a.prompt)
    d = Path(a.out) if a.out else cfg.out_dir / "imagenes" / nombre
    refs = [Path(r) for r in a.referencia or []]
    try:
        if a.via == "api":
            coste = f"~{nb.COSTE_1K * a.n:.2f} $" if a.tamano == "1K" else "según Google (más que a 1K)"
            pago.aprobar("gemini", f"{a.n} imagen(es) con Nano Banana 3 por API", coste, a.si)
            res = nb.con_api(cfg, a.prompt, d, nombre, n=a.n, transparente=a.transparente, aspecto=a.aspecto,
                             tamano=a.tamano, referencias=refs)
        else:
            res = nb.con_antigravity(a.prompt, d, nombre, n=a.n, transparente=a.transparente, capas=a.capas,
                                     aspecto=a.aspecto, referencias=refs)
    except (nb.NanoBananaError, pago.PagoError) as e:
        raise SystemExit(str(e)) from e
    if a.transparente:
        res["alfa_limpiado"] = {Path(f).name: nb.limpiar_alfa(f) for f in res["archivos"]}
    res["avisos"] = nb.revisar(res["archivos"], a.transparente)
    res["siguiente"] = ("míralas con Read; para pixel art pásalas por `sparkloom pixelize`/`limpiar`; como entrada de "
                        "Meshy, una ilustración de frente (no pixel art); a la biblioteca con `sparkloom biblioteca añadir`")
    say(res)


def cmd_meshy(cfg, a):
    m = pago.Meshy(cfg)
    if a.accion == "saldo":
        say(m.saldo())
        return 0
    d = _out(cfg, a, "meshy")
    nombre = a.nombre or (Path(a.entrada[0]).stem if a.entrada else "meshy")
    if a.accion == "imagen":
        if not a.aun_asi:
            for f in a.entrada:
                motivo = parece_pixel_art(Path(f))
                if motivo:
                    raise SystemExit(f"{Path(f).name} parece pixel art ({motivo}). Meshy copia los píxeles en 3D "
                                     "(pelo en escalones): usa una ilustración o la vista de frente de ComfyUI "
                                     "(`sparkloom views`). Si de verdad quieres esta imagen, repite con --aun-asi.")
        coste = creditos.coste_meshy_3d(textura=not a.sin_textura, topologia=a.topologia, ultra=a.ultra,
                                        low_poly=a.low_poly, textura_res=a.textura_res, modelo=a.modelo)
        pago.aprobar("meshy", f"imagen→3D de {nombre}" + (f" (smart topology {a.topologia})" if a.topologia else ""),
                     f"~{coste} créditos", a.si)
        tid = m.imagen_a_3d([Path(p) for p in a.entrada], textura=not a.sin_textura, pbr=not a.sin_pbr,
                            poligonos=a.poligonos, pose=a.pose, low_poly=a.low_poly, topologia=a.topologia,
                            ultra=a.ultra, textura_res=a.textura_res, realce=not a.sin_realce, modelo=a.modelo)
    elif a.accion == "retextura":
        pago.aprobar("meshy", f"retexturizar {nombre}", f"~{creditos.COSTE['meshy']['retextura']} créditos", a.si)
        tid = m.retexturizar(Path(a.entrada[0]), prompt=a.prompt,
                             imagen=Path(a.referencia) if a.referencia else None)
    elif a.accion == "rig":
        pago.aprobar("meshy", f"rig de {nombre}", f"~{creditos.COSTE['meshy']['rig']} créditos", a.si)
        tid = m.rig(Path(a.entrada[0]) if a.entrada else None, a.tarea, altura=a.altura or 0,
                    tipo="quadruped" if a.cuadrupedo else "biped", esqueleto=a.esqueleto)
    elif a.accion == "animar":
        acc = [int(x) for x in (a.acciones or "").split(",") if x]
        if not acc and not a.movimiento:
            raise SystemExit("animar: --acciones <ids de la librería> o --movimiento <tarea de `meshy movimiento`>")
        n = 1 if a.movimiento else len(acc)
        pago.aprobar("meshy", f"{n} animaciones", f"~{creditos.COSTE['meshy']['animacion'] * n} créditos", a.si)
        tid = m.animar(a.tarea, acc, movimiento=a.movimiento)
    elif a.accion == "movimiento":
        if not a.prompt:
            raise SystemExit('movimiento: --prompt "lo que hace" (en inglés, hasta 400 caracteres)')
        pago.aprobar("meshy", f"movimiento desde texto ({a.duracion} s)",
                     "créditos según Meshy (se apuntan al acabar; ver `meshy saldo`)", a.si)
        tid = m.movimiento(a.prompt, a.duracion, a.modo_movimiento)
    else:
        raise SystemExit(f"acción desconocida {a.accion}")
    print(f"Meshy: tarea {tid} lanzada, esperando…", file=sys.stderr)
    t = m.esperar(tid)
    pago.apuntar_gasto("meshy", a.accion, t.get("consumed_credits"), {"tarea": tid, "nombre": nombre})
    archivos = m.bajar(t, d, nombre)
    bid = None
    glbs = [p for p in archivos if p.suffix == ".glb"]
    if glbs:
        bid = _guardar_en_biblioteca(cfg, a, glbs + [p for p in archivos if p.suffix == ".png"][:1], nombre=nombre,
                                     tipo="modelo3d", licencia="MESHY-PRO", origen=f"meshy:{a.accion}",
                                     coste=f"{t.get('consumed_credits')} créditos")
    say({"tarea": tid, "creditos": t.get("consumed_credits"), "archivos": archivos, "biblioteca": bid,
         "siguiente": "sparkloom process <glb> para retopo/LOD/colisiones antes de usarlo en el motor"})
    return 0


# ------------------------------------------------------------------ PixelLab
def _meta_pl(img: Path) -> dict:
    """Descripción, vista y dirección con que se hizo una imagen de PixelLab (archivo .pixellab.json al lado)."""
    if not img:
        return {}
    f = Path(img).with_suffix(".pixellab.json")
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def _guardar_meta_pl(rutas, **meta) -> None:
    for r in rutas:
        Path(r).with_suffix(".pixellab.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def cmd_pixellab(cfg, a):
    p = pago.PixelLab(cfg)
    if a.accion == "saldo":
        say(p.saldo())
        return 0
    d = _out(cfg, a, "pixellab")
    nombre = a.nombre or "pixellab"
    if a.accion == "imagen":
        pago.aprobar("pixellab", f"imagen {a.ancho}x{a.alto}", "~0,01 USD", a.si)
        rutas = p.imagen(a.prompt, a.ancho, a.alto, d, nombre, vista=a.vista, direccion=a.direccion,
                         paleta=Path(a.paleta) if a.paleta else None, sin_fondo=not a.con_fondo)
        _guardar_meta_pl(rutas, prompt=a.prompt, vista=a.vista, direccion=a.direccion)
        tipo = "sprite"
    elif a.accion == "personaje":
        if not a.prompt:
            raise SystemExit("personaje necesita --prompt (no se ha gastado nada).")
        lado = a.lado or a.ancho
        coste = f"~{1 + -(-lado * lado * 8 // 65536)} generaciones" if a.modo == "v3" else "10-25 generaciones"
        pago.aprobar("pixellab", f"personaje {a.modo} de {lado}px en 8 direcciones", coste, a.si)
        vista = a.vista or "low top-down"
        r = p.personaje(a.prompt, lado, d, nombre, modo=a.modo, vista=vista,
                        referencia=Path(a.referencia) if a.referencia else None)
        rutas = r["archivos"]
        _guardar_meta_pl(rutas, prompt=a.prompt, vista=vista, character_id=r["character_id"], modo=a.modo)
        for f in rutas:   # la dirección de cada archivo, para animarlo después desde él
            m = _meta_pl(f)
            m["direccion"] = f.stem[len(nombre) + 1:]
            f.with_suffix(".pixellab.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        tipo = "sprite"
    elif a.accion == "animar" and (a.personaje or _meta_pl(a.referencia or "").get("character_id")):
        meta = _meta_pl(a.referencia or "")
        cid = a.personaje or meta["character_id"]
        if a.direcciones == "todas":
            dirs = list(pago.PixelLab.DIRECCIONES)
        else:
            dirs = a.direcciones.split(",") if a.direcciones else [a.direccion or meta.get("direccion") or "south"]
        pago.aprobar("pixellab", f"animación '{a.plantilla or a.accion_texto}' ({a.modo_animacion}) en {len(dirs)} "
                     f"dirección(es)", f"~{len(dirs)}-{2 * len(dirs)} generaciones", a.si)
        rutas = p.animar_personaje(cid, a.accion_texto, d, nombre, direcciones=dirs, fotogramas=a.fotogramas,
                                   modo=a.modo_animacion, plantilla=a.plantilla)
        tipo = "animacion"
    elif a.accion == "animar":
        # sin personaje guardado: modelo v3 desde la imagen. Sin descripción PixelLab inventa a otro.
        meta = _meta_pl(a.referencia)
        prompt = a.prompt or meta.get("prompt")
        if not prompt:
            raise SystemExit("animar necesita describir al personaje: pasa --prompt con la misma descripción "
                             "que usaste para crearlo (no se ha gastado nada).")
        pago.aprobar("pixellab", f"animación v3 '{a.accion_texto}' desde la imagen", "~1-2 generaciones", a.si)
        rutas = p.animar_imagen_v3(Path(a.referencia), f"{prompt}, {a.accion_texto}", d, nombre,
                                   fotogramas=a.fotogramas)
        tipo = "animacion"
    elif a.accion == "rotar":
        dirs = a.a.split(",") if a.a else [x for x in pago.PixelLab.DIRECCIONES if x != (a.direccion or "south")]
        pago.aprobar("pixellab", f"rotar a {len(dirs)} direcciones", f"~{0.011 * len(dirs):.3f} USD", a.si)
        rutas = []
        for to in dirs:
            nuevas = p.rotar(Path(a.referencia), a.direccion or "south", to, d, f"{nombre}_{to}", a.ancho)
            meta = _meta_pl(a.referencia)
            _guardar_meta_pl(nuevas, prompt=a.prompt or meta.get("prompt"), vista=a.vista or meta.get("vista"),
                             direccion=to)
            rutas += nuevas
        tipo = "sprite"
    elif a.accion == "v2":
        cuerpo = json.loads(Path(a.cuerpo).read_text(encoding="utf-8")) if a.cuerpo and Path(a.cuerpo).is_file() else json.loads(a.cuerpo or "{}")
        pago.aprobar("pixellab", f"v2/{a.endpoint}", "según el endpoint (ver PixelLab)", a.si)
        rutas = p.llamar_v2(a.endpoint, cuerpo, d, nombre)
        tipo = "animacion" if "anim" in a.endpoint else "sprite"
    else:
        raise SystemExit(f"acción desconocida {a.accion}")
    res = {"archivos": rutas}
    if a.limpiar and rutas:
        res["limpio"] = limpiar.limpiar(rutas, d / f"{nombre}_limpio", colores=a.colores, paleta=a.paleta,
                                        lado=a.lado, fps=a.fps, normales_luz=a.normales)
    res["biblioteca"] = _guardar_en_biblioteca(cfg, a, rutas, nombre=nombre, tipo=tipo, licencia="PIXELLAB",
                                               origen=f"pixellab:{a.accion}")
    say(res)
    return 0


# ------------------------------------------------------------------ ElevenLabs
def cmd_eleven(cfg, a):
    e = pago.ElevenLabs(cfg)
    if a.accion == "saldo":
        say(e.suscripcion())
        return 0
    if a.accion == "voces":
        say([{"id": v.get("voice_id"), "nombre": v.get("name"), "etiquetas": v.get("labels")} for v in e.voces()])
        return 0
    if a.accion == "lote":
        from . import eleven_lote
        meta, piezas = eleven_lote.cargar(Path(a.texto))
        est = sum(eleven_lote.estimar(p) for p in piezas)
        pago.aprobar("elevenlabs", f"lote '{meta.get('nombre') or Path(a.texto).stem}' ({len(piezas)} piezas)",
                     f"~{est} créditos (tope {a.tope or 'ninguno'})", a.si)
        say(eleven_lote.correr(cfg, Path(a.texto), _out(cfg, a, "audio_pago"), tope=a.tope,
                               biblio=not a.sin_biblioteca, solo=(a.solo or "").split(",") if a.solo else None))
        return 0
    d = _out(cfg, a, "audio_pago")
    nombre = a.nombre or a.accion
    if a.accion == "diseñar":
        pago.aprobar("elevenlabs", f"diseñar voz '{nombre}'", "~100-250 créditos", a.si)
        res = e.diseñar_voz(a.texto, d / "voces_diseño", nombre, texto=a.muestra)
        say({"muestras": res, "siguiente": f"sparkloom eleven crear-voz <generated_voice_id> --nombre {nombre} --desc \"...\""})
        return 0
    if a.accion == "crear-voz":
        say({"voice_id": e.crear_voz(nombre, a.desc or nombre, a.texto)})
        return 0
    if a.accion == "efecto":
        est = f"~{int(10 * a.segundos)} créditos" if a.segundos else "~100 créditos"
        pago.aprobar("elevenlabs", f"efecto '{a.texto[:40]}'", est, a.si)
        f = e.efecto(a.texto, d / f"{nombre}.mp3", segundos=a.segundos, bucle=a.bucle)
        tipo = "sonido"
    elif a.accion == "musica":
        pago.aprobar("elevenlabs", f"música de {a.segundos or 60}s",
                     f"~{int((a.segundos or 60) / 60 * 750)} créditos (Starter: tope de 17 min de música al mes)", a.si)
        f = e.musica(a.texto, d / f"{nombre}.mp3", segundos=a.segundos or 60, instrumental=not a.con_voz)
        tipo = "musica"
    elif a.accion == "voz":
        if not a.voz:
            raise SystemExit("Falta --voz <id> (lista: sparkloom eleven voces)")
        pago.aprobar("elevenlabs", f"voz ({len(a.texto)} caracteres)", f"~{len(a.texto)} créditos", a.si)
        f = e.voz(a.texto, a.voz, d / f"{nombre}.mp3", modelo=a.modelo or "eleven_multilingual_v2")
        tipo = "voz"
    else:
        raise SystemExit(f"acción desconocida {a.accion}")
    g = pago.gastos()
    coste = f"{g[-1].get('coste')} créditos ElevenLabs" if g and g[-1].get("servicio") == "elevenlabs" else ""
    bid = _guardar_en_biblioteca(cfg, a, [f], nombre=nombre, tipo=tipo, licencia="ELEVENLABS",
                                 origen=f"elevenlabs:{a.accion}", coste=coste)
    say({"archivo": f, "biblioteca": bid})
    return 0


# ------------------------------------------------------------------ biblioteca
def cmd_biblioteca(cfg, a):
    if a.accion == "buscar":
        res = biblioteca.buscar(cfg, a.texto or "", tipo=a.tipo, estilo=a.estilo, solo_comercial=not a.todas)
        say([{k: f[k] for k in ("id", "nombre", "tipo", "licencia", "origen", "estilo", "proyectos")} for f in res[:a.max]])
    elif a.accion == "añadir":
        # el primer archivo cae en `texto` (el posicional de búsqueda): también es un archivo
        archivos = ([a.texto] if a.texto else []) + list(a.archivos)
        say(biblioteca.añadir(cfg, [Path(x) for x in archivos], nombre=a.nombre, tipo=a.tipo or "otro",
                              licencia=a.licencia, origen=a.origen or "manual", autor=a.autor or "",
                              url=a.url or "", tags=(a.tags or "").split(","), estilo=a.estilo or "",
                              proyecto=cfg.profile))
    elif a.accion == "usar":
        if a.godot:   # instalarlo en el juego como uno generado (material, escala y colisión, créditos)
            from . import biblioteca_motor
            from .cli import install, process
            say(biblioteca_motor.instalar(cfg, a.texto, process=process, install=install, nombre=a.nombre,
                                          altura=a.altura, colision=a.colision, relieve=a.relieve or 0.0))
            return 0
        dest = Path(a.dest) if a.dest else cfg.out_dir / "biblioteca"
        say({"copiado": biblioteca.usar(cfg, a.texto, a.proyecto or cfg.profile, dest)})
    elif a.accion == "creditos":
        md = biblioteca.creditos_md(cfg, a.proyecto or cfg.profile)
        if a.dest:
            Path(a.dest).write_text(md, encoding="utf-8")
        print(md)
    elif a.accion == "polyhaven":
        say(biblioteca.polyhaven_buscar(a.texto or "", a.tipo_ph))
    elif a.accion == "web":
        if a.fuente == "todas":
            res = fuentes.buscar_web(a.texto or "", a.tipo or "modelo3d", a.max)
        elif a.fuente == "ambientcg":
            res = {"ambientcg": fuentes.ambientcg_buscar(a.texto or "", a.tipo or "textura", a.max)}
        elif a.fuente == "polypizza":
            res = {"polypizza": fuentes.polypizza_buscar(a.texto or "", a.max, max_tris=a.max_tris)}
        elif a.fuente == "freesound":
            res = {"freesound": fuentes.freesound_buscar(a.texto or "", a.max, max_segundos=a.max_segundos,
                                                         solo_cc0=a.solo_cc0)}
        elif a.fuente == "sketchfab":
            res = {"sketchfab": fuentes.sketchfab_buscar(a.texto or "", a.max, max_tris=a.max_tris)}
        else:
            res = {"polyhaven": biblioteca.polyhaven_buscar(a.texto or "", a.tipo_ph)}
        if a.lamina:
            slug = re.sub(r"[^a-z0-9]+", "-", (a.texto or "todo").lower()).strip("-") or "todo"
            res["_lamina"] = fuentes.lamina_resultados(res, cfg.out_dir / "_biblioteca" / slug)
        say(res)
    elif a.accion == "importar":
        f = a.fuente if a.fuente != "todas" else "polyhaven"
        if f == "ambientcg":
            say(fuentes.ambientcg_importar(cfg, a.texto, a.resolucion, proyecto=cfg.profile))
        elif f == "polypizza":
            say(fuentes.polypizza_importar(cfg, a.texto, proyecto=cfg.profile))
        elif f == "sketchfab":
            say(fuentes.sketchfab_importar(cfg, a.texto, proyecto=cfg.profile))
        elif f == "freesound":
            say(fuentes.freesound_importar(cfg, a.texto, proyecto=cfg.profile))
        else:
            say(biblioteca.polyhaven_importar(cfg, a.texto, a.tipo_ph, a.resolucion, proyecto=cfg.profile))
    elif a.accion == "paquete":
        say(fuentes.importar_paquete(cfg, Path(a.texto), autor=a.autor or "desconocido", licencia=a.licencia
                                     if a.licencia != "PROPIA" else "CC0", url=a.url or "", estilo=a.estilo or "",
                                     tipos=tuple((a.tipos or "modelo3d,sonido").split(","))))
    elif a.accion == "ruta":
        print(biblioteca.raiz(cfg))
    return 0


# ------------------------------------------------------------------ normales / limpiar / vista
def cmd_normales(cfg, a):
    ent = Path(a.entrada)
    archivos = sorted(ent.glob("*.png")) if ent.is_dir() else [ent]
    archivos = [f for f in archivos if not f.stem.endswith(("_normal", "_rugosidad", "_profundidad"))]
    out = []
    for f in archivos:
        m = normales.generar(f, Path(a.out) if a.out else None, fuerza=a.fuerza, forma=a.forma,
                             brillo=a.brillo, repetible=a.repetible, invertir_brillo=a.invertir)
        if a.godot:
            m.update(normales.godot_recursos(f, m, a.godot, Path(m["normal"]).parent))
        out.append({"imagen": str(f), **m})
    say(out)
    return 0


def cmd_vista_material(cfg, a):
    from . import blender
    alb = Path(a.albedo)
    base = alb.with_name(alb.stem)
    n = Path(a.normal) if a.normal else Path(f"{base}_normal.png")
    r = Path(a.rugosidad) if a.rugosidad else Path(f"{base}_rugosidad.png")
    if not n.is_file():
        m = normales.generar(alb, repetible=True)
        n, r = Path(m["normal"]), Path(m["rugosidad"])
    out = Path(a.out) if a.out else alb.with_name(alb.stem + "_vista.png")
    res = blender.run(cfg.get("blender", "exe"), "vista_material.py",
                      {"albedo": str(alb.resolve()), "normal": str(n.resolve()),
                       "rugosidad": str(r.resolve()) if r.is_file() else "", "output": str(out.resolve()),
                       "pixel": a.pixel, "repetir": a.repetir, "fuerza_normal": a.fuerza, "luz": a.luz})
    if a.pixel:
        from PIL import Image
        from . import pixel as _px
        im = _px.binarize_alpha(Image.open(out).convert("RGBA"))
        pal = _px.shared_palette([im], a.colores)          # render convertido en pixel art de verdad
        im = _px.map_to_palette(im, pal)
        if a.ampliar > 1:
            im = im.resize((im.width * a.ampliar, im.height * a.ampliar), Image.NEAREST)
        im.save(out)
    say(res)
    return 0


def cmd_limpiar(cfg, a):
    out = Path(a.out) if a.out else cfg.out_dir / "limpio" / Path(a.entradas[0]).stem
    exe = cfg.get("aseprite", "exe") if a.aseprite else None
    say(limpiar.limpiar([Path(x) for x in a.entradas], out, colores=a.colores, paleta=a.paleta, lado=a.lado,
                        alto=a.alto, contorno=a.contorno, huerfanos=not a.con_huerfanos, fps=a.fps,
                        normales_luz=a.normales, res_path=a.res, aseprite_exe=exe))
    return 0


# ------------------------------------------------------------------ parsers
def add_parsers(sp):
    s = sp.add_parser("creditos", help="saldo de Meshy, PixelLab y ElevenLabs, cuándo renuevan y qué hacer con lo que caduca")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_creditos)

    s = sp.add_parser("cola", help="cola de mejoras: assets a rehacer con pago cuando sobren créditos")
    s.add_argument("accion", nargs="?", default="ver", choices=["ver", "añadir", "hecho", "descartar"])
    s.add_argument("asset", nargs="?", help="nombre/ruta del asset (añadir) o id (hecho/descartar)")
    s.add_argument("--servicio", choices=list(creditos.COSTE))
    s.add_argument("--tipo", help="acción: imagen3d, retextura, rig, personaje8, animacion, efecto, musica, voz...")
    s.add_argument("--importancia", default="media", choices=["alta", "media", "baja"])
    s.add_argument("--nota")
    s.add_argument("--origen")
    s.add_argument("--todo", action="store_true", help="incluir hechos y descartados")
    s.set_defaults(fn=cmd_cola)

    s = sp.add_parser("gastos", help="lo gastado en servicios de pago (registro/gastos.jsonl)")
    s.add_argument("--desde", help="AAAA-MM-DD")
    s.add_argument("--ultimos", type=int, default=30)
    s.set_defaults(fn=cmd_gastos)

    s = sp.add_parser("nanobanana", help="imágenes con Nano Banana 3 (Google): por Antigravity con tu cuenta (por defecto) o por API (pago, --si)")
    s.add_argument("prompt", help="qué imagen (mejor en inglés)")
    s.add_argument("--via", choices=["antigravity", "api"], default="antigravity")
    s.add_argument("--n", type=int, default=1, help="cuántas imágenes")
    s.add_argument("--transparente", action="store_true", help="fondo transparente (sprites, iconos, objetos)")
    s.add_argument("--capas", action="store_true", help="antigravity: además, separada en capas")
    s.add_argument("--aspecto", default="1:1", help="1:1, 16:9, 9:16, 4:3, 3:2...")
    s.add_argument("--tamano", default="1K", choices=["1K", "2K", "4K"], help="api: resolución (1K = 0,034 $)")
    s.add_argument("--referencia", nargs="*", help="imágenes de referencia de estilo o diseño")
    s.add_argument("--nombre")
    s.add_argument("--out")
    s.add_argument("--si", action="store_true", help="api: el usuario ya aprobó el gasto")
    s.set_defaults(fn=cmd_nanobanana)

    s = sp.add_parser("meshy", help="Meshy por API: imagen→3D, retextura, rig, animar, movimiento (animación desde texto), saldo (pide --si para gastar)")
    s.add_argument("accion", choices=["saldo", "imagen", "retextura", "rig", "animar", "movimiento"])
    s.add_argument("entrada", nargs="*", help="imagen(es) (1-4 vistas, la primera de frente) o .glb")
    s.add_argument("--nombre")
    s.add_argument("--sin-textura", action="store_true")
    s.add_argument("--sin-pbr", action="store_true")
    s.add_argument("--poligonos", type=int, help="remallado a este número de polígonos")
    s.add_argument("--pose", choices=["a-pose", "t-pose"], help="para personajes que vas a riggear")
    s.add_argument("--aun-asi", action="store_true", help="manda la imagen aunque parezca pixel art")
    s.add_argument("--low-poly", action="store_true", help="añade versión low poly (Meshy 7.5, +10)")
    s.add_argument("--topologia", choices=["quad", "triangle"],
                   help="smart topology: malla limpia para juego sin retopología (quad: meshy-t3-preview ~20; triangle: meshy-t2.5 ~15)")
    s.add_argument("--modelo", help="ai_model de Meshy (latest, meshy-7.5, meshy-6-lite, meshy-t2, meshy-t2.5, meshy-t3-preview)")
    s.add_argument("--ultra", choices=["2k", "4k"], help="geometría Ultra (+5; no con smart topology)")
    s.add_argument("--textura-res", choices=["2k", "4k", "8k"], help="resolución de textura (8k +5)")
    s.add_argument("--sin-realce", action="store_true", help="respeta la imagen tal cual (no con smart topology)")
    s.add_argument("--prompt", help="retextura: estilo del material")
    s.add_argument("--referencia", help="retextura: imagen de estilo")
    s.add_argument("--tarea", help="rig/animar: id de la tarea anterior")
    s.add_argument("--altura", type=float, help="rig: altura en metros")
    s.add_argument("--esqueleto", choices=pago.Meshy.ESQUELETOS,
                   help="rig: plantilla de esqueleto (meshyrig, mixamo, ue5_mannequin...); sin ella decide Meshy")
    s.add_argument("--cuadrupedo", action="store_true")
    s.add_argument("--acciones", help="animar: ids de la librería de Meshy separados por comas (1-10, un solo archivo)")
    s.add_argument("--movimiento", help="animar: id de una tarea de `meshy movimiento` (en vez de --acciones)")
    s.add_argument("--duracion", type=float, default=3.0, help="movimiento: 2-10 s, en pasos de 0,5")
    s.add_argument("--modo-movimiento", choices=["prime", "swift"], default="prime", help="movimiento: prime (FBX) o swift (BVH)")
    _comunes(s)
    s.set_defaults(fn=cmd_meshy)

    s = sp.add_parser("pixellab", help="PixelLab por API: personaje (8 direcciones, modelos v3/Pro), animar, imagen, rotar, v2, saldo")
    s.add_argument("accion", choices=["saldo", "personaje", "imagen", "animar", "rotar", "v2"])
    s.add_argument("--modo", choices=["v3", "pro"], default="v3",
                   help="personaje: v3 (~2 generaciones a 64 px) o pro (10-25, más calidad)")
    s.add_argument("--personaje", help="animar: character_id de PixelLab (si no, se lee del .pixellab.json de --referencia)")
    s.add_argument("--modo-animacion", choices=["v3", "pixminimax", "skeleton-v3"], default="v3",
                   help="animar: v3 (por defecto), pixminimax (beta, hasta 40 fotogramas), skeleton-v3")
    s.add_argument("--plantilla", help="animar: movimiento de la web (walking, running, full sprinting, idle breathing, punch...)")
    s.add_argument("--direcciones", help="animar: direcciones separadas por comas, o 'todas' (por defecto la de --direccion o south)")
    s.add_argument("--prompt", default="")
    s.add_argument("--ancho", type=int, default=64)
    s.add_argument("--alto", type=int, default=64)
    s.add_argument("--vista", choices=["side", "low top-down", "high top-down"])
    s.add_argument("--direccion", choices=pago.PixelLab.DIRECCIONES)
    s.add_argument("--a", help="rotar: direcciones destino separadas por comas (por defecto las otras 7)")
    s.add_argument("--referencia", help="imagen del personaje (animar/rotar)")
    s.add_argument("--accion-texto", default="walk", help="animar: walk, run, attack, idle...")
    s.add_argument("--fotogramas", type=int, default=8)
    s.add_argument("--endpoint", help="v2: p. ej. create-character-with-8-directions")
    s.add_argument("--cuerpo", help="v2: JSON (texto o archivo) con los parámetros del endpoint")
    s.add_argument("--paleta", help="paleta del juego (hex/png) para forzar colores y para limpiar")
    s.add_argument("--con-fondo", action="store_true")
    s.add_argument("--limpiar", action="store_true", help="pasa el resultado por `sparkloom limpiar`")
    s.add_argument("--colores", type=int, default=24)
    s.add_argument("--lado", type=int)
    s.add_argument("--fps", type=float, default=8)
    s.add_argument("--normales", action="store_true", help="normales por fotograma para luces 2D")
    s.add_argument("--nombre")
    _comunes(s)
    s.set_defaults(fn=cmd_pixellab)

    s = sp.add_parser("eleven", help="ElevenLabs por API: efecto, musica, voz, voces, saldo, diseñar y crear-voz (voces nuevas), lote (TOML, reanudable)")
    s.add_argument("accion", choices=["saldo", "voces", "efecto", "musica", "voz", "diseñar", "crear-voz", "lote"])
    s.add_argument("texto", nargs="?", default="",
                   help="prompt; en diseñar, la descripción de la voz; en crear-voz, el generated_voice_id; en lote, el .toml")
    s.add_argument("--tope", type=int, help="lote: para al gastar estos créditos")
    s.add_argument("--solo", help="lote: solo estas piezas (nombres separados por comas)")
    s.add_argument("--muestra", help="diseñar: frase que dice la voz (100-1000 caracteres; si no, la inventa)")
    s.add_argument("--desc", help="crear-voz: descripción que se guarda con la voz")
    s.add_argument("--modelo", help="voz: eleven_multilingual_v2 (1 crédito/carácter) o eleven_flash_v2_5 (0,5)")
    s.add_argument("--segundos", type=float)
    s.add_argument("--bucle", action="store_true", help="efecto que se repite sin corte")
    s.add_argument("--con-voz", action="store_true", help="música con letra (por defecto instrumental)")
    s.add_argument("--voz", help="id de voz (sparkloom eleven voces)")
    s.add_argument("--nombre")
    _comunes(s)
    s.set_defaults(fn=cmd_eleven)

    s = sp.add_parser("biblioteca", help="biblioteca compartida: buscar (local), web (Poly Haven, ambientCG, Poly Pizza, Freesound), importar, paquete (Kenney/Quaternius), usar, creditos")
    s.add_argument("accion", choices=["buscar", "web", "añadir", "usar", "creditos", "polyhaven", "importar", "paquete", "ruta"])
    s.add_argument("texto", nargs="?", help="búsqueda, id (usar/importar) o zip/carpeta (paquete)")
    s.add_argument("--fuente", default="todas", choices=["todas", "polyhaven", "ambientcg", "polypizza", "freesound", "sketchfab"])
    s.add_argument("--godot", action="store_true", help="usar: instalar en el juego del perfil (material, escala, colisión)")
    s.add_argument("--altura", type=float, help="usar --godot: altura real del modelo en metros")
    s.add_argument("--colision", choices=["convex", "trimesh", "none"], help="usar --godot: forma de colisión")
    s.add_argument("--relieve", type=float, nargs="?", const=3.0,
                   help="usar --godot (texturas): relieve falso por paralaje con el mapa de altura (3 = normal; 5 o más, más hondo pero de cerca emborrona los cantos; hasta 16)")
    s.add_argument("--lamina", action="store_true", help="web: descarga las miniaturas y monta una lámina numerada para elegir viendo")
    s.add_argument("--max-tris", type=int)
    s.add_argument("--max-segundos", type=float)
    s.add_argument("--solo-cc0", action="store_true")
    s.add_argument("--tipos", help="paquete: tipos a catalogar (modelo3d,sonido,sprite,hdri)")
    s.add_argument("archivos", nargs="*")
    s.add_argument("--tipo", choices=biblioteca.TIPOS)
    s.add_argument("--estilo")
    s.add_argument("--todas", action="store_true", help="incluir licencias no comerciales")
    s.add_argument("--max", type=int, default=20)
    s.add_argument("--nombre")
    s.add_argument("--licencia", default="PROPIA")
    s.add_argument("--origen")
    s.add_argument("--autor")
    s.add_argument("--url")
    s.add_argument("--tags")
    s.add_argument("--proyecto")
    s.add_argument("--dest")
    s.add_argument("--tipo-ph", default="models", choices=["models", "textures", "hdris"])
    s.add_argument("--resolucion", default="1k", help="1k, 2k, 4k... (ambientCG: también 2K-JPG)")
    s.set_defaults(fn=cmd_biblioteca)

    s = sp.add_parser("normales", help="mapas de normales, rugosidad y profundidad de un sprite/tile (o carpeta)")
    s.add_argument("entrada")
    s.add_argument("--out")
    s.add_argument("--fuerza", type=float, default=2.0)
    s.add_argument("--forma", type=float, help="volumen desde el borde (0 = nada; por defecto 0,65 en sprites)")
    s.add_argument("--brillo", type=float, default=0.35, help="relieve del sombreado dibujado")
    s.add_argument("--repetible", action="store_true", help="tile sin costuras")
    s.add_argument("--invertir", action="store_true", help="lo oscuro sobresale (p. ej. pintura sobre fondo claro)")
    s.add_argument("--godot", metavar="RES_DIR", help="escribe CanvasTexture y StandardMaterial3D apuntando a res://...")
    s.set_defaults(fn=cmd_normales)

    s = sp.add_parser("vista-material", help="previsualiza una textura con sus mapas en una superficie ondulada (Blender)")
    s.add_argument("albedo")
    s.add_argument("--normal")
    s.add_argument("--rugosidad")
    s.add_argument("--out")
    s.add_argument("--pixel", type=int, default=170, help="ancho del render antes de ampliar (0 = alta resolución)")
    s.add_argument("--ampliar", type=int, default=4)
    s.add_argument("--repetir", type=int, default=1)
    s.add_argument("--fuerza", type=float, default=0.8)
    s.add_argument("--luz", type=float, default=4.0)
    s.add_argument("--colores", type=int, default=20, help="paleta del render en modo pixel")
    s.set_defaults(fn=cmd_vista_material)

    s = sp.add_parser("limpiar", help="limpia pixel art de fuera: paleta común, huérfanos, alinea fotogramas, hoja y Godot")
    s.add_argument("entradas", nargs="+", help="PNGs o carpetas (una subcarpeta por animación)")
    s.add_argument("--out")
    s.add_argument("--colores", type=int, default=24)
    s.add_argument("--paleta")
    s.add_argument("--lado", type=int, help="lienzo final (p. ej. 64)")
    s.add_argument("--alto", type=int)
    s.add_argument("--contorno", action="store_true")
    s.add_argument("--con-huerfanos", action="store_true", help="no quitar píxeles sueltos")
    s.add_argument("--fps", type=float, default=8)
    s.add_argument("--normales", action="store_true", help="hoja de normales para luces 2D")
    s.add_argument("--res", help="ruta res:// de la hoja para el SpriteFrames de Godot")
    s.add_argument("--aseprite", action="store_true", help="exporta también sprite.aseprite con etiquetas")
    s.set_defaults(fn=cmd_limpiar)


def _comunes(s):
    s.add_argument("--out")
    s.add_argument("--si", action="store_true", help="el usuario ya ha aprobado este gasto")
    s.add_argument("--sin-biblioteca", action="store_true")
    s.add_argument("--tags")
    s.add_argument("--estilo")
