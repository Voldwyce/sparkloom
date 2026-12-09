"""estudiar escanear sin Universal Modder: motor, datos en texto, empaquetados y ensamblado detectados por Sparkloom."""
from pathlib import Path

import pytest

from sparkloom import estudiar, herramientas
from sparkloom.herramientas import HerramientaError


def _archivo(p: Path, contenido: bytes = b"x") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(contenido)
    return p


def _sin_um(monkeypatch):
    def falta(args, run=None, timeout=600):
        raise HerramientaError("Falta Universal Modder: sparkloom herramienta universal-modder")
    monkeypatch.setattr(estudiar, "_um", falta)


def _rimworld(base: Path) -> Path:   # Unity Mono con Defs en XML legibles
    j = base / "RimWorld"
    _archivo(j / "RimWorldWin64.exe")
    _archivo(j / "UnityPlayer.dll")
    _archivo(j / "RimWorldWin64_Data" / "globalgamemanagers")
    _archivo(j / "RimWorldWin64_Data" / "sharedassets0.assets")
    _archivo(j / "RimWorldWin64_Data" / "Managed" / "Assembly-CSharp.dll")
    for i in range(3):
        _archivo(j / "Data" / "Core" / "Defs" / f"Cosas{i}.xml", b"<Defs/>")
    _archivo(j / "MonoBleedingEdge" / "etc" / "config.xml")   # del runtime: no cuenta
    return j


def test_unity_mono_sin_universal_modder(tmp_path, monkeypatch):
    _sin_um(monkeypatch)
    j = _rimworld(tmp_path)
    r = estudiar.escanear(str(j))
    assert r["engine"]["key"] == "unity-mono" and r["engine"]["data_dir"] == "RimWorldWin64_Data"
    assert r["fuente"] == "sparkloom" and "sin Universal Modder" in r["warnings"][0] and not r["solo_lectura"]
    assert r["datos_texto"][0]["carpeta"] == str(Path("Data/Core/Defs")) and r["datos_texto"][0]["archivos"] == 3
    assert not any("MonoBleedingEdge" in d["carpeta"] for d in r["datos_texto"])
    assert r["empaquetados"][0]["extension"] == ".assets" and "UnityPy" in r["empaquetados"][0]["herramienta"]
    assert r["ensamblado"].endswith("Assembly-CSharp.dll")


def test_stardew_monogame_elige_el_dll_del_exe(tmp_path, monkeypatch):
    _sin_um(monkeypatch)
    j = tmp_path / "Stardew Valley"
    _archivo(j / "Stardew Valley.exe", b"x" * 10)
    _archivo(j / "Stardew Valley.dll", b"x" * 5)
    _archivo(j / "StardewModdingAPI.exe", b"x" * 50)   # SMAPI: no es el juego, aunque pese más
    _archivo(j / "StardewModdingAPI.dll", b"x" * 50)
    _archivo(j / "MonoGame.Framework.dll")
    for i in range(4):
        _archivo(j / "Mods" / "Expanded" / "[CP] Expanded" / f"d{i}.json", b"{}")   # de terceros
    _archivo(j / "Stardew Valley.deps.json", b"{}")    # del runtime: no cuenta como dato
    _archivo(j / "Content" / "Data" / "Crops.xnb")
    _archivo(j / "Content" / "Maps" / "Farm.xnb")
    r = estudiar.escanear(str(j))
    assert r["engine"]["key"] == "xna-fna"
    assert Path(r["ensamblado"]).name == "Stardew Valley.dll"
    assert r["empaquetados"][0]["archivos"] == 2 and "StardewXnbHack" in r["empaquetados"][0]["herramienta"]
    assert r["datos_texto"] == [] and r["mods_instalados"]["mods"] == 1
    assert r["mods_instalados"]["archivos_texto"] == 4


def test_il2cpp_y_por_nombre_en_biblioteca(tmp_path, monkeypatch):
    _sin_um(monkeypatch)
    j = tmp_path / "steamapps" / "common" / "Shadows of Doubt"
    _archivo(j / "UnityPlayer.dll")
    _archivo(j / "GameAssembly.dll")
    _archivo(j / "Shadows of Doubt_Data" / "il2cpp_data" / "Metadata" / "global-metadata.dat")
    _archivo(j / "Shadows of Doubt_Data" / "StreamingAssets" / "aa" / "x.bundle")
    monkeypatch.setattr(estudiar, "carpetas_de_juegos", lambda: [j.parent])
    r = estudiar.escanear("shadows of doubt")
    assert Path(r["path"]) == j and r["engine"]["key"] == "unity-il2cpp"
    assert r["ensamblado"].endswith("GameAssembly.dll") and r["empaquetados"][0]["extension"] == ".bundle"
    with pytest.raises(HerramientaError, match="No encuentro el juego"):
        estudiar.escanear("juego que no existe")


def test_resolver_nombres_aproximados(tmp_path):
    for n in ("Travellers Rest", "RimWorld", "Stardew Valley"):
        (tmp_path / n).mkdir()
    assert estudiar.resolver("travellers rest", [tmp_path]).name == "Travellers Rest"
    assert estudiar.resolver("Stardew", [tmp_path]).name == "Stardew Valley"
    assert estudiar.resolver(str(tmp_path / "RimWorld"), []).name == "RimWorld"
    assert estudiar.resolver("nada parecido", [tmp_path]) is None


def test_con_universal_modder_se_completa_el_inventario(tmp_path, monkeypatch):
    j = _rimworld(tmp_path)
    monkeypatch.setattr(estudiar, "_um", lambda args, run=None, timeout=600: (
        '{"name": "RimWorld", "path": %r, "engine": {"key": "native"}, "anti_cheat": []}' % str(j)).replace("'", '"'))
    r = estudiar.escanear("RimWorld")
    assert r["engine"]["key"] == "unity-mono"   # su "native" se corrige con la detección propia
    assert r["datos_texto"] and "fuente" not in r


def test_externos_del_checkout_principal_en_un_worktree(tmp_path):
    principal = tmp_path / "sparkloom"
    (principal / "externos" / "universal-modder").mkdir(parents=True)
    wt = principal / ".claude" / "worktrees" / "x"
    wt.mkdir(parents=True)
    (wt / ".git").write_text(f"gitdir: {principal / '.git' / 'worktrees' / 'x'}\n", encoding="utf-8")
    assert herramientas._externos(wt) == principal / "externos"
    (wt / "externos").mkdir()   # si el worktree tiene la suya, manda la suya
    assert herramientas._externos(wt) == wt / "externos"
    assert herramientas._externos(principal) == principal / "externos"
