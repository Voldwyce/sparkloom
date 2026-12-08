"""`sparkloom ccgs actualizar`: comparar la copia de CCGS con una versión publicada y sustituirla solo si se pide.
Todo con un CCGS de mentira en un repositorio git local con dos versiones (sin internet)."""
import shutil
import subprocess
from pathlib import Path

import pytest

from sparkloom import ccgs_update, newgame

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="sin git")


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _escribe(raiz: Path, archivos: dict):
    for ruta, texto in archivos.items():
        f = raiz / ruta
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(texto, encoding="utf-8")


V1 = {"LICENSE": "MIT License\n", "CLAUDE.md": "# CCGS\n", "project.yaml": "v: 1\n",
      ".claude/skills/start/SKILL.md": "start v1\n", ".claude/skills/viejo/SKILL.md": "viejo\n",
      ".claude/settings.json": "{}\n", "README.md": "uno\n",
      "CHANGELOG.md": "# Changelog\n\n## [1.0.0] — 2026-01-01\n\nPrimera.\n",
      "UPGRADING.md": "# Upgrading\n"}


@pytest.fixture()
def upstream(tmp_path):
    repo = tmp_path / "upstream"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@t")
    _git(repo, "config", "user.name", "t")
    _escribe(repo, V1)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "v1")
    _git(repo, "tag", "v1.0.0")
    shutil.rmtree(repo / ".claude/skills/viejo")
    _escribe(repo, {".claude/skills/start/SKILL.md": "start v2\n", ".claude/skills/nuevo/SKILL.md": "nuevo\n",
                    ".claude/settings.json": '{"hooks": {}}\n', "docs/guia.md": "guía\n",
                    "CHANGELOG.md": "# Changelog\n\n## [1.1.0] — 2026-02-01\n\nTrae nuevo.\n\nMás texto.\n\n"
                                    "## [1.0.0] — 2026-01-01\n\nPrimera.\n",
                    "UPGRADING.md": "# Upgrading\n\n## v1.0.0 → v1.1.0\n\nCopia la skill nueva.\n"})
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "v2")
    _git(repo, "tag", "v1.1.0")
    # la copia de Sparkloom, en la v1.0.0
    clon = tmp_path / "clon"
    _git(tmp_path, "clone", "-q", "--branch", "v1.0.0", str(repo), str(clon))
    plantilla = tmp_path / "plantillas" / "ccgs"
    newgame.guardar_plantilla(clon, plantilla)
    (plantilla / "ORIGEN.toml").write_text(
        f'# cabecera que se conserva\nurl = "{repo.as_posix()}"\nversion = "v1.0.0"\nlicencia = "MIT"\n', encoding="utf-8")
    capa = tmp_path / "capa"
    capa.mkdir()
    (capa / "anexos.toml").write_text('[[anexo]]\narchivo = "CLAUDE.md"\ntexto = "<!-- sparkloom -->\\n"\n',
                                      encoding="utf-8")
    return repo, plantilla, capa, tmp_path


def test_informe_sin_tocar_nada(upstream):
    repo, plantilla, capa, tmp = upstream
    antes = sorted(p.as_posix() for p in plantilla.rglob("*"))
    res = ccgs_update.actualizar(plantilla=plantilla, capa=capa, informes=tmp / "informes")
    assert res["actual"] == "v1.0.0" and res["nueva"] == "v1.1.0" and not res["aplicado"]
    assert res["archivos"] == {"nuevos": 2, "borrados": 1, "cambiados": 4}
    assert res["skills_nuevas"] == ["nuevo"] and res["skills_quitadas"] == ["viejo"]
    assert "_claude/settings.json" in res["revisar"]
    assert [n["version"] for n in res["novedades"]] == ["[1.1.0] — 2026-02-01"]
    assert res["novedades"][0]["resumen"] == "Trae nuevo."
    assert res["guia_actualizacion"] == ["v1.0.0 → v1.1.0"]
    assert res["capa"] == "encaja" and res["licencia"] == "MIT" and "--aplicar" in res["siguiente"]
    assert "Copia la skill nueva" in Path(res["informe"]).read_text(encoding="utf-8")
    assert sorted(p.as_posix() for p in plantilla.rglob("*")) == antes   # no ha cambiado nada


def test_al_dia(upstream):
    repo, plantilla, capa, tmp = upstream
    (plantilla / "ORIGEN.toml").write_text(f'url = "{repo.as_posix()}"\nversion = "v1.1.0"\n', encoding="utf-8")
    res = ccgs_update.actualizar(plantilla=plantilla, capa=capa)
    assert res["al_dia"] and "última" in res["mensaje"]
    atras = ccgs_update.actualizar("v1.0.0", plantilla=plantilla, capa=capa)
    assert "volver atrás" in atras["aviso"] and atras["novedades"] == []


def test_aplicar_sustituye_y_anota_la_version(upstream):
    repo, plantilla, capa, tmp = upstream
    res = ccgs_update.actualizar("v1.1.0", aplicar=True, plantilla=plantilla, capa=capa)
    assert res["aplicado"]
    assert (plantilla / "_claude/skills/nuevo/SKILL.md").is_file() and not (plantilla / "_claude/skills/viejo").exists()
    assert (plantilla / "_claude/skills/start/SKILL.md").read_text(encoding="utf-8") == "start v2\n"
    assert (plantilla / "_CLAUDE.md").is_file() and not (plantilla / ".claude").exists()
    org = (plantilla / "ORIGEN.toml").read_text(encoding="utf-8")
    assert 'version = "v1.1.0"' in org and "# cabecera que se conserva" in org and "commit = " in org
    assert not plantilla.with_name("ccgs.viejo").exists()


def test_no_aplica_si_la_capa_no_encaja(upstream):
    repo, plantilla, capa, tmp = upstream
    (capa / "anexos.toml").write_text('[[anexo]]\narchivo = "CLAUDE.md"\nancla = "ya no existe"\ntexto = "x"\n',
                                      encoding="utf-8")
    res = ccgs_update.actualizar("v1.1.0", plantilla=plantilla, capa=capa)
    assert res["capa"].startswith("NO encaja") and "anexos.toml" in res["siguiente"]
    with pytest.raises(SystemExit, match="no encaja"):
        ccgs_update.actualizar("v1.1.0", aplicar=True, plantilla=plantilla, capa=capa)
    assert 'version = "v1.0.0"' in (plantilla / "ORIGEN.toml").read_text(encoding="utf-8")


def test_no_aplica_si_cambia_la_licencia(upstream):
    repo, plantilla, capa, tmp = upstream
    _escribe(repo, {"LICENSE": "Business Source License 1.1\n"})
    _git(repo, "commit", "-q", "-am", "bsl")
    _git(repo, "tag", "v2.0.0")
    res = ccgs_update.actualizar(plantilla=plantilla, capa=capa)
    assert res["nueva"] == "v2.0.0" and res["licencia"].startswith("CAMBIADA")
    with pytest.raises(SystemExit, match="licencia"):
        ccgs_update.actualizar("v2.0.0", aplicar=True, plantilla=plantilla, capa=capa)
