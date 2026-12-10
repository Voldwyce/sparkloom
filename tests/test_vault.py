"""Plan A, tarea A6.2: Sparkloom escribe solo en el vault de Obsidian lo que se puede generar, sin pisar lo de mano."""
import json

import pytest

from sparkloom import cli, vault
from sparkloom.config import Config

PLANTILLA = ("---\ntags: [juego/NOMBRE, ficha]\nmotor:\ncarpeta:\nperfil:\nestado: idea\ncreado: {{date:YYYY-MM-DD}}\n"
             "---\n# {{title}}\n\n## Notas del juego\n- [[{{title}} - Estado]]\n\nAñadir a [[MOC Juegos]].\n")
MOC = ("---\ntags: [moc, juego]\n---\n# MOC Juegos\n\n| Juego | Tipo | Estado | Notas |\n|---|---|---|---|\n"
       "| [[Taller Turbo]] | coop | Hito 1 | — |\n\n## Comparación que manda\nTexto de mano.\n")


@pytest.fixture()
def boveda(tmp_path):
    v = tmp_path / "Vault"
    (v / "90 Plantillas").mkdir(parents=True)
    (v / "90 Plantillas" / "Plantilla - Juego nuevo.md").write_text(PLANTILLA, encoding="utf-8")
    (v / "40 Juegos").mkdir()
    (v / "40 Juegos" / "MOC Juegos.md").write_text(MOC, encoding="utf-8")
    repo = tmp_path / "repo"
    (repo / "notas").mkdir(parents=True)
    (repo / "notas" / "uno.md").write_text("---\ntitulo: Pinturas con rejilla\netiquetas: [material, textura]\n"
                                           "fecha: 2026-12-08\n---\nSalen con rejilla.\n", encoding="utf-8")
    (repo / "fallos").mkdir()
    (repo / "fallos" / "registro.json").write_text(json.dumps({"entradas": [
        {"id": "f1", "motor": "godot", "veces": 2, "causa": "a | b", "arreglo": "x"}]}), encoding="utf-8")
    (repo / ".claude/skills/sparkloom-x").mkdir(parents=True)
    (repo / ".claude/skills/sparkloom-x/SKILL.md").write_text("---\nname: sparkloom-x\ndescription: hace x\n---\n## Uno\n",
                                                              encoding="utf-8")
    (repo / "docs").mkdir()
    (repo / "docs" / "ESTADO.md").write_text("# Estado de Sparkloom\n\n## Hecho\n- algo\n", encoding="utf-8")
    return v, repo


def test_sin_ruta_no_hace_nada(tmp_path, monkeypatch):
    monkeypatch.delenv("SPARKLOOM_SIN_VAULT")
    assert vault.ruta(Config({})) is None
    assert vault.ruta(Config({"vault": {"ruta": str(tmp_path / "no_existe")}})) is None
    assert vault.ruta(Config({"vault": {"ruta": str(tmp_path)}})) == tmp_path


def test_bandeja_una_vez(boveda):
    v, repo = boveda
    assert vault.bandeja(v, repo) == 1
    nota = (v / "30 Aprendizajes" / "Bandeja" / "Pinturas con rejilla.md").read_text(encoding="utf-8")
    assert "fuente: notas/uno.md" in nota and "tema/material" in nota and "Salen con rejilla." in nota
    assert vault.bandeja(v, repo) == 0   # ya está (por su fuente): no la repite
    # aunque se clasifique a mano en otra carpeta, sigue sin repetirse
    (v / "30 Aprendizajes" / "Bandeja" / "Pinturas con rejilla.md").rename(v / "clasificada.md")
    assert vault.bandeja(v, repo) == 0


def test_fallos_y_notas_propias(boveda):
    v, repo = boveda
    vault.fallos_nota(v, repo)
    f = v / "30 Aprendizajes" / "Errores" / "Registro de fallos.md"
    assert "| f1 | godot | 2 | a \\| b | x |" in f.read_text(encoding="utf-8")
    f.write_text(f.read_text(encoding="utf-8") + "Lo escribí yo.\n", encoding="utf-8")
    vault.fallos_nota(v, repo)   # regenerar conserva lo de "## Notas propias"
    assert f.read_text(encoding="utf-8").count("Lo escribí yo.") == 1


def test_juego_nuevo(boveda):
    v, _ = boveda
    ficha = vault.juego_nuevo(v, "Mi Juego", "Godot 4", r"C:\juegos\mi-juego", "mi-juego")   # ruta de Windows
    t = ficha.read_text(encoding="utf-8")
    assert "tags: [juego/mi-juego, ficha]" in t and "motor: Godot 4" in t and "perfil: mi-juego" in t
    assert r"carpeta: C:\juegos\mi-juego" in t
    assert "# Mi Juego" in t and "[[Mi Juego - Estado]]" in t and "{{" not in t
    moc = (v / "40 Juegos" / "MOC Juegos.md").read_text(encoding="utf-8")
    lineas = moc.splitlines()
    assert lineas.index("| [[Mi Juego]] | Godot 4 | nuevo (" + vault.hoy() + ") | [[Mi Juego - ESTADO del repo]] |") == \
        lineas.index("| [[Taller Turbo]] | coop | Hito 1 | — |") + 1   # dentro de la tabla
    assert "Texto de mano." in moc
    ficha.write_text("de mano\n", encoding="utf-8")
    assert vault.juego_nuevo(v, "Mi Juego") is None   # si ya existe, no la toca
    assert ficha.read_text(encoding="utf-8") == "de mano\n"
    assert moc.count("[[Mi Juego]]") == 1


def test_estado(boveda):
    v, repo = boveda
    n = vault.estado(v, repo / "docs" / "ESTADO.md")
    t = n.read_text(encoding="utf-8")
    assert n.name == "Estado del plan.md" and "generado: true" in t and "## Estado de Sparkloom" in t
    j = vault.estado(v, repo / "docs" / "ESTADO.md", "Mi Juego")
    assert j == v / "40 Juegos" / "Mi Juego" / "Mi Juego - ESTADO del repo.md"


def test_estado_que_cita_notas_propias_no_crece(tmp_path):
    """Si el ESTADO cita "## Notas propias" dentro de una línea, regenerar no debe duplicar el final de la nota."""
    estado_md = tmp_path / "ESTADO.md"
    estado_md.write_text('# Estado\n\n## Hecho\n- se respeta lo escrito bajo "## Notas propias".\n\n## Fin\n- x\n',
                         encoding="utf-8")
    v = tmp_path / "vault"
    n = vault.estado(v, estado_md)
    n.write_text(n.read_text(encoding="utf-8") + "Lo escribí yo.\n", encoding="utf-8")
    primera = vault.estado(v, estado_md).read_text(encoding="utf-8")
    segunda = vault.estado(v, estado_md).read_text(encoding="utf-8")
    assert primera == segunda and segunda.count("## Fin") == 1 and segunda.count("Lo escribí yo.") == 1


def test_actualizar_todo(boveda):
    v, repo = boveda
    res = vault.actualizar(v, repo)
    assert res["skills"] == 1 and res["fallos"] == 1 and res["bandeja_nuevas"] == 1 and res["cli"] > 50
    assert (v / "10 Sparkloom" / "CLI" / "sparkloom vault.md").is_file()
    assert (v / "10 Sparkloom" / "CLI" / "sparkloom estilo.md").is_file()
    assert "[[sparkloom vault]]" in (v / "10 Sparkloom" / "CLI" / "Comandos de la CLI.md").read_text(encoding="utf-8")
    assert vault.actualizar(v, repo)["bandeja_nuevas"] == 0   # dos veces no duplica


def test_cli_sin_vault(tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="No hay vault"):
        cli.main(["vault", "actualizar", "--ruta", str(tmp_path / "no")])


def test_new_escribe_la_ficha(tmp_path, monkeypatch, boveda):
    """`sparkloom new` crea la ficha en el vault configurado (y en los tests, solo si se pide)."""
    v, _ = boveda
    monkeypatch.delenv("SPARKLOOM_SIN_VAULT")
    monkeypatch.setattr(vault, "ruta", lambda cfg: v)
    (tmp_path / "profiles").mkdir()
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "sparkloom" / "cli.py"))
    cli.main(["new", "Juego Vault", "--template", "ninguna", "--engine", "godot", "--dir", str(tmp_path / "j")])
    assert (v / "40 Juegos" / "Juego Vault" / "Juego Vault.md").is_file()
    cli.main(["new", "Prueba Suelta", "--template", "ninguna", "--engine", "godot", "--dir", str(tmp_path / "p"),
              "--sin-vault"])
    assert (tmp_path / "p" / "prueba-suelta" / "project.godot").is_file()
    assert not (v / "40 Juegos" / "Prueba Suelta").exists()


def test_notas_y_estudios_van_al_vault(tmp_path):
    from sparkloom import notes
    v = tmp_path / "vault"
    (v / "30 Aprendizajes" / "Errores").mkdir(parents=True)
    (v / "30 Aprendizajes" / "Errores" / "Cámara cenital rota.md").write_text(
        "---\ntags: [aprendizaje/error, tema/camara]\n---\n# Cámara cenital rota\n\nA 90 grados pierde el arriba.\n",
        encoding="utf-8")
    nueva = vault.nota_bandeja(v, "Sombra: con acné", "subir el bias", ["godot"])
    assert nueva == v / "30 Aprendizajes" / "Bandeja" / "Sombra con acné.md" and "tema/godot" in nueva.read_text(encoding="utf-8")
    assert vault.nota_bandeja(v, "Sombra: con acné", "y bajar normal bias") == nueva   # misma nota, se añade
    assert "bajar normal bias" in nueva.read_text(encoding="utf-8")
    hits = notes.search("camara cenital", root=tmp_path / "sin_notas", vault=v)
    assert hits and hits[0]["titulo"] == "Cámara cenital rota" and hits[0]["vault"]
    e = vault.nota_estudio(v, "Balatro", "LÖVE (Lua)", "estudio/balatro")
    t = e.read_text(encoding="utf-8")
    assert e.name == "Estudio - Balatro.md" and "Cómo lo haríamos nosotros" in t and "material: estudio/balatro" in t
    e.write_text(t + "\nmío\n", encoding="utf-8")
    assert vault.nota_estudio(v, "Balatro") == e and e.read_text(encoding="utf-8").endswith("mío\n")   # no se pisa
