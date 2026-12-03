---
name: forja-pixel
description: Crea pixel art real para juegos en local (sprites, iconos, tiles y animaciones), con FLUX + LoRA o renderizando modelos 3D, y lo limpia a cuadrícula y paleta reales. Úsala cuando el usuario pida sprites, pixel art, iconos, tiles o animaciones 2D.
---

# Forja Pixel: pixel art de verdad, no "estilo pixel"

La IA genera imágenes que *parecen* pixel art pero tienen píxeles de tamaños distintos, colores de más y bordes difusos. Forja siempre las pasa a **cuadrícula real + paleta limitada + contorno limpio**. Todo con `python -m forja`.

## Elige la ruta

| Necesita | Ruta |
|---|---|
| Sprite suelto, icono, objeto, retrato | **A. Texto -> pixel** |
| Personaje animado en 4/8 direcciones, coherente entre frames | **B. 3D -> sprites** |
| Ya tiene imágenes (Retro Diffusion, dibujos, capturas) | **C. Pixelizar** |
| Tiles de suelo/pared | A con `--view tile`, y revisión a mano en Aseprite |

Pregunta una sola vez, si no lo sabes: **tamaño final** (16, 32, 48, 64 px) y **paleta** (libre con N colores, o `pico8`, `sweetie16`, `gameboy`, o un .hex de lospec.com). Para un mismo juego, usa siempre la misma paleta.

## A. Texto -> pixel

```
python -m forja pixel "hooded rogue with a dagger" --view side --style 16bit --size 32 --palette sweetie16 --n 8
```

- Descripción en inglés, un solo sujeto.
- Abre `px/_contact.png` con Read. Elige por: silueta legible a tamaño real, sin píxeles sueltos raros, proporciones correctas y fiel a lo pedido.
- Si el tamaño detectado no cuadra (`cell_detected` en el JSON), repite con `pixelize --cell N` o cambia `--size`.
- Entrega `px/<n>.png` (tamaño real) y `px/x8/<n>.png` (para verlo).

## B. 3D -> sprites (animaciones coherentes)

1. Modelo con `forja-3d` (preset `character` o `psx_character`), riggeado y animado por el usuario (AccuRIG/Mixamo o Auto-Rig Pro), exportado a GLB o FBX con sus acciones.
2. Render y pixelado con paleta común a todos los frames:
```
python -m forja sprites3d out/heroe/heroe_anim.glb --dirs 8 --size 48 --elev 30 --palette sweetie16 --fps 10
```
- `--elev 0` vista lateral (plataformas), `30` vista 3/4 (RPG), `90` cenital.
- `--lit` si quiere volumen; por defecto la luz es plana (más pixel art).
3. Revisa `<nombre>_sheet_x4.png`: que no tiemble entre frames, que se lean brazos y piernas y que todas las direcciones tengan el mismo tamaño.
4. Salen `<nombre>_sheet.png`, `.json` y `.tres` (SpriteFrames de Godot 4, una animación por acción y dirección, como `walk_se`).

## C. Pixelizar imágenes existentes

```
python -m forja pixelize ruta/*.png --size 32 --colors 12 --outline 141018
```
`--outline none` para no añadir contorno. `--canvas 32` para encajar en un lienzo fijo (anclado abajo).

## Acabado

- La IA no sustituye el repaso: dile al usuario qué conviene retocar en Aseprite (ojos, manos, 2 o 3 píxeles de brillo). Sé concreto.
- Retro Diffusion (dentro de Aseprite) da los mejores sprites locales: si el usuario lo usa, pasa luego sus resultados por la ruta C para unificar paleta y contorno con el resto del juego.

## A Godot

```
python -m forja godot out/heroe/heroe_sheet.png
```
Copia el PNG y el `.tres` con la ruta `res://` corregida. Recuérdale una vez: *Project Settings > Rendering > Textures > Default Texture Filter = Nearest*.

## Reglas

- Respuestas cortas en español, con la imagen de revisión.
- No subas `--colors` por encima de 32: deja de parecer pixel art.
- Nunca entregues una imagen sin pasar por Forja: tiene que ser pixel art real.
