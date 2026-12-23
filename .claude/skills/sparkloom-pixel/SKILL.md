---
name: sparkloom-pixel
description: Crea pixel art real para juegos en local (sprites, iconos con marco, tilesets con autotile, barajas de cartas, sprites isométricos y con normal maps) usando motores gratis (Z-Image, SDXL, FLUX) o renderizando modelos 3D, y lo retoca en Aseprite; lo entrega en el formato del motor del juego. Úsala cuando el usuario pida sprites, pixel art, iconos, tiles, cartas o animaciones 2D.
---

# Sparkloom Pixel: pixel art de verdad, con lo mínimo de trabajo para el usuario

La IA genera imágenes que *parecen* pixel art. Sparkloom siempre las convierte en **cuadrícula real + paleta limitada + contorno limpio**. Usa el **perfil del juego** (`--profile ...`): fija tamaño, paleta, colores, contorno y estilo, para que todo el juego case.

Si falta algo que el perfil no fija (tamaño, vista), pregúntalo con AskUserQuestion como indica la skill `sparkloom`.

## Qué ruta usar

| Necesita | Comando |
|---|---|
| Sprite suelto, retrato, objeto | `pixel "desc" --view side` |
| Iconos de inventario | `icons "rusty key" "potion" ... --size 24` |
| Suelo / terreno que encaje solo | `tileset "grass" --on "dirt" --tile 16` |
| Baraja completa | `cards --generate`  |
| Personaje animado coherente | `sprites3d <modelo animado>` |
| Edificios / vehículos en isométrico | `sprites3d <glb> --camera iso --dirs 4` |
| Plataformas / vista lateral | `sprites3d <glb> --camera lateral` (derecha e izquierda) |
| Top-down (shooter, coches, naves) | `sprites3d <glb> --camera cenital` |
| Objeto que gira suave en top-down (coche, árbol, torre) en falso 3D | `apilar <glb> --ancho 48` (tira de capas + 16 direcciones; skill `sprite-stacking` para pintarlo en tiempo real) |
| Personaje/NPC/monstruo en 8 direcciones sin modelo 3D propio, o sentado en muebles | skill `sparkloom-spritecast` |
| Luces 2D (estilo 2D-HD) | `sprites3d ... --normals` |
| Imágenes que ya tiene | `pixelize ruta/*.png` |

## Texto -> pixel (varios motores)

`sparkloom --profile <juego> pixel "hooded rogue with a dagger" --view side --n 4`
- Genera con todos los motores exportados (`zimage`, `zimage_alt`, `sdxl`, `flux` y `retro` = Retro Diffusion si su checkpoint está en ComfyUI: el más limpio, 1 s por imagen, sprites de unos 32 px) y ordena por puntuación (`ranking`). Mira `px/_contact.png` con Read y elige por silueta legible, proporciones y fidelidad. La puntuación ayuda, pero tú decides.
- Lleva la cuenta de qué motor gana más y díselo al usuario de vez en cuando.
- Si el perfil tiene LoRA de estilo, se aplica solo (nodo `SPARKLOOM_LORA`): no hace falta tocar nada.

## Retro Diffusion Studio v2 (opcional, si el usuario la tiene)

Extensión de Aseprite con motor local y MCP oficial en `http://127.0.0.1:19580/mcp` (solo responde con Aseprite abierto).
Si responde, úsala en vez del motor `retro` de ComfyUI (v1):
1. `rd_native_generate`: `width`/`height` 16-256, `remove_bg: true`, `target: "new_sprite"`, `seed` fija y `style` (`default`, `top_down`,
   `isometric`, `platformer`, `painterly`, `horror`, `simple`). Describe el objeto en inglés con «on a plain white background, no ground,
   no shadow»; no pongas «pixel art». Unos 10 s por imagen de 64 px en una RTX 5080.
2. `aseprite_export` (`export_image`, ruta absoluta) saca el PNG real. La imagen que devuelve el paso 1 es solo una vista ampliada.
3. `sparkloom limpiar <png> --lado 64 --colores 24`: sale con cientos de colores.
- Armas largas: pídelas en vertical, que en horizontal tocan el borde. Con «small figure» y márgenes muy anchos, el personaje sale diminuto.
- Permisos: el usuario marca «Give full trust» en el primer aviso; si no, los avisos se apilan y sale «C stack overflow». Al aceptar, reiniciar Aseprite.
- La nube gasta créditos: viene bloqueada y solo la activa el usuario.
- Licencia: su web permite vender lo generado, pero el EULA publicado prohíbe el uso comercial del programa y combinarlo con otro
  software, y no dice si cubre la v2. Avisa al usuario antes de usarla en un juego que se vaya a vender.

## Iconos

`sparkloom --profile <juego> icons "rusty key" "two AA batteries" "first aid kit" --size 24`
Mismo marco y paleta para todos (`--no-plate` sin marco). Revisa `_iconos.png`.

## Tilesets (autotile 47 piezas)

`sparkloom --profile <juego> tileset "dirty cracked white floor tiles" --on "dark wet concrete" --tile 16`
- Crea el PNG, un `TileSet` `.tres` de Godot con el terreno configurado (pintas con la herramienta Terrains y elige la pieza sola) y `_preview.png` con un mapa de prueba. **Mira el preview**: que no se vean costuras y que los bordes se lean. Si la textura no te gusta, `--image-a`/`--image-b` con otra imagen.

## Cartas

`sparkloom --profile mi-juego cards --generate` (baraja española: 40 cartas + reverso; `--with-8-9` para 48; `--deck poker`).
- Genera lo que falte: 4 iconos de palo + sota, caballo y rey de cada palo. Las cartas numéricas se componen solas con los iconos, como en una baraja real.
- Revisa `cartas/baraja_preview.png`. Para rehacer una figura, borra `art/<palo>_<figura>.png` y repite, o mete una tuya en `art/`.

## 3D -> sprites (personajes, edificios, vehículos)

`sparkloom --profile <juego> sprites3d out/<n>/<n>_animated.glb --dirs 8`
- `--camera` según el juego (si el perfil no lo fija en `[sprites] camera`):
  `tresquartos` (RPG/acción, por defecto) · `lateral` (plataformas, 2 direcciones) · `frontal` (retratos, combate por turnos) · `cenital` (top-down) · `iso` (pixel art 2:1) · `isoreal` (isométrica matemática) · `estrategia` (RTS) · `giro` (24 vistas para escaparates o selección de personaje).
- `--dirs` cambia las direcciones de la cámara; `--elev` fija el ángulo a mano.
- `--normals` crea también `<n>_sheet_n.png` + `<n>_sheet_material.tres`: asígnalo como material del AnimatedSprite2D y reacciona a las luces 2D.
- Revisa `<n>_sheet_x4.png` (y `_n_x4`): que no tiemble y todas las direcciones tengan el mismo tamaño.

## Retoque final en Aseprite (lo haces tú)

1. `sparkloom aseprite out/<n>/frames` → `.aseprite` con una etiqueta por animación.
2. Retoca con el MCP `aseprite`: ojos, manos, brillos, píxeles que bailan entre frames. Revisa exportando ampliado.
3. `sparkloom aseprite out/<n>/frames.aseprite --sheet` → vuelve a spritesheet + `.tres`.

## A Godot

`sparkloom godot <archivo>` (`--kind icons|tilesets|cards` si no es un sprite). Copia el PNG con sus `.tres`, normales y material, con rutas `res://` corregidas. Recuérdale una vez: *Default Texture Filter = Nearest*.

**Sombras por silueta** (vista cenital o 3/4): `sparkloom sombras-2d` copia `SparkloomSombras2D`, un CanvasGroup
que pinta la silueta de cada sprite (también el fotograma actual de un AnimatedSprite2D y su volteo) aplastada e
inclinada según la hora (`poner_hora(h)`), por debajo de los sprites y sin oscurecer el doble donde se solapan.
Los sprites, con el origen en los pies. Probado en la prueba A12 (2026-12-10).

## Reglas

- Siempre perfil si es para un juego. No subas `--colors` por encima de 32.
- Nunca entregues una imagen sin pasar por Sparkloom.
- Solo motores gratis con uso comercial permitido.
- Para listas largas, usa la skill `sparkloom-lote`.

## Efectos visuales, interfaz, animación y variantes

- **Efectos** (`sparkloom vfx <efecto> --godot`), tres motores:
  1. **spritefx** (por defecto si está en `externos/spritefx`): la mejor calidad en pixel art. Efectos de serie: explosion, humo, fuego, chispas, impacto, magia, curar, polvo, tajo, rayo, portal, veneno, hielo, agua, meteoro, laser, escudo, fuegos, agujero_negro (o cualquier ejemplo de spritefx). Para un efecto **nuevo o a medida**, lee `externos/spritefx/SKILL.md` y sus `references/`, escribe el JSON del efecto (con la paleta del juego) y pásalo con `--spec efecto.json`; su auditoría para el build si algo está mal.
  2. **IA** (`--motor ia --desc "..."`): imagen clave + Wan 2.2 imagen a vídeo; para efectos pintados o muy concretos. Más lento; revisa los frames.
  3. **procedural** (`--motor procedural`): sin instalar nada (también `destello`); `--smooth` para juegos que no son pixel art.
  4. **blender** (`--motor blender`, para juegos 3D o HD; usa `--smooth`): Blender sin abrirlo. Simulación Mantaflow para efectos de un disparo (`explosion`, `humo`, `polvo`) y volúmenes de ruido animado para **bucles perfectos** (`fuego`; `portal`/`magia`/`curar`/`veneno` dan un aura; `--tipo niebla` o `humo_bucle`). Render con Cycles y eliminación de ruido. Tarda minutos por efecto: úsalo para los efectos importantes. Mantaflow necesita el programa Blender ([blender] exe), no el módulo `bpy`.
  5. **importado** (`--from-frames hoja.png --grid 8x8`, carpeta de PNG o vídeo): efectos hechos fuera, p. ej. simulados en EmberGen (de pago, local). Fondo negro -> transparente.
  - **Carpeta vigilada** (`sparkloom vfx explosion --watch C:/ruta/exportaciones --smooth --godot`): cada hoja o vídeo que exportes ahí (EmberGen u otra herramienta) se instala solo. La rejilla va en el nombre (`fuego_loop_8x8.png`); `loop`/`bucle` en el nombre lo marca como bucle. `--once` procesa lo que haya y termina.
  - **Diseño**: antes de inventar un efecto importante, carga la skill `vfx-realtime` (forma, tiempos, color, capas y presupuesto de rendimiento) y aplícala: anticipación-acción-continuación, núcleo aditivo con humo en mezcla normal, primero contraste de valor y después color.
  En Godot deja también un `GPUParticles2D` y un `GPUParticles3D` (flipbook, para juegos 3D) listos; en web, la config de partículas de Phaser en el manifiesto y, para three.js, `threeFlipbook`/`threeBurst` en `sparkloom.js`; spritefx añade capa aditiva y emisiva. Para juegos 3D que no son pixel art, usa `--smooth`.
- **Juice**: `sparkloom juice` (y la skill `game-feel` de awesome-gamedev-agent-skills para aplicarlo bien) instala sacudida de cámara, pausa al golpear, destellos, aplastar/estirar y números flotantes (Godot: autoload `Juice`; web: `juice.js`). Úsalo al montar combates o saltos: sin juice, un juego se siente plano.
- **Interfaz**, dos caminos:
  - **Con IA** (mejor para juegos con estética propia): `sparkloom ui --ai --style <estilo> [--desc "ornate fantasy wood and gold"]` → el modelo de imagen del perfil dibuja una hoja de elementos y Sparkloom los recorta en `_piezas.png` (con número y tipo probable). Mira la hoja, elige y monta: `sparkloom ui --name <mismo> --from-pieces --map panel=3 boton_normal=5 barra_fondo=7 barra_relleno=8 casilla=9 --godot` (calcula márgenes 9-slice y deriva hover/pulsado/desactivado si no los eliges).
  - **Procedural** (rápido y limpio): `sparkloom ui --style pixel|redondeado|scifi|madera|minimal --font-size 8 --godot`.
  Ambos dan tema de Godot (`_tema.tres`), CSS en web o bordes 9-slice en Unity. Revisa `contraste_texto` (≥ 4.5). Las guías de diseño de interfaz (HUD, foco con mando, zonas seguras) están en la skill `game-ui-ux` de awesome-gamedev-agent-skills.
- **Fuentes**: `sparkloom font <ttf> --size 8` → fuente bitmap nítida (BMFont) con tildes, ñ, ¿ y ¡. Usa fuentes con licencia OFL.
- **Animar sin rig** (2D): `sparkloom anim sprite.png --anims respirar saltitos golpe muerte --godot` (también flotar, girar, latir, temblar).
- **Variantes de color**: `sparkloom recolor enemigo.png --n 3` (élite, veneno, hielo...).

## PixelLab (pago) y limpieza de pixel art de fuera

Para personajes principales en pixel art (regla de `sparkloom` §1c):
- Saldo: `sparkloom pixellab saldo`. Gasto: la orden se para sin `--si`; pregunta antes.
- Personaje (lo normal): `sparkloom pixellab personaje --prompt "..." --lado 64` crea las 8 direcciones con el modelo v3 (~2 generaciones) y lo guarda en PixelLab para animarlo. `--modo pro` (10-25 generaciones) solo para protagonistas: más limpio y fiel al texto. Probado: los dos son muy superiores a `imagen`/`rotar` (API v1, que inventa diseños).
- Animación: `sparkloom pixellab animar --referencia <personaje>_south.png --accion-texto "walking forward" --fotogramas 8 --limpiar --lado 64` (lee el personaje del `.pixellab.json`; `--direcciones todas`, `--plantilla walking|running|punch...`, `--modo-animacion pixminimax` hasta 40 fotogramas). Los fotogramas salen en un lienzo mayor: pásalos siempre por `--limpiar --lado`.
- Imagen suelta (objetos, no personajes): `sparkloom pixellab imagen --prompt "..." --ancho 64 --alto 64 --paleta <paleta del juego>`.
- Personajes por direcciones (API v2): `sparkloom pixellab v2 --endpoint create-character-with-8-directions --cuerpo params.json`
- Añade `--limpiar --lado 64 --normales` para dejarlo listo para el motor.

### PixelLab por su MCP (todo lo que no es personaje)

El proyecto conecta el servidor MCP oficial de PixelLab (`.mcp.json`, clave en `PIXELLAB_API_KEY`); sus herramientas
salen como `mcp__pixellab__*`. Úsalo para lo que `sparkloom pixellab` no cubre. Antes de una tanda:
`sparkloom pixellab saldo` (o `get_balance`) y pregunta al usuario el gasto si pasa de ~20 generaciones; al acabar,
vuelve a mirar el saldo y apunta lo gastado con `sparkloom gastos` (lo que va por MCP no se apunta solo).

| Asset | Herramienta | Notas |
|---|---|---|
| Animal | `create_character` con `body_type="quadruped"` y `template` | bear, cat, dog, horse, lion |
| Sprite propio → 8 direcciones | `create_character` v3 + `reference_image_url` | la referencia **mirando a cámara (sur)** o se etiquetan mal |
| Terreno cenital | `create_topdown_tileset` | dos terrenos por juego; encadena con `lower_base_tile_id` |
| Plataformas | `create_sidescroller_tileset` | encadenar otra superficie sobre el mismo cuerpo pide `mode="pro"` |
| Isométrico | `create_isometric_tile` | `thin tile` / `thick tile` / `block` |
| Objeto, una vista | `create_map_object` | transparente hasta 200×200; `background_image` para que case con el mapa |
| Objeto que gira | `create_8_direction_object` | 10–25 generaciones; `style_object_id` para una familia |
| Panel o marco de UI | `create_ui_asset` | ~10 generaciones; `palette` / `style_image_base64` |
| Mapa o sala entera | `create_map`, `create_room` | luego `place_map_object` y `view_map` |
| Fuente | `create_font` | |
| Retrato que habla | `create_portrait_character`, `create_talking_gif` | con las voces de ElevenLabs |
| Hechizo, golpe, explosión | `vfx_workbench` | gratis: tú haces de artista |
| Retoque exacto | `pixelart_workbench`, `reduce_colors`, `correct_pixelart` | gratis |
| Convertir una imagen | `image_to_pixelart`, `unzoom_image` | |

Las dudas de la herramienta: `search_help`, `search_knowledge`. Todo es asíncrono: lanza, espera con `wait_for_jobs`
(gratis, sin sondear) y baja con `get_*`. Si una animación llega solo en algunas direcciones, completa el resto con el
mismo `animation_group_id` y el mismo `animation_name`.

Plantillas de animación humanoide (1 generación por dirección, más barato que el texto libre): `breathing-idle`,
`walking-6-frames`, `walking-8-frames`, `running-6-frames`, `running-8-frames`, `jumping-1`, `two-footed-jump`,
`lead-jab`, `cross-punch`, `high-kick`, `fireball`, `throw-object`, `taking-punch` (= daño), `falling-back-death`,
`getting-up`, `running-slide` (= dash), `crouching`, `picking-up`. No existen `hurt`, `dashing`, `casting`,
`shooting`: usa la más cercana. Los cuadrúpedos tienen otras (`get_character` las lista).

Coherencia entre assets:
- Una sola vista para personajes, objetos y tilesets. Los tilesets cenitales estándar siempre salen en
  `high top-down`; si los personajes son `low top-down`, usa tilesets `mode="pro"` con `view="low top-down"`.
- Un solo tamaño de sprite. Las animaciones agrandan el lienzo (un personaje de 96 px anima a ~132): las colisiones
  se miden en el fotograma de reposo, y todo pasa por `sparkloom limpiar --lado`.
- Primero el personaje ancla y el resto a juego con él (`style_character_id` en pro, `style_image` en pro_flash,
  `style_object_id`, `style_image_base64`). La paleta solo la aceptan los modos pro y las herramientas sin modo estándar.
- Ahorro: tilesets estándar y plantillas mientras se prototipa; pro solo en la pasada final de lo que más se ve. Anima
  solo las direcciones que usa el juego (plataformas: `east` y espejo en el motor).
(Tabla y reglas adaptadas de PixelStrata, Apache-2.0, y de la documentación de PixelLab.)

`sparkloom limpiar <pngs|carpetas> --lado 64 --colores 24 [--paleta X] [--contorno] [--normales] [--aseprite]`:
paleta común, fuera huérfanos, misma caja para todos los fotogramas (conserva el bote, quita el baile),
hoja + SpriteFrames de Godot, normales por fotograma para luces 2D y `.aseprite` con etiquetas.
Úsalo también con lo que salga de Retro Diffusion.

Normales de cualquier sprite o tile: `sparkloom normales <png|carpeta> [--repetible] [--godot res://ruta]`
y vista previa: `sparkloom vista-material tile.png`.
