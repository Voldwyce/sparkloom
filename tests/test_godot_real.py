"""Pruebas con Godot de verdad (sin ventana para cargar recursos; con servidor X virtual para jugar).
Se ejecutan solo si SPARKLOOM_GODOT apunta al ejecutable de Godot 4 (lo hace el CI de GitHub Actions).
"""
import json
import os
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from sparkloom import cli, playtest

GODOT = os.environ.get("SPARKLOOM_GODOT")
pytestmark = pytest.mark.skipif(not GODOT or not (shutil.which(GODOT) or Path(GODOT).is_file()),
                                reason="sin Godot (define SPARKLOOM_GODOT)")


@pytest.fixture()
def proj(tmp_path, monkeypatch):
    (tmp_path / "profiles").mkdir()
    (tmp_path / "palettes").mkdir()
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "sparkloom" / "cli.py"))
    cli.main(["new", "Real", "--template", "ninguna", "--engine", "godot", "--dim", "2d", "--dir", str(tmp_path)])
    p = tmp_path / "real"
    cfg = tmp_path / "sparkloom.toml"
    cfg.write_text(f'out_dir = "{(tmp_path / "out").as_posix()}"\n[godot]\nproject = "{p.as_posix()}"\n'
                   f'assets_subdir = "assets/sparkloom"\nexe = "{GODOT}"\n', encoding="utf-8")
    return p, cfg


def j(capsys):
    return json.loads(capsys.readouterr().out)


def test_resources_load_in_godot(proj, tmp_path, capsys):
    p, cfg = proj
    capsys.readouterr()
    for args in (["vfx", "chispas", "--size", "32", "--godot"], ["ui", "--font-size", "8", "--godot"],
                 ["level", "mazmorra", "--godot"], ["font", "--size", "10", "--godot"]):
        assert cli.main(["--config", str(cfg), *args]) == 0
        capsys.readouterr()
    spr = tmp_path / "s.png"
    im = Image.new("RGBA", (16, 16))
    ImageDraw.Draw(im).ellipse([2, 2, 13, 15], fill=(200, 80, 80, 255))
    im.save(spr)
    cli.main(["--config", str(cfg), "anim", str(spr), "--anims", "respirar", "golpe", "--godot"])
    capsys.readouterr()
    rc = cli.main(["--config", str(cfg), "verify"])
    res = j(capsys)
    assert rc == 0 and res["godot"]["estado"] == "ok", res


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="jugar necesita pantalla (xvfb-run en el CI)")
def test_playtest_and_control(proj, capsys):
    p, cfg = proj
    capsys.readouterr()
    rc = cli.main(["--config", str(cfg), "playtest", "--seconds", "2"])
    res = j(capsys)
    assert rc == 0 and res["ok"] and len(res["capturas"]) == 2, res
    assert "SparkloomPlaytest=" in (p / "project.godot").read_text(encoding="utf-8")
    cli.main(["--config", str(cfg), "play", "start"])
    res = j(capsys)
    try:
        assert Path(res["captura"]).is_file()
        cli.main(["--config", str(cfg), "play", "do", '[{"actions": true}, {"get": "/root/Main", "props": ["name"]}]'])
        res = j(capsys)
        assert res["resultados"][1]["ok"] and "Main" in res["resultados"][1]["value"]["name"]
    finally:
        cli.main(["--config", str(cfg), "play", "stop"])
        capsys.readouterr()
    assert playtest.parse_log("")["errores"] == []


def test_personaje_modular_en_godot(tmp_path):
    """Kit hecho con Blender (bpy) -> Godot: poner, ocultar zonas, tinte, estado y la escena de creador."""
    pytest.importorskip("bpy")
    import subprocess
    from types import SimpleNamespace

    from sparkloom import cli_extra, newgame

    from tests import test_blender as tb
    src = tb._muneco(tmp_path / "m.glb")
    out = tmp_path / "kit"
    res = tb.run_script("personaje.py", {"modo": "kit", "input": str(src), "out_dir": str(out), "nombre": "m"}, tmp_path)
    assert "error" not in res, res
    juego = tmp_path / "juego"
    juego.mkdir()
    newgame.scaffold_godot(juego, "J", "3d")
    vals = {("godot", "project"): str(juego), ("project", "engine"): "godot"}
    cfg = SimpleNamespace(get=lambda s, k, d=None: vals.get((s, k), d))
    info = cli_extra.instalar_personaje(cfg, out / "m_kit.json")
    escena = "res://" + Path(info["creador"]).relative_to(juego).as_posix()
    (juego / "prueba.gd").write_text(f"""extends SceneTree
func _init():
\tawait process_frame
\tvar e = load("{escena}").instantiate()
\troot.add_child(e)
\tawait process_frame
\tvar p = e.get_node("Personaje")
\tvar ok = p.poner("gorro")
\tp.tinte("cabeza", Color.RED)
\tvar est = p.estado()
\tp.quitar("cabeza")
\tvar vacio = p.zonas_ocultas().size() == 0 and p.puesta("cabeza") == ""
\tp.aplicar_estado(est)
\tprint("RESULTADO=", JSON.stringify({{"ok": ok, "puesta": p.puesta("cabeza"), "vacio": vacio,
\t\t"filas": e.get_node("UI/Creador").get_child(0).get_child_count(), "tinte": est["tintes"].get("cabeza", "")}}))
\tquit()
""", encoding="utf-8")
    subprocess.run([GODOT, "--headless", "--import", "--path", str(juego)], capture_output=True, timeout=300)
    p = subprocess.run([GODOT, "--headless", "--path", str(juego), "-s", "prueba.gd"], capture_output=True, text=True,
                       timeout=300)
    linea = [x for x in p.stdout.splitlines() if x.startswith("RESULTADO=")]
    assert linea, p.stdout + p.stderr
    r = json.loads(linea[0].split("=", 1)[1])
    assert r["ok"] and r["puesta"] == "gorro" and r["vacio"] and r["filas"] >= 3 and r["tinte"].startswith("ff0000"), r


def test_optimizar_escena(tmp_path):
    """20 cajas iguales -> un MultiMesh; objetos pequeños -> visibility_range; la escena guardada sigue cargando."""
    from sparkloom import newgame, optimizar
    juego = tmp_path / "juego"
    juego.mkdir()
    newgame.scaffold_godot(juego, "J", "3d")
    nodos = []
    for i in range(20):
        nodos.append(f'[node name="Caja{i}" type="MeshInstance3D" parent="."]\n'
                     f'transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, {i * 2}, 0, 0)\nmesh = SubResource("caja")\n')
    nodos.append('[node name="Grande" type="MeshInstance3D" parent="."]\nmesh = SubResource("grande")\n')
    nodos.append('[node name="Luz" type="OmniLight3D" parent="."]\nshadow_enabled = true\n')
    (juego / "nivel.tscn").write_text('[gd_scene load_steps=3 format=3]\n\n[sub_resource type="BoxMesh" id="caja"]\n'
                                       'size = Vector3(0.5, 0.5, 0.5)\n\n[sub_resource type="BoxMesh" id="grande"]\n'
                                       'size = Vector3(30, 1, 30)\n\n[node name="Nivel" type="Node3D"]\n\n'
                                       + "\n".join(nodos), encoding="utf-8")
    import subprocess
    subprocess.run([GODOT, "--headless", "--import", "--path", str(juego)], capture_output=True, timeout=300)
    r = optimizar.optimizar(GODOT, juego, "res://nivel.tscn")
    # celdas de 24 m: las cajas de x = 0..22 y de x = 24..38 van en dos MultiMesh (recorte por cámara y LOD)
    assert r["resumen"]["grupos_multimesh"] == 2 and sorted(m["copias"] for m in r["multimesh"]) == [8, 12], r
    assert r["resumen"]["sin_visibility_range"] == 20 and r["resumen"]["luces_con_sombra"] == 1
    r = optimizar.optimizar(GODOT, juego, "res://nivel.tscn", aplicar=True, fsr=True)
    assert r["guardado"] and r["aplicado"]["objetos_juntados"] == 20, r
    assert r["despues"]["mallas"] == 1 and r["despues"]["grupos_multimesh"] == 0
    assert (juego / "nivel.tscn.bak").is_file() and "scaling_3d/mode=1" in (juego / "project.godot").read_text(encoding="utf-8")
    txt = (juego / "nivel.tscn").read_text(encoding="utf-8")
    assert "MultiMeshInstance3D" in txt and "Caja0" not in txt
    # sin ventana, set_instance_transform no guardaba nada y las cajas acababan todas en el origen
    assert "buffer = PackedFloat32Array(" in txt and ", 38, 0, " in txt.replace(".0,", ",")
    r = optimizar.optimizar(GODOT, juego, "res://nivel.tscn")  # la escena guardada vuelve a cargar
    assert r["resumen"]["grupos_multimesh"] == 0


def test_optimizar_escenas_instanciadas(tmp_path):
    """El caso normal: el mismo GLB de atrezo instanciado muchas veces. Se sustituye entero por MultiMesh, con su
    posición; una instancia con script se deja como está."""
    from sparkloom import newgame, optimizar
    juego = tmp_path / "juego"
    juego.mkdir()
    newgame.scaffold_godot(juego, "J", "3d")
    (juego / "barril.tscn").write_text(
        '[gd_scene load_steps=2 format=3]\n\n[sub_resource type="CylinderMesh" id="c"]\n\n'
        '[node name="Barril" type="Node3D"]\n\n[node name="Cuerpo" type="MeshInstance3D" parent="."]\n'
        'transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0.5, 0)\nmesh = SubResource("c")\n', encoding="utf-8")
    (juego / "mueve.gd").write_text("extends Node3D\n", encoding="utf-8")
    nodos = [f'[node name="B{i}" parent="Props" instance=ExtResource("1")]\n'
             f'transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, {i * 2}, 0, 3)\n' for i in range(10)]
    nodos.append('[node name="ConScript" parent="Props" instance=ExtResource("1")]\nscript = ExtResource("2")\n')
    (juego / "nivel.tscn").write_text(
        '[gd_scene load_steps=3 format=3]\n\n[ext_resource type="PackedScene" path="res://barril.tscn" id="1"]\n'
        '[ext_resource type="Script" path="res://mueve.gd" id="2"]\n\n[node name="Nivel" type="Node3D"]\n\n'
        '[node name="Props" type="Node3D" parent="."]\n'
        'transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 5)\n\n' + "\n".join(nodos), encoding="utf-8")
    import subprocess
    subprocess.run([GODOT, "--headless", "--import", "--path", str(juego)], capture_output=True, timeout=300)
    r = optimizar.optimizar(GODOT, juego, "res://nivel.tscn")
    assert r["resumen"]["instancias_de_atrezo"] == 10 and r["multimesh"][0]["copias"] == 10, r
    r = optimizar.optimizar(GODOT, juego, "res://nivel.tscn", aplicar=True)
    assert r["aplicado"]["instancias_sustituidas"] == 10 and r["guardado"], r
    txt = (juego / "nivel.tscn").read_text(encoding="utf-8").replace(".0,", ",")
    assert '"B0"' not in txt and "ConScript" in txt
    # B9 respecto a Props: x = 18, y = 0.5 (la malla va subida dentro del barril), z = 3
    assert "1, 0, 0, 18, 0, 1, 0, 0.5, 0, 0, 1, 3" in txt, txt[-800:]



def test_mods_cargador_y_mod_de_ejemplo(tmp_path):
    """Godot Mod Loader instalado desde una copia local: autoloads los primeros y el mod de ejemplo se carga."""
    import subprocess

    from sparkloom import mods, newgame
    fuente = Path("/tmp/ext/godot-mod-loader")
    if not (fuente / "addons" / "mod_loader").is_dir():
        pytest.skip("sin copia local de godot-mod-loader")
    juego = tmp_path / "juego"
    juego.mkdir()
    newgame.scaffold_godot(juego, "J", "2d")
    r = mods.instalar(juego, "Prueba", fuente=fuente)
    txt = (juego / "project.godot").read_text(encoding="utf-8")
    assert txt.index("ModLoaderStore=") < txt.index("ModLoader=") and (juego / "mods-unpacked/Prueba-Ejemplo/manifest.json").is_file()
    mods.poner_autoloads(juego)
    assert (juego / "project.godot").read_text(encoding="utf-8").count("ModLoaderStore=") == 1
    subprocess.run([GODOT, "--headless", "--import", "--path", str(juego)], capture_output=True, timeout=300)
    p = subprocess.run([GODOT, "--headless", "--path", str(juego), "--quit-after", "30"], capture_output=True, text=True,
                       timeout=300)
    salida = p.stdout + p.stderr
    assert "Prueba-Ejemplo" in salida and "cargado desde" in salida, salida[-2000:]
    assert r["licencia"].startswith("CC0")


def test_sombras_2d_siguen_la_hora(tmp_path):
    """SparkloomSombras2D: la silueta sale de los pies, se tumba a un lado por la mañana y al otro por la tarde, es
    más corta a mediodía y desaparece de noche."""
    import shutil as _sh
    import subprocess
    from sparkloom import newgame
    juego = tmp_path / "juego"
    juego.mkdir()
    newgame.scaffold_godot(juego, "J", "2d")
    _sh.copy(Path(__file__).resolve().parent.parent / "godot_files" / "sparkloom_sombras_2d.gd", juego / "sombras.gd")
    (juego / "prueba.gd").write_text('''extends SceneTree
func _init() -> void:
	var g = load("res://sombras.gd").new()
	root.add_child(g)
	var s := Sprite2D.new()
	var img := Image.create(16, 32, false, Image.FORMAT_RGBA8)
	img.fill(Color.WHITE)
	s.texture = ImageTexture.create_from_image(img)
	s.offset = Vector2(0, -16)
	s.position = Vector2(100, 200)
	root.add_child(s)
	g.agregar(s)
	process_frame.connect(_medir.bind(g), CONNECT_ONE_SHOT)


func _medir(g) -> void:   # en el primer fotograma: antes, la escena aún no está en el árbol
	var r := {}
	for h in [8.0, 12.75, 17.5, 22.0]:
		g.poner_hora(h)
		g._process(0.0)
		var sil: Sprite2D = g.get_child(0)
		var t: Transform2D = sil.global_transform
		r[str(h)] = [sil.visible, snappedf(t.origin.x, 0.01), snappedf(t.origin.y, 0.01), snappedf(t.y.x, 0.01), snappedf(t.y.y, 0.01), snappedf(g.self_modulate.a, 0.01)]
	print("RESULTADO=", JSON.stringify(r))
	quit()
''', encoding="utf-8")
    subprocess.run([GODOT, "--headless", "--import", "--path", str(juego)], capture_output=True, timeout=300)
    p = subprocess.run([GODOT, "--headless", "--path", str(juego), "-s", "prueba.gd"], capture_output=True, text=True,
                       timeout=300)
    linea = [x for x in p.stdout.splitlines() if x.startswith("RESULTADO=")]
    assert linea, p.stdout + p.stderr
    r = json.loads(linea[0].split("=", 1)[1])
    manana, mediodia, tarde, noche = r["8.0"], r["12.75"], r["17.5"], r["22.0"]
    assert manana[0] and manana[1:3] == [100, 200]           # sale de los pies
    assert manana[3] < 0 < tarde[3]                          # se tumba a un lado y luego al otro
    assert mediodia[4] < manana[4] and mediodia[4] < tarde[4]  # más corta a mediodía
    assert not noche[0] and noche[5] == 0                    # de noche, nada
