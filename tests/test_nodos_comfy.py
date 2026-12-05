from types import SimpleNamespace

from sparkloom import herramientas


def _cfg(**comfy):
    return SimpleNamespace(get=lambda sec, key, default=None: comfy.get(key, default) if sec == "comfy" else default)


def test_instala_los_nodos_propios(tmp_path):
    dest = tmp_path / "custom_nodes"
    dest.mkdir()
    (dest / "otro").mkdir()
    res = herramientas.install_comfy_nodes(dest)
    assert "sparkloom-tiling" in res["nodos"]
    assert (dest / "sparkloom-tiling" / "__init__.py").is_file() and (dest / "otro").is_dir()


def test_custom_nodes_junto_a_output(tmp_path):
    (tmp_path / "custom_nodes").mkdir()
    assert herramientas.comfy_custom_nodes(_cfg(output_dir=str(tmp_path / "output"))) == tmp_path / "custom_nodes"
    assert herramientas.comfy_custom_nodes(_cfg(custom_nodes="X:/cn")).as_posix() == "X:/cn"
    assert herramientas.comfy_custom_nodes(_cfg()) is None


def test_el_nodo_de_mosaico_declara_sus_clases():
    src = (herramientas.COMFY_NODES / "sparkloom-tiling" / "__init__.py").read_text(encoding="utf-8")
    assert "SparkloomSeamlessModel" in src and "SparkloomCircularVAEDecode" in src
