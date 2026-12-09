# Sparkloom

Taller local para crear juegos con Claude Code: **modelos 3D**, **pixel art**, **sonido, música y voces**, **playtest automático**, **grabación y tráilers** y **chequeo antes de publicar**. Sin créditos ni nube. Funciona con **cualquier motor o framework**: Godot 4, juegos web (Three.js, Babylon.js, PlayCanvas, Phaser, PixiJS, Kaplay, Excalibur...), Unity, Unreal, Bevy, LÖVE, raylib, MonoGame, Defold, pygame u otro, entregando cada asset en el formato que ese motor lee. Se usa solo o como plugin dentro de cualquier proyecto, y se integra con [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios).

```
3D:     texto ─Z-Image─► concepto (+ vistas) ─TRELLIS.2─► malla ─Blender─► GLB + colisiones + .tscn ─► Godot
        personaje ─Make-It-Animatable─► rig Mixamo ─► + tus animaciones      criatura ─UniRig─► rig
Pixel:  texto ─Z-Image / SDXL / FLUX─► Sparkloom ─► pixel art real (cuadrícula, paleta, contorno)
        modelo 3D ─Blender─► 4/8 direcciones (+ iso, + normal maps) ─► spritesheet ─Aseprite─► Godot
        tilesets autotile 47 · iconos con marco · barajas completas
Niveles: kits modulares a rejilla ─► MeshLibrary para GridMap · materiales PBR repetibles · shader PSX
Lotes:  lista .toml ─► todo de noche ─► revisión desde el móvil por la mañana
Estilo: assets aprobados ─► LoRA propio del juego (ai-toolkit, local) ─► todo sale con tu estilo
Sonido: efectos con variaciones · ambientes en bucle · música (ACE-Step) · voces con reparto fijo ─► OGG + recursos del motor
Jugar:  escenario de pasos ─► Godot juega solo ─► capturas + errores · grabación ─► tráiler al ritmo (16:9 y 9:16)
Publicar: secretos, archivos, nombres, licencias de modelos ─► CREDITOS.md + borrador de declaración de IA de Steam
```

## Novedades 4.5: multimedia, personajes modulares, estudio de juegos y orden

- **Todos los comandos** (107), generados del propio programa: [docs/COMANDOS.md](docs/COMANDOS.md). Lo que falta por instalar: `sparkloom doctor --falta`.
- **Imágenes** con Nano Banana 3 (`sparkloom nanobanana`, con tu cuenta de Google por Antigravity, o API de pago).
- **Personajes con ropa y pelo intercambiables** (`sparkloom personaje base|kit|vestir|tarjeta`) y creador de personajes para Godot.
- **Materiales reales** en modelos generados (`sparkloom aplicar-material`), **rendimiento** de escenas (`sparkloom rendimiento`) y control de calidad con números (`sparkloom qa`).
- **Sonido**: earshot hace efectos gratis y escucha por Claude (`sparkloom oido`).
- **Vídeo como código** (`sparkloom motion`, con los estilos de Lemo-Opuscar) y **renders** (`sparkloom render`).
- **Estudiar cómo están hechos otros juegos** sin copiar nada (`sparkloom estudiar`, Universal Modder, GDRE Tools, REA).
- **Mods en tus juegos de Godot** (`sparkloom mods instalar`, Godot Mod Loader).
- **Asistente de arranque** (skill `sparkloom-arranque`): investigar, capturas objetivo, decidir y planear antes de producir.
- **Memoria en Obsidian**: notas, estudios y planes van al vault; el repositorio es solo la herramienta.
- **Nombres más claros** (los antiguos siguen valiendo): `peso` (antes `optimize`), `rendimiento` (`optimizar`), `aplicar-material` (`materiales`), `texturizar-nivel` (`nivel`), `kit-modular` (`kit`), `galeria` (`review`), `vistas-cerca` (`revisar`).
- Terceros, versiones y licencias: [docs/TERCEROS.md](docs/TERCEROS.md).

## Novedades 4.4: más bibliotecas gratis y retarget

- `sparkloom biblioteca web "<texto>" --tipo modelo3d|textura|hdri|sonido` busca a la vez en Poly Haven, ambientCG,
  Poly Pizza y Freesound (solo licencias que permiten vender); `importar <id> --fuente ...` lo guarda con su crédito.
- `sparkloom biblioteca paquete <zip>` cataloga paquetes CC0 (Kenney, Quaternius, KayKit) archivo por archivo.
- `sparkloom herramienta rokoko` + `sparkloom retarget`: animaciones entre esqueletos distintos.

## Novedades 4.2: pago con cabeza, biblioteca y renders

- **Servicios de pago por API** solo para lo importante: Meshy (3D), PixelLab (pixel art) y ElevenLabs (audio).
  Nada gasta sin aprobación (`--si`), cada gasto queda en `registro/gastos.jsonl` y las claves viven en variables de entorno.
- **Créditos**: `sparkloom creditos` (saldo, lo que caduca y cuándo) y `sparkloom cola` (mejoras a hacer cuando sobren).
- **Biblioteca compartida** entre juegos (`sparkloom biblioteca ...`) con origen y licencia de cada asset, importación
  CC0 de Poly Haven y `CREDITOS.md` automático. La skill `sparkloom` decide cuándo buscar y cuándo crear.
- **Pixel art de fuera**: `sparkloom limpiar` (paleta común, huérfanos, fotogramas alineados, hoja, Godot, .aseprite).
- **Mapas de material**: `sparkloom normales` y `sparkloom vista-material` (estilo pixel).
- **Renders y escenas**: `sparkloom render` (HDRI, suelo, niebla, DOF, giratoria en vídeo, versión pixel),
  `sparkloom generar` (geometría procedural de los .blend instalados) y `sparkloom addons instalar <carpeta>`.
- **Motion graphics como código**: Claude escribe la animación (Canvas, SVG, GSAP, Three.js, Web Audio) y
  `sparkloom motion grabar` la pasa a MP4 fotograma a fotograma, con reloj virtual (exacta y repetible) y sonido.
  `sparkloom motion ideas` busca entre 703 prompts reales (awesome-opus5-5-videos, MIT).

## Qué resuelve

| Problema | Qué hace Sparkloom |
|---|---|
| Mallas sucias, escala aleatoria | Limpieza, escala real en metros, origen en la base |
| Topología caótica | Decimate, QRemeshify (quads gratis), vóxel + QuadriFlow o Quad Remesher en vivo |
| Texturas pegadas a la malla densa | UVs nuevas + bake de color y normales |
| Colisiones a mano | Colisión convexa o exacta que Godot crea al importar |
| Ruedas y puertas pegadas | Piezas separadas, cada una con su pivote |
| Armas que no encajan en la mano | Origen en la empuñadura |
| Espaldas inventadas | Vistas lateral y trasera generadas desde el concepto |
| Riggear y animar | Rig automático + tu biblioteca Mixamo aplicada sola |
| "Pixel art" falso | Cuadrícula real, paleta OKLab, contorno, píxeles sueltos fuera |
| Animaciones 2D incoherentes | Render 3D en 8 direcciones con paleta común (y normales) |
| Tiles que no encajan | Autotile de 47 piezas + TileSet de Godot listo |
| Cada asset de un estilo | Perfil por juego: estilo, paleta, presets, proyecto |
| Ir uno a uno | Lotes nocturnos con elección automática e informe |
| Elegir entre variantes 3D | Se queda la que más se parece al concepto (silueta + color) |
| "Casi, pero con capucha" | `refine`: edita el concepto con una instrucción |
| Tienes una imagen de referencia | `--ref`: referencia + texto |
| Montar niveles | Kits modulares a medida exacta + MeshLibrary |
| Paredes y suelos con relieve | Materiales PBR (albedo, normal, rugosidad) |
| Look PS1 a medias | Material PSX automático + post-proceso |
| Revisar desde el sofá | Galería en el móvil con Aprobar / Rehacer |
| Cada juego con su identidad | LoRA de estilo entrenado con lo aprobado |
| ¿Funciona todo? | `selftest`: prueba cada pieza y te dice cómo arreglar lo que falle |
| Ver los assets en el motor | `demo`: escena de Godot con todo lo instalado y cámara libre |
| Regenerar lo que ya tenías | Catálogo entre juegos: `find` y `reuse` |
| Una mancha en la textura | `fix-texture`: marcas la zona y se rehace solo esa parte |
| Sprites para tu tipo de juego | Cámaras: tres cuartos, lateral, frontal, cenital, iso 2:1, iso real, estrategia, giro |
| Efectos que suenan repetidos | Variaciones + AudioStreamRandomizer (tono y volumen al azar) |
| Bucles con "clic" al repetir | Fundido del final con el principio, medido |
| Voces distintas en cada línea | Reparto: una voz fija por personaje (diseñada o clonada) |
| Probar a mano cada cambio | `playtest`: el juego se juega solo y devuelve capturas y errores |
| Montar un tráiler | `record` + `trailer`: cortes en los golpes de la música, lo más movido de cada clip |
| Publicar con algo olvidado | `publish-check`: claves, archivos, nombres, licencias, créditos |
| Repetir los mismos errores | Notas de campo que Claude consulta antes de cada tarea |

## De dónde sale cada cosa

Sparkloom no reinventa lo que ya existe y es bueno: lo integra. Todo local y con licencia que permite vender el juego.

| Parte | Qué usa |
|---|---|
| Imágenes y pixel art | Z-Image Turbo, FLUX.2 klein 4B, SDXL + LoRAs de pixel art (ComfyUI) |
| 3D | TRELLIS.2, Make-It-Animatable, UniRig, Blender, QRemeshify |
| Efectos visuales | [spritefx](https://github.com/HoangLong256/spritefx) (MIT); Wan 2.2 imagen a vídeo (Apache 2.0); procedural propio |
| Interfaz | el modelo de imagen del perfil + recorte y 9-slice automáticos; procedural propio |
| Sonido | ACE-Step 1.5, MOSS-SoundEffect v2.0 (o Stable Audio), Kokoro / Qwen3-TTS / Chatterbox, Demucs, Rhubarb Lip Sync |
| Guías de código de juego | [awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills) (Apache-2.0): juice, UI/UX, audio, procedural, por motor; `sparkloom new` lo activa |
| Sprites sobre guía 3D | [SpriteCast](https://github.com/Sunghwan0112/spritecast) (MIT) con Qwen-Image-Edit-2511 o FLUX.2 klein 4B en vez de OpenAI; movimientos de Quaternius (CC0) |
| Niveles texturizados | [trompe](https://github.com/patch-gg/trompe) (Apache-2.0) con tu ComfyUI en vez de fal |
| Animar criaturas | [anymove](https://github.com/patch-gg/anymove) (Apache-2.0) con Wan 2.2 local en vez de MiniMax en fal (experimental) |
| Sprite stacking | [sprite-stacking](https://github.com/danielwh2/sprite-stacking) (MIT) + corte exacto de modelos 3D propio (`sparkloom apilar`) |
| Diseño y producción | [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios) (MIT); guías de género y registro de fallos de [OpenGame](https://github.com/leigest519/OpenGame) (Apache-2.0) |
| Probar | Godot (autoload propio), Playwright (web) |

## Instalación (Windows)

1. Mira [COMPRAS.md](COMPRAS.md): lo imprescindible es gratis (0 €; el sonido no cuesta nada).
2. `.\scripts\setup.ps1` (también deja el comando `sparkloom` disponible en cualquier carpeta). Para sonido y vídeo, ffmpeg: `winget install Gyan.FFmpeg`.
3. Exporta los workflows de ComfyUI: [workflows/README.md](workflows/README.md).
4. Ajusta `sparkloom.toml` (rutas de Blender y Godot) y crea un perfil por juego (`sparkloom link <carpeta del juego>` o `profiles/_ejemplo.toml`).
5. `sparkloom doctor`
6. `sparkloom --profile <juego> selftest` → prueba de punta a punta; arregla lo que marque y abre `assets/sparkloom/_demo/sparkloom_demo.tscn` en Godot (F6).

En Linux o macOS: `python3 -m venv .venv && .venv/bin/pip install -e .` (deja el comando `sparkloom` en ese entorno). En Windows también vale `.venv\Scripts\pip install -e .` si no quieres depender de `bin\sparkloom.cmd`.

O abre Claude Code en la carpeta y dile *"configura sparkloom"*.

## Uso con Claude Code

Abre Claude Code aquí (o en tu proyecto con el plugin) y pide:
- *"Una espada oxidada, un cofre y una carreta para el juego"*
- *"Un guardia con armadura, riggeado y con animaciones"*
- *"Iconos de 24 px de llave, poción y mapa"*
- *"Un tileset de hierba sobre tierra"*
- *"Sonidos de pasos sobre madera y una música tranquila de pueblo en bucle"*
- *"Que la tabernera tenga voz grave y diga estas tres frases"*
- *"Prueba que el juego arranca y que se puede saltar"* · *"Hazme un tráiler de 30 s para TikTok"*
- *"¿Está listo para subir a itch.io?"*
- *"Déjame generando esta lista esta noche"*

La skill `sparkloom` entiende la petición, te pregunta con opciones solo lo que falta (juego, tipo, tamaño, extras) y pasa a la skill que toca: `sparkloom-3d`, `sparkloom-pixel`, `sparkloom-sonido`, `sparkloom-jugar`, `sparkloom-publicar`, `sparkloom-lote` o `sparkloom-ccgs`.

## Empezar un juego nuevo

```bash
sparkloom new "Mi juego" --engine godot          # plantilla Claude-Code-Game-Studios + Sparkloom enlazada
sparkloom new "Mi juego" --engine three          # (o phaser, pixi, babylon, unity, unreal, bevy...)
sparkloom new "Prototipo" --template ninguna --engine phaser   # sin plantilla: esqueleto mínimo que ya arranca
```

Con plantilla (por defecto, [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios)): la clona sin su historial y empieza un repositorio nuevo, activa el plugin de Sparkloom solo en tu máquina (`.claude/settings.local.json`; Claude Code te pide confirmarlo al abrir el proyecto) y crea el perfil del juego. Después: `claude`, `/setup-engine <motor>` y `/start`. `--template` acepta otra URL o carpeta.

Sin plantilla (`--template ninguna`): Godot (proyecto con escena 2D o 3D, `--dim`) o web con Vite (Three.js, Phaser, PixiJS, Babylon o canvas) que ya se ve y se prueba con `sparkloom playtest`; en el resto de motores prepara la carpeta y el perfil para que crees el proyecto con su editor.

## De la idea a la tienda

```bash
sparkloom new "Mi juego" --engine godot                      # proyecto + CCGS + plugins + perfil
sparkloom make3d / pixel / tileset / sprites3d ...           # assets (ver arriba)
sparkloom vfx explosion --godot ; sparkloom juice                # efectos y "juice"
sparkloom ui --ai --style madera ; sparkloom ui --from-pieces ...  # interfaz con IA (o --style sin --ai)
sparkloom level mazmorra --tileset out/.../hierba.png --godot  # niveles comprobados
sparkloom sfx / ambience / music / music-layers / voice      # sonido, música adaptativa, voces con labios
sparkloom verify                                             # ¿carga todo en el motor?
sparkloom play start ; sparkloom play do '{"key":"D"}'           # Claude juega mirando la pantalla
sparkloom explore --steps 300 ; sparkloom sim "<cmd {seed}>"     # buscar fallos y equilibrar
sparkloom i18n extract --langs en fr ; sparkloom i18n export     # idiomas
sparkloom a11y ; sparkloom peso --platform web               # accesibilidad y tamaño
sparkloom build ; sparkloom store-art --title "Mi juego"         # builds e imágenes de tienda
sparkloom record ; sparkloom trailer --format 16x9 9x16          # tráiler
sparkloom presskit info.toml ; sparkloom publish-check           # prensa, licencias, declaración de IA
sparkloom publish-itch build/windows yo/mi-juego windows     # subir (Steam: sparkloom steam ...)
sparkloom status ; sparkloom radar                               # cómo va el juego; modelos nuevos
```

## Motores y frameworks

`sparkloom link <carpeta>` detecta el motor (project.godot, package.json con three/phaser/pixi..., .uproject, Cargo.toml con bevy, main.lua, game.project...) y crea el perfil; `--engine` lo fuerza. Luego `--godot`/`--instalar` en cualquier comando deja el asset en el proyecto así:

| Motor | Modelos 3D | Sprites animados | Tilesets | Audio | Extra |
|---|---|---|---|---|---|
| Godot 4 | GLB + `.tscn`, colisiones al importar | `SpriteFrames .tres` | `TileSet .tres` con terreno | OGG + `AudioStreamRandomizer` | PSX, demo, MeshLibrary, playtest |
| Web (Three.js, Babylon, PlayCanvas, Phaser, PixiJS, Kaplay, Excalibur) | GLB optimizado (meshopt, KTX2/WebP) + LODs + `_collision.glb` para la física | atlas TexturePacker JSON con animaciones | Tiled `.tsx` | OGG + M4A (Safari) | `_sparkloom/sparkloom.js`: carga modelos (Three, Babylon), atlas, animaciones y sonidos (Phaser, Pixi); playtest y grabación |
| Unity | FBX con ejes de Unity + `_collision.fbx` | `.meta` con la hoja ya cortada | Tiled `.tsx` (SuperTiled2Unity) | OGG | menú *Sparkloom > Crear animaciones de sprites* |
| Unreal 5 | FBX con colisiones `UCX_` | `.paper2dsprites` (Paper2D) | Tiled `.tsx` | WAV | `sparkloom_unreal_import.py` (importa todo con filtro de píxel) |
| Bevy · raylib · Defold · otros | GLB + `_collision.glb` | TexturePacker JSON (Defold: `.atlas`) | Tiled `.tsx` | OGG (raylib: + WAV) | |
| LÖVE · pygame | (sin 3D) | TexturePacker JSON | Tiled `.tsx` | OGG | |
| MonoGame / FNA | FBX + `_collision.fbx` | TexturePacker JSON | Tiled `.tsx` | OGG | |

Todo lo instalado queda listado en `sparkloom_manifest.json` (rutas, animaciones, fps, variaciones de sonido, bucles, colisiones) para que el código del juego, o Claude, lo cargue sin adivinar. Los nombres siguen la convención del motor (snake, kebab o PascalCase).

Playtest y grabación: Godot (dentro del motor) y web (navegador real con Playwright: arranca `npm run dev` o sirve la carpeta, pulsa teclas, hace capturas, recoge errores de consola y FPS). Unity y Unreal todavía no: sus assets sí, y `sparkloom trailer` monta vídeos grabados con OBS.

## Gráficos de alto nivel en 3D

| Qué | Comando | Con qué |
|---|---|---|
| Plantilla web con post-procesado de cine y calidad adaptativa | `sparkloom new "X" --engine three-aaa` | three.js WebGPU (GTAO, bloom, TRAA, grano, viñeta, sombras VSM), respaldo WebGL2 |
| Cielo/entorno 360° HDR | `sparkloom hdri "descripción"` o `--from panorama.png` | ComfyUI (plantilla de cielo HDR o Qwen-Image + Qwen 360 Diffusion, MIT) |
| Luz horneada | `sparkloom lightmap escena.glb` | Blender/Cycles; segundo juego de UV para three.js, Godot, Unity, Unreal |
| Modelos web ligeros | automático al instalar en web | gltf-transform: meshopt, KTX2 (o WebP) y LODs |
| Fondos fotográficos | `sparkloom splat imagen.png` | TripoSplat (MIT) en ComfyUI; Spark (MIT) en three.js |
| Rendimiento | `sparkloom explore --perf` | FPS reales por nivel de calidad en Chromium |
| Efectos 3D | `sparkloom vfx ... --smooth --godot`; `--motor blender` (Mantaflow y volúmenes de ruido en bucle); `--watch` para EmberGen | GPUParticles3D con flipbook; `threeFlipbook`/`threeBurst`; skill `vfx-realtime` (Apache 2.0) para diseñarlos |
| Sonido 3D | `sparkloom sfx "..." --3d --godot` | mono + `AudioStreamPlayer3D`; `threePositionalSound` en web |

La interfaz (`sparkloom ui`) sirve igual para un HUD de juego 3D: es una capa 2D encima de la escena (CanvasLayer en Godot, HTML/CSS o un overlay en web).

## Hacer el juego entero (no solo los assets)

| Qué | Comando | Detalle |
|---|---|---|
| Cómo trabajar | skill `sparkloom-juego` | Modos de tarea, porción jugable primero, definición de terminado (adaptada de las skills de OhMyGame, Apache 2.0) |
| Lista de assets | `sparkloom assets init/add/check` | `sparkloom-assets.toml`: cada asset del diseño, instalado y **usado** por el código; `sparkloom status` lo resume |
| Ajuste en vivo | `sparkloom tune init/add/list` | `tuning.json` con sliders mientras juegas (F2); web y Godot; compatible con el panel Tune de OhMyGame; `{"tune": {...}}` en los escenarios de prueba |
| Multijugador | `sparkloom multi init/server/test` | Web: servidor Colyseus (MIT) con reglas, reconexión y pruebas en Node; Godot: red ENet integrada (autoload `Red`). `test` abre un navegador o una copia del juego por jugador y comprueba que todos ven lo mismo |
| Puente local | `sparkloom servir` | API en 127.0.0.1:8765 para que otras apps generen con tus modelos; plugin de OhMyGame en `integrations/ohmygame/sparkloom-local` |

## Como plugin en cualquier proyecto (y con Claude-Code-Game-Studios)

Sparkloom es también un plugin de Claude Code. En tu proyecto de juego:

```
/plugin marketplace add <carpeta donde clonaste Sparkloom>
/plugin install sparkloom@sparkloom
```

Luego, en la raíz del proyecto, pide *"conecta Sparkloom a este proyecto"* (o `sparkloom link .`): crea el perfil con el motor, la carpeta de assets y la convención de nombres, saca la paleta del art bible y, en Godot, instala el autoload de playtest (inofensivo: solo actúa al lanzarse con `--sparkloom-playtest`). Dentro de esa carpeta, `sparkloom` usa ese perfil solo.

Con **Claude-Code-Game-Studios**: CCGS diseña (art bible, `/asset-spec`, manifiesto) y Sparkloom produce. `sparkloom ccgs batch` convierte las fichas en `Needed` en un lote; al generarse, cada ficha pasa a `In Progress` en la ficha y en el manifiesto, y cada archivo queda en `assets/provenance.yaml` con `origin: ai` y los modelos usados. Los nombres siguen la convención de CCGS (minúsculas y guion bajo; PascalCase en Unity/Unreal).

## Uso a mano

```bash
# (si `sparkloom` no está en el PATH: sparkloom desde esta carpeta)
# 3D
sparkloom --profile mi-juego make3d "rusty iron sword" --kind weapon --auto --godot
sparkloom --profile mi-juego make3d "old wooden cart" --kind vehicle --height 1.6 --auto \
    --part-names caja rueda_1 rueda_2
sparkloom --profile mi-juego make3d "town guard in leather armor" --kind character --auto --views --rig --godot

# Pixel art
sparkloom --profile mi-juego pixel "small green slime" --view side
sparkloom --profile mi-juego icons "rusty key" "health potion" "old map"
sparkloom --profile mi-juego tileset "lush grass" --on "dry dirt" --tile 16
sparkloom --profile mi-juego cards --generate                  # baraja española o --deck poker
sparkloom --profile mi-juego sprites3d out/mi-juego/torre/torre.glb --camera iso --dirs 4
sparkloom --profile mi-juego sprites3d out/mi-juego/heroe/heroe_animated.glb --camera lateral --normals
sparkloom --profile mi-juego sprites3d out/mi-juego/nave/nave.glb --camera cenital

# Niveles y materiales
sparkloom --profile mi-juego kit "medieval stone house" --grid 2 --height 3 --godot
sparkloom --profile mi-juego material "mossy cobblestone" --godot

# Iterar y referencias
sparkloom refine out/mi-juego/guardia/concept/concept_01.png "same guard but with a hood"
sparkloom --profile mi-juego make3d "innkeeper" --kind character --ref foto.png --auto

# Catálogo, retoques y comprobación
sparkloom find chair silla
sparkloom --profile mi-juego reuse otro-juego/silla-madera --reprocess --godot
sparkloom fix-texture out/mi-juego/espada/espada.glb --view 34 --box 0.4 0.3 0.6 0.5
sparkloom --profile mi-juego demo
sparkloom --profile mi-juego selftest

# Lotes, revisión y estilo
sparkloom --profile mi-juego batch lotes/ejemplo.toml
sparkloom --profile mi-juego review              # abre la URL en el móvil
sparkloom --profile mi-juego review --pending
sparkloom --profile mi-juego train-style --run   # cuando tengas 15+ aprobados

# Sonido
sparkloom sfx "footsteps on old wooden floor, close" --n 4 --godot
sparkloom sfx "soft menu click" --ui --seconds 0.5 --godot
sparkloom ambience "light rain on a tin roof" --seconds 30 --godot
sparkloom music "calm medieval village, lute and flute, 80 bpm" --loop --seconds 90 --godot
sparkloom cast "Tabernera" --desc "mujer de 50 años, voz grave y cálida, habla rápido"
sparkloom voice --script dialogos.toml --godot

# Jugar, grabar, tráiler
sparkloom playtest --seconds 8                                  # prueba de humo
sparkloom playtest godot_files/playtest/ejemplo.toml            # recorrido con pasos y capturas
sparkloom record escenario.toml
sparkloom trailer --music out/mi-juego/sonido/tema/tema.ogg --title "Mi juego" --format 16x9 9x16

# Publicar, notas y proyectos
sparkloom publish-check --game "Mi juego"
sparkloom notes find "bucle música"
sparkloom link ../mi-juego                                      # perfil desde la carpeta del juego (detecta el motor)
sparkloom link ../mi-juego-web --engine phaser                  # o lo fuerzas
sparkloom install out/mi-juego/cofre/cofre.glb                  # instalar algo ya generado
sparkloom ccgs batch                                            # fichas de CCGS -> lote
```

## Shader PSX en Godot

Con `[godot] psx = true` en el perfil, cada modelo que instales lleva un material PSX: vértices que tiemblan, texturas afines, iluminación por vértice, 5 bits de color con dithering. Para el look completo añade el post-proceso: *CanvasLayer > ColorRect (Full Rect)* con un ShaderMaterial de `assets/sparkloom/_psx/psx_post.gdshader` (240p simulados). Para personajes animados u otros GLB: script de importación `_psx/sparkloom_psx_import.gd`.

## LoRA de estilo por juego

Cuando un juego tenga 15 o más assets aprobados en `review`, `train-style` prepara el dataset (imágenes + descripción) y la configuración de **ai-toolkit** partiendo del ejemplo que trae tu instalación para Z-Image (no se inventa parámetros), y con `--run` lo entrena en tu GPU (1-2 h). Luego pones el LoRA en el perfil y todo lo que generes para ese juego sale con su estilo.

`sparkloom <comando> --help` para todas las opciones.

## Tipos de asset (`--kind`) y presets

| kind | Preset normal | Preset PSX | Extras |
|---|---|---|---|
| `prop` | 3.000 tris, 1024 | 500 tris, 128 nearest | colisión convexa |
| `item` | 1.500, 512 | 250, 64 | colisión convexa |
| `weapon` | 4.000, 1024 | 400, 128 | origen en empuñadura |
| `vehicle` | 12.000, 2048 | 1.500, 256 | piezas con pivote, colisión por pieza |
| `building` | 20.000, 2048 | 2.000, 256 | colisión exacta |
| `character` | 8.000 quads, 2048 | 1.200, 256 | rig Mixamo + animaciones |
| `creature` | 8.000 quads, 2048 | 1.200, 256 | rig UniRig |

Los perfiles eligen el preset de cada tipo (`[kinds]`). Todo se puede ajustar con `process --tris --tex --collision --origin --parts`.

## Perfiles de juego

`profiles/<juego>.toml` (personales: git los ignora; plantilla en `profiles/_ejemplo.toml`, o pídele a Claude *"crea un perfil para mi juego"*). Cada uno fija el estilo de los prompts, los presets por tipo, la paleta y el tamaño del pixel art, la vista (iso, normales) y el proyecto de Godot. Los resultados van a `out/<perfil>/`. Copia uno para un juego nuevo.

## Biblioteca de animaciones (una vez)

1. mixamo.com (cuenta gratis de Adobe): descarga las animaciones que necesites, **FBX Binary, Without Skin, 30 fps**. Para caminar o correr marca **In Place**.
2. Ponlas en una carpeta y apúntala en `sparkloom.toml > [animations] library`.

Cada personaje nuevo recibe todas esas animaciones automáticamente.

## En Godot

- Modelos: `assets/sparkloom/models/<n>/<n>.glb` + `<n>.tscn`. Colisiones creadas al importar (`-convcolonly`, `-colonly`).
- Sprites: PNG + `SpriteFrames` `.tres`; con normales, `_sheet_material.tres` para el AnimatedSprite2D.
- Tilesets: PNG + `TileSet` `.tres` con el terreno configurado.
- Sonido: OGG en `audio/sfx|ambientes|musica|voces`; efectos con variaciones en un `AudioStreamRandomizer` `.tres` (úsalo como stream de un AudioStreamPlayer); bucles con la importación en bucle ya puesta; diálogos con `dialogos.json` (id → archivo y texto).
- Playtest: `addons/sparkloom_playtest/` + autoload `SparkloomPlaytest` (no hace nada en partidas normales).

Otros motores: ver *Motores y frameworks* arriba.
- Pixel art: *Project Settings > Rendering > Textures > Default Texture Filter = Nearest*.

## Estructura

```
sparkloom/              CLI y lógica. Comandos por tema: cli.py (núcleo), cli_3d, cli_2d, cli_juego, cli_sonido,
                    cli_publicar, cli_herramientas, cli_pago, cli_render, cli_motion (cli_comun: lo compartido)
blender_scripts/    se ejecutan dentro de Blender (malla, piezas, colisiones, sprites, normales, animaciones)
aseprite_scripts/   Lua para Aseprite en modo batch
godot_files/        shaders PSX, MeshLibrary y playtest que Sparkloom copia a tu proyecto de Godot
engine_files/       ayudantes para otros motores (JS web, C# de Unity, Python de Unreal)
profiles/           un perfil por juego (personales; _ejemplo.toml de plantilla)
lotes/              listas de assets para generar en lote (las tuyas no se suben a git)
workflows/          tus workflows de ComfyUI exportados en formato API
palettes/           paletas .hex (añade las de lospec.com)
.claude/skills/     skills de Claude Code (también se instalan como plugin: .claude-plugin/)
extras/             plugin aparte `sparkloom-extras` con las skills poco frecuentes
scripts/            instalación, lista de comandos y el hook que pide permiso antes de gastar por MCP
bin/                comando `sparkloom` para usarlo desde cualquier carpeta
notas/              notas de campo generales (base/); las tuyas van al vault de Obsidian
.mcp.json           servidores MCP de Blender, Aseprite y PixelLab
tests/              python -m pytest -q
out/                resultados (no se sube a git)
```

## Licencias de los modelos

- TRELLIS.2: MIT. Z-Image Turbo y FLUX.2 klein 4B: Apache 2.0. Make-It-Animatable: Apache 2.0.
- UniRig y las LoRAs: revisa la licencia de cada uno antes de vender un juego.
- Hunyuan3D: **no** se usa (su licencia excluye la UE). FLUX.2 klein 9B y FLUX.2 dev: no comerciales.
- Efectos: spritefx y pixelfx (MIT), skill vfx-realtime (Apache 2.0, copiada en `.claude/skills/vfx-realtime` con su licencia), Blender/Mantaflow (GPL, solo como herramienta: los efectos son tuyos)
- Sonido: ACE-Step 1.5 MIT; MOSS-SoundEffect v2.0 Apache 2.0; Kokoro y Qwen3-TTS Apache 2.0; Chatterbox MIT; Stable Audio con licencia comunitaria (gratis por debajo de 1 M$ al año, con registro). MusicGen, AudioGen, XTTS, MMAudio y Woosh (pesos públicos): **no** (no comerciales). Clona voces solo con permiso.
- `sparkloom publish-check` hace el resumen de lo que has usado en cada juego.
