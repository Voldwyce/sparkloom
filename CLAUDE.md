# Sparkloom

Taller local para crear juegos: modelos 3D, pixel art, sonido, música y voces, playtest, grabación, tráilers y chequeo de publicación. Herramienta general: no la ates a ningún juego concreto.
ComfyUI genera (Z-Image/SDXL/FLUX, TRELLIS.2, Make-It-Animatable, ACE-Step, Stable Audio, TTS); Blender limpia, retopologiza, hornea y anima; ffmpeg procesa audio y vídeo; Godot juega y graba; Sparkloom lo orquesta.
Objetivo: que el usuario haga lo mínimo. Tú generas, revisas, eliges y retocas; él aprueba.

- CLI: `sparkloom <comando>` (o `python -m sparkloom` desde esta carpeta). Todo devuelve JSON con rutas.
- Skills: empieza por `sparkloom` (entiende la petición y pregunta con opciones); luego `sparkloom-3d`, `sparkloom-pixel`, `sparkloom-sonido`, `sparkloom-jugar`, `sparkloom-publicar`, `sparkloom-lote`, `sparkloom-ccgs`, `sparkloom-setup` (en `.claude/skills/`; también como plugin vía `.claude-plugin/`).
- Juego nuevo: `sparkloom new "Nombre" --engine <motor>` (plantilla CCGS + plugin + perfil; `--template ninguna` = esqueleto Godot o web con Vite).
- Perfiles en `profiles/` (`--profile`, personales: no se suben a git; plantilla `_ejemplo.toml`; `sparkloom link <carpeta>` crea uno). Dentro de un proyecto enlazado se elige solo.
- Motor: cualquiera (`sparkloom/engines.py`): Godot recibe escenas y recursos; web, Unity, Unreal, Bevy, LÖVE, raylib, MonoGame, Defold, pygame reciben sus formatos (FBX/GLB, atlas, .meta, Paper2D, Tiled, WAV/M4A) y `sparkloom_manifest.json`. `sparkloom link` detecta el motor. Nombres: `[project] naming` kebab | snake | pascal.
- Playtest/grabación: Godot (autoload) y web (Playwright). Unity/Unreal: aún no. `sparkloom play` = Claude juega mirando la pantalla; `explore` busca fallos solo; `sim` equilibra números.
- Antes de construir algo nuevo, busca si ya existe una skill, modelo o herramienta buena con licencia comercial (como spritefx para efectos o awesome-gamedev-agent-skills para guías de código) e intégralo en vez de reinventarlo.
- Tras instalar assets: `sparkloom verify`.
- Resultados: `out/<perfil>/<nombre>/` (sonido en `sonido/`, voces en `voces/`, playtest en `_playtest/`, tráilers en `_trailers/`), con historial en `sparkloom_log.jsonl`.
- Revisa SIEMPRE visualmente (Read sobre `_contact.png`, `_ondas.png`, `_capturas.png`, `*_fotogramas.jpg`) antes de dar algo por bueno. El audio no lo puedes oír: decide con las medidas y `sparkloom oido escuchar` (earshot), y deja la última palabra al usuario en `review`. Modelos 3D: además, `sparkloom qa` (números: z-fighting, piezas sueltas, normales, UV).
- Licencias: solo modelos con uso comercial permitido en la UE. **Nada de Hunyuan3D**, FLUX.2 klein 9B/dev, MusicGen, AudioGen ni XTTS.
- Estilo en el motor: `sparkloom estilo lista|aplicar|quitar` (recetas en `recetas/`). Solo cambia shader y contorno en Godot; no condiciona lo que se genera.
- Revisión del usuario: `sparkloom review` (móvil, con reproductor) y `review --pending`. Estilo propio: `train-style` (LoRA).
- Antes de generar, busca en el catálogo (`find`) por si ya existe (`reuse`). Antes de algo que ya falló, `notes find`; si aprendes algo útil, `notes add`.
- Primera puesta en marcha o algo raro: `selftest` (y `demo` para verlo en Godot).
- MCP del proyecto (`.mcp.json`): `blender` (Quad Remesher en vivo, si lo tiene), `aseprite` (retoques) y `pixellab` (tilesets, objetos, UI, mapas, efectos; clave en `PIXELLAB_API_KEY`, gasto como en la skill `sparkloom-pixel`).
- Imágenes con Nano Banana 3: `sparkloom nanobanana` (Antigravity con la cuenta del usuario; `--via api` de pago). Materiales reales en props generados: `sparkloom materiales`. Animación desde texto en Meshy: `sparkloom meshy movimiento`.
- Herramientas gratis en `externos/` (no se suben a git): `sparkloom herramienta qremeshify`, `sparkloom herramienta nodos` (nodos de ComfyUI propios: mosaico), `sparkloom herramienta spritecast`, `trompe`, `anymove`, `earshot` (efectos gratis en CPU y oídos: `sparkloom oido`), `opuscar` (estilos de película para motion), `terrain3d` (terreno de Godot), `mpfb` (MakeHuman en Blender) y `aseprite` (compila Aseprite; su EULA prohíbe repartir el ejecutable: no lo empaquetes, ni lo subas, ni lo metas en el zip de Sparkloom).
- Código: Python 3.11+, sin dependencias pesadas (numpy, pillow, scipy). Los scripts de `blender_scripts/` corren dentro de Blender (`bpy`); `godot_files/` es GDScript para Godot 4. Tests: `python -m pytest -q`.
- Personajes con ropa/pelo intercambiables: `sparkloom personaje base|kit|vestir|tarjeta` (+ `SparkloomPersonaje`, `SparkloomTarjeta` y `SparkloomLuzPersonaje` en Godot). Rendimiento: `sparkloom optimizar <escena> [--aplicar]` y medir con `playtest`.
- Estudiar cómo está hecho otro juego (ideas y sistemas, nunca copiar código ni assets): skill `sparkloom-estudiar`, `sparkloom estudiar escanear|extraer|notas`; lo extraído va a `estudio/` (fuera de git).
- Juego o demo nuevo: empieza siempre por la skill `sparkloom-arranque` (investigar, decidir, planear).
- **Obsidian es la memoria; este repo, la herramienta.** Información (estudios, aprendizajes, planes, decisiones, estado de juegos) va al vault (`[vault] ruta` en `sparkloom.toml`; reglas en su `00 Inicio/Mantener el vault`): `notes add` escribe en su bandeja, `notes find` y `estudiar` lo usan. Aquí solo código, skills, recetas, scripts, `docs/ESTADO.md` (relevo entre sesiones) y la documentación de la herramienta.
- Terceros integrados, versiones y licencias: `docs/TERCEROS.md`.
- Responde en el idioma del usuario y con respuestas cortas.
