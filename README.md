# Forja

Fábrica local de assets para juegos en Godot 4: **modelos 3D** (objetos, armas, vehículos, edificios, personajes, criaturas) y **pixel art** (sprites, iconos, tilesets, cartas), sin créditos ni nube, pensada para usarla con Claude Code.

```
3D:     texto ─Z-Image─► concepto (+ vistas) ─TRELLIS.2─► malla ─Blender─► GLB + colisiones + .tscn ─► Godot
        personaje ─Make-It-Animatable─► rig Mixamo ─► + tus animaciones      criatura ─UniRig─► rig
Pixel:  texto ─Z-Image / SDXL / FLUX─► Forja ─► pixel art real (cuadrícula, paleta, contorno)
        modelo 3D ─Blender─► 4/8 direcciones (+ iso, + normal maps) ─► spritesheet ─Aseprite─► Godot
        tilesets autotile 47 · iconos con marco · barajas completas
Lotes:  lista .toml ─► todo de noche ─► informe por la mañana
```

## Qué resuelve

| Problema | Qué hace Forja |
|---|---|
| Mallas sucias, escala aleatoria | Limpieza, escala real en metros, origen en la base |
| Topología caótica | Decimate, vóxel + QuadriFlow o Quad Remesher en vivo |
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

## Instalación (Windows)

1. Compra e instala lo de [COMPRAS.md](COMPRAS.md) (~172 €).
2. `.\scripts\setup.ps1`
3. Exporta los workflows de ComfyUI: [workflows/README.md](workflows/README.md).
4. Ajusta `forja.toml` y los perfiles de `profiles/` (ruta de cada proyecto de Godot).
5. `.venv\Scripts\python -m forja doctor`

O abre Claude Code en la carpeta y dile *"configura forja"*.

## Uso con Claude Code

Abre Claude Code aquí y pide:
- *"Para el juego de terror: un hacha de bombero, una furgoneta vieja y una caseta abandonada"*
- *"Un vecino con chubasquero, riggeado y con animaciones"*
- *"Iconos de 24 px de llave, pilas y botiquín"*
- *"Un tileset de baldosas sucias sobre hormigón"*
- *"La baraja española completa para el roguelike de cartas"*
- *"Déjame generando esta lista esta noche"*

La skill `forja` entiende la petición, te pregunta con opciones solo lo que falta (juego, tipo, tamaño, extras) y pasa a `forja-3d`, `forja-pixel` o `forja-lote`, que generan variantes, las revisan mirando las imágenes, iteran y te enseñan el resultado.

## Uso a mano

```bash
# 3D
python -m forja --profile terror-psx make3d "rusty fire axe" --kind weapon --auto --godot
python -m forja --profile terror-psx make3d "old delivery van" --kind vehicle --height 2.2 --auto \
    --part-names carroceria rueda_1 rueda_2 rueda_3 rueda_4
python -m forja --profile terror-psx make3d "man in a raincoat" --kind character --auto --views --rig --godot

# Pixel art
python -m forja --profile terror-psx pixel "pale ghost girl" --view side
python -m forja --profile terror-psx icons "rusty key" "AA batteries" "first aid kit"
python -m forja --profile terror-psx tileset "cracked floor tiles" --on "wet concrete" --tile 16
python -m forja --profile cartas-baraja cards --generate
python -m forja --profile colonia-scifi sprites3d out/colonia-scifi/hangar/hangar.glb --iso --dirs 4
python -m forja --profile roguelike-2dhd sprites3d out/roguelike-2dhd/heroe/heroe_animated.glb --normals

# Lotes
python -m forja --profile terror-psx batch lotes/ejemplo.toml
```

`python -m forja <comando> --help` para todas las opciones.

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
2. Ponlas en una carpeta y apúntala en `forja.toml > [animations] library`.

Cada personaje nuevo recibe todas esas animaciones automáticamente.

## En Godot

- Modelos: `assets/forja/models/<n>/<n>.glb` + `<n>.tscn`. Colisiones creadas al importar (`-convcolonly`, `-colonly`).
- Sprites: PNG + `SpriteFrames` `.tres`; con normales, `_sheet_material.tres` para el AnimatedSprite2D.
- Tilesets: PNG + `TileSet` `.tres` con el terreno configurado.
- Pixel art: *Project Settings > Rendering > Textures > Default Texture Filter = Nearest*.

## Estructura

```
forja/              CLI y lógica (ComfyUI, pixel art, tilesets, cartas, lotes, Godot)
blender_scripts/    se ejecutan dentro de Blender (malla, piezas, colisiones, sprites, normales, animaciones)
aseprite_scripts/   Lua para Aseprite en modo batch
profiles/           un perfil por juego (personales; _ejemplo.toml de plantilla)
lotes/              listas de assets para generar en lote (las tuyas no se suben a git)
workflows/          tus workflows de ComfyUI exportados en formato API
palettes/           paletas .hex (añade las de lospec.com)
.claude/skills/     skills de Claude Code
.mcp.json           servidores MCP de Blender y Aseprite
tests/              python -m pytest -q
out/                resultados (no se sube a git)
```

## Licencias de los modelos

- TRELLIS.2: MIT. Z-Image Turbo y FLUX.2 klein 4B: Apache 2.0. Make-It-Animatable: Apache 2.0.
- UniRig y las LoRAs: revisa la licencia de cada uno antes de vender un juego.
- Hunyuan3D: **no** se usa (su licencia excluye la UE). FLUX.2 klein 9B y FLUX.2 dev: no comerciales.
