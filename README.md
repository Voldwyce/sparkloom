<div align="center">

# ✦ Sparkloom

**Tu estudio de assets de juego, en local y dirigido por Claude Code.**

Pides *"una espada oxidada, un cofre y una música de taberna"* y te llegan al motor modelos 3D limpios, pixel art de verdad, sonido en bucle y voces, ya probados en el juego.

[![CI](https://github.com/Voldwyce/sparkloom/actions/workflows/ci.yml/badge.svg)](https://github.com/Voldwyce/sparkloom/actions/workflows/ci.yml)
![Licencia MIT](https://img.shields.io/badge/licencia-MIT-green)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-d97757)
![109 comandos](https://img.shields.io/badge/comandos-109-orange)

</div>

---

## Por qué Sparkloom

Generar un modelo 3D con IA es fácil. Que salga **a escala, con buena topología, UVs, colisiones, pivotes y rig, y que cargue sin errores en tu motor**, no lo es. Lo mismo pasa con el "pixel art" que en realidad es un borrón, o con los bucles de música que hacen clic al repetirse.

Sparkloom junta los mejores modelos abiertos (ComfyUI, Blender, ffmpeg, Godot, Playwright) en una sola cadena y deja que Claude haga el trabajo pesado: **genera, revisa con sus propios ojos, elige la mejor variante, la retoca y la instala**. Tú solo apruebas.

- **Local y sin créditos.** Todo lo imprescindible es gratis y corre en tu GPU. Los servicios de pago son opcionales y nunca gastan sin tu permiso.
- **Licencias limpias.** Solo modelos con uso comercial permitido. Puedes vender lo que hagas.
- **Para cualquier motor.** Godot, web (Three.js, Phaser, PixiJS, Babylon…), Unity, Unreal, Bevy, LÖVE, raylib, MonoGame, Defold o pygame, cada uno en su formato.
- **Comprobado, no prometido.** Control de calidad con números, capturas para revisar y playtests automáticos antes de dar algo por bueno.

## Qué puede hacer

| | |
|---|---|
| 🧊 **3D** | De texto o imagen a GLB listo para el juego: concepto, vistas, malla (TRELLIS.2), limpieza, retopología a quads, bake de texturas, colisiones, piezas con pivote y rig automático con tus animaciones. Kits modulares, materiales PBR y shader PSX. |
| 👾 **Pixel art** | Cuadrícula real, paleta común y contorno. Sprites en 4 u 8 direcciones renderizados desde 3D (con normal maps), tilesets autotile de 47 piezas, iconos, barajas e interfaz con 9-slice. Retoque en Aseprite. |
| 🔊 **Sonido** | Efectos con variaciones, ambientes en bucle sin clic, música (ACE-Step) y capas adaptativas, voces con reparto fijo por personaje y sincronía de labios. |
| 🎮 **Jugar y probar** | El juego se juega solo con un guion y devuelve capturas y errores. Claude puede jugar mirando la pantalla, un explorador busca fallos solo y `sim` equilibra los números. |
| 🎬 **Vídeo** | Grabación de partidas, tráilers cortados al ritmo de la música (16:9 y 9:16), renders en Blender y motion graphics escritos como código. |
| 🗺️ **Niveles** | Mazmorras, cuevas e islas generadas y comprobadas: se pueden recorrer de principio a fin. Multijugador con Colyseus o la red de Godot. |
| 🚀 **Publicar** | Chequeo de claves, archivos, nombres y licencias; `CREDITOS.md`, borrador de declaración de IA de Steam, idiomas, accesibilidad, imágenes de tienda y subida a itch.io. |
| 🎨 **Tu estilo** | Entrena un LoRA con lo que ya has aprobado y todo lo nuevo sale con la identidad de tu juego. Revisión desde el móvil con Aprobar / Rehacer. |

## Cómo funciona

```
 tu petición ─► skill sparkloom ─► pregunta lo justo ─► genera variantes (ComfyUI)
                                                              │
     motor del juego ◄─ instala ◄─ retoca (Blender/Aseprite) ◄─ Claude revisa y elige
           │
           └─► playtest automático ─► capturas + errores ─► tú apruebas
```

```
3D:      texto ─Z-Image─► concepto ─TRELLIS.2─► malla ─Blender─► GLB + colisiones + rig ─► motor
Pixel:   texto ─Z-Image / SDXL / FLUX─► pixel art real   ·   modelo 3D ─► 8 direcciones ─► spritesheet
Sonido:  efectos · ambientes en bucle · música · voces ─► OGG/WAV + recursos del motor
Lotes:   lista .toml ─► se genera de noche ─► lo revisas desde el móvil por la mañana
```

## Empieza en 3 pasos

1. **Instala** (Windows): `.\scripts\setup.ps1`. En Linux o macOS: `python3 -m venv .venv && .venv/bin/pip install -e .`
   Lo que necesitas (todo gratis) está en [COMPRAS.md](COMPRAS.md); los workflows de ComfyUI, en [workflows/README.md](workflows/README.md).
2. **Comprueba**: `sparkloom doctor` y luego `sparkloom selftest`, que prueba cada pieza de punta a punta y te dice cómo arreglar lo que falle.
3. **Pide**: abre Claude Code en la carpeta y escribe lo que quieras.

O, más fácil todavía, abre Claude Code aquí y dile *"configura sparkloom"*.

## Pídelo como lo dirías

> *"Un guardia con armadura, riggeado y con animaciones"*
> *"Iconos de 24 px de llave, poción y mapa"*
> *"Un tileset de hierba sobre tierra"*
> *"Pasos sobre madera y una música tranquila de pueblo en bucle"*
> *"Que la tabernera tenga voz grave y diga estas tres frases"*
> *"Prueba que el juego arranca y que se puede saltar"*
> *"Hazme un tráiler de 30 s para TikTok"*
> *"Déjame generando esta lista esta noche"*

La skill `sparkloom` entiende la petición, pregunta con opciones solo lo que falta y pasa a la especialista: `sparkloom-3d`, `-pixel`, `-sonido`, `-jugar`, `-niveles`, `-render`, `-motion`, `-publicar`… (23 skills en total).

## Un juego nuevo, de la idea a la tienda

```bash
sparkloom new "Mi juego" --engine godot     # proyecto + plantilla + plugins + perfil
sparkloom make3d "rusty iron sword" --kind weapon --auto --godot
sparkloom tileset "lush grass" --on "dry dirt" --tile 16
sparkloom music "calm medieval village, lute and flute" --loop --godot
sparkloom playtest                          # el juego se prueba solo
sparkloom trailer --format 16x9 9x16        # tráiler al ritmo
sparkloom publish-check                     # ¿listo para subir?
```

`sparkloom new` parte de [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios) y activa las guías de [awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills); con `--engine unreal`, también el plugin oficial de Epic para controlar el editor por MCP.

## También como plugin

Úsalo dentro de cualquier proyecto de juego:

```
/plugin marketplace add <carpeta de Sparkloom>
/plugin install sparkloom@sparkloom
```

Luego pide *"conecta Sparkloom a este proyecto"*: detecta el motor, crea el perfil, saca la paleta del art bible e instala lo necesario para el playtest.

## Hecho con lo mejor que ya existe

Sparkloom no reinventa lo que funciona: lo integra, siempre con licencia que permite vender tu juego.

| Parte | Con qué |
|---|---|
| Imagen | Z-Image Turbo, FLUX.2 klein 4B, SDXL + LoRAs de pixel art |
| 3D | TRELLIS.2, Make-It-Animatable, UniRig, Blender, QRemeshify |
| Sonido | ACE-Step 1.5, MOSS-SoundEffect, Stable Audio, Kokoro, Qwen3-TTS, Chatterbox, Demucs, Rhubarb |
| Efectos y vídeo | spritefx, Wan 2.2, Mantaflow |
| Probar | Godot (autoload propio), Playwright |
| Diseño | Claude-Code-Game-Studios, awesome-gamedev-agent-skills, OpenGame |

Lista completa con versiones y licencias: [docs/TERCEROS.md](docs/TERCEROS.md).

## Documentación

- [docs/GUIA.md](docs/GUIA.md): guía detallada (motores, presets, uso a mano, Godot, estructura).
- [docs/COMANDOS.md](docs/COMANDOS.md): los 109 comandos, generados del propio programa.
- [docs/COMFYUI.md](docs/COMFYUI.md) y [workflows/README.md](workflows/README.md): modelos y workflows.
- [COMPRAS.md](COMPRAS.md): qué hace falta (spoiler: nada de pago).
- `sparkloom <comando> --help`: todas las opciones.

## Contribuir

Issues y pull requests bienvenidos. Código en Python 3.11+, sin dependencias pesadas (numpy, pillow, scipy). Pruebas: `python -m pytest -q`.

## Licencia

[MIT](LICENSE) © 2026 Voldwyce. Los archivos de terceros incluidos conservan su propia licencia, junto a ellos.
