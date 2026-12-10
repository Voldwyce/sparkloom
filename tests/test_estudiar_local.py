"""estudiar escanear sin Universal Modder: motor, datos en texto, empaquetados y ensamblado detectados por Sparkloom."""
import json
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
    assert r["fuente"] == "sparkloom" and "sin Universal Modder" in r["warnings"][0] and r["solo_lectura"]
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


def _pe(f: Path, clr: bool) -> Path:
    """Un PE32+ mínimo, con o sin directorio CLR (código .NET)."""
    d = bytearray(1024)
    d[0:2] = b"MZ"
    d[0x3C:0x40] = (0x80).to_bytes(4, "little")
    d[0x80:0x84] = b"PE\0\0"
    d[0x98:0x9A] = (0x20B).to_bytes(2, "little")
    if clr:
        d[0x178:0x180] = (0x2000).to_bytes(4, "little") + (0x48).to_bytes(4, "little")
    return _archivo(f, bytes(d))


def test_lanzador_nativo_de_net_cuenta_como_managed(tmp_path, monkeypatch):
    j = tmp_path / "Stardew Valley"
    _pe(j / "Stardew Valley.exe", clr=False)   # el lanzador (apphost) es nativo
    _pe(j / "Stardew Valley.dll", clr=True)    # el código está aquí
    _pe(j / "createdump.exe", clr=False)
    _pe(j / "Herramienta.exe", clr=True)       # .NET Framework: el .exe ya es managed
    assert estudiar.es_managed(j / "Stardew Valley.dll") and not estudiar.es_managed(j / "Stardew Valley.exe")
    de_um = {"stardew valley.exe": {"arch": "x64", "managed": False}, "createdump.exe": {"managed": False}}
    ex = estudiar.ejecutables(j, de_um)
    assert ex["stardew valley.exe"] == {"arch": "x64", "managed": True, "lanzador_nativo": True,
                                        "ensamblado": "Stardew Valley.dll"}
    assert ex["createdump.exe"]["managed"] is False and ex["herramienta.exe"]["managed"] is True
    assert de_um["stardew valley.exe"]["managed"] is False   # no cambia lo que dio Universal Modder


def test_escanear_siempre_es_de_solo_lectura(tmp_path, monkeypatch):
    _sin_um(monkeypatch)
    assert estudiar.escanear(str(_rimworld(tmp_path)))["solo_lectura"] is True
    monkeypatch.setattr(estudiar, "_um", lambda args, run=None, timeout=600: json.dumps(
        {"path": str(tmp_path / "RimWorld"), "engine": {"key": "unity-mono"}, "anti_cheat": ["EasyAntiCheat"]}))
    r = estudiar.escanear("RimWorld")
    assert r["solo_lectura"] is True and any("anti-cheat" in w for w in r["warnings"])


def test_stardewxnbhack_desde_copia_temporal_sin_tocar_el_juego(tmp_path, monkeypatch):
    juego = tmp_path / "Stardew Valley"
    _archivo(juego / "Stardew Valley.dll")
    _archivo(juego / "Stardew Valley.runtimeconfig.json", b"{}")
    _archivo(juego / "smapi-internal" / "SMAPI.Toolkit.dll")
    _archivo(juego / "Content" / "Data" / "Crops.xnb")
    _archivo(juego / "Content" / "Maps" / "Farm.xnb")
    antes = sorted(str(p.relative_to(juego)) for p in juego.rglob("*"))
    xnb = _archivo(tmp_path / "externos" / "stardewxnbhack" / "StardewXnbHack.exe")
    monkeypatch.setattr(estudiar, "xnbhack_exe", lambda: xnb)
    vistas = {}

    def run(cmd, cwd=None, **k):   # como StardewXnbHack: toma su carpeta como la del juego y escribe ahí
        base = Path(cwd)
        vistas["base"] = base
        assert Path(cmd[0]).parent == base and (base / "Stardew Valley.dll").is_file()
        assert (base / "smapi-internal" / "SMAPI.Toolkit.dll").is_file()
        for x in (base / "Content").rglob("*.xnb"):
            _archivo(base / "Content (unpacked)" / x.relative_to(base / "Content").with_suffix(".json"), b"{}")

        class P:
            stdout, stderr, returncode = "Done!", "", 0
        return P()
    r = estudiar.desempaquetar_stardew(juego, tmp_path / "salida", run=run, temporal=tmp_path)
    assert r["archivos"] == 2 and r["xnb"] == 2 and (tmp_path / "salida" / "Data" / "Crops.json").is_file()
    assert sorted(str(p.relative_to(juego)) for p in juego.rglob("*")) == antes   # el juego, intacto
    assert not vistas["base"].exists()                                            # la temporal, borrada
    with pytest.raises(HerramientaError, match="ya tiene archivos"):
        estudiar.desempaquetar_stardew(juego, tmp_path / "salida", run=run, temporal=tmp_path)
    with pytest.raises(HerramientaError, match="no pueden estar dentro del juego"):
        estudiar.desempaquetar_stardew(juego, tmp_path / "otra", run=run, temporal=juego)
    assert sorted(str(p.relative_to(juego)) for p in juego.rglob("*")) == antes


def test_resS_y_resource_de_unity(tmp_path):
    j = tmp_path / "J"
    _archivo(j / "UnityPlayer.dll")
    _archivo(j / "J_Data" / "globalgamemanagers")
    _archivo(j / "J_Data" / "sharedassets0.assets.resS")
    _archivo(j / "J_Data" / "sharedassets0.resource")
    _archivo(j / "J_Data" / "resources.resource")
    emp = {e["extension"]: e for e in estudiar.inventario(j, "unity-mono")["empaquetados"]}
    assert ".resS" in emp and ".ress" not in emp and emp[".resource"]["archivos"] == 2
    assert all("AssetRipper" not in e["herramienta"] for e in emp.values())


def test_il2cppdumper_sin_tecla_y_con_salida_propia(tmp_path, monkeypatch):
    monkeypatch.setattr(estudiar, "EXTERNOS", tmp_path / "externos")
    exe = _archivo(tmp_path / "externos" / "il2cppdumper" / "Il2CppDumper.exe")
    (exe.parent / "config.json").write_text('﻿{"DumpMethod": true, "RequireAnyKey": true}', encoding="utf-8")
    j = tmp_path / "juego"
    _archivo(j / "GameAssembly.dll")
    _archivo(j / "J_Data" / "il2cpp_data" / "Metadata" / "global-metadata.dat")
    visto = {}

    def run(cmd, cwd=None, **k):
        visto.update(cmd=cmd, cwd=cwd)
        assert Path(cmd[3]).is_dir() and Path(cmd[3]).is_absolute()   # la salida ya existe
        _archivo(Path(cmd[3]) / "dump.cs", b"// x")

        class P:
            stdout = stderr = ""
        return P()
    r = estudiar.extraer_il2cpp(j, tmp_path / "estudio" / "j", run=run)
    assert Path(r["dump"]).is_file() and visto["cwd"] == visto["cmd"][3]
    cfg = json.loads((exe.parent / "config.json").read_text(encoding="utf-8"))
    assert cfg == {"DumpMethod": True, "RequireAnyKey": False}
    assert sorted(p.name for p in exe.parent.iterdir()) == ["Il2CppDumper.exe", "config.json"]   # nada más ahí
def _pck(ruta: Path, archivos: dict, formato: int = 3, cifrado: bool = False) -> Path:
    """Un .pck de Godot 4 mínimo (formato 2 o 3) con los archivos dados."""
    import struct
    flags = (1 if cifrado else 0) | 2   # base relativa
    nombres = list(archivos)
    datos = b"".join(archivos[n] for n in nombres)
    cab = b"GDPC" + struct.pack("<4I", formato, 4, 5 if formato == 3 else 4, 1)
    fijo = len(cab) + 12 + (8 if formato >= 3 else 64)
    base = fijo
    dir_ofs = base + len(datos)
    entradas, ofs = b"", 0
    for n in nombres:
        nb = n.encode() + b"\0" * (4 - len(n) % 4)
        entradas += struct.pack("<I", len(nb)) + nb + struct.pack("<QQ", ofs, len(archivos[n])) + b"\0" * 16 + \
            struct.pack("<I", 0)
        ofs += len(archivos[n])
    directorio = struct.pack("<I", len(nombres)) + entradas
    if formato >= 3:
        cuerpo = cab + struct.pack("<IQ", flags, base) + struct.pack("<Q", dir_ofs) + datos + directorio
    else:
        base = fijo + len(directorio)
        cuerpo = cab + struct.pack("<IQ", flags, base) + b"\0" * 64 + directorio + datos
    ruta.write_bytes(cuerpo)
    return ruta


@pytest.mark.parametrize("formato", [2, 3])
def test_lector_de_pck_sin_gdre(tmp_path, monkeypatch, formato):
    """Sin GDRE Tools: lista el .pck y saca el texto (shaders, listas); los .gdc no se tocan."""
    juego = tmp_path / "juego"
    juego.mkdir()
    (juego / "juego.exe").write_bytes(b"MZ")
    _pck(juego / "juego.pck", {"assets/cielo.gdshader": b"shader_type canvas_item;\n",
                               "main/economia.gdc": b"\x01\x02binario", "lista.txt": b"uno\ndos\n"}, formato)
    info = estudiar.leer_pck(juego / "juego.pck")
    assert not info["cifrado"] and [a["ruta"] for a in info["archivos"]][0] == "assets/cielo.gdshader"
    assert estudiar.resumen_pck(info)["scripts_compilados"] == 1
    monkeypatch.setattr(estudiar, "gdre_exe", lambda: None)
    r = estudiar.extraer_godot(juego, tmp_path / "estudio")
    assert r["archivos_texto"] == 2 and "GDRE" in r["aviso"]
    assert (tmp_path / "estudio" / "texto" / "assets" / "cielo.gdshader").read_bytes() == b"shader_type canvas_item;\n"
    assert (tmp_path / "estudio" / "texto" / "lista.txt").read_bytes() == b"uno\ndos\n"


def test_pck_cifrado_no_se_abre(tmp_path, monkeypatch):
    juego = tmp_path / "juego"
    juego.mkdir()
    _pck(juego / "juego.pck", {"a.txt": b"x"}, 2, cifrado=True)
    assert estudiar.leer_pck(juego / "juego.pck")["cifrado"]
    monkeypatch.setattr(estudiar, "gdre_exe", lambda: None)
    with pytest.raises(HerramientaError, match="cifrado"):
        estudiar.extraer_godot(juego, tmp_path / "estudio")


def test_gdre_comprueba_el_sha256_de_la_release(tmp_path, monkeypatch):
    import hashlib
    import io
    import json as _json
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("gdre_tools.exe", b"x")
    datos = buf.getvalue()
    monkeypatch.setattr(estudiar, "EXTERNOS", tmp_path)

    def get_con(digest):
        info = {"tag_name": "v9", "assets": [{"name": "GDRE_tools-v9-windows.zip", "browser_download_url": "zip",
                                              "digest": digest}]}
        return lambda url: datos if url == "zip" else _json.dumps(info).encode()
    monkeypatch.setattr(estudiar.os, "name", "nt")
    with pytest.raises(HerramientaError, match="sha256"):
        estudiar.instalar_gdre(get=get_con("sha256:" + "0" * 64))
    r = estudiar.instalar_gdre(get=get_con("sha256:" + hashlib.sha256(datos).hexdigest()))
    assert r["sha256"] == "comprobado"


def test_registro_de_gastos_del_checkout_principal_en_un_worktree(tmp_path):
    from sparkloom.config import checkout_principal
    principal = tmp_path / "sparkloom"
    (principal / ".git" / "worktrees" / "x").mkdir(parents=True)
    wt = principal / ".claude" / "worktrees" / "x"
    wt.mkdir(parents=True)
    (wt / ".git").write_text(f"gitdir: {principal / '.git' / 'worktrees' / 'x'}\n", encoding="utf-8")
    assert checkout_principal(wt) == principal
    assert checkout_principal(principal) == principal          # .git es carpeta: no es worktree
    (wt / ".git").write_text("gitdir: /otra/cosa/.git/modules/sub\n", encoding="utf-8")
    assert checkout_principal(wt) == wt                         # submódulo u otro caso: se queda donde está


def test_config_y_perfiles_del_checkout_principal_en_un_worktree(tmp_path, monkeypatch):
    """Sin sparkloom.toml ni perfiles propios (son personales, fuera de git), un worktree usa los del principal."""
    from sparkloom import config
    principal = tmp_path / "sparkloom"
    (principal / ".git" / "worktrees" / "x").mkdir(parents=True)
    (principal / "profiles").mkdir()
    (principal / "profiles" / "mio.toml").write_text("", encoding="utf-8")
    (principal / "sparkloom.toml").write_text('[blender]\nexe = "C:/blender.exe"\n', encoding="utf-8")
    wt = principal / ".claude" / "worktrees" / "x"
    (wt / "sparkloom").mkdir(parents=True)
    (wt / "profiles").mkdir()
    (wt / "profiles" / "_ejemplo.toml").write_text("", encoding="utf-8")
    (wt / ".git").write_text(f"gitdir: {principal / '.git' / 'worktrees' / 'x'}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SPARKLOOM_PROFILE", raising=False)
    import importlib.util
    import shutil
    import sys
    shutil.copy(config.__file__, wt / "sparkloom" / "config.py")   # el mismo código, cargado desde el worktree
    spec = importlib.util.spec_from_file_location("config_en_worktree", wt / "sparkloom" / "config.py")
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "config_en_worktree", mod)
    spec.loader.exec_module(mod)
    assert mod.PROFILES == principal / "profiles" and mod.list_profiles() == ["mio"]
    assert mod.load().get("blender", "exe") == "C:/blender.exe"
