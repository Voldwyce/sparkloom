"""sparkloom ascii: imagen / fotogramas / vídeo -> rejilla de letras de color con hojas de datos para el motor."""
import json
import shutil

import numpy as np
import pytest
from PIL import Image, ImageDraw

from sparkloom import ascii_arte, cli

HAS_FFMPEG = shutil.which("ffmpeg") is not None


def _imagen(dibujo, size=(320, 320), fondo=(0, 0, 0, 0)):
    im = Image.new("RGBA", size, fondo)
    dibujo(ImageDraw.Draw(im))
    return im


def _letras(rej, i=0):
    cs = rej["charset"]
    return [cs[k] for k in rej["idx"][i].ravel() if cs[k] != " "]


def test_transparente_queda_vacio_y_la_silueta_llena():
    im = _imagen(lambda d: d.ellipse((80, 40, 240, 280), fill=(40, 30, 80, 255)))
    rej = ascii_arte.convertir([im], cols=40, recorte=False)
    idx = rej["idx"][0]
    assert idx[0, 0] == 0 and idx[-1, -1] == 0                     # esquinas transparentes: espacio
    r, c = idx.shape
    assert idx[r // 2, c // 2] != 0                                 # dentro de una figura oscura hay letra (piso)
    assert rej["fg"][0][0, 0].tolist() == [0, 0, 0]


def test_la_letra_sigue_la_direccion_del_borde():
    # trazo fino como el de una letra: con uno más grueso, según la fuente del sistema, gana una letra más densa
    linea = _imagen(lambda d: d.line((80, 320, 240, 0), fill=(255, 255, 255, 255), width=5), fondo=(0, 0, 0, 255))
    otra = _imagen(lambda d: d.line((80, 0, 240, 320), fill=(255, 255, 255, 255), width=5), fondo=(0, 0, 0, 255))
    vert = _imagen(lambda d: d.rectangle((150, 0, 154, 320), fill=(255, 255, 255, 255)), fondo=(0, 0, 0, 255))
    diag = _letras(ascii_arte.convertir([linea], cols=20, piso=0, recorte=False))
    rect = _letras(ascii_arte.convertir([vert], cols=20, piso=0, recorte=False))
    contra = _letras(ascii_arte.convertir([otra], cols=20, piso=0, recorte=False))
    assert diag.count("/") > diag.count("\\") and "/" in diag
    assert contra.count("\\") > contra.count("/") and "\\" in contra
    assert rect and set(rect) <= set("|!ijlt1:()[]")                 # trazos verticales


def test_densidad_sube_con_la_luz():
    grad = Image.fromarray(np.tile(np.linspace(0, 255, 400, dtype=np.uint8), (200, 1)), "L").convert("RGBA")
    rej = ascii_arte.convertir([grad], cols=40, piso=0, recorte=False)
    M = ascii_arte.mascaras(rej["charset"], 8, 16).mean((1, 2))
    cob = M[rej["idx"][0]].mean(0)
    assert cob[-5:].mean() > cob[5:10].mean()


def test_color_por_celda_y_brillo_en_lo_claro():
    def dib(d):
        d.rectangle((0, 0, 160, 320), fill=(220, 30, 30, 255))
        d.rectangle((160, 0, 320, 320), fill=(30, 40, 255, 255))
    rej = ascii_arte.convertir([_imagen(dib)], cols=20, recorte=False)
    fg = rej["fg"][0]
    izq, der = fg[:, 2].astype(int), fg[:, -3].astype(int)
    assert (izq[:, 0] > izq[:, 2]).all() and (der[:, 2] > der[:, 0]).all()
    blanco = _imagen(lambda d: d.rectangle((0, 0, 320, 320), fill=(255, 255, 255, 255)))
    assert ascii_arte.convertir([blanco], cols=10, recorte=False)["brillo"][0].max() > 200


def test_modo_fondo_y_metodo_rampa():
    im = _imagen(lambda d: d.ellipse((40, 40, 280, 280), fill=(200, 150, 50, 255)), fondo=(0, 0, 0, 255))
    f = ascii_arte.convertir([im], cols=20, modo="fondo", recorte=False)
    r, c = f["idx"][0].shape
    assert f["bg"][0][r // 2, c // 2].max() > 60                     # el volumen va en el fondo
    rampa = ascii_arte.convertir([im], cols=20, metodo="rampa", recorte=False)
    assert set(_letras(rampa)) <= set(ascii_arte.RAMPA)
    with pytest.raises(ValueError):
        ascii_arte.convertir([im], modo="otro")


def test_recorte_comun_y_animaciones_con_la_misma_rejilla():
    f1 = _imagen(lambda d: d.rectangle((100, 100, 140, 200), fill=(255, 255, 255, 255)))
    f2 = _imagen(lambda d: d.rectangle((120, 100, 220, 200), fill=(255, 255, 255, 255)))
    a, b = ascii_arte.recortar([f1, f2])
    assert a.size == b.size and a.size[0] < 320
    rejs = ascii_arte.convertir_animaciones({"reposo": [f1], "tajo": [f2, f1]}, cols=30)
    assert rejs["reposo"]["idx"].shape[1:] == rejs["tajo"]["idx"].shape[1:]
    assert rejs["tajo"]["idx"].shape[0] == 2


def test_vivo_cambia_letras_entre_fotogramas_con_semilla():
    im = _imagen(lambda d: d.ellipse((40, 40, 280, 280), fill=(180, 180, 200, 255)))
    quieto = ascii_arte.convertir([im, im], cols=30)
    assert (quieto["idx"][0] == quieto["idx"][1]).all()
    vivo = ascii_arte.convertir([im, im], cols=30, vivo=0.3, semilla=1)
    assert (vivo["idx"][0] != vivo["idx"][1]).any()
    assert (ascii_arte.convertir([im, im], cols=30, vivo=0.3, semilla=1)["idx"] == vivo["idx"]).all()


def test_guardar_y_leer_ida_y_vuelta(tmp_path):
    fr = [_imagen(lambda d, x=x: d.ellipse((40 + x, 60, 200 + x, 260), fill=(90, 200, 120, 255))) for x in (0, 20, 40)]
    rej = ascii_arte.convertir(fr, cols=24, vivo=0.1)
    res = ascii_arte.guardar(rej, tmp_path, "prueba", fps=8, vista=(6, 12), ffmpeg=False)
    meta = json.loads((tmp_path / "prueba.json").read_text(encoding="utf-8"))
    assert meta["fotogramas"] == 3 and meta["columnas"] == 24 and meta["formato"] == "sparkloom-ascii/1"
    back = ascii_arte.leer(tmp_path / "prueba.json")
    for k in ("idx", "fg", "bg", "brillo"):
        assert (back[k] == rej[k]).all(), k
    assert Image.open(res["vista"]).size == (24 * 6, rej["rows"] * 12)
    assert Image.open(res["contact"]).size[0] > 0
    assert (tmp_path / "prueba.txt").read_text(encoding="utf-8").strip()


def test_cli_carpeta_de_animaciones(tmp_path, capsys):
    src = tmp_path / "personaje"
    for anim, n in (("reposo", 2), ("tajo", 3)):
        (src / anim).mkdir(parents=True)
        for i in range(n):
            _imagen(lambda d, i=i: d.ellipse((60 + 10 * i, 40, 220, 300), fill=(120, 60, 200, 255))).save(
                src / anim / f"{i:03d}.png")
    out = tmp_path / "out"
    rc = cli.main(["ascii", str(src), "--columnas", "30", "--out", str(out), "--nombre", "mago", "--vista", "4x8"])
    res = json.loads(capsys.readouterr().out)
    assert rc in (0, None)
    assert set(res["animaciones"]) == {"reposo", "tajo"}
    a = json.loads((out / "reposo" / "mago_reposo.json").read_text(encoding="utf-8"))
    b = json.loads((out / "tajo" / "mago_tajo.json").read_text(encoding="utf-8"))
    assert (a["columnas"], a["filas"]) == (b["columnas"], b["filas"]) and b["fotogramas"] == 3


@pytest.mark.skipif(not HAS_FFMPEG, reason="sin ffmpeg")
def test_cli_video(tmp_path, capsys):
    fr = tmp_path / "fr"
    fr.mkdir()
    for i in range(6):
        _imagen(lambda d, i=i: d.ellipse((40 + 20 * i, 80, 200 + 20 * i, 240), fill=(250, 200, 60, 255)),
                fondo=(0, 0, 0, 255)).save(fr / f"{i:03d}.png")
    import subprocess
    mp4 = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "6", "-i", str(fr / "%03d.png"), "-pix_fmt",
                    "yuv420p", str(mp4)], check=True)
    rc = cli.main(["ascii", str(mp4), "--columnas", "20", "--fps", "6", "--out", str(tmp_path / "o"), "--vista", "4x8"])
    res = json.loads(capsys.readouterr().out)
    assert rc in (0, None) and res["fotogramas"] >= 5 and "video" in res


def _figura_con_textura():
    rng = np.random.default_rng(3)
    im = _imagen(lambda d: d.ellipse((40, 20, 280, 300), fill=(140, 90, 200, 255)))
    a = np.array(im).astype(int)
    ruido = rng.integers(-18, 18, a.shape[:2])
    a[..., :3] = np.clip(a[..., :3] + ruido[..., None], 0, 255)
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def test_umbral_forma_rellena_el_cuerpo_con_rampa():
    im = _figura_con_textura()
    con = ascii_arte.convertir([im], cols=30, recorte=False, umbral_forma=0.6, realce=0)
    sin = ascii_arte.convertir([im], cols=30, recorte=False, umbral_forma=0.0, realce=0)
    fuera = lambda r: sum(c not in ascii_arte.CUERPO for c in _letras(r))  # noqa: E731
    assert fuera(con) < fuera(sin)


def test_estabilidad_quita_parpadeo():
    rng = np.random.default_rng(5)
    fr = []
    for _ in range(4):
        a = np.array(_figura_con_textura()).astype(int)
        a[..., :3] = np.clip(a[..., :3] + rng.integers(-6, 6, a.shape[:2])[..., None], 0, 255)
        fr.append(Image.fromarray(a.astype(np.uint8), "RGBA"))
    cambios = lambda r: sum(int((r["idx"][i] != r["idx"][i - 1]).sum()) for i in range(1, 4))  # noqa: E731
    assert cambios(ascii_arte.convertir(fr, cols=30, estabilidad=0.3)) < cambios(
        ascii_arte.convertir(fr, cols=30, estabilidad=0.0))


def test_realce_y_paleta():
    def dib(d):
        d.ellipse((40, 20, 280, 300), fill=(120, 120, 120, 255))
        d.ellipse((120, 100, 200, 180), fill=(150, 150, 150, 255))
    im = _imagen(dib)
    plano = ascii_arte.convertir([im], cols=30, recorte=False, realce=0)
    real = ascii_arte.convertir([im], cols=30, recorte=False, realce=1.0)
    assert real["fg"][0].astype(int).std() > plano["fg"][0].astype(int).std()
    gris = ascii_arte.convertir([im], cols=20, recorte=False, saturacion=1.0)
    rojo = ascii_arte.convertir([im], cols=20, recorte=False, saturacion=1.0, paleta=["#ff0000"], fuerza_paleta=0.8)
    r, c = gris["idx"][0].shape
    g, t = gris["fg"][0][r // 2, c // 2].astype(int), rojo["fg"][0][r // 2, c // 2].astype(int)
    assert t[0] - t[2] > g[0] - g[2] + 20


def test_perfiles_mismo_ancho_en_pantalla_y_letras_propias():
    for p, o in ((p, ascii_arte.opciones(p, 960)) for p in ascii_arte.PERFILES):
        assert abs(o["cols"] * o["vista"][0] - 960) < o["vista"][0], p
    assert set(ascii_arte.PERFILES["limpio"]["charset"]) == set(r" .:=#@/\|_")
    assert len(ascii_arte.PERFILES["detalle"]["charset"]) > len(ascii_arte.PERFILES["color"]["charset"])
    assert ascii_arte.opciones("color", 960, saturacion=1.0)["saturacion"] == 1.0   # un cambio pisa el perfil
    assert ascii_arte.opciones("medio", 960) == ascii_arte.opciones("color", 960)       # alias viejo
    assert ascii_arte.opciones(None)["cols"] == 120
    with pytest.raises(ValueError):
        ascii_arte.opciones("ultra")


def test_cli_perfil_todos_mismo_encuadre_y_tiempos(tmp_path, capsys):
    src = tmp_path / "pj"
    for anim, n in (("reposo", 2), ("tajo", 3)):
        (src / anim).mkdir(parents=True)
        for i in range(n):
            _imagen(lambda d, i=i: d.ellipse((60 + 10 * i, 40, 220, 300), fill=(120, 60, 200, 255))).save(
                src / anim / f"{i:03d}.png")
    out = tmp_path / "out"
    rc = cli.main(["ascii", str(src), "--perfil", "todos", "--ancho-px", "240", "--out", str(out), "--nombre", "pj"])
    res = json.loads(capsys.readouterr().out)
    assert rc in (0, None) and set(res["perfiles"]) == {"limpio", "color", "detalle"}
    tam = set()
    for p in ("limpio", "color", "detalle"):
        m = json.loads((out / p / "tajo" / "pj_tajo.json").read_text(encoding="utf-8"))
        assert m["perfil"] == p and m["fotogramas"] == 3 and m["fps"] == 12
        atlas = Image.open(out / p / "tajo" / m["atlas"])
        assert atlas.size == (len(m["charset"]) * m["celda_px"][0], m["celda_px"][1])
        tam.add((m["columnas"] * m["celda_px"][0], m["filas"] * m["celda_px"][1]))
    anchos = {t[0] for t in tam}
    altos = {t[1] for t in tam}
    assert max(anchos) - min(anchos) <= 7 and max(altos) - min(altos) <= 28   # mismo tamaño en pantalla (±1 celda)
