"""Hook de Claude Code (PreToolUse): lo que gasta por MCP también pide permiso y queda apuntado.

Las herramientas del MCP de PixelLab que generan (create_*, animate_*, image_to_pixelart...) gastan generaciones sin
pasar por `sparkloom pixellab --si`. Este hook hace que Claude Code pregunte siempre al usuario antes de lanzarlas y
apunta la petición en registro/gastos.jsonl (coste desconocido: el saldo real, con `sparkloom pixellab saldo`).
Solo usa la biblioteca estándar. Si algo falla, no bloquea nada."""
import json
import re
import sys
import time
from pathlib import Path

GRATIS = ("get_", "list_", "wait_for_", "search_", "view_", "delete_", "vfx_workbench", "pixelart_workbench",
          "reduce_colors", "correct_pixelart")
PREFIJOS = {"mcp__pixellab__": "pixellab"}


def _repo() -> Path:
    """El checkout principal, también si el hook corre desde un worktree: un solo registro de gastos."""
    repo = Path(__file__).resolve().parent.parent
    git = repo / ".git"
    if git.is_file():
        m = re.match(r"gitdir:\s*(.+)", git.read_text(encoding="utf-8", errors="replace").strip())
        if m:
            gitdir = Path(m.group(1).strip())
            gitdir = gitdir if gitdir.is_absolute() else (repo / gitdir).resolve()
            if gitdir.parent.name == "worktrees" and gitdir.parents[1].name == ".git":
                return gitdir.parents[2]
    return repo


def main() -> int:
    try:
        ev = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return 0
    nombre = ev.get("tool_name", "")
    servicio = next((s for p, s in PREFIJOS.items() if nombre.startswith(p)), None)
    if not servicio:
        return 0
    accion = nombre.split("__", 2)[-1]
    if accion.startswith(GRATIS):
        return 0
    try:
        reg = _repo() / "registro"
        reg.mkdir(exist_ok=True)
        with open(reg / "gastos.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "servicio": servicio, "accion": f"mcp:{accion}",
                                "coste": None, "unidad": "generaciones", "via": "mcp"}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "ask",
        "permissionDecisionReason": f"{servicio}: `{accion}` gasta generaciones de la cuenta. ¿Lo lanzo?"}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
