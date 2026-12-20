"""Asistente inicial (plan A, tarea A2): la skill `sparkloom-arranque`, las normas que mandan a ella y `sparkloom lamina`."""
import json
from pathlib import Path

import pytest
from PIL import Image

from sparkloom import cli

RAIZ = Path(__file__).resolve().parent.parent
SKILL = RAIZ / ".claude/skills/sparkloom-arranque/SKILL.md"
BORRADOR = RAIZ / "docs/borradores/sparkloom-arranque/SKILL.md"


def _skill() -> str:
    if SKILL.is_file():
        return SKILL.read_text(encoding="utf-8")
    if BORRADOR.is_file():
        pytest.skip("la skill sigue en docs/borradores: falta copiarla a .claude/skills (ver docs/borradores/README.md)")
    pytest.fail("no existe la skill sparkloom-arranque")


def test_skill_arranque_bien_formada():
    texto = _skill()
    cabecera = texto.split("---")[1]
    assert "name: sparkloom-arranque" in cabecera and "description:" in cabecera
    # los cuatro pasos y lo que deja escrito
    for paso in ("## 1. La idea", "## 2. Investigación", "## 3. Decisiones", "## 4. Especificación y plan"):
        assert paso in texto
    for doc in ("design/investigacion.md", "design/decisiones.md", "design/game-brief.md",
                "docs/especificacion.md", "docs/plan-hito1.md", "docs/ESTADO.md", "sparkloom lamina"):
        assert doc in texto, doc
    # las reglas que salieron del feedback de la primera demo
    for regla in ("Nunca inventes cifras", "pide permiso al usuario antes de descargar", "licencia comprobada",
                  "coste en créditos", "No se programa nada hasta que el usuario apruebe el plan"):
        assert regla in texto, regla


def test_borrador_igual_que_la_skill_copiada():
    if SKILL.is_file() and BORRADOR.is_file():
        assert SKILL.read_text(encoding="utf-8") == BORRADOR.read_text(encoding="utf-8")


def test_en_los_juegos_manda_ccgs_y_el_arranque_es_opcional():
    normas = (RAIZ / "plantillas/ccgs-sparkloom/archivos/_claude/sparkloom/normas.md").read_text(encoding="utf-8")
    normas = " ".join(normas.split())
    assert "Mandan las normas y el flujo de CCGS" in normas and "manda CCGS" in normas
    assert "sparkloom-arranque" in normas and "opcional" in normas
    assert "mandan estas" not in normas


def test_lamina(tmp_path, capsys):
    refs = tmp_path / "references"
    refs.mkdir()
    for i, color in enumerate(["red", "green", "blue", "white"]):
        Image.new("RGB", (800 + i * 100, 450), color).save(refs / f"juego{i}-captura.png")
    (refs / "notas.txt").write_text("no es imagen", encoding="utf-8")
    cli.main(["lamina", str(refs), "--cols", "2", "--cell", "200"])
    res = json.loads(capsys.readouterr().out)
    lamina = Image.open(res["lamina"])
    assert res["imagenes"] == 4 and lamina.size == (400, 2 * 218)
    cli.main(["lamina", str(refs), "--cols", "2", "--cell", "200"])   # rehacerla no se mete a sí misma
    assert json.loads(capsys.readouterr().out)["imagenes"] == 4
    with pytest.raises(SystemExit, match="No hay imágenes"):
        cli.main(["lamina", str(tmp_path / "vacia")])
