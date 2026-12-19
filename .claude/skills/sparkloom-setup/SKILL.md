---
name: sparkloom-setup
description: Instala y comprueba Sparkloom (Python, ComfyUI con TRELLIS.2, Z-Image y modelos de audio, Blender con addons, ffmpeg, Godot, blender-mcp, Aseprite). Úsala la primera vez, cuando `sparkloom doctor` falle o cuando el usuario pregunte qué instalar o comprar.
---

# Puesta en marcha de Sparkloom

Pensado para Windows con una GPU NVIDIA de 12-16 GB y 32 GB de RAM (en Linux funciona igual con `bin/sparkloom`). Todo va en local. Pregunta al usuario su GPU si no la sabes: con menos de 12 GB, TRELLIS.2 y la música necesitan ajustes de resolución o duración.

Si estás en un proyecto de juego (Sparkloom instalada como plugin), los archivos de Sparkloom están en la carpeta de la variable SPARKLOOM_HOME (o donde el usuario la clonó).

Haz los pasos en orden, comprobando cada uno. Lo que requiera clics del usuario (instaladores, compras, ComfyUI), díselo en una lista corta y espera.

1. **Python y dependencias**: `.\scripts\setup.ps1` (crea `.venv`, instala, crea `sparkloom.toml`, pone el comando `sparkloom` en el PATH y pasa los tests). **ffmpeg** para sonido y vídeo: `winget install Gyan.FFmpeg`.
2. **ComfyUI** (Desktop o portable), **actualizado**. Desde *Templates* y *Manager* instala:
   - "Pixal3D & TRELLIS.2: Image to Model" (poner *Switch to Trellis2* = true).
   - Z-Image Turbo (plantilla oficial) y sus LoRAs `tarn59/pixel_art_style_lora_z_image_turbo` y `reverentelusarca/elusarca-pixel-art-style-lora-zimage-turbo`.
   - SDXL 1.0 base + `nerijs/pixel-art-xl` (recomendado: píxeles más auténticos).
   - Opcional: FLUX.2 klein 4B + `Limbicnation/pixel-art-lora`.
   - Pack **ComfyUI-BrainDead** (nodo *BD AutoRig (Make-It-Animatable)*) y, para criaturas, **ComfyUI-UniRig**.
   - Modelo de edición para `edit_api.json` (referencias, refinado y vistas): FLUX.2 klein 4B con referencia.
   - **Sonido** (sección *Sonido* de `workflows/README.md`): ACE-Step 1.5 (música, plantilla oficial), Stable Audio 3 Small SFX (efectos; licencia comunitaria con registro), y voces con Qwen3-TTS (diseña y clona) mediante los nodos propios: `sparkloom herramienta nodos` (también instala el nodo de texturas en mosaico) y reinicia ComfyUI.
3. **Workflows**: guía al usuario con `workflows/README.md` (títulos `SPARKLOOM_*` y *Export (API)*). Si ComfyUI está abierto, puedes revisar tú los JSON exportados y corregir títulos.
4. **Blender** 4.2+ (ruta en `sparkloom.toml`). Retopología gratis: `sparkloom herramienta qremeshify`. Aseprite gratis: `sparkloom herramienta aseprite` (en Windows añade `--deps` la primera vez; tarda 10-30 min). Quad Remesher es opcional (ver `COMPRAS.md`).
5. **MCP** (ya declarados en `.mcp.json`; Claude Code pedirá aprobarlos):
   - `blender`: `uvx blender-mcp` + addon de blender-mcp en Blender (panel N > BlenderMCP > Connect).
   - `aseprite`: `uvx aseprite-live-mcp` (funciona sin abrir Aseprite; para el modo en vivo, su README explica el script puente).
6. **Aseprite** (Steam) y su ruta en `sparkloom.toml > [aseprite] exe`.
7. **Biblioteca de animaciones**: carpeta con FBX de Mixamo (ver README) en `[animations] library`.
8. **ai-toolkit** (opcional, para el LoRA de estilo): clónalo de github.com/ostris/ai-toolkit, sigue su instalación de Windows y pon la carpeta en `[training] ai_toolkit` y la de LoRAs de ComfyUI en `comfy_loras_dir`.
9. **Motor del juego**: `sparkloom link <carpeta del juego>` crea el perfil (detecta Godot, web, Unity, Unreal, Bevy, LÖVE, raylib, MonoGame, Defold, pygame; `--engine` lo fuerza). Godot: `[godot] exe` en `sparkloom.toml` para playtest y grabar. Web: Playwright (lo instala `setup.ps1`; si no, usa Chrome o Edge) y `[web] url`/`start` en el perfil.
9b. **Complementos**: spritefx (efectos; lo clona `setup.ps1` en `externos/spritefx`) y, en cada juego, awesome-gamedev-agent-skills 3.x (lo activa `sparkloom new`: `router`, el paquete del motor, `disciplines`, `genres` y `workflows`, y escribe en el `CLAUDE.md` del juego la línea para que el router arranque solo; a mano: `claude plugin marketplace add gamedev-skills/awesome-gamedev-agent-skills` y `claude plugin install <paquete>@awesome-gamedev-agent-skills`). Para efectos con IA, el workflow `vfx_video_api.json` (Wan 2.2).
9c. **Unreal** (solo si el juego es de Unreal): `sparkloom new --engine unreal` activa el plugin oficial de Epic (`unreal-engine-skills-for-claude-code@claude-plugins-official`, MIT), que controla el Unreal Editor por MCP (actores, Blueprints, materiales, Niagara, Sequencer, pruebas...). En el editor: activa los plugins **ModelContextProtocol** y **AllToolsets**, ejecuta `ModelContextProtocol.StartServer` (puerto 8000) y `ModelContextProtocol.GenerateClientConfig ClaudeCode` en la consola para crear el `.mcp.json`; comprueba con `/mcp` que sale `unreal-mcp`. Su hook de inicio necesita bash (Git Bash vale).
10. `sparkloom doctor` hasta `"listo": true`.
11. **Prueba de arranque**: `sparkloom --profile <juego> selftest` (o `--quick` sin 3D). Genera un asset mínimo de cada tipo, lo instala en Godot y crea la escena de prueba. Lee `pasos`: para cada `FALLO` aplica el `arreglo` indicado y repite hasta que no quede ninguno. Los `opcional` no bloquean.
12. Dile al usuario que abra `assets/sparkloom/_demo/sparkloom_demo.tscn` en Godot y pulse F6 para verlo todo (ratón + WASD, P para el filtro PSX).

La lista de la compra con precios está en `COMPRAS.md`.

## Problemas típicos

- *"formato de interfaz, no de API"*: ha usado *Save* en vez de *Export (API)*.
- *"no tiene ningún nodo titulado SPARKLOOM_PROMPT"*: falta renombrar el nodo de texto.
- *No encuentra el GLB*: pon `[comfy] output_dir` con la carpeta `output` de ComfyUI.
- *Falta VRAM en TRELLIS.2*: cierra otras apps de GPU; baja la resolución en la plantilla.
- *`sparkloom` no se reconoce*: abre una terminal nueva tras `setup.ps1` (cambia el PATH) o usa `sparkloom` en la carpeta de Sparkloom.
- *Playtest sin capturas*: Godot necesita ventana (no `--headless`); revisa `[godot] exe`.
- *Playtest web: "No sé cómo arrancar el juego"*: pon `[web] url` (si ya está arrancado) o `[web] start` en el perfil.
- *Unity/Unreal: modelos sin convertir*: la conversión a FBX usa Blender; revisa `[blender] exe`.
- *QuadriFlow falló*: Sparkloom usa decimate automáticamente; para personajes instala QRemeshify (`sparkloom herramienta qremeshify`), o Quad Remesher en vivo si lo tienes (skill sparkloom-3d).
- *Compilar Aseprite falla*: revisa que `sparkloom doctor` no marque faltas; en Windows, `sparkloom herramienta aseprite --deps` y vuelve a lanzarlo en una terminal nueva. Nunca subas ni compartas el ejecutable (EULA).
- *El rig sale raro*: la malla debe estar en A-pose o T-pose y de pie; repite el concepto con esa pose.
- *Animaciones desplazadas o gigantes*: revisa `escala_cadera` en el JSON de `animate`; baja las animaciones de Mixamo con el mismo personaje y en 30 fps.
- **Nunca** instales Hunyuan3D: su licencia no es válida en la UE.
