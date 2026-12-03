# Forja

Pipeline local de assets para los juegos del usuario (Godot 4): modelos 3D y pixel art.
ComfyUI genera (Z-Image/FLUX/SDXL/Retro Diffusion, TRELLIS.2, Make-It-Animatable); Blender limpia, retopologiza, hornea y anima; Aseprite empaqueta y retoca; Forja lo orquesta.
Objetivo: que el usuario haga lo mínimo. Tú generas, revisas, eliges y retocas; él aprueba.

- CLI: `python -m forja <comando>` (en Windows, `.venv\Scripts\python -m forja`). Todo devuelve JSON con rutas.
- Skills: `forja-3d`, `forja-pixel`, `forja-setup` (en `.claude/skills/`). Úsalas.
- Resultados: `out/<nombre>/`, con historial en `forja_log.jsonl`.
- Revisa SIEMPRE visualmente (Read sobre los `_contact.png`) antes de dar algo por bueno.
- Licencias: solo modelos con uso comercial permitido en la UE. **Nada de Hunyuan3D** ni FLUX.2 klein 9B/dev.
- MCP del proyecto (`.mcp.json`): `blender` (Quad Remesher en vivo) y `aseprite` (retoques).
- Código: Python 3.11+, sin dependencias pesadas (numpy, pillow, scipy). Los scripts de `blender_scripts/` corren dentro de Blender (`bpy`). Tests: `python -m pytest -q`.
- Habla con el usuario en español y con respuestas cortas.
