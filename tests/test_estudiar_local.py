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


def _github_falso(repo: str, asset: str, contenido: dict, licencia: str = "MIT", url: str | None = None):
    import io
    import json
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nombre, datos in contenido.items():
            z.writestr(nombre, datos)
    url = url or f"https://github.com/{repo}/releases/download/x/{asset}"
    pedidas = []

    def get(u):
        pedidas.append(u)
        if u == f"https://api.github.com/repos/{repo}":
            return json.dumps({"license": {"spdx_id": licencia}}).encode()
        if "/releases/tags/" in u:
            return json.dumps({"assets": [{"name": "otro-linux.zip", "browser_download_url": "x"},
                                          {"name": asset, "browser_download_url": url}]}).encode()
        return buf.getvalue()
    return get, pedidas


def test_instalar_xnbhack_e_il2cppdumper(tmp_path, monkeypatch):
    monkeypatch.setattr(estudiar, "EXTERNOS", tmp_path)
    monkeypatch.setattr(estudiar, "_so", lambda: "windows")
    get, pedidas = _github_falso(estudiar.XNBHACK_REPO, "StardewXnbHack-1.1.2-for-Windows.zip",
                                 {"StardewXnbHack/StardewXnbHack.exe": "x"})
    import os
    if os.name == "nt":
        r = estudiar.instalar_xnbhack(get=get)
        assert r["licencia"] == "MIT" and r["version"] == "1.1.2" and Path(r["exe"]).is_file()
        assert f"/releases/tags/{estudiar.XNBHACK_TAG}" in pedidas[1]
    get, _ = _github_falso(estudiar.IL2CPP_REPO, "Il2CppDumper-win-v6.7.46.zip", {"Il2CppDumper.exe": "x"})
    r = estudiar.instalar_il2cppdumper(get=get)
    assert r["asset"] == "Il2CppDumper-win-v6.7.46.zip" and estudiar.il2cppdumper_exe().name == "Il2CppDumper.exe"
    j = tmp_path / "juego"
    _archivo(j / "GameAssembly.dll")
    _archivo(j / "UnityPlayer.dll")
    _archivo(j / "J_Data" / "il2cpp_data" / "Metadata" / "global-metadata.dat")
    hs = estudiar.inventario(j, "unity-il2cpp")["herramientas"]
    assert next(h for h in hs if h["herramienta"].startswith("Il2CppDumper"))["instalada"]


def test_instalar_se_niega_sin_mit_o_con_enlace_raro(tmp_path, monkeypatch):
    monkeypatch.setattr(estudiar, "EXTERNOS", tmp_path)
    monkeypatch.setattr(estudiar, "_so", lambda: "windows")
    get, _ = _github_falso(estudiar.IL2CPP_REPO, "Il2CppDumper-win-v6.7.46.zip", {"a": "x"}, licencia="GPL-3.0")
    with pytest.raises(HerramientaError, match="ya no dice MIT"):
        estudiar.instalar_il2cppdumper(get=get)
    get, _ = _github_falso(estudiar.IL2CPP_REPO, "Il2CppDumper-win-v6.7.46.zip", {"a": "x"},
                           url="https://otro-sitio.example/Il2CppDumper.zip")
    with pytest.raises(HerramientaError, match="no es el oficial"):
        estudiar.instalar_il2cppdumper(get=get)
    assert not (tmp_path / "il2cppdumper").exists()


def test_instalar_unitypy_usa_la_version_fijada(monkeypatch):
    llamadas = []

    class P:
        returncode, stdout, stderr = 0, "", ""
    monkeypatch.setattr(estudiar, "find_uv", lambda: None)
    r = estudiar.instalar_unitypy(run=lambda cmd, **k: llamadas.append(cmd) or P())
    assert llamadas[0][-1] == estudiar.UNITYPY and r["licencia"] == "MIT"


def test_xnb_de_otro_juego_avisa(tmp_path, monkeypatch):
    j = tmp_path / "Otro"
    _archivo(j / "MonoGame.Framework.dll")
    _archivo(j / "Content" / "a.xnb")
    hs = estudiar.inventario(j, "xna-fna")["herramientas"]
    assert "solo sirve para Stardew" in next(h for h in hs if "Xnb" in h["herramienta"])["aviso"]
