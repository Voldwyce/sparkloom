"""`sparkloom rendimiento`: revisa el rendimiento de una escena 3D de Godot y aplica los arreglos seguros.

Godot ya hace solo el frustum culling (no dibuja lo que está fuera de cámara) y el LOD de mallas al importar. Esto
comprueba lo demás y lo arregla cuando no hay riesgo:
- objetos repetidos (rocas, árboles, farolas) -> MultiMesh (una llamada de dibujo para todos);
- objetos pequeños sin visibility_range -> dejan de dibujarse de lejos, con fundido;
- importaciones de modelos con el LOD o la compresión de texturas apagados (se arreglan en el .import);
- y avisa de lo que pide criterio: luces con sombra, oclusores (se hornean en el editor), texturas enormes.
FSR (dibujar a menos resolución y reescalar) solo con --fsr: cambia el aspecto."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "godot_files" / "sparkloom_optimizar.gd"


def revisar_imports(proyecto: Path, aplicar: bool = False) -> dict:
    """Modelos importados sin LOD y texturas 3D sin compresión de VRAM."""
    sin_lod, sin_vram, arreglados = [], [], []
    for imp in proyecto.rglob("*.import"):
        if ".godot" in imp.parts:
            continue
        txt = imp.read_text(encoding="utf-8", errors="ignore")
        nuevo = txt
        rel = imp.relative_to(proyecto).as_posix()[:-7]
        if 'importer="scene"' in txt and re.search(r"meshes/generate_lods\s*=\s*false", txt):
            sin_lod.append(rel)
            nuevo = re.sub(r"meshes/generate_lods\s*=\s*false", "meshes/generate_lods=true", nuevo)
        # texturas de modelos (las detecta Godot como 3D) que se quedaron sin comprimir
        if 'importer="texture"' in txt and re.search(r"detect_3d/compress_to\s*=\s*0", txt) \
                and re.search(r"compress/mode\s*=\s*0", txt) and "/models/" in "/" + rel:
            sin_vram.append(rel)
            nuevo = re.sub(r"compress/mode\s*=\s*0", "compress/mode=2", nuevo)
        if aplicar and nuevo != txt:
            imp.write_text(nuevo, encoding="utf-8")
            arreglados.append(rel)
    return {"modelos_sin_lod": sin_lod, "texturas_sin_vram": sin_vram, "imports_arreglados": arreglados}


def activar_fsr(proyecto: Path, escala: float = 0.77) -> bool:
    """FSR 1 al 77 %: dibuja a menos resolución y la reescala con nitidez (mucho más FPS en GPUs justas)."""
    pg = proyecto / "project.godot"
    txt = pg.read_text(encoding="utf-8")
    lineas = f"scaling_3d/mode=1\nscaling_3d/scale={escala}\n"
    if "scaling_3d/mode" in txt:
        return False
    if "[rendering]" in txt:
        txt = txt.replace("[rendering]\n", "[rendering]\n\n" + lineas, 1)
    else:
        txt = txt.rstrip("\n") + "\n\n[rendering]\n\n" + lineas
    pg.write_text(txt, encoding="utf-8")
    return True


def godot(exe: str, proyecto: Path, escena: str, aplicar: bool, minimo: int = 8, run=subprocess.run,
          timeout: int = 600) -> dict:
    proyecto = proyecto.resolve()
    destino = proyecto / ".sparkloom" / SCRIPT.name
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    ign = proyecto / ".sparkloom" / ".gdignore"
    ign.touch()  # que el editor no lo importe como parte del juego
    salida = Path(tempfile.mkdtemp()) / "informe.json"
    res_escena = escena if escena.startswith("res://") else \
        "res://" + Path(escena).resolve().relative_to(proyecto).as_posix()
    cmd = [exe, "--headless", "--path", str(proyecto), "-s", str(destino), "--", res_escena, str(salida),
           "aplicar" if aplicar else "analizar", str(minimo)]
    p = run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    if not salida.is_file():
        raise RuntimeError(f"Godot no devolvió el informe (código {p.returncode}):\n{(p.stdout + p.stderr)[-1500:]}")
    return json.loads(salida.read_text(encoding="utf-8"))


def optimizar(exe: str, proyecto: Path, escena: str, aplicar: bool = False, fsr: bool = False, minimo: int = 8,
              run=subprocess.run) -> dict:
    informe = godot(exe, proyecto, escena, aplicar, minimo, run=run)
    informe["imports"] = revisar_imports(proyecto, aplicar)
    if informe["imports"]["modelos_sin_lod"]:
        informe.setdefault("avisos", []).append(
            f"{len(informe['imports']['modelos_sin_lod'])} modelos importados con el LOD apagado")
    if fsr:
        informe["fsr"] = activar_fsr(proyecto)
    informe["siguiente"] = ("mide antes y después con `sparkloom playtest` (rendimiento: fps, tirones, memoria); "
                            "si aplicaste, revisa la escena en el editor (copia en <escena>.bak) y vuelve a "
                            "importar el proyecto si cambiaron .import")
    return informe
