# Comandos de Sparkloom

Generado por `python scripts/lista_comandos.py`; no lo edites a mano. Son 109 comandos. Detalle de cada uno: `sparkloom <comando> --help`.

| Comando | También | Qué hace |
|---|---|---|
| `a11y` |  | accesibilidad: daltonismo sobre capturas y colores que se confunden |
| `addons` |  | instala addons/extensiones/.blend descargados (Gumroad…) en Blender y Aseprite |
| `ambience` |  | ambiente en bucle sin corte (lluvia, zumbido, bosque...) |
| `anim` |  | animación procedural: 2D desde un sprite o 3D en un GLB |
| `animate` |  | aplica tu biblioteca de animaciones Mixamo al personaje |
| `anymove` |  | animaciones de criaturas desde un vídeo de dos cámaras (anymove + tu ComfyUI) |
| `apilar` |  | sprite stacking: modelo 3D (o tira PNG) → capas + sprites en N direcciones |
| `aplicar-material` | `materiales` | cambia la textura de la IA por materiales PBR reales de biblioteca (madera, metal, piedra...) en las zonas que digas y lo hornea (para crear un material nuevo: `material`) |
| `ascii` |  | imagen, fotogramas o vídeo -> arte ASCII de color (letra por forma y borde, color por celda, brillo) con hojas de datos para el motor |
| `aseprite` |  | frames <-> .aseprite (con etiquetas por animación) |
| `assets` |  | lista de assets del juego frente a lo instalado y lo que usa el código |
| `batch` |  | genera una lista de assets sin supervisión (ver lotes/ejemplo.toml) |
| `biblioteca` |  | biblioteca compartida: buscar (local), web (Poly Haven, ambientCG, Poly Pizza, Freesound), importar, paquete (Kenney/Quaternius), usar, creditos |
| `build` |  | exporta el juego (Godot, web, Unity, Unreal) |
| `cards` |  | baraja completa (española o póker) en pixel art |
| `cast` |  | reparto de voces: una voz fija por personaje |
| `catalog` |  | actualiza el catálogo de todos los assets de todos los juegos |
| `ccgs` |  | fichas de assets de Claude-Code-Game-Studios (ver, pasar a lote, marcar estado) y `actualizar` la versión de CCGS que usa Sparkloom |
| `character` | `rigear` | malla -> limpia -> rig -> animaciones, de una vez (personaje de una pieza; con ropa y pelo intercambiables: `personaje`) |
| `cola` |  | cola de mejoras: assets a rehacer con pago cuando sobren créditos |
| `concept` |  | genera imágenes de concepto (texto -> imagen); --kind captura: escena del juego terminado |
| `creditos` |  | saldo de Meshy, PixelLab y ElevenLabs, cuándo renuevan y qué hacer con lo que caduca |
| `demo` |  | escena de prueba en Godot con todo lo instalado |
| `doctor` |  | comprueba ComfyUI, workflows, Blender, Aseprite, Godot y las herramientas opcionales |
| `eleven` |  | ElevenLabs por API: efecto, musica, voz, voces, saldo, diseñar y crear-voz (voces nuevas), lote (TOML, reanudable) |
| `estilo` |  | estilo del juego desde las referencias del usuario (referencias, comparar) y shaders del motor (lista, aplicar, quitar) |
| `estudiar` |  | estudiar cómo está hecho otro juego (motor, código, datos) para aprender de sus sistemas sin copiar nada: lista, escanear, extraer, notas |
| `explore` |  | explorador automático: juega al azar buscando errores y atascos |
| `fallos` |  | registro de fallos que aprende entre proyectos (buscar, anotar, reglas, lista) |
| `find` |  | busca en el catálogo (en todos los juegos) |
| `fix-texture` |  | retoca la textura en una zona marcada sobre una vista de la revisión |
| `font` |  | fuente bitmap (BMFont .fnt) desde una TTF, nítida para pixel art |
| `galeria` | `review` | galería para revisar desde el móvil (aprobar / rehacer) (para mirar tú un modelo de cerca: `vistas-cerca`) |
| `gastos` |  | lo gastado en servicios de pago (registro/gastos.jsonl) |
| `generar` |  | geometría procedural de un .blend (Buildify, hiedra, terreno…) → .glb |
| `hdri` |  | entorno 360° HDR (cielo, luz y reflejos) con IA o desde tu panorama |
| `herramienta` |  | instala o compila herramientas gratis: qremeshify (retopología), aseprite, spritecast (sprites sobre maniquí 3D), trompe, anymove, nodos (nodos de ComfyUI de Sparkloom), rokoko (retarget), earshot (efectos en CPU y oídos para Claude), opuscar (estilos de película para motion), terrain3d (terreno para Godot), universal-modder y gdre (estudiar juegos), stardewxnbhack (XNB de Stardew), unitypy (assets de Unity), il2cppdumper (Unity IL2CPP) |
| `i18n` |  | idiomas: extraer textos, ver qué falta, comprobar y exportar |
| `icons` |  | iconos de inventario en lote, con marco y paleta común |
| `install` | `godot` | copia assets al proyecto del juego en el formato de su motor (Godot: .tscn/.tres) |
| `juice` |  | instala los ayudantes de sacudida, pausa al golpear, destellos... |
| `kit-modular` | `kit` | kit modular a rejilla (paredes, suelos, puertas...) + MeshLibrary (piezas de escenario; los personajes con ropa intercambiable son `personaje kit`) |
| `lamina` |  | lámina de referencias: las imágenes de una carpeta en una hoja con sus nombres |
| `level` | `niveles` | nivel jugable generado y comprobado (para texturizar un nivel 3D ya hecho: `texturizar-nivel`): mazmorra, cueva, islas, plataformas |
| `lightmap` |  | hornea luz y sombras de una escena en una textura (Blender/Cycles) |
| `limpiar` |  | limpia pixel art de fuera: paleta común, huérfanos, alinea fotogramas, hoja y Godot |
| `link` |  | conecta un proyecto (CCGS o cualquier carpeta de juego) y crea su perfil |
| `lipsync` |  | bocas sincronizadas con la voz (Rhubarb si está; si no, por volumen) |
| `make3d` |  | flujo 3D completo: concepto -> (vistas) -> malla -> asset -> (rig) -> Godot |
| `material` |  | material PBR repetible (albedo, normal, rugosidad) + StandardMaterial3D (para ponerlo en un modelo generado: `aplicar-material`) |
| `meshy` |  | Meshy por API: imagen→3D, retextura, rig, animar, movimiento (animación desde texto), saldo (pide --si para gastar) |
| `model3d` |  | imagen -> malla 3D en bruto (TRELLIS.2) |
| `mods` |  | prepara un juego de Godot para aceptar mods (Godot Mod Loader, CC0) con un mod de ejemplo |
| `motion` |  | motion graphics y explicativos como código: ideas, nuevo, grabar (a MP4), hoja, estilos (películas de Lemo-Opuscar) |
| `multi` |  | multijugador: servidor y cliente (web: Colyseus; Godot: ENet) y pruebas con varios jugadores |
| `music` |  | música (ACE-Step): temas o bucles |
| `music-layers` |  | música adaptativa: capas calma/tensión/combate sincronizadas |
| `nanobanana` |  | imágenes con Nano Banana 3 (Google): por Antigravity con tu cuenta (por defecto) o por API (pago, --si) |
| `new` |  | juego nuevo: plantilla Claude-Code-Game-Studios (o esqueleto) + Sparkloom enlazada |
| `normales` |  | mapas de normales, rugosidad y profundidad de un sprite/tile (o carpeta) |
| `notes` |  | notas de campo: lo aprendido (fallos y trucos) para no repetirlo |
| `oido` |  | earshot: efectos gratis en CPU (hacer, conjunto) y escuchar audio (escuchar, repasar) |
| `personaje` |  | personaje modular: base (MPFB2/MakeHuman, CC0), kit (desde uno riggeado), vestir (prenda nueva al kit), tarjeta (PNG con el personaje dentro); ropa y pelo intercambiables en el juego |
| `peso` | `optimize` | tamaño: texturas, modelos y audio, con presupuesto por plataforma (no es `rendimiento`, que mira los FPS de una escena) |
| `pixel` |  | texto -> sprites de pixel art con varios motores |
| `pixelize` |  | convierte imágenes cualesquiera en pixel art real |
| `pixellab` |  | PixelLab por API: personaje (8 direcciones, modelos v3/Pro), animar, imagen, rotar, v2, saldo |
| `play` |  | partida paso a paso para que Claude juegue mirando la pantalla |
| `playtest` |  | juega solo con un escenario de pasos y recoge capturas y errores |
| `presskit` |  | kit de prensa (página HTML) con imágenes, tráiler y datos |
| `process` |  | malla en bruto -> asset limpio para Godot (Blender) |
| `publish-check` |  | antes de publicar: secretos, archivos, nombres, créditos y declaración de IA |
| `publish-itch` |  | sube una build a itch.io con butler |
| `qa` |  | control de calidad con números de un modelo (z-fighting, piezas sueltas, normales, UV, pesos, materiales) |
| `radar` |  | modelos nuevos en Hugging Face por tarea, con su licencia |
| `recolor` |  | variantes de color de un sprite (enemigos élite, equipos...) |
| `record` |  | graba una partida (Movie Maker de Godot) -> MP4 para tráilers |
| `refine` |  | refina un concepto con una instrucción ("igual pero con capucha") |
| `render` |  | renderiza modelos y generadores: imagen, giratoria (vídeo) o escena .blend |
| `rendimiento` | `optimizar` | rendimiento de una escena 3D de Godot: MultiMesh, distancias de dibujado, LOD, sombras, oclusores (--aplicar para arreglar lo seguro) (no es `peso`, que reduce el tamaño de los archivos) |
| `retarget` |  | pasa animaciones entre esqueletos distintos (Mixamo, UE, Rigify, Meshy…) con Rokoko |
| `reuse` |  | trae un asset de otro juego al perfil actual |
| `rig` |  | rig automático (Make-It-Animatable para humanoides, UniRig para criaturas) |
| `selftest` |  | prueba de arranque: recorre cada pieza y dice cómo arreglar lo que falle |
| `servir` |  | puente local (127.0.0.1) para generar desde OhMyGame u otras apps con tus modelos |
| `sfx` |  | efectos de sonido (con variaciones) -> OGG + AudioStreamRandomizer |
| `sheet` |  | carpeta de frames -> spritesheet + .tres (+ normales) |
| `sim` |  | balance: corre la lógica del juego muchas veces y resume los números |
| `sombras-2d` |  | Godot 2D: sombras por silueta que siguen al sprite y giran con la hora del día |
| `splat` |  | escena/fondo como Gaussian splat (TripoSplat) para verse fotográfico |
| `spritecast` |  | ejecuta un script de SpriteCast dibujando con tu ComfyUI (sin OpenAI) |
| `sprites3d` |  | modelo 3D (animado) -> spritesheet + SpriteFrames (+ normales, iso) |
| `status` |  | estado del juego: qué hay generado, revisado, instalado y pendiente |
| `steam` |  | scripts de SteamPipe (.vdf) para subir builds |
| `store-art` |  | cápsulas de Steam, portada de itch y capturas a 1080p |
| `subs` |  | subtítulos SRT/VTT de una secuencia de líneas de diálogo |
| `texturizar-nivel` | `nivel` | texturiza un nivel 3D entero desde su esbozo gris (trompe + tu ComfyUI) (para generar niveles jugables: `level`) |
| `tileset` |  | tileset de 47 piezas con encaje automático + TileSet de Godot |
| `trailer` |  | tráiler/vídeo corto: cortes al ritmo, momentos con acción y rótulos |
| `train-style` |  | entrena un LoRA de estilo del juego con los assets aprobados |
| `tune` |  | ajuste en vivo: tuning.json con sliders mientras el juego corre (F2) |
| `ui` |  | kit de interfaz 9-slice + tema del motor (+ fuente bitmap) |
| `vault` |  | vault de Obsidian: actualizar lo automático (comandos, skills, fallos, notas) y copiar el ESTADO de un juego |
| `verify` |  | comprueba que lo instalado se abre de verdad (y con Godot, si está) |
| `vfx` |  | efectos visuales (spritefx, IA con Wan 2.2 o procedural) |
| `views` |  | a partir del concepto, genera vista lateral y trasera |
| `vista-material` |  | previsualiza una textura con sus mapas en una superficie ondulada (Blender) |
| `vistas-cerca` | `revisar` | vistas de cerca (1024 px) de un modelo ya hecho para revisar su textura a la distancia del jugador (la galería del usuario es `galeria`) |
| `voice` |  | líneas de diálogo con la voz de cada personaje |
