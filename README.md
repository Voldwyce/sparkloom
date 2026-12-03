# Forja

Fábrica local de assets para juegos en Godot 4: **modelos 3D** (objetos, armas, vehículos, edificios, personajes, criaturas) y **pixel art** (sprites, iconos, tilesets, cartas), sin créditos ni nube, pensada para usarla con Claude Code.

```
3D:     texto ─Z-Image─► concepto (+ vistas) ─TRELLIS.2─► malla ─Blender─► GLB + colisiones + .tscn ─► Godot
        personaje ─Make-It-Animatable─► rig Mixamo ─► + tus animaciones      criatura ─UniRig─► rig
Pixel:  texto ─Z-Image / SDXL / FLUX─► Forja ─► pixel art real (cuadrícula, paleta, contorno)
        modelo 3D ─Blender─► 4/8 direcciones (+ iso, + normal maps) ─► spritesheet ─Aseprite─► Godot
        tilesets autotile 47 · iconos con marco · barajas completas
Niveles: kits modulares a rejilla ─► MeshLibrary para GridMap · materiales PBR repetibles · shader PSX
Lotes:  lista .toml ─► todo de noche ─► revisión desde el móvil por la mañana
Estilo: assets aprobados ─► LoRA propio del juego (ai-toolkit, local) ─► todo sale con tu estilo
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

## Instalación (Windows)

1. Compra e instala lo de [COMPRAS.md](COMPRAS.md) (~172 €).
2. `.\scripts\setup.ps1`
3. Exporta los workflows de ComfyUI: [workflows/README.md](workflows/README.md).
4. Ajusta `forja.toml` y los perfiles de `profiles/` (ruta de cada proyecto de Godot).
5. `.venv\Scripts\python -m forja doctor`
6. `.venv\Scripts\python -m forja --profile <juego> selftest` → prueba de punta a punta; arregla lo que marque y abre `assets/forja/_demo/forja_demo.tscn` en Godot (F6).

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

# Niveles y materiales
python -m forja --profile terror-psx kit "abandoned wooden house" --grid 2 --height 3 --godot
python -m forja --profile terror-psx material "dirty cracked bathroom tiles" --godot

# Iterar y referencias
python -m forja refine out/terror-psx/vecino/concept/concept_01.png "same man but with a hood"
python -m forja --profile terror-psx make3d "nurse" --kind character --ref foto.png --auto

# Catálogo, retoques y comprobación
python -m forja find chair silla
python -m forja --profile colonia-scifi reuse terror-psx/silla-madera --reprocess --godot
python -m forja fix-texture out/terror-psx/hacha/hacha.glb --view 34 --box 0.4 0.3 0.6 0.5
python -m forja --profile terror-psx demo
python -m forja --profile terror-psx selftest

# Lotes, revisión y estilo
python -m forja --profile terror-psx batch lotes/ejemplo.toml
python -m forja --profile terror-psx review              # abre la URL en el móvil
python -m forja --profile terror-psx review --pending
python -m forja --profile terror-psx train-style --run   # cuando tengas 15+ aprobados
```

## Shader PSX en Godot

Con `[godot] psx = true` en el perfil, cada modelo que instales lleva un material PSX: vértices que tiemblan, texturas afines, iluminación por vértice, 5 bits de color con dithering. Para el look completo añade el post-proceso: *CanvasLayer > ColorRect (Full Rect)* con un ShaderMaterial de `assets/forja/_psx/psx_post.gdshader` (240p simulados). Para personajes animados u otros GLB: script de importación `_psx/forja_psx_import.gd`.

## LoRA de estilo por juego

Cuando un juego tenga 15 o más assets aprobados en `review`, `train-style` prepara el dataset (imágenes + descripción) y la configuración de **ai-toolkit** partiendo del ejemplo que trae tu instalación para Z-Image (no se inventa parámetros), y con `--run` lo entrena en tu GPU (1-2 h). Luego pones el LoRA en el perfil y todo lo que generes para ese juego sale con su estilo.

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
godot_files/        shaders PSX y script de MeshLibrary que Forja copia a tu proyecto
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
