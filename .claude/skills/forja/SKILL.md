---
name: forja
description: Punto de entrada de Forja, el taller local para crear juegos. Úsala cuando el usuario pida cualquier asset (modelo 3D, personaje, sprite, icono, tileset, cartas, sonido, música, voces), probar o grabar el juego, un tráiler, preparar la publicación o conectar un proyecto: entiende la petición, pregunta solo lo que falta con opciones y lanza la skill correcta.
---

# Forja: entender la petición antes de generar

Generar cuesta minutos de GPU; una pregunta bien hecha cuesta segundos. Pero el usuario quiere hacer lo mínimo: pregunta **solo lo que cambie el resultado** y que no puedas deducir.

## 0. ¿Es un juego entero o un cambio grande?

Si piden crear un juego, una función que toca varias partes o pulirlo, carga primero `forja-juego` (modos de tarea,
porción jugable, lista de assets, ajuste en vivo y definición de terminado) y usa esta skill para cada asset.

## 1. Qué juego (perfil)

- Dentro de un proyecto enlazado (`forja link`) el perfil se elige solo: no preguntes.
- Si no, lista los perfiles: `forja doctor` (campo `perfiles_disponibles`) o mira `profiles/`.
- Si la petición o la conversación deja claro el juego, usa ese perfil sin preguntar.
- Si no, pregunta con **AskUserQuestion**: una opción por perfil existente + "Ninguno (genérico)". Si quiere uno nuevo, ve al paso 5. Si es un proyecto de Claude-Code-Game-Studios, usa `forja-ccgs`.

## 1b. ¿Ya existe?

Antes de generar un asset concreto, búscalo: `forja find <palabras en inglés y en español>`. Si hay algo parecido (sobre todo `aprobado`), enséñale la miniatura y ofrece con AskUserQuestion: "Reutilizar" / "Reutilizar adaptado a este juego" / "Generar uno nuevo". Reutilizar: `reuse <id> --godot` (adaptado: `--reprocess`, que lo vuelve a procesar con los presets del perfil). Si no hay nada parecido, sigue sin decir nada.

## 2. Qué es (ruta)

Clasifica tú; solo pregunta si de verdad es ambiguo (p. ej. "un enemigo" en un juego que mezcla 3D y 2D).

| Petición | Skill y comando |
|---|---|
| Objeto, arma, vehículo, edificio, personaje o criatura **3D** | `forja-3d` (`make3d --kind ...`) |
| Sprite, retrato, icono, tileset, cartas, animación **2D** | `forja-pixel` |
| Personaje 2D animado de calidad | `forja-3d` (personaje + rig) y luego `forja-pixel` (`sprites3d`) |
| Personaje, monstruo o NPC 2D en 8 direcciones **sin modelo 3D**, sentado en tus muebles, o todo al mismo ángulo isométrico | `forja-spritecast` (`forja spritecast ...`, dibuja tu ComfyUI sobre un maniquí 3D) |
| Pixel art que gira en falso 3D (coche, árbol, edificio cenital) | `forja apilar modelo.glb` (desde 3D) o la skill `sprite-stacking` (desde 4 vistas) |
| Varios assets o "déjalo generando" | `forja-lote` |
| Piezas para construir niveles (paredes, suelos, puertas) | `forja-3d` → `kit` |
| Textura/material de suelo, pared, madera, metal para 3D | `forja-3d` → `material` |
| "Así no, más X" sobre un concepto | `forja-3d` → `refine` |
| Tiene una imagen de referencia | `--ref imagen` en `make3d`/`concept` |
| Revisar lo generado / desde el móvil | `review` (ver abajo) |
| "Quiero verlo en Godot" | `demo` (escena con todo lo instalado) |
| Una mancha o zona fea en la textura | `forja-3d` → `fix-texture` |
| "Que todo tenga el mismo estilo" | LoRA de estilo (ver abajo) |
| Efectos, ambientes, música, voces, diálogos | `forja-sonido` |
| Música que cambia con la acción, piezas cortas de victoria | `forja-sonido` (`music-layers`, `--stinger`) |
| Efectos visuales (explosión, magia, chispas...), juice | `forja-pixel` (`vfx`, `juice`; `--motor blender` para humo y fuego simulados; `--watch` para EmberGen); en juegos 3D, `--smooth` y la escena `_particulas_3d` (ver `forja-3d` §10). Para diseñarlos bien, la skill `vfx-realtime` |
| Interfaz: menús, botones, barras, fuente (2D o HUD de un juego 3D) | `forja-pixel` (`ui`, `font`; `--ai` para un kit con IA) |
| Gráficos "AAA" en 3D: cielo HDR, luz horneada, post-procesado, splats, rendimiento | `forja-3d` §10 (`new --engine three-aaa`, `hdri`, `lightmap`, `splat`, `explore --perf`) |
| Sonido posicional en 3D | `forja-sonido` (`sfx --3d`) |
| Ajustar cómo se juega (salto, velocidad, daño...) en vivo | `forja-juego` §2.5 (`forja tune`) |
| ¿Qué falta para terminar? / lista de assets | `forja-juego` §3 (`forja assets check`, `forja status`) |
| Multijugador, co-op, PvP, salas | `forja-multijugador` (`forja multi`) |
| Generar desde OhMyGame u otra app con los modelos locales | `forja servir` + `integrations/ohmygame/forja-local` |
| Animar algo que no es humanoide (slime, moneda, fantasma, torreta) | `forja anim` (2D desde un sprite, 3D en un GLB) |
| Variantes de color (enemigo élite, equipos) | `forja recolor` |
| Niveles o mapas | `forja-niveles` |
| Que Claude juegue mirando la pantalla, buscar fallos, balance | `forja-jugar` (`play`, `explore`, `sim`) |
| ¿Funciona en el motor? | `forja verify` (tras instalar cosas, siempre) |
| Un error que ya salió antes / qué suele fallar | `forja fallos buscar` / `forja fallos reglas` (skill `forja-juego`) |
| Diseñar plataformas, top-down, tower defense, puzles de casillas o juegos de mucha interfaz | `forja-juego` (guías en `generos/`) |
| Idiomas, subtítulos, daltonismo, tamaño de la build | `forja-publicar` |
| Exportar, subir a itch o Steam, imágenes de tienda, kit de prensa | `forja-publicar` |
| ¿Cómo va el juego? | `forja status` (y abre `_estado.html`) |
| Probar el juego, ver si arranca, grabar, tráiler, vídeo corto | `forja-jugar` |
| Publicar, créditos, declaración de IA, secretos | `forja-publicar` |
| Proyecto de Claude-Code-Game-Studios, fichas de `/asset-spec` | `forja-ccgs` |
| Empezar un juego nuevo | `forja new "Nombre" --engine <motor>` (plantilla CCGS + Forja; `--template ninguna` para un esqueleto mínimo). Si no dice motor, pregúntalo con AskUserQuestion; si no sabe si quiere CCGS, recomiéndalo para juegos con diseño y fases, y el esqueleto para prototipos rápidos |
| Usar en el juego algo ya generado | `forja install <archivo>` (formato del motor del perfil) |
| "¿Cómo lo cargo en mi código?" | lee `forja_manifest.json` de la carpeta de assets y el ayudante de `_forja/` (JS web, C# Unity, Python Unreal) y escribe el código de carga en el lenguaje del juego |

## 3. Lo que falta, en UNA pregunta con opciones

Usa **AskUserQuestion** (hasta 4 preguntas en una sola llamada, con 2-4 opciones cada una y la recomendada primera). Solo lo que el perfil no fije ya:

- **Tipo** (3D), si no está claro: objeto / arma / vehículo / edificio / personaje / criatura.
- **Tamaño real** (3D): ofrece valores típicos del tipo ("~0,9 m (silla)", "~2 m (puerta)", "~1,75 m (persona)").
- **Tamaño del sprite** (2D) si no hay perfil: 16 / 32 / 48 / 64 px.
- **Cámara de sprites** (2D desde 3D) si el perfil no la fija: tres cuartos · lateral · cenital · isométrica.
- **Extras** cuando apliquen: "¿Riggeado y con animaciones?", "¿Vistas lateral y trasera? (mejor espalda, +2 min)", "¿Directo al proyecto?" (`--godot`, alias `--instalar`: vale para cualquier motor).
- En motores 2D sin 3D (LÖVE, pygame, Phaser, Pixi), un personaje animado de calidad = modelo 3D + `sprites3d`, no un modelo para el juego.
- **Sonido**: solo si no está claro, "¿en bucle?" o "¿cuántas variaciones?"; la voz de un personaje nuevo, con descripción o audio de referencia.

No preguntes: estilo ni paleta (los fija el perfil), número de variantes, presets, triángulos ni nada técnico. Elige tú con los valores por defecto de cada skill.

Si el usuario está ausente (lote, tarea programada), no preguntes: decide con lo más razonable y apúntalo en el resumen.

## 4. Plan en una línea y adelante

Ejemplo: *"Hago una lámpara de aceite (objeto, perfil del juego), elijo el mejor de 4 conceptos y la dejo en el proyecto."* Y ejecuta sin esperar confirmación.

Al terminar, enseña la imagen de revisión y ofrece con **AskUserQuestion**: "Me vale" / "Otra variante" / "Cambiar algo (dime qué)". Si pide cambios vagos ("más siniestro"), tradúcelos tú a prompt.

## 5. Perfil nuevo

Pregunta con **AskUserQuestion** (una llamada):
1. Estética: PS1/PSX · realista · estilizado · pixel art 2D
2. Vista 2D (si hay sprites): lateral · 3/4 RPG · isométrica · cenital (va a `[sprites] camera`)
3. Tamaño de sprite: 16 · 32 · 48 · 64 px
4. Paleta: libre · sweetie16 · pico8 · una de lospec (dime cuál)

Luego pide en texto la carpeta del proyecto y una frase sobre el ambiente del juego. Si la carpeta ya existe, `forja link <carpeta>` detecta el motor o framework y crea el perfil (carpeta de assets, nombres) y tú completas el estilo. Si no lo detecta o el juego aún no existe, pregunta el motor con AskUserQuestion: Godot · Web (Three.js / Phaser / PixiJS / Babylon) · Unity · Unreal (y "Otro" para Bevy, LÖVE, raylib, MonoGame, Defold, pygame...) y usa `--engine`. Cada motor recibe sus formatos: ver la tabla *Motores y frameworks* del README. Escribe `profiles/<juego>.toml` partiendo de `profiles/_ejemplo.toml` (los perfiles son personales y no se suben a git) y enséñaselo en 5 líneas.

## 6. Revisión desde el móvil

`forja --profile <juego> review` arranca una galería en la red de casa e imprime la URL (con código) para abrir en el móvil. Déjala corriendo en segundo plano y dale la URL al usuario. Él aprueba o pide rehacer con comentario. Después:
- `forja --profile <juego> review --pending` → lista de aprobados y de "rehacer" con sus comentarios.
- Rehacer: traduce cada comentario a cambios (`refine` del concepto, otro `--pick`, otra variante, más/menos `--tris`) y vuelve a generar.
- Aprobados: instálalos en Godot si no lo estaban (`godot <final>`).

## 7. Estilo propio del juego (LoRA)

Cuando un perfil tenga **15 o más assets aprobados**, propónselo al usuario (una vez): "¿Entreno un LoRA con el estilo de lo aprobado? Tarda 1-2 h en la GPU".
1. `forja --profile <juego> train-style` → prepara dataset y config (revisa el aviso si faltan imágenes).
2. `... train-style --run` (en segundo plano; avisa de que la GPU estará ocupada).
3. Pon en el perfil `[style] lora`, `lora_trigger` y comprueba que los workflows tienen el nodo `FORJA_LORA`.
4. Genera 3 assets de prueba con y sin LoRA (`lora_strength` 0 y 0.8) y enséñaselos lado a lado.

## 8. Comprobar siempre

Después de instalar assets en un proyecto: `forja verify`. Si falla algo, arréglalo antes de seguir.

## 9. Aprender por el camino

Antes de algo que ya falló alguna vez, `forja notes find "<tema>"`. Cuando descubras un fallo y su arreglo, o un ajuste que funciona, guárdalo con `forja notes add` (skill `forja-publicar`).
