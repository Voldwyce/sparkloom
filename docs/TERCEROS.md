# Herramientas de terceros integradas (diciembre de 2026)

Revisadas el 2026-12-08. Cada una con su licencia y qué se puede hacer con lo que sale de ella.

| Qué | Dónde | Licencia | Lo que generas | Cómo entra |
|---|---|---|---|---|
| Claude-Code-Game-Studios v1.3.0 (Donchitos) | se descarga de su repo al hacer `sparkloom new` (versión en `plantillas/ccgs.toml`, caché en `~/.cache/sparkloom/ccgs`) | MIT | sin restricciones | plantilla de juego; `sparkloom ccgs actualizar` para cambiar de versión |
| awesome-gamedev-agent-skills 3.x (gamedev-skills) | marketplace activado en el juego por `sparkloom new` (desde su repo) | Apache-2.0 | sin restricciones | router + su motor, disciplinas, géneros y flujos |
| earshot (Leon Lin) | `externos/earshot` (no en git) | MIT; modelos de escucha Apache-2.0 (CLAP) y BSD-3 (AST) | sonidos libres, también para vender, sin crédito | `sparkloom herramienta earshot [--escuchar]`, `sparkloom oido` |
| Lemo-Opuscar (LemoLab) | `externos/lemo-opuscar` (no en git) | código MIT; guías y STYLE.md CC BY-NC 4.0 + permiso para hacer películas propias y de clientes | películas tuyas, también comerciales, sin crédito | `sparkloom herramienta opuscar`, `sparkloom motion estilos` |
| blender-skills (EL4CTEO), 6 de 28 | `.claude/skills/blender-*` (copiadas, con su LICENSE) | MIT | sin restricciones | skills + `sparkloom qa` |
| Terrain3D (Tokisan Games) | `addons/terrain_3d` del juego | MIT | sin restricciones; su LICENSE en los créditos del juego | `sparkloom herramienta terrain3d` |
| MPFB2 / MakeHuman | extensión de tu Blender (clon en `externos/mpfb2`) | código GPL-3.0 (solo en Blender, no va en el juego); assets CC0 | cuerpos, ropa, pelo y pieles CC0 | `sparkloom herramienta mpfb`, `sparkloom personaje base` |
| Universal Modder (rehan-remade) | `externos/universal-modder` (no en git) | MIT | — (solo estudio) | `sparkloom herramienta universal-modder`, `sparkloom estudiar` |
| GDRE Tools | `externos/gdre` (no en git) | MIT | — (solo estudio) | `sparkloom herramienta gdre` |
| StardewXnbHack 1.1.2 (Pathoschild) | `externos/stardewxnbhack` (no en git); se lanza desde una copia temporal, sin tocar el juego | MIT | — (solo estudio) | `sparkloom herramienta stardewxnbhack` |
| UnityPy 1.25.4 (K0lb3) | paquete de Python en `.venv` | MIT | — (solo estudio) | `sparkloom herramienta unitypy` |
| Il2CppDumper v6.7.46 (Perfare) | `externos/il2cppdumper` (no en git) | MIT | — (solo estudio) | `sparkloom herramienta il2cppdumper`, `sparkloom estudiar extraer` en Unity IL2CPP |
| PixelStrata (Jason Mello) | ideas en `sparkloom-pixel` y `sparkloom-sonido` | Apache-2.0 | — | guía de PixelLab por MCP y de prompts de ElevenLabs, adaptadas con atribución |
| godogen (htdt) | ideas en `sparkloom-juego` | MIT | — | vídeo de prueba al cerrar hitos; leer el código instalado |
| game-dev-pipeline (holger1411) | ideas en `sparkloom-arranque`, `-juego`, `-jugar` | MIT | — | capturas objetivo, game feel, contrato de pruebas, bucle de visión |
| threejs-game-skills (Majid Manzarpour) | skills del proyecto en juegos Three.js | MIT | — | `sparkloom new --engine web` con Three.js las instala (`npx skills add`) |
| REA (morluto) | `npx rea-agents@7.0.0` y su MCP | MIT | — (solo estudio) | `sparkloom estudiar extraer` en juegos web/Electron; Ghidra (gratis) para nativos |
| MCP de PixelLab | `.mcp.json` | servicio de pago | según tu plan de PixelLab | tilesets, objetos, UI, mapas, efectos |
| Nano Banana 3 (Google) | `sparkloom nanobanana` | servicio (Antigravity con tu cuenta o API de pago) | las condiciones de Google para lo generado | `agy` sin ventana o API de Gemini |
| Godot Mod Loader (GodotModding) | `addons/mod_loader` del juego (clon en `externos/`) | CC0 1.0 | sin restricciones | `sparkloom mods instalar` (commit `2fbf7b0`) |
| Retro Diffusion (Astropulse), modelos SD 1.5 | `ComfyUI/models/checkpoints` (de pago; nunca en git ni en el zip) | EULA personal sin uso comercial: para usarlos con Sparkloom hace falta **permiso escrito del autor** | según ese permiso | motor de pixel art `retro` (`workflows/pixel_retro_api.json`); si ComfyUI no tiene el checkpoint, `pixel` lo salta |
| Jolt Physics | dentro de Godot 4.4+ | MIT | sin restricciones | esqueletos 3D nuevos de `sparkloom new` |

Versiones fijadas:
- Universal Modder: commit `a34eae75732d7fd5e7810abde188063e72829525` (0.2.0): `um scan`, guías por motor y notas de la comunidad. Su parte de assets (fal, de pago) no se usa: los assets los hace Sparkloom.
- MPFB2: commit `3dd4b202ab5c2f1ac47e391d89302e0258ca3803` (2.0.18), probado sin ventana con Blender 5.3 (cuerpo, rig de juego de 53 huesos y exportación).
- earshot: commit `7a7f7c5c70d4a763a1eca4b3666af7c77e313f97` (1.0.0). Se instala desde GitHub: en PyPI, el nombre `earshot` es de otro proyecto.
- Lemo-Opuscar: commit `439b98af08b04400f8fd8a8dd19cd773c0c96532`. Se clona sin las demos ni la galería (33 MB en vez de 257 MB).
- blender-skills: commit `6a3a46fe136f07a00f27ac961d6cb3762057e7a0`. Se han copiado `blender-asset-qa`, `blender-game-optimization`, `blender-lighting-lookdev`, `blender-stylized-npr`, `blender-time-of-day` y `blender-weather-fx`. Las demás repiten lo que ya hace Sparkloom (retopología, rig, bake, exportación). Cambio propio en `blender-asset-qa/scripts/qa_check.py`: el resultado lleva `points` (dónde están las caras que se pisan, las pegadas y las piezas sueltas) para que `sparkloom qa` las marque en las vistas.
- Terrain3D: `v1.0.2-stable`. Su autor la da por buena para Godot 4.4–4.6.

## Avisos

- **Lemo-Opuscar.** No se copia nada de sus guías a este repositorio ni se reparte. Si algún día Sparkloom se vende como producto o servicio (por ejemplo, desde SAVO), las guías necesitan su licencia comercial (lemomo.studio@gmail.com). Tampoco se pueden usar sus narraciones de ejemplo (Edge TTS, Doubao) ni a Clawd, el personaje de Anthropic que sale en algunas demos.
- **earshot.** Escuchar descarga unos 1,1 GB de modelos la primera vez y usa la CPU: tarda unos segundos por archivo.
- **Descartadas.**
  - Humanizer (creador de personajes para Godot): la Asset Library dice CC0, pero su repositorio de GitHub lleva AGPL-3.0 (revisado el 2026-12-08). Meterlo en un juego obligaría a publicar su código. Sparkloom tiene su propio `SparkloomPersonaje`.
  - Effekseer (MIT): sus efectos se diseñan en su editor y Claude no puede hacerlo bien. Las partículas de Godot ya están cubiertas.
  - Voxel Tools: necesita compilar Godot con el módulo.
  - Recast: Godot ya lo usa por dentro para la navegación. Para juegos web en Three.js existe recast-navigation-js (MIT), si alguna vez hace falta.
