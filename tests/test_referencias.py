"""Estilo desde las referencias del usuario: `sparkloom estilo referencias` y `sparkloom estilo comparar`."""
import json

import pytest
from PIL import Image, ImageDraw

from sparkloom import ccgs, cli, referencias

VERDE, OCRE, NOCHE = (52, 92, 60), (196, 150, 70), (24, 28, 44)


def _ref(f, colores, rayas=False):
    im = Image.new("RGB", (320, 200), colores[0])
    d = ImageDraw.Draw(im)
    for i, c in enumerate(colores[1:]):
        d.rectangle((40 + i * 100, 40, 120 + i * 100, 160), fill=c)
    if rayas:
        for x in range(0, 320, 8):
            d.line((x, 0, x, 200), fill=colores[-1])
    im.save(f)


@pytest.fixture()
def juego(tmp_path):
    refs = tmp_path / "references"
    refs.mkdir()
    _ref(refs / "bosque.png", [VERDE, OCRE, NOCHE])
    _ref(refs / "noche.jpg", [NOCHE, VERDE, OCRE])
    (refs / "notas.txt").write_text("no es imagen", encoding="utf-8")
    return tmp_path


def test_referencias_crea_estilo_lamina_y_paleta(juego, capsys):
    cli.main(["estilo", "referencias", str(juego / "references"), "--project", str(juego), "--colores", "6"])
    res = json.loads(capsys.readouterr().out)
    md = juego / "design" / "estilo.md"
    assert res["estado"] == "creado" and md.is_file() and (juego / "references/lamina.png").is_file()
    texto = md.read_text(encoding="utf-8")
    for parte in ("## Referencias", "**bosque.png**", "**noche.jpg**", "## Evitar", "## Para los prompts", "Paleta común"):
        assert parte in texto, parte
    # los colores de las referencias salen en la paleta (cuantizar puede moverlos un poco)
    pal = [tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in res["paleta"]]
    for c in (VERDE, OCRE, NOCHE):
        assert min(sum((a - b) ** 2 for a, b in zip(c, p)) ** 0.5 for p in pal) < 20, c
    # sparkloom link toma la paleta de estilo.md antes que la del art bible
    (juego / "design/art").mkdir(parents=True)
    (juego / "design/art/art-bible.md").write_text("#ff00ff\n", encoding="utf-8")
    assert "ff00ff" not in ccgs.palette_from_art_bible(juego) and ccgs.palette_from_art_bible(juego)


def test_relanzar_no_pisa_lo_que_escribio_el_usuario(juego, capsys):
    args = ["estilo", "referencias", str(juego / "references"), "--project", str(juego)]
    cli.main(args)
    capsys.readouterr()
    md = juego / "design" / "estilo.md"
    md.write_text(md.read_text(encoding="utf-8").replace("## En una frase\n\n…", "## En una frase\n\nbosque húmedo de noche"),
                  encoding="utf-8")
    _ref(juego / "references/tercera.png", [OCRE, OCRE, VERDE], rayas=True)
    cli.main(args)
    assert json.loads(capsys.readouterr().out)["estado"] == "medidas actualizadas"
    texto = md.read_text(encoding="utf-8")
    assert "bosque húmedo de noche" in texto and texto.count(referencias.INICIO) == 1


def test_comparar_un_asset(juego, capsys):
    cli.main(["estilo", "referencias", str(juego / "references"), "--project", str(juego)])
    capsys.readouterr()
    bien = juego / "bien.png"
    _ref(bien, [VERDE, NOCHE, OCRE])
    cli.main(["estilo", "comparar", str(bien), "--project", str(juego)])
    res = json.loads(capsys.readouterr().out)
    assert res["en_paleta"] > 0.9 and res["encaja"]
    mal = juego / "mal.png"
    _ref(mal, [(255, 0, 200), (0, 255, 255), (255, 255, 0)], rayas=True)
    cli.main(["estilo", "comparar", str(mal), "--project", str(juego)])
    res = json.loads(capsys.readouterr().out)
    assert res["en_paleta"] < 0.2 and not res["encaja"]


def test_sprite_transparente_solo_cuenta_lo_visible(juego, capsys):
    cli.main(["estilo", "referencias", str(juego / "references"), "--project", str(juego)])
    capsys.readouterr()
    sprite = Image.new("RGBA", (64, 64), (255, 0, 255, 0))   # fondo magenta pero transparente
    ImageDraw.Draw(sprite).rectangle((16, 16, 48, 48), fill=(*OCRE, 255))
    sprite.save(juego / "sprite.png")
    cli.main(["estilo", "comparar", str(juego / "sprite.png"), "--project", str(juego)])
    assert json.loads(capsys.readouterr().out)["en_paleta"] == 1.0


def test_sin_imagenes_o_sin_referencias(tmp_path):
    (tmp_path / "vacia").mkdir()
    with pytest.raises(SystemExit, match="No hay imágenes"):
        cli.main(["estilo", "referencias", str(tmp_path / "vacia"), "--project", str(tmp_path)])
    with pytest.raises(SystemExit, match="estilo referencias"):
        cli.main(["estilo", "comparar", str(tmp_path / "x.png"), "--project", str(tmp_path)])
