"""Herramientas gratis: QRemeshify y compilación de Aseprite (sin red ni compilar)."""
import zipfile
from pathlib import Path

import pytest

from sparkloom import aseprite, herramientas as h


def test_qremeshify_url_por_sistema():
    assert h.qremeshify_url("Windows").endswith("QRemeshify-1.1.0-windows.zip")
    assert h.qremeshify_url("Darwin").endswith("-macos.zip")
    assert h.qremeshify_url("Linux").endswith("-linux.zip")


def test_install_qremeshify_desde_zip(tmp_path):
    z = tmp_path / "q.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("QRemeshify/__init__.py", "")
    res = h.install_qremeshify(zip_path=z, dest=tmp_path / "dest")
    assert h.qremeshify_installed(tmp_path / "dest") and res["licencia"].startswith("GPL")
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as f:
        f.writestr("otra/cosa.txt", "")
    with pytest.raises(h.HerramientaError):
        h.install_qremeshify(zip_path=bad, dest=tmp_path / "d2")


def test_ultima_version_estable():
    tags = ["v1.2.9", "v1.3", "v1.3.17", "v1.3.17-beta1", "v1.10.0-rc1", "v1.3.2", "nada"]
    assert h.latest_tag(tags) == "v1.3.17"
    with pytest.raises(h.HerramientaError):
        h.latest_tag(["v1.4-beta1"])


def test_orden_de_compilacion():
    assert h.build_command(Path("x"), "Linux") == ["bash", "build.sh", "--auto", "--norun"]
    cmd = h.build_command(Path("x"), "Windows", vcvars=r"C:\VS\vcvars64.bat", git_sh=r"C:\Git\bin\sh.exe")
    assert cmd[:4] == ["cmd", "/d", "/s", "/c"]
    assert "vcvars64.bat" in cmd[4] and r".\build.cmd --auto --norun" in cmd[4]
    assert h.build_command(Path("x"), "Linux", incremental=True) == ["ninja", "-C", "build", "aseprite"]
    assert "ninja -C build aseprite" in h.build_command(Path("x"), "Windows", vcvars="v.bat", incremental=True)[4]
    line = h.to_cmdline(cmd)
    assert line.startswith('cmd /d /s /c "call "C:\\VS\\vcvars64.bat"') and '\\"' not in line
    assert h.to_cmdline(["bash", "build.sh"]) == ["bash", "build.sh"]
    assert h.aseprite_exe(Path("b"), "Windows").name == "aseprite.exe"
    assert h.aseprite_exe(Path("b"), "Linux") == Path("b/build/bin/aseprite")


def test_aseprite_compilado_se_encuentra_solo(tmp_path, monkeypatch):
    exe = h.aseprite_exe(tmp_path)  # aseprite.exe en Windows, aseprite en Linux/macOS
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    monkeypatch.setattr(h, "aseprite_dir", lambda: tmp_path)
    assert aseprite.find_exe("no-existe-este-aseprite") == str(exe)


def test_el_binario_nunca_va_a_git():
    ign = (Path(__file__).resolve().parent.parent / ".gitignore").read_text(encoding="utf-8")
    assert "externos/" in ign
