"""La CLI entera: todos los comandos tienen función, los nombres viejos siguen valiendo, versión única,
y las piezas de cli_motion y cli_render que no necesitan Blender ni navegador."""
import argparse
import json
from pathlib import Path

import pytest

import sparkloom
from sparkloom import cli, cli_motion, cli_render

RAIZ = Path(__file__).resolve().parent.parent


def _subcomandos():
    p = cli.build_parser()
    acc = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction))
    return acc.choices


def test_todos_los_comandos_tienen_funcion_y_ayuda():
    for nombre, sub in _subcomandos().items():
        assert callable(sub.get_default("fn")), nombre
        assert sub.format_help()


@pytest.mark.parametrize("viejo,nuevo", [("optimize", "peso"), ("optimizar", "rendimiento"),
                                         ("materiales", "aplicar-material"), ("nivel", "texturizar-nivel"),
                                         ("kit", "kit-modular"), ("review", "galeria"), ("revisar", "vistas-cerca")])
def test_los_nombres_viejos_siguen_valiendo(viejo, nuevo):
    subs = _subcomandos()
    assert subs[viejo] is subs[nuevo]


def test_version_unica():
    plugin = json.loads((RAIZ / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    extras = json.loads((RAIZ / "extras" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert plugin["version"] == extras["version"] == sparkloom.__version__


def test_skills_con_cabecera():
    for f in list((RAIZ / ".claude" / "skills").glob("*/SKILL.md")) + list((RAIZ / "extras" / "skills").glob("*/SKILL.md")):
        t = f.read_text(encoding="utf-8")
        assert t.startswith("---") and "\nname:" in t and "\ndescription:" in t, f


def test_motion_ideas_y_nuevo(tmp_path, capsys):
    assert cli.main(["motion", "ideas", "logo", "--max", "2"]) == 0
    ideas = json.loads(capsys.readouterr().out)
    assert isinstance(ideas, list) and all(len(i["prompt"]) <= 401 for i in ideas)
    assert cli.main(["motion", "nuevo", str(tmp_path / "anim"), "--nombre", "Prueba"]) == 0
    assert (tmp_path / "anim" / "index.html").is_file()
    assert cli_motion.cmd_motion is _subcomandos()["motion"].get_default("fn")


def test_render_parametros_y_generador(tmp_path, monkeypatch):
    b = tmp_path / "edificio.blend"
    b.write_bytes(b"BLENDER")
    assert cli_render._buscar_blend(f"{b}:Edificio") == (str(b), "Edificio")
    monkeypatch.setattr(cli_render.addons, "blends_instalados",
                        lambda: [{"nombre": "Buildify 1.0", "blend": "/x/buildify.blend", "grupos_nodos": ["building"]}])
    assert cli_render._buscar_blend("buildify") == ("/x/buildify.blend", "building")
    with pytest.raises(SystemExit, match="addons lista"):
        cli_render._buscar_blend("noexiste")
    p = cli_render._params(["pisos=4", "ancho=2.5", "nombre=torre"])
    assert p["nombre"] == "torre" and float(p["pisos"]) == 4


def test_lista_de_comandos_al_dia():
    import importlib.util
    spec = importlib.util.spec_from_file_location("lista_comandos", RAIZ / "scripts" / "lista_comandos.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert (RAIZ / "docs" / "COMANDOS.md").read_text(encoding="utf-8") == mod.texto(), \
        "docs/COMANDOS.md está viejo: python scripts/lista_comandos.py"


def test_doctor_falta_separa_lo_imprescindible_y_no_cuenta_lo_informativo():
    from sparkloom.cli import doctor_falta
    rep = {"perfil": "ninguno", "comfyui": "NO: no conecta", "qremeshify": "OK (retopología en quads gratis)",
           "blender_addons": {"addons_necesarios": "ninguno", "quad_remesher_operador": False,
                              "qremeshify_extension": False},
           "workflows": {"hdri": "opcional, no exportado", "concept": "OK"},
           "3d_alto_nivel": {"splat": False}, "listo": False}
    r = doctor_falta(rep)
    assert r["imprescindible"] == {"comfyui": "NO: no conecta"}
    assert set(r["opcional"]) == {"blender_addons.quad_remesher_operador", "workflows.hdri", "3d_alto_nivel.splat"}
    rep["qremeshify"] = "opcional: sparkloom herramienta qremeshify"
    assert "blender_addons.qremeshify_extension" in doctor_falta(rep)["opcional"]


def test_creador_de_personaje_arranca_vestido():
    from sparkloom import cli_3d
    prendas = [{"id": "largo", "ranura": "pelo"}, {"id": "corto", "ranura": "pelo"}, {"id": "top", "ranura": "torso"},
               {"id": "traje", "ranura": "cuerpo_entero"}, {"id": "botas", "ranura": "calzado"}]
    assert cli_3d.conjunto_inicial(prendas) == ["largo", "traje", "botas"]
    tscn = cli_3d._escena_creador("res://k.json", "res://p.gd", "res://c.gd", "heroe", "res://l.gd", ["largo", "traje"])
    assert 'puestas_al_inicio = PackedStringArray("largo", "traje")' in tscn


def test_veta_de_la_textura():
    import numpy as np
    from PIL import Image
    from sparkloom import materials
    y = np.arange(128)[:, None] * np.ones((1, 128))
    rayas = (127 + 100 * np.sin(y / 2.0)).astype("uint8")      # bandas horizontales: la veta corre en x
    assert materials.direccion_veta(Image.fromarray(rayas)) == "x"
    assert materials.direccion_veta(Image.fromarray(rayas.T.copy())) == "y"
    ruido = np.random.default_rng(1).integers(0, 255, (128, 128)).astype("uint8")
    assert materials.direccion_veta(Image.fromarray(ruido)) is None


def test_aplicar_material_no_escribe_en_la_biblioteca(tmp_path):
    from sparkloom import cli_3d
    from sparkloom.config import Config
    cfg = Config({"biblioteca": {"ruta": str(tmp_path / "bib")}, "out_dir": str(tmp_path / "out"), "profile": "p"})
    dentro = tmp_path / "bib" / "modelo3d" / "mesa" / "mesa.gltf"
    dentro.parent.mkdir(parents=True)
    assert cli_3d._salida_material(cfg, dentro.resolve()).is_relative_to((tmp_path / "out").resolve())
    fuera = tmp_path / "juego" / "silla.glb"
    assert cli_3d._salida_material(cfg, fuera) == fuera.with_name("silla_mat.glb")


def test_new_usa_la_version_del_godot_instalado(tmp_path):
    import subprocess
    from sparkloom import newgame
    exe = tmp_path / "godot.exe"
    exe.write_bytes(b"")
    run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "4.7.2.stable.official.abc123\n", "")  # noqa: E731
    assert newgame.version_godot(str(exe), run=run) == "4.7"
    assert newgame.version_godot(str(tmp_path / "no_existe.exe")) is None
    (tmp_path / "j").mkdir()
    newgame.scaffold_godot(tmp_path / "j", "J", "3d", "4.7")
    assert 'PackedStringArray("4.7")' in (tmp_path / "j" / "project.godot").read_text(encoding="utf-8")


def test_concepto_captura_es_una_escena():
    """La captura objetivo del arranque es una escena del juego terminado, no un objeto suelto sobre gris."""
    from sparkloom import presets
    p = presets.concept_prompt("lighthouse at night in a storm", "captura", "stylized")
    assert "screenshot" in p and "single isolated" not in p and "plain light gray" not in p
    assert "scene" not in presets.CAPTURA_NEGATIVE and "scene" in presets.CONCEPT_NEGATIVE
    assert "single isolated object" in presets.concept_prompt("barrel", "prop")
    assert "captura" in _subcomandos()["concept"].format_help()


def test_relieve_por_defecto_es_3():
    """Con 5 los cantos de un ladrillo de Poly Haven se emborronan de cerca (prueba A13): por defecto, 3."""
    for args in (["material", "x.png", "--relieve"], ["biblioteca", "usar", "x", "--godot", "--relieve"]):
        a = cli.build_parser().parse_args(args)
        assert a.relieve == 3.0, args
