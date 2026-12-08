"""Recetas de estilo (`sparkloom estilo`): aplicar a un proyecto de Godot, instalar lo que no se puede redistribuir
desde su zip, no dejar nada a medias si falta, y quitarlas. No tocan lo que se genera."""
import json
import zipfile
from pathlib import Path

import pytest

from sparkloom import cli, estilos


@pytest.fixture()
def godot(tmp_path):
    p = tmp_path / "juego"
    p.mkdir()
    (p / "project.godot").write_text('config_version=5\n\n[application]\n\nconfig/name="Juego"\n\n[autoload]\n\n'
                                     'Otro="*res://otro.gd"\n', encoding="utf-8")
    return p


def _zip_stylized(tmp_path) -> Path:
    z = tmp_path / "StylizedToon_Lite_v1.0.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("StylizedToonLite/addons/stylized_toon_lite/toon_lite.gdshader", "shader_type spatial;\n")
        f.writestr("StylizedToonLite/addons/stylized_toon_lite/LICENSE.txt", "licencia\n")
        f.writestr("StylizedToonLite/project.godot", "no se copia\n")
    return z


def test_lista_las_recetas():
    ids = {r["id"]: r for r in estilos.lista()}
    assert {"cartoon-tinta", "realista-pbr", "psx"} <= set(ids)
    assert set(ids["cartoon-tinta"]["variantes"]) == {"stylized", "toonforge"}
    assert ids["psx"]["solo_documentacion"]


def test_aplicar_cartoon_tinta(godot, tmp_path):
    res = estilos.aplicar(godot, "cartoon-tinta", "stylized", _zip_stylized(tmp_path))
    assert res["aplicado"] and res["variante"] == "stylized"
    # lo que no se puede redistribuir, desde su zip (solo la carpeta del addon)
    assert (godot / "addons/stylized_toon_lite/toon_lite.gdshader").is_file()
    assert not (godot / "addons/stylized_toon_lite/project.godot").exists()
    # lo MIT, copiado de la receta con su licencia
    assert "MIT" in (godot / "addons/print_paint_fx/LICENSE").read_text(encoding="utf-8")
    assert (godot / "addons/print_paint_fx/shaders/ink_hull_outline.gdshader").is_file()
    # el autoload con los parámetros de la variante, en GDScript
    gd = (godot / "addons/sparkloom_estilo/estilo.gd").read_text(encoding="utf-8")
    assert 'const SHADER := "res://addons/stylized_toon_lite/toon_lite.gdshader"' in gd
    assert '"shadow_color": Vector3(0.66, 0.6, 0.8),' in gd and '"band_count": 2,' in gd
    assert '"outline_width": 3.0,' in gd and "{" + "params}" not in gd
    pg = (godot / "project.godot").read_text(encoding="utf-8")
    assert pg.count('SparkloomEstilo="*res://addons/sparkloom_estilo/estilo.gd"') == 1 and 'Otro="*res://otro.gd"' in pg
    # cambiar de variante no duplica el autoload; el addon que ya está no pide el zip
    estilos.aplicar(godot, "cartoon-tinta", "stylized")
    assert (godot / "project.godot").read_text(encoding="utf-8").count("SparkloomEstilo=") == 1


def test_personajes_anime(godot, tmp_path):
    estilos.aplicar(godot, "cartoon-tinta", "stylized", _zip_stylized(tmp_path))
    assert (godot / "addons/sparkloom_anime/anime.gdshader").is_file()
    assert (godot / "addons/sparkloom_anime/anime_contorno.gdshader").is_file()
    gd = (godot / "addons/sparkloom_estilo/estilo.gd").read_text(encoding="utf-8")
    assert 'const PERSONAJE_SHADER := "res://addons/sparkloom_anime/anime.gdshader"' in gd
    assert '"anime_sombra": Color(0.8, 0.68, 0.76, 1.0),' in gd and '"anime_borde": 0.22,' in gd
    assert "const RAMPA := [[0.0, 0.0], [0.52, 1.0]]" in gd
    assert "{personaje" not in gd and "{rampa}" not in gd
    # el shader escribe POSITION: tiene que hacerlo para todas las piezas, no solo para cejas y pestañas
    sh = (godot / "addons/sparkloom_anime/anime.gdshader").read_text(encoding="utf-8")
    vertex = sh.split("void vertex()")[1].split("void fragment()")[0]
    assert vertex.rstrip().rstrip("}").rstrip().endswith("POSITION = PROJECTION_MATRIX * vec4(v, 1.0);")


def test_sin_el_zip_no_deja_nada_a_medias(godot):
    with pytest.raises(SystemExit, match="toon-forge-3d-lite"):
        estilos.aplicar(godot, "cartoon-tinta", "toonforge")
    assert not (godot / "addons").exists()
    assert "SparkloomEstilo" not in (godot / "project.godot").read_text(encoding="utf-8")


def test_zip_equivocado(godot, tmp_path):
    with pytest.raises(SystemExit, match="no contiene addons/toon_forge_lite"):
        estilos.aplicar(godot, "cartoon-tinta", "toonforge", _zip_stylized(tmp_path))


def test_realista_quita_el_estilo(godot, tmp_path):
    estilos.aplicar(godot, "cartoon-tinta", "stylized", _zip_stylized(tmp_path))
    res = estilos.aplicar(godot, "realista-pbr")
    assert res["aplicado"] and not (godot / "addons/sparkloom_estilo").exists()
    pg = (godot / "project.godot").read_text(encoding="utf-8")
    assert "SparkloomEstilo" not in pg and 'Otro="*res://otro.gd"' in pg
    assert (godot / "addons/stylized_toon_lite").is_dir()   # los addons de terceros se quedan


def test_psx_solo_documenta(godot):
    assert estilos.aplicar(godot, "psx")["aplicado"] is False


def test_cli(godot, tmp_path, capsys):
    cli.main(["estilo", "aplicar", "cartoon-tinta", "--project", str(godot), "--desde", str(_zip_stylized(tmp_path))])
    assert json.loads(capsys.readouterr().out)["variante"] == "stylized"   # la de por defecto
    cli.main(["estilo", "quitar", "--project", str(godot)])
    assert "SparkloomEstilo" not in (godot / "project.godot").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="variante 'nada'"):
        cli.main(["estilo", "aplicar", "cartoon-tinta", "--variante", "nada", "--project", str(godot)])
