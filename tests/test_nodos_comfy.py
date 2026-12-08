from types import SimpleNamespace

from sparkloom import herramientas


def _cfg(**comfy):
    return SimpleNamespace(get=lambda sec, key, default=None: comfy.get(key, default) if sec == "comfy" else default)


def test_instala_los_nodos_propios(tmp_path):
    dest = tmp_path / "custom_nodes"
    dest.mkdir()
    (dest / "otro").mkdir()
    res = herramientas.install_comfy_nodes(dest, deps=False)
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


def test_crea_el_entorno_de_qwen3tts_una_vez(tmp_path, monkeypatch):
    dest = tmp_path / "custom_nodes"
    dest.mkdir()
    calls = []
    monkeypatch.setattr(herramientas, "find_uv", lambda: "uv")
    res = herramientas.install_comfy_nodes(dest, run=lambda cmd, **k: calls.append(cmd))
    assert res["entornos"]["sparkloom-qwen3tts"] == "creado"
    assert (dest / "sparkloom-qwen3tts" / "worker.py").is_file()
    flat = [" ".join(c) for c in calls]
    assert any("venv --python 3.12" in c for c in flat)
    assert any("transformers" in open(c.split("-r ")[1], encoding="utf-8").read() for c in flat if "-r " in c)
    assert any("--no-deps qwen-tts" in c for c in flat)
    py = herramientas.node_venv_python(dest / "sparkloom-qwen3tts")
    py.parent.mkdir(parents=True)
    py.write_text("", encoding="utf-8")
    calls.clear()
    assert herramientas.install_comfy_nodes(dest, run=lambda cmd, **k: calls.append(cmd))["entornos"][
        "sparkloom-qwen3tts"] == "ya estaba" and not calls


def test_sin_deps_no_crea_entornos(tmp_path):
    dest = tmp_path / "cn"
    dest.mkdir()
    res = herramientas.install_comfy_nodes(dest, deps=False, run=lambda *a, **k: 1 / 0)
    assert res["entornos"]["sparkloom-qwen3tts"].startswith("sin crear")


def test_process_cae_a_decimate_si_qremeshify_no_termina(tmp_path, monkeypatch):
    import subprocess
    from sparkloom import blender, cli, config
    toml = tmp_path / "sparkloom.toml"
    toml.write_text(f'out_dir = "{tmp_path.as_posix()}"\n[blender]\nqremeshify_timeout = 5\n', encoding="utf-8")
    cfg = config.load(str(toml))
    llamadas = []

    def fake_run(exe, script, args, timeout=3600):
        llamadas.append((args["retopo"], timeout))
        if args["retopo"] != "decimate":
            raise subprocess.TimeoutExpired("blender", timeout)
        return {"output": args["output"]}

    monkeypatch.setattr(blender, "run", fake_run)
    monkeypatch.setattr(cli, "log", lambda *a, **k: None)
    res = cli.process(cfg, tmp_path / "x.glb", "x", "character", {}, preview=False)
    assert llamadas == [("auto", 5), ("decimate", 3600)]
    assert "QRemeshify no terminó" in res["avisos"][0]
