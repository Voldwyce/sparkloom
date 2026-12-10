"""earshot (oído), Lemo-Opuscar (estilos de película), Terrain3D y Jolt: sin red ni instalaciones de verdad."""
import io
import os
import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from sparkloom import herramientas, newgame, oido, opuscar, personaje, terreno


class FakeRun:
    def __init__(self, out: dict | None = None, rc: int = 0, stderr: str = ""):
        self.calls, self.out, self.rc, self.stderr = [], out or {}, rc, stderr

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, self.rc, json.dumps(self.out), self.stderr)


def test_oido_hacer_devuelve_audios(tmp_path, monkeypatch):
    monkeypatch.setattr(oido, "instalado", lambda base=None: True)
    run = FakeRun({"sound": "door/creak", "files": [str(tmp_path / "d_1.ogg"), str(tmp_path / "d_2.ogg")],
                   "summary": "ok", "also": ["door/shut"], "not_in_sound": []})
    res = oido.hacer("wooden door creak", tmp_path, "puerta", n=2, run=run)
    cmd = run.calls[0]
    assert cmd[1:3] == ["make", "wooden door creak"] and "--json" in cmd and cmd[cmd.index("--n") + 1] == "2"
    assert cmd[cmd.index("-o") + 1].endswith("puerta.ogg")
    assert [a["archivo"] for a in res["audios"]] == run.out["files"] and res["kind"] == "sfx" and not res["aviso"]


def test_oido_avisa_lo_que_no_cubre(tmp_path, monkeypatch):
    monkeypatch.setattr(oido, "instalado", lambda base=None: True)
    res = oido.hacer("dragon roar", tmp_path, "rugido",
                     run=FakeRun({"files": [], "not_in_sound": ["dragon"], "sound": "roar/beast"}))
    assert "dragon" in res["aviso"]


def test_oido_sin_instalar_lo_dice(monkeypatch):
    monkeypatch.setattr(oido, "instalado", lambda base=None: False)
    with pytest.raises(herramientas.HerramientaError, match="sparkloom herramienta earshot"):
        oido.ejecutar(["describe", "x.wav"])


def test_oido_escuchar_pide_el_extra(monkeypatch):
    monkeypatch.setattr(oido, "instalado", lambda base=None: True)
    run = FakeRun(rc=2, stderr="this command needs the listen extra")
    with pytest.raises(herramientas.HerramientaError, match="--escuchar"):
        oido.escuchar(Path("x.wav"), "door creak", run=run)


def test_oido_instalar_fija_version(tmp_path, monkeypatch):
    monkeypatch.setattr(oido, "find_uv", lambda: None)
    run = FakeRun()
    res = oido.instalar(escuchar=True, base=tmp_path, run=run)
    planos = [" ".join(map(str, c)) for c in run.calls]
    assert any("download.pytorch.org/whl/cpu" in c for c in planos)
    assert any(f"git+{oido.GIT}@{oido.COMMIT}" in c and "listen" in c for c in planos)
    assert res["licencia"].startswith("MIT")


def test_opuscar_estilos(tmp_path):
    for slug, needs in (("bauhaus-shapes", []), ("manga-panels", ["image-generation"]), ("_template", [])):
        d = tmp_path / "styles" / slug
        d.mkdir(parents=True)
        (d / "style.json").write_text(json.dumps({"slug": slug, "en": slug.title(), "category_en": "Graphic",
                                                  "uses": ["Explainers"], "needs": needs}), encoding="utf-8")
    e = opuscar.estilos(tmp_path)
    assert [x["slug"] for x in e] == ["bauhaus-shapes", "manga-panels"]
    assert [x["imagenes"] for x in e] == [False, True]


def test_opuscar_instalar_sin_demos(tmp_path):
    run = FakeRun()
    opuscar.instalar(base=tmp_path / "lib", deps=False, run=run)
    planos = [" ".join(map(str, c)) for c in run.calls]
    assert any("sparse-checkout set --no-cone" in c and "!/styles/*/demo/" in c for c in planos)
    assert any(f"checkout -q {opuscar.COMMIT}" in c for c in planos)


def _zip_terrain() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Terrain3D_v1/addons/terrain_3d/plugin.cfg", "[plugin]\n")
        z.writestr("Terrain3D_v1/addons/terrain_3d/bin/terrain.dll", b"x")
        z.writestr("Terrain3D_v1/demo/x.tscn", "no")
    return buf.getvalue()


def test_terrain3d_copia_addon_y_activa_plugin(tmp_path):
    proj = tmp_path / "juego"
    proj.mkdir()
    newgame.scaffold_godot(proj, "Juego", "3d")
    zf = tmp_path / "t.zip"
    zf.write_bytes(_zip_terrain())
    res = terreno.instalar(proj, zip_path=zf)
    assert (proj / "addons/terrain_3d/plugin.cfg").is_file() and not (proj / "demo").exists()
    txt = (proj / "project.godot").read_text(encoding="utf-8")
    assert 'enabled=PackedStringArray("res://addons/terrain_3d/plugin.cfg")' in txt and "MIT" in res["licencia"]
    terreno.activar_plugin(proj)  # dos veces no lo duplica
    assert (proj / "project.godot").read_text(encoding="utf-8").count("terrain_3d/plugin.cfg") == 1


def test_terrain3d_url_desde_la_api():
    info = {"assets": [{"name": "Terrain3D_v1.0.2.zip", "browser_download_url": "https://x/t.zip"}]}
    assert terreno.url_zip(get=lambda url: json.dumps(info).encode()) == "https://x/t.zip"


def test_godot_3d_usa_jolt(tmp_path):
    newgame.scaffold_godot(tmp_path, "J", "3d")
    assert '3d/physics_engine="Jolt Physics"' in (tmp_path / "project.godot").read_text(encoding="utf-8")
    d2 = tmp_path / "dos"
    d2.mkdir()
    newgame.scaffold_godot(d2, "J", "2d")
    assert "Jolt" not in (d2 / "project.godot").read_text(encoding="utf-8")


def test_skills_de_blender_con_licencia():
    raiz = Path(__file__).resolve().parent.parent / ".claude" / "skills"
    for s in ("blender-asset-qa", "blender-stylized-npr", "blender-lighting-lookdev", "blender-game-optimization",
              "blender-time-of-day", "blender-weather-fx"):
        assert (raiz / s / "SKILL.md").is_file() and "MIT" in (raiz / s / "LICENSE").read_text(encoding="utf-8")


def test_revisar_imports(tmp_path):
    from sparkloom import optimizar
    m = tmp_path / "assets" / "models" / "roca"
    m.mkdir(parents=True)
    (m / "roca.glb.import").write_text('[remap]\nimporter="scene"\n[params]\nmeshes/generate_lods=false\n', encoding="utf-8")
    r = optimizar.revisar_imports(tmp_path, aplicar=True)
    assert r["modelos_sin_lod"] == ["assets/models/roca/roca.glb"] and r["imports_arreglados"]
    assert "generate_lods=true" in (m / "roca.glb.import").read_text(encoding="utf-8")


def test_personaje_args_base():
    from types import SimpleNamespace
    a = SimpleNamespace(nombre="heroe", genero=0.0, edad=None, peso=0.4, musculo=None, altura=None, proporciones=None,
                        sin_cara=False, pelo=["long01"], ropa=["female_casualsuit01.mhclo"], piel="young_caucasian_female")
    d = personaje.args_base(a)
    assert d["modo"] == "base" and d["genero"] == 0.0 and d["peso"] == 0.4 and "edad" not in d
    assert ["hair", "long01.mhclo"] in d["assets"] and ["clothes", "female_casualsuit01.mhclo"] in d["assets"]
    assert ["eyes", "low-poly.mhclo"] in d["assets"] and d["piel"].endswith(".mhmat")


def test_estudiar_love_y_rpgmaker(tmp_path):
    from sparkloom import estudiar
    juego = tmp_path / "juego"
    juego.mkdir()
    import zipfile as zf
    lov = tmp_path / "g.love"
    with zf.ZipFile(lov, "w") as z:
        z.writestr("main.lua", "function dano(a, d) return math.max(1, a * 2 - d) end\n")
    (juego / "Juego.exe").write_bytes(b"MZ" + b"\0" * 5000 + lov.read_bytes())  # así van los .exe de LÖVE
    esc = {"name": "Juego", "path": str(juego), "engine": {"key": "love2d", "label": "LÖVE"}, "anti_cheat": []}
    r = estudiar.extraer("juego", escaneo=esc, base=tmp_path / "estudio")
    assert r["archivos"] == 1 and "math.max" in (Path(r["codigo"]) / "main.lua").read_text(encoding="utf-8")
    assert "no se copia" in (tmp_path / "estudio" / "juego" / "NOTAS.md").read_text(encoding="utf-8")
    rpg = tmp_path / "rpg"
    (rpg / "www" / "js" / "plugins").mkdir(parents=True)
    (rpg / "www" / "data").mkdir()
    (rpg / "www" / "data" / "Skills.json").write_text("[]", encoding="utf-8")
    esc = {"name": "RPG", "path": str(rpg), "engine": {"key": "rpgmaker-mvmz", "label": "RPG Maker MZ"}}
    r = estudiar.extraer("rpg", escaneo=esc, base=tmp_path / "estudio")
    assert (Path(r["codigo"]) / "data" / "Skills.json").is_file()
    esc = {"name": "Nativo", "path": str(rpg), "engine": {"key": "native"}, "routes": [{"route": "Ghidra"}]}
    assert "Ghidra" in estudiar.extraer("x", escaneo=esc, base=tmp_path / "estudio")["manual"]


def test_estudiar_avisa_anticheat(monkeypatch):
    from sparkloom import estudiar
    monkeypatch.setattr(estudiar, "_um", lambda args, run=None: json.dumps(
        {"path": "/x", "engine": {"key": "unreal"}, "anti_cheat": ["EasyAntiCheat"], "playbook": "skills/a.md"}))
    r = estudiar.escanear("juego")
    assert r["solo_lectura"] and any("anti-cheat" in w for w in r["warnings"]) and r["guia"].endswith("a.md")


def test_gdre_elige_zip_del_sistema(monkeypatch, tmp_path):
    from sparkloom import estudiar
    monkeypatch.setattr(estudiar, "EXTERNOS", tmp_path)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("gdre_tools.x86_64" if os.name != "nt" else "gdre_tools.exe", "x")
    info = {"tag_name": "v2.0", "assets": [{"name": "GDRE_tools-v2.0-windows.zip", "browser_download_url": "w"},
                                           {"name": "GDRE_tools-v2.0-linux.zip", "browser_download_url": "l"},
                                           {"name": "GDRE_tools-v2.0-macos.zip", "browser_download_url": "m"}]}
    pedidas = []

    def get(url):
        pedidas.append(url)
        return json.dumps(info).encode() if "api.github" in url else buf.getvalue()
    r = estudiar.instalar_gdre(get=get)
    assert r["version"] == "v2.0" and pedidas[1] in ("w", "l", "m") and Path(r["gdre_tools"]).is_file()


def test_estudio_va_al_vault(tmp_path):
    from sparkloom import vault
    moc = tmp_path / "30 Aprendizajes" / "MOC Aprendizajes.md"
    moc.parent.mkdir(parents=True)
    moc.write_text("# MOC\n\n## Estudios de juegos ajenos\n- [[Estudio - Otro]] — x\n\n## Errores\n- y\n", encoding="utf-8")
    nota = vault.estudio(tmp_path, "Balatro", "LÖVE", "estudio/balatro")
    assert nota.name == "Estudio - Balatro.md" and "aprendizaje/estudio" in nota.read_text(encoding="utf-8")
    nota.write_text("de mano", encoding="utf-8")
    vault.estudio(tmp_path, "Balatro")  # no pisa la nota ni duplica el enlace
    assert nota.read_text(encoding="utf-8") == "de mano"
    lineas = moc.read_text(encoding="utf-8").splitlines()
    assert sum("[[Estudio - Balatro]]" in x for x in lineas) == 1
    assert lineas.index(next(x for x in lineas if "Balatro" in x)) < lineas.index("## Errores")


def test_estudiar_con_vault(tmp_path):
    from sparkloom import estudiar
    juego = tmp_path / "rpg"
    (juego / "www" / "data").mkdir(parents=True)
    (juego / "www" / "data" / "Items.json").write_text("[]", encoding="utf-8")
    v = tmp_path / "vault"
    v.mkdir()
    esc = {"name": "Mi RPG", "path": str(juego), "engine": {"key": "rpgmaker-mvmz", "label": "RPG Maker MZ"}}
    r = estudiar.extraer("rpg", escaneo=esc, base=tmp_path / "estudio", vault_dir=v)
    assert r["notas"].endswith("Estudio - Mi RPG.md") and Path(r["notas"]).is_file()
    assert not (tmp_path / "estudio" / "mi-rpg" / "NOTAS.md").exists()


def test_skills_threejs_en_el_proyecto(tmp_path, monkeypatch):
    llamadas = []
    monkeypatch.setattr(newgame.shutil, "which", lambda n: "/usr/bin/npx" if n == "npx" else None)

    def run(cmd, **kw):
        llamadas.append((cmd, kw.get("cwd")))
        return subprocess.CompletedProcess(cmd, 0, "", "")
    assert newgame.skills_threejs(tmp_path, run=run)
    cmd, cwd = llamadas[0]
    assert cwd == tmp_path and newgame.THREEJS_SKILLS in cmd and "-g" not in cmd   # en el proyecto, no global
    monkeypatch.setattr(newgame.shutil, "which", lambda n: None)
    assert not newgame.skills_threejs(tmp_path, run=run)


def test_rea_en_juegos_web(tmp_path, monkeypatch):
    from sparkloom import estudiar
    monkeypatch.setattr(estudiar.shutil, "which", lambda n: "/usr/bin/npx" if n == "npx" else None)
    juego = tmp_path / "web"
    juego.mkdir()
    (juego / "index.html").write_text("<script src=game.js></script>", encoding="utf-8")
    llamadas = []

    def run(cmd, **kw):
        llamadas.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, '{"modules": 3}', "")
    esc = {"name": "Web", "path": str(juego), "engine": {"key": "html", "label": "HTML5"}}
    r = estudiar.extraer("web", escaneo=esc, base=tmp_path / "estudio", run=run)
    assert estudiar.REA in llamadas[0] and "analyze-javascript-application" in llamadas[0]
    assert '"modules": 3' in Path(r["rea"]["analisis"]).read_text(encoding="utf-8")


def test_oido_escuchar_resume_y_guarda_el_detalle(tmp_path, monkeypatch):
    """El veredicto arriba y corto; las tablas de calibración de earshot, en <archivo>.escucha.json."""
    monkeypatch.setattr(oido, "instalado", lambda base=None: True)
    describe = {"duration": 0.5, "shape": "short one-shot", "measurements": {"lufs": -17.4},
                "top_tags": [{"term": "a creaking door"}, {"term": "a wood creak"}, {"term": "a drawer"}, {"term": "x"}],
                "summary": "suena a puerta"}
    encaja = {"query": "a door opening", "verdict": "strong", "z": 3.6, "rank_in_vocab": 2,
              "results": [{"vocab_size": 322}], "summary": "encaja", "verdict_evidence": {"mucho": "texto"}}
    salidas = iter([describe, encaja])

    def run(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 0, json.dumps(next(salidas)), "")
    wav = tmp_path / "puerta.ogg"
    wav.write_bytes(b"")
    r = oido.escuchar(wav, "a door opening", run=run)
    assert r["encaja"] == "strong" and r["suena_a"] == ["a creaking door", "a wood creak", "a drawer"]
    assert r["puesto"] == "2 de 322" and "verdict_evidence" not in json.dumps(r)
    assert "verdict_evidence" in Path(r["detalle"]).read_text(encoding="utf-8")
    assert oido.pedido_desde_nombre(Path("power_up.ogg")) == "a power up sound"


def test_hoja_de_ondas_del_conjunto(tmp_path):
    import numpy as np
    from sparkloom import audio
    from sparkloom.cli_sonido import ondas
    fs = []
    for i in range(4):
        f = tmp_path / f"s{i}.wav"
        audio.write(f, (np.sin(np.linspace(0, 400, audio.SR // 4)) * 0.5)[:, None].repeat(2, 1))
        fs.append(f)
    from PIL import Image
    hoja = Image.open(ondas(fs, tmp_path))
    assert hoja.size == (3 * 480 + 8, 2 * 94)
