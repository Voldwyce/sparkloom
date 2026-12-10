"""Comandos de sonido: earshot (oído), labios, subtítulos y música por capas.
Se registran en build_parser de cli.py a través de cli_extra.add_parsers."""
from __future__ import annotations

import json

from pathlib import Path

from . import herramientas, speech
from . import music_layers, pixel

from .cli_comun import C, godot_helper, project_info, res_of


# ------------------------------------------------------------------ voces: labios y subtítulos
def cmd_lipsync(cfg, a):
    res = {}
    for f in map(Path, a.files):
        r = speech.lipsync(f, a.text, lang=a.lang or cfg.get("project", "idioma") or "es")
        res[f.name] = {"bocas": len(r["mouthCues"]), "metodo": r["metodo"],
                       "archivo": str(f.with_name(f.stem + "_labios.json"))}
    if not speech.rhubarb_exe():
        res["nota"] = "Sin Rhubarb Lip Sync: bocas por volumen. Con Rhubarb (MIT) en el PATH salen por fonemas."
    C().say(res)


def cmd_subs(cfg, a):
    man_f = Path(a.dialogos) if a.dialogos else cfg.out_dir / "voces" / "dialogos.json"
    man = json.loads(man_f.read_text(encoding="utf-8"))
    ids = a.ids or list(man)
    lines = [{**man[i], "mostrar_nombre": a.names} for i in ids if i in man]
    cues = speech.build_cues(lines)
    out = cfg.out_dir / "voces" / "subtitulos"
    out.mkdir(parents=True, exist_ok=True)
    name = a.name or "dialogo"
    (out / f"{name}.srt").write_text(speech.srt(cues), encoding="utf-8")
    (out / f"{name}.vtt").write_text(speech.vtt(cues), encoding="utf-8")
    C().say({"srt": str(out / f"{name}.srt"), "vtt": str(out / f"{name}.vtt"), "bloques": len(cues),
             "segundos": round(cues[-1]["fin"], 2) if cues else 0})


# ------------------------------------------------------------------ música por capas
def cmd_music_layers(cfg, a):
    cli = C()
    src = Path(a.track)
    name = a.name or cli.slugify(src.stem + " capas")
    d = cfg.out_dir / "sonido" / name
    res = music_layers.build(src, d, name, use_demucs=not a.no_demucs)
    waves = []
    for lname, info in res["capas"].items():
        w = d / f"{Path(info['archivo']).stem}_wave.png"
        from . import audio
        audio.waveform_png(audio.read(Path(info["archivo"])), w, title=f"{lname} · {info['rms_db']} dB")
        waves.append(w)
    res["ondas"] = str(pixel.contact_sheet(waves, d / "_ondas.png", cols=1, cell=320, checker=False))
    if a.godot:
        files = [Path(f) for f in res["archivos"]]
        res["instalado"] = cli.install(cfg, files, "audio/musica", name, extra={"capas": list(res["capas"]),
                                                                                "bucle": True, "sonido": "music"})
        root, sub, eid = project_info(cfg)
        if eid == "godot":
            t = root / sub / "audio" / "musica" / name / f"{name}.tres"
            t.write_text(music_layers.godot_synchronized([res_of(cfg, "audio", "musica", name, f.name) for f in files]),
                         encoding="utf-8")
            for f in files:
                (t.parent / f"{f.name}.import").write_text(
                    __import__("sparkloom.godot", fromlist=["loop_import"]).loop_import(
                        res_of(cfg, "audio", "musica", name, f.name)), encoding="utf-8")
            res["godot"] = {"stream": str(t), "script": godot_helper(cfg, "music/sparkloom_music.gd")}
    cli.log(d, "music_layers", res)
    cli.say(res)


def ondas(archivos: list, d: Path) -> str | None:
    """Hoja con la forma de onda de cada sonido (Claude no oye: así ve silencios, cortes y picos)."""
    from . import audio  # noqa: PLC0415
    ws = []
    for f in archivos:
        try:
            x = audio.read(Path(f))
        except Exception:  # noqa: BLE001  (un formato que no lee no debe parar el resto)
            continue
        ws.append(audio.waveform_png(x, d / "_ondas" / f"{Path(f).stem}.png", w=480, h=90,
                                     title=f"{Path(f).name} · {len(x) / audio.SR:.2f} s"))
    if not ws:
        return None
    from PIL import Image  # noqa: PLC0415  (tiras en rejilla: las celdas cuadradas dejaban la hoja casi vacía)
    cols, w, h = 3, 480, 90
    hoja = Image.new("RGB", (cols * w + (cols - 1) * 4, -(-len(ws) // cols) * (h + 4)), (12, 12, 16))
    for i, f in enumerate(ws):
        hoja.paste(Image.open(f), ((i % cols) * (w + 4), (i // cols) * (h + 4)))
    hoja.save(d / "_ondas.png")
    return str(d / "_ondas.png")


def cmd_oido(cfg, a):
    """earshot: hacer efectos gratis en CPU y escuchar audio (Claude no oye)."""
    from . import oido  # noqa: PLC0415
    from .cli import engine_id, install_audio, slugify  # noqa: PLC0415
    try:
        if a.accion == "hacer":
            nombre = a.nombre or slugify(a.texto)
            res = oido.hacer(a.texto, cfg.out_dir / "sonido" / nombre, nombre, n=a.n, formato=a.formato,
                             seed=a.seed, mono=a.mono)
            if a.godot and res["audios"]:
                res["instalado"] = install_audio(cfg, res, "audio/sfx", randomizer=True)
                res["motor_juego"] = engine_id(cfg)
        elif a.accion == "conjunto":
            d = cfg.out_dir / "sonido" / f"conjunto_{a.texto}"
            res = oido.conjunto(a.texto, d, formato=a.formato)
            res["ondas"] = ondas(res["archivos"], d)
            if a.revisar:   # ¿suena cada uno a lo que dice su nombre?
                res["revision"] = [{"archivo": Path(f).name, **{k: v for k, v in oido.escuchar(
                    Path(f), oido.pedido_desde_nombre(Path(f))).items() if k in ("encaja", "z", "suena_a")}}
                    for f in res["archivos"]]
                res["como_leerlo"] = (
                    "suena_a es lo que oye earshot (fuentes físicas: kalimba, golpe seco, burbujas). El veredicto "
                    "«encaja» solo vale para sonidos de algo físico (puerta, agua, pasos, golpes): para interfaz y "
                    "recompensas (menú, subir de nivel) sale «no match» aunque estén bien, porque su vocabulario no "
                    "tiene esas funciones. Si un sonido físico no encaja, rehazlo con `sparkloom oido hacer "
                    "\"<qué suena, de qué material>\"` o búscalo en la biblioteca; la última palabra es del usuario.")
        elif a.accion == "escuchar":
            res = oido.escuchar(Path(a.texto), a.descripcion)
        else:
            res = oido.repasar(Path(a.texto), Path(a.video) if a.video else None)
    except herramientas.HerramientaError as e:
        raise SystemExit(str(e)) from e
    print(json.dumps(res, ensure_ascii=False, indent=2))


def add_parsers(sp):
    s = sp.add_parser("oido", help="earshot: efectos gratis en CPU (hacer, conjunto) y escuchar audio (escuchar, repasar)")
    s.add_argument("accion", choices=["hacer", "conjunto", "escuchar", "repasar"])
    s.add_argument("texto", help="hacer: petición en inglés · conjunto: ui|game|arcade|film · escuchar/repasar: archivo")
    s.add_argument("descripcion", nargs="?", help="escuchar: lo que debería sonar, para puntuar si encaja")
    s.add_argument("--nombre")
    s.add_argument("--n", type=int, default=3, help="tomas distintas (variaciones)")
    s.add_argument("--formato", default="ogg", choices=["ogg", "wav", "flac", "mp3", "m4a", "webm"])
    s.add_argument("--seed", type=int)
    s.add_argument("--mono", action="store_true", help="para sonidos posicionados en 3D")
    s.add_argument("--godot", action="store_true", help="instálalo en el motor del perfil (Godot: AudioStreamRandomizer)")
    s.add_argument("--video", help="repasar: vídeo para comprobar la sincronía")
    s.add_argument("--revisar", action="store_true",
                   help="conjunto: escucha cada sonido y dice si suena a lo que dice su nombre")
    s.set_defaults(fn=cmd_oido)

    s = sp.add_parser("lipsync", help="bocas sincronizadas con la voz (Rhubarb si está; si no, por volumen)")
    s.add_argument("--lang", help="idioma de la voz (es, en...): fuera del inglés Rhubarb usa su reconocedor fonético")
    s.add_argument("files", nargs="+")
    s.add_argument("--text")
    s.set_defaults(fn=cmd_lipsync)

    s = sp.add_parser("subs", help="subtítulos SRT/VTT de una secuencia de líneas de diálogo")
    s.add_argument("ids", nargs="*")
    s.add_argument("--dialogos")
    s.add_argument("--names", action="store_true", help="poner el nombre del personaje")
    s.add_argument("--name")
    s.set_defaults(fn=cmd_subs)

    s = sp.add_parser("music-layers", help="música adaptativa: capas calma/tensión/combate sincronizadas")
    s.add_argument("track")
    s.add_argument("--no-demucs", action="store_true")
    s.add_argument("--name")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.set_defaults(fn=cmd_music_layers)
