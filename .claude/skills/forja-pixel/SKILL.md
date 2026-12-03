---
name: forja-pixel
description: Crea pixel art real para juegos en local (sprites, iconos con marco, tilesets con autotile, barajas de cartas, sprites isométricos y con normal maps) usando motores gratis (Z-Image, SDXL, FLUX) o renderizando modelos 3D, y lo retoca en Aseprite; lo entrega en el formato del motor del juego. Úsala cuando el usuario pida sprites, pixel art, iconos, tiles, cartas o animaciones 2D.
---

# Forja Pixel: pixel art de verdad, con lo mínimo de trabajo para el usuario

La IA genera imágenes que *parecen* pixel art. Forja siempre las convierte en **cuadrícula real + paleta limitada + contorno limpio**. Usa el **perfil del juego** (`--profile ...`): fija tamaño, paleta, colores, contorno y estilo, para que todo el juego case.

Si falta algo que el perfil no fija (tamaño, vista), pregúntalo con AskUserQuestion como indica la skill `forja`.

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
| Luces 2D (estilo 2D-HD) | `sprites3d ... --normals` |
| Imágenes que ya tiene | `pixelize ruta/*.png` |

## Texto -> pixel (varios motores)

`forja --profile <juego> pixel "hooded rogue with a dagger" --view side --n 4`
- Genera con todos los motores exportados (`zimage`, `zimage_alt`, `sdxl`, `flux`) y ordena por puntuación (`ranking`). Mira `px/_contact.png` con Read y elige por silueta legible, proporciones y fidelidad. La puntuación ayuda, pero tú decides.
- Lleva la cuenta de qué motor gana más y díselo al usuario de vez en cuando.
- Si el perfil tiene LoRA de estilo, se aplica solo (nodo `FORJA_LORA`): no hace falta tocar nada.

## Iconos

`forja --profile <juego> icons "rusty key" "two AA batteries" "first aid kit" --size 24`
Mismo marco y paleta para todos (`--no-plate` sin marco). Revisa `_iconos.png`.

## Tilesets (autotile 47 piezas)

`forja --profile <juego> tileset "dirty cracked white floor tiles" --on "dark wet concrete" --tile 16`
- Crea el PNG, un `TileSet` `.tres` de Godot con el terreno configurado (pintas con la herramienta Terrains y elige la pieza sola) y `_preview.png` con un mapa de prueba. **Mira el preview**: que no se vean costuras y que los bordes se lean. Si la textura no te gusta, `--image-a`/`--image-b` con otra imagen.

## Cartas

`forja --profile mi-juego cards --generate` (baraja española: 40 cartas + reverso; `--with-8-9` para 48; `--deck poker`).
- Genera lo que falte: 4 iconos de palo + sota, caballo y rey de cada palo. Las cartas numéricas se componen solas con los iconos, como en una baraja real.
- Revisa `cartas/baraja_preview.png`. Para rehacer una figura, borra `art/<palo>_<figura>.png` y repite, o mete una tuya en `art/`.

## 3D -> sprites (personajes, edificios, vehículos)

`forja --profile <juego> sprites3d out/<n>/<n>_animated.glb --dirs 8`
- `--camera` según el juego (si el perfil no lo fija en `[sprites] camera`):
  `tresquartos` (RPG/acción, por defecto) · `lateral` (plataformas, 2 direcciones) · `frontal` (retratos, combate por turnos) · `cenital` (top-down) · `iso` (pixel art 2:1) · `isoreal` (isométrica matemática) · `estrategia` (RTS) · `giro` (24 vistas para escaparates o selección de personaje).
- `--dirs` cambia las direcciones de la cámara; `--elev` fija el ángulo a mano.
- `--normals` crea también `<n>_sheet_n.png` + `<n>_sheet_material.tres`: asígnalo como material del AnimatedSprite2D y reacciona a las luces 2D.
- Revisa `<n>_sheet_x4.png` (y `_n_x4`): que no tiemble y todas las direcciones tengan el mismo tamaño.

## Retoque final en Aseprite (lo haces tú)

1. `forja aseprite out/<n>/frames` → `.aseprite` con una etiqueta por animación.
2. Retoca con el MCP `aseprite`: ojos, manos, brillos, píxeles que bailan entre frames. Revisa exportando ampliado.
3. `forja aseprite out/<n>/frames.aseprite --sheet` → vuelve a spritesheet + `.tres`.

## A Godot

`forja godot <archivo>` (`--kind icons|tilesets|cards` si no es un sprite). Copia el PNG con sus `.tres`, normales y material, con rutas `res://` corregidas. Recuérdale una vez: *Default Texture Filter = Nearest*.

## Reglas

- Siempre perfil si es para un juego. No subas `--colors` por encima de 32.
- Nunca entregues una imagen sin pasar por Forja.
- Solo motores gratis con uso comercial permitido.
- Para listas largas, usa la skill `forja-lote`.
