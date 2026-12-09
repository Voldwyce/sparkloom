"""Genera docs/COMANDOS.md con todos los comandos de la CLI (nombre, alias y ayuda), sacados del propio parser.
Uso: python scripts/lista_comandos.py   (tests/test_cli_general.py comprueba que está al día)"""
import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def texto() -> str:
    from sparkloom import cli
    p = cli.build_parser()
    acc = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction))
    ayuda = {a.dest: a.help or "" for a in acc._choices_actions}
    alias: dict[int, list[str]] = {}
    for nombre, sub in acc.choices.items():
        alias.setdefault(id(sub), []).append(nombre)
    filas = []
    for nombres in alias.values():
        principal = next((n for n in nombres if n in ayuda), nombres[0])
        otros = [n for n in nombres if n != principal]
        h = ayuda.get(principal, "").replace("|", "\\|")
        filas.append((principal, f"| `{principal}` | {', '.join(f'`{o}`' for o in otros)} | {h} |"))
    filas.sort()
    return ("# Comandos de Sparkloom\n\nGenerado por `python scripts/lista_comandos.py`; no lo edites a mano. "
            f"Son {len(filas)} comandos. Detalle de cada uno: `sparkloom <comando> --help`.\n\n"
            "| Comando | También | Qué hace |\n|---|---|---|\n" + "\n".join(f for _, f in filas) + "\n")


if __name__ == "__main__":
    (RAIZ / "docs" / "COMANDOS.md").write_text(texto(), encoding="utf-8")
    print("docs/COMANDOS.md actualizado")
