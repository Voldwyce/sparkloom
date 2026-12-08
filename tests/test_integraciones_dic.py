"""earshot (oído), Lemo-Opuscar (estilos de película), Terrain3D y Jolt: sin red ni instalaciones de verdad."""
import io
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
