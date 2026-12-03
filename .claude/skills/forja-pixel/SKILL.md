---
name: forja-pixel
description: Crea pixel art real para juegos en local (sprites, iconos, tiles y animaciones) con varios motores (Z-Image, FLUX, SDXL, Retro Diffusion) o renderizando modelos 3D, lo limpia a cuadrícula y paleta reales y lo retoca en Aseprite. Úsala cuando el usuario pida sprites, pixel art, iconos, tiles o animaciones 2D.
---

# Forja Pixel: pixel art de verdad, con lo mínimo de trabajo para el usuario

La IA genera imágenes que *parecen* pixel art. Forja siempre las convierte en **cuadrícula real + paleta limitada + contorno limpio**. El objetivo es que el usuario solo elija y apruebe: el resto lo haces tú.

## Elige la ruta

| Necesita | Ruta |
|---|---|
| Sprite suelto, icono, objeto, retrato | **A. Texto -> pixel (varios motores)** |
| Personaje animado en 4/8 direcciones, coherente entre frames | **B. 3D -> sprites** |
| Ya tiene imágenes | **C. Pixelizar** |
| Tiles | A con `--view tile` + revisión en Aseprite (paso D) |

Pregunta una sola vez, si no lo sabes, el **tamaño** (16, 32, 48, 64 px) y la **paleta** (`pico8`, `sweetie16`, `gameboy`, un .hex de lospec.com o N colores libres). Para un mismo juego, usa siempre la misma paleta.

## A. Texto -> pixel, con varios motores

```
python -m forja pixel "hooded rogue with a dagger" --view side --style 16bit --size 32 --palette sweetie16 --n 4
```
- Usa todos los motores exportados (`pixel_zimage`, `pixel_flux`, `pixel_sdxl`, `pixel_rd`). Cada archivo lleva el motor en el nombre (`zimage_00`, `flux_01`...).
- Abre `px/_contact.png` con Read y elige tú la mejor según: silueta legible a tamaño real, proporciones, sin píxeles raros y fiel a lo pedido. Enseña al usuario la elegida y, como mucho, una alternativa.
- Lleva la cuenta de qué motor gana más a menudo y díselo al usuario de vez en cuando: así sabrá si le compensa Retro Diffusion o algún motor sobra (`--engines` para limitar).
- Si la cuadrícula falla (`cell_detected` en el JSON), repite con `pixelize --cell N` o cambia `--size`.

## B. 3D -> sprites (animaciones coherentes)

1. Personaje con la skill `forja-3d` hasta el paso de animación (`forja character`), que da un GLB con todas las animaciones.
2. `python -m forja sprites3d out/heroe/heroe_animated.glb --dirs 8 --size 48 --elev 30 --palette sweetie16 --fps 10`
   - `--elev 0` lateral (plataformas), `30` 3/4 (RPG), `90` cenital. `--lit` si quiere volumen.
3. Revisa `<nombre>_sheet_x4.png`: que no tiemble, que se lean brazos y piernas y que todas las direcciones tengan el mismo tamaño.

## C. Pixelizar imágenes existentes

`python -m forja pixelize ruta/*.png --size 32 --colors 12` (`--outline none`, `--canvas 32`).

## D. Retoque final en Aseprite (lo haces tú, no el usuario)

1. Empaqueta: `python -m forja aseprite out/heroe/frames` → `frames.aseprite` con una etiqueta por animación.
2. Retoca con el MCP de Aseprite (`aseprite`, configurado en `.mcp.json`): ojos, manos, 2 o 3 píxeles de brillo, píxeles que bailan entre frames. Exporta vistas ampliadas para revisarte tú.
3. Vuelve: `python -m forja aseprite out/heroe/frames.aseprite --sheet` → frames, spritesheet y `.tres` nuevos.
4. El usuario solo tiene que abrir el `.aseprite` si quiere tocar algo él.

## A Godot

`python -m forja godot out/heroe/heroe_sheet.png` (copia PNG y `.tres` con la ruta `res://`). Recuérdale una vez: *Project Settings > Rendering > Textures > Default Texture Filter = Nearest*.

## Reglas

- Respuestas cortas en español, siempre con la imagen de revisión.
- No subas `--colors` por encima de 32.
- Nunca entregues una imagen sin pasar por Forja.
- No uses copias del modelo de Retro Diffusion de terceros; solo el que el usuario compre.
