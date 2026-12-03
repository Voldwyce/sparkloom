# Forja

Fábrica local de assets para juegos en Godot 4: **modelos 3D** y **pixel art**, sin créditos ni nube, pensada para usarla con Claude Code.

```
3D:        texto ─Z-Image─► concepto ─TRELLIS.2─► malla ─Blender─► GLB limpio ─► Godot
Personaje: GLB limpio ─Make-It-Animatable─► rig Mixamo ─Blender─► + tus animaciones ─► Godot
Pixel:     texto ─Z-Image / FLUX / SDXL / Retro Diffusion─► Forja ─► pixel art real
           personaje animado ─Blender─► 8 direcciones ─Forja─► spritesheet ─Aseprite─► Godot
```

## Qué resuelve frente a "solo generar"

| Problema de la IA | Qué hace Forja |
|---|---|
| Mallas con basura flotante y escala aleatoria | Limpieza, escala a metros reales, origen en la base |
| Topología densa y caótica | Decimate, vóxel + QuadriFlow, o Quad Remesher en vivo |
| Texturas pegadas a la malla densa | UVs nuevas y bake de color y normales a la malla ligera |
| Estética PS1 | Preset `psx`: pocos polígonos, textura pequeña con filtrado nearest |
| "Pixel art" falso (píxeles irregulares, 300 colores) | Detecta la cuadrícula, reduce a píxel real, paleta en OKLab, limpia sueltos, contorno |
| Animaciones 2D incoherentes | Render 3D en 8 direcciones con paleta común a todos los frames |
| Revisión a ciegas | Hojas de contacto y vista de alambre para que Claude (y tú) revisen |
| Riggear a mano | Rig automático con esqueleto Mixamo, sin marcadores |
| Animar a mano | Aplica tu biblioteca de animaciones Mixamo de golpe |
| Retoques de pixel art | Claude retoca en Aseprite vía MCP y lo devuelve a spritesheet |
| ¿Qué modelo de pixel art es mejor? | Genera con todos y los compara en una sola hoja |

## Instalación (Windows)

1. Compra e instala lo de [COMPRAS.md](COMPRAS.md).
2. `.\scripts\setup.ps1`
3. Exporta los tres workflows de ComfyUI siguiendo [workflows/README.md](workflows/README.md).
4. Ajusta `forja.toml` (rutas de Blender, ComfyUI y tu proyecto de Godot).
5. `.venv\Scripts\python -m forja doctor`

O abre Claude Code en la carpeta y dile: *"configura forja"* (usa la skill `forja-setup`).

## Uso con Claude Code

Abre Claude Code en esta carpeta y pide lo que quieras:

- *"Hazme un barril oxidado estilo PSX de 0,9 m para el juego de terror"*
- *"Un personaje enfermera para riggear, 1,70 m"*
- *"Sprites de 32 px de un pícaro con daga, paleta sweetie16"*
- *"Convierte este modelo animado en sprites de 8 direcciones"*

Claude sigue las skills de `.claude/skills/`: genera variantes, las revisa mirando las imágenes, itera y te enseña el resultado.

## Uso a mano

```bash
python -m forja concept "rusty oil barrel" --style psx --n 4 --name barril
python -m forja model3d out/barril/concept/concept_01.png --name barril --n 2
python -m forja process out/barril/raw/raw_00.glb --preset psx --height 0.9 --name barril
python -m forja godot out/barril/barril.glb

python -m forja pixel "hooded rogue with dagger" --size 32 --palette sweetie16 --n 8
python -m forja pixelize mis_imagenes/*.png --size 48 --colors 12
python -m forja sprites3d out/heroe/heroe_anim.glb --dirs 8 --size 48 --elev 30
python -m forja sheet carpeta_frames --fps 10

python -m forja character out/heroe/raw/raw_00.glb --height 1.75 --name heroe   # limpia + rig + animaciones
python -m forja rig out/heroe/heroe.glb
python -m forja animate out/heroe/rig/heroe_rig.fbx --anims C:/mixamo
python -m forja aseprite out/heroe/frames                    # frames -> .aseprite con etiquetas
python -m forja aseprite out/heroe/frames.aseprite --sheet   # y de vuelta a spritesheet + .tres
```

## Biblioteca de animaciones (una vez)

1. Entra en mixamo.com (cuenta gratis de Adobe) y sube cualquier humanoide, o usa uno suyo.
2. Descarga las animaciones que necesites: **FBX Binary, Without Skin, 30 fps**. Para caminar o correr marca **In Place**.
   Para un juego de terror suelen bastar: idle, walk, run, crouch walk, look around, hit reaction, death, pick up, open door.
3. Ponlas todas en una carpeta y apúntala en `forja.toml > [animations] library`.

Cada personaje que hagas recibe todas esas animaciones automáticamente.

`python -m forja <comando> --help` para todas las opciones.

### Presets 3D

| Preset | Triángulos | Textura | Retopo | Uso |
|---|---|---|---|---|
| `prop` | 3.000 | 1024 + normal | decimate | escenario |
| `hero` | 15.000 | 2048 + normal | decimate | objetos que se ven de cerca |
| `character` | 8.000 | 2048 + normal | QuadriFlow (quads) | personajes para riggear |
| `psx` | 500 | 128 nearest | vóxel + decimate | terror PS1 |
| `psx_character` | 1.200 | 256 nearest | QuadriFlow | personajes PS1 |

Todo se puede ajustar con `--tris`, `--tex`, `--retopo`, `--height`.

## Estructura

```
forja/              CLI y lógica (ComfyUI, pixel art, spritesheets)
blender_scripts/    se ejecutan dentro de Blender (malla, sprites, animaciones, Quad Remesher en vivo)
aseprite_scripts/   Lua para Aseprite en modo batch (empaquetar/desempaquetar animaciones)
.mcp.json           servidores MCP de Blender y Aseprite para Claude Code
workflows/          tus workflows de ComfyUI exportados en formato API
palettes/           paletas .hex (añade las de lospec.com)
.claude/skills/     skills de Claude Code: forja-3d, forja-pixel, forja-setup
tests/              python -m pytest -q
out/                resultados (no se sube a git)
```

## Licencias de los modelos

- TRELLIS.2: MIT. Z-Image Turbo y FLUX.2 klein 4B: Apache 2.0. Make-It-Animatable: Apache 2.0.
- Hunyuan3D: **no** se usa; su licencia excluye la Unión Europea.
- FLUX.2 klein 9B y FLUX.2 dev: no comerciales, no los uses.
- LoRAs: revisa la licencia de cada una antes de vender un juego.
- Retro Diffusion: lo que generes es tuyo; el modelo solo si lo compras.
