---
name: sparkloom
description: Punto de entrada de Sparkloom, el taller multimedia local para crear juegos, renders y vídeos. Úsala cuando el usuario pida cualquier asset (modelo 3D, personaje, sprite, icono, tileset, cartas, sonido, música, voces), un render o una escena, probar o grabar el juego, un tráiler, preparar la publicación o conectar un proyecto: entiende la petición, pregunta solo lo que falta con opciones y lanza la skill correcta.
---

# Sparkloom: entender la petición antes de generar

Generar cuesta minutos de GPU; una pregunta bien hecha cuesta segundos. Pero el usuario quiere hacer lo mínimo: pregunta **solo lo que cambie el resultado** y que no puedas deducir.

## 0. ¿Es un juego entero o un cambio grande?

Si piden crear un juego, una función que toca varias partes o pulirlo, carga primero `sparkloom-juego` (modos de tarea,
porción jugable, lista de assets, ajuste en vivo y definición de terminado) y usa esta skill para cada asset.

Si el juego es **nuevo** o aún no tiene `docs/especificacion.md` ni `docs/plan-hito1.md`, carga antes
`sparkloom-arranque` (investigar juegos parecidos, decidir y planear). No se programa nada hasta que el usuario
apruebe el plan.

## 1. Qué juego (perfil)

- Dentro de un proyecto enlazado (`sparkloom link`) el perfil se elige solo: no preguntes.
- Si no, lista los perfiles: `sparkloom doctor` (campo `perfiles_disponibles`) o mira `profiles/`.
- Si la petición o la conversación deja claro el juego, usa ese perfil sin preguntar.
- Si no, pregunta con **AskUserQuestion**: una opción por perfil existente + "Ninguno (genérico)". Si quiere uno nuevo, ve al paso 5. Si es un proyecto de Claude-Code-Game-Studios, usa `sparkloom-ccgs`.

## 1b. ¿Ya existe?

Antes de generar un asset concreto, búscalo: `sparkloom find <palabras en inglés y en español>`. Si hay algo parecido (sobre todo `aprobado`), enséñale la miniatura y ofrece con AskUserQuestion: "Reutilizar" / "Reutilizar adaptado a este juego" / "Generar uno nuevo". Reutilizar: `reuse <id> --godot` (adaptado: `--reprocess`, que lo vuelve a procesar con los presets del perfil). Si no hay nada parecido, sigue sin decir nada.

## 1c. Buscar o crear, y con qué (local o de pago)

Regla general. Es una propuesta, no una decisión: di qué harías y por qué (y lo que cuesta, si es de pago) y deja que el usuario elija con AskUserQuestion. Lo que diga el usuario o `design/estilo.md` manda sobre esta regla.

**Siempre se crean (únicos):** protagonista, personajes, enemigos principales, jefes, el objeto clave y lo que identifica al juego.
- Importancia **alta** → propón de pago: 3D con Meshy (`sparkloom meshy imagen ...`), pixel art con PixelLab (`sparkloom pixellab ...`).
  Después siempre local: `process` (retopo/LOD), rig y animación locales, `limpiar` para el pixel art.
- Importancia **media/baja** (NPC secundario, enemigo común) → propón local primero; si no da la calidad, ofrece pago.

**Se buscan antes de crear (genéricos):** props, decorado, vegetación, rocas, muebles, armas genéricas, texturas, HDRI, efectos de sonido comunes.
1. Tu biblioteca: `sparkloom biblioteca buscar "<palabras>"` (y `sparkloom find` en el proyecto).
2. Bibliotecas gratis, todas a la vez y viendo las miniaturas:
   `sparkloom biblioteca web "<palabras en inglés>" --tipo modelo3d|textura|hdri|sonido --lamina`
   (Poly Haven y ambientCG CC0; Sketchfab solo CC0/CC-BY descargables; Poly Pizza CC0/CC-BY; Freesound CC0/CC-BY).
   Mira la lámina con Read y elige. Importa la mejor:
   `sparkloom biblioteca importar <id> --fuente polyhaven|ambientcg|sketchfab|polypizza|freesound`, y ponla en el juego con
   `sparkloom biblioteca usar <id> --godot [--nombre x] [--altura 0.75] [--colision convex|trimesh|none]`
   (texturas con su material del motor; modelos sin retopología, solo escala, origen y colisión). Las CC-BY apuntan
   el crédito solas; las NC, ND y SA no se importan. Paquetes CC0 descargados a mano (Kenney, Quaternius, KayKit):
   `sparkloom biblioteca paquete <zip|carpeta> --autor Kenney --url https://kenney.nl` (una vez; quedan catalogados).
3. Generadores procedurales instalados: `sparkloom addons lista` → `sparkloom generar <generador> --param ...`.
4. Comunidad de Meshy (CC0) solo si lo pide el usuario o es un prop destacado: con el navegador, sin API.
5. Generar: local si es relleno; de pago si se ve de cerca o es importante.
Lo reutilizado se **adapta al estilo** del juego (paleta, pixelado, materiales, escala) antes de usarlo.

**Imágenes 2D sueltas** (capturas objetivo, conceptos, iconos, sprites con fondo transparente, piezas de UI,
referencias para Meshy): `sparkloom nanobanana "<prompt>" [--transparente] [--capas] [--n 3]` usa Nano Banana 3 por
Antigravity con la cuenta de Google del usuario (sin coste aparte; hace falta `agy` instalado y con sesión). Si
falla o se acaba la cuota, `--via api` (0,034 $ por imagen a 1K, pide `--si`). Local y gratis: `sparkloom concept`.
Para Meshy nunca pixel art: una ilustración de frente.
Para materiales (madera, metal, piedra) de props generados: `sparkloom aplicar-material` con texturas de biblioteca
(skill `sparkloom-3d`).

**Audio:** música y voces de personajes se crean (ElevenLabs si es importante, local si no). Efectos comunes: biblioteca → generar.

**Créditos:** antes de un lote de pago, `sparkloom creditos`.
- `modo sobrado` (caducan pronto): sube a pago los assets de importancia media y propone el lote de `sparkloom cola` (un sí por lote).
- `modo justo`: pago solo para lo imprescindible de importancia alta.
- Si algo local "quedaría mejor" con pago, apúntalo: `sparkloom cola añadir <asset> --servicio meshy --tipo imagen3d --importancia media`.

**Gasto:** las órdenes de pago se paran sin `--si`. Pregunta con AskUserQuestion qué se va a hacer y cuánto cuesta
(lo dice la propia orden), y solo tras el sí repítela con `--si`. Nunca pongas `--si` por tu cuenta.
Las claves están en variables de entorno del PC del usuario: no las pidas, no las escribas en archivos ni en el chat.

**Créditos del juego:** al publicar, `sparkloom biblioteca creditos --proyecto <perfil> --dest CREDITOS.md`.

## 2. Qué es (ruta)

Clasifica tú; solo pregunta si de verdad es ambiguo (p. ej. "un enemigo" en un juego que mezcla 3D y 2D).

| Petición | Skill y comando |
|---|---|
| Objeto, arma, vehículo, edificio, personaje o criatura **3D** | `sparkloom-3d` (`make3d --kind ...`) |
| Sprite, retrato, icono, tileset, cartas, animación **2D** | `sparkloom-pixel` |
| Personaje 2D animado de calidad | `sparkloom-3d` (personaje + rig) y luego `sparkloom-pixel` (`sprites3d`) |
| Personaje, monstruo o NPC 2D en 8 direcciones **sin modelo 3D**, sentado en tus muebles, o todo al mismo ángulo isométrico | `sparkloom-spritecast` (`sparkloom spritecast ...`, dibuja tu ComfyUI sobre un maniquí 3D) |
| Texturas de un nivel 3D entero (realista) desde su esbozo gris | `sparkloom-nivel` (`sparkloom texturizar-nivel esbozo.glb --estilo ...`) |
| Animaciones de una criatura no humana (dragón, lobo, araña, demonio) | `sparkloom-anymove` (`sparkloom anymove ...`, experimental) |
| Pixel art que gira en falso 3D (coche, árbol, edificio cenital) | `sparkloom apilar modelo.glb` (desde 3D) o la skill `sprite-stacking` (desde 4 vistas) |
| Vídeo animado, motion graphic, explicativo, intro, títulos, vídeo para redes (TikTok/Reels/Shorts) | `sparkloom-motion` (`sparkloom motion ideas/nuevo/grabar`) |
| Render, imagen o vídeo de una escena/modelo (no para el juego), giratoria, póster, portada | `sparkloom-render` (`sparkloom render ...`) |
| Edificios, ciudades, hiedra, cables, terreno procedurales | `sparkloom-render` → `sparkloom generar` |
| Limpiar pixel art que viene de PixelLab, Retro Diffusion o la web | `sparkloom-pixel` → `sparkloom limpiar` |
| Normales/rugosidad de un sprite o tile (luces 2D, material 3D pixel) | `sparkloom normales` (+ `vista-material`) |
| Varios assets o "déjalo generando" | `sparkloom-lote` |
| Piezas para construir niveles (paredes, suelos, puertas) | `sparkloom-3d` → `kit` |
| Textura/material de suelo, pared, madera, metal para 3D | `sparkloom-3d` → `material` |
| "Así no, más X" sobre un concepto | `sparkloom-3d` → `refine` |
| Tiene una imagen de referencia | `--ref imagen` en `make3d`/`concept` |
| Revisar lo generado / desde el móvil | `review` (ver abajo) |
| "Quiero verlo en Godot" | `demo` (escena con todo lo instalado) |
| Una mancha o zona fea en la textura | `sparkloom-3d` → `fix-texture` |
| "Que todo tenga el mismo estilo" | LoRA de estilo (ver abajo) |
| Efectos, ambientes, música, voces, diálogos | `sparkloom-sonido` |
| Música que cambia con la acción, piezas cortas de victoria | `sparkloom-sonido` (`music-layers`, `--stinger`) |
| Efectos visuales (explosión, magia, chispas...), juice | `sparkloom-pixel` (`vfx`, `juice`; `--motor blender` para humo y fuego simulados; `--watch` para EmberGen); en juegos 3D, `--smooth` y la escena `_particulas_3d` (ver `sparkloom-3d` §10). Para diseñarlos bien, la skill `vfx-realtime` |
| Interfaz: menús, botones, barras, fuente (2D o HUD de un juego 3D) | `sparkloom-pixel` (`ui`, `font`; `--ai` para un kit con IA) |
| Gráficos "AAA" en 3D: cielo HDR, luz horneada, post-procesado, splats, rendimiento | `sparkloom-3d` §10 (`new --engine three-aaa`, `hdri`, `lightmap`, `splat`, `explore --perf`) |
| Sonido posicional en 3D | `sparkloom-sonido` (`sfx --3d`) |
| Ajustar cómo se juega (salto, velocidad, daño...) en vivo | `sparkloom-juego` §2.5 (`sparkloom tune`) |
| ¿Qué falta para terminar? / lista de assets | `sparkloom-juego` §3 (`sparkloom assets check`, `sparkloom status`) |
| Multijugador, co-op, PvP, salas | `sparkloom-multijugador` (`sparkloom multi`) |
| Generar desde OhMyGame u otra app con los modelos locales | `sparkloom servir` + `integrations/ohmygame/sparkloom-local` |
| Animar algo que no es humanoide (slime, moneda, fantasma, torreta) | `sparkloom anim` (2D desde un sprite, 3D en un GLB) |
| Variantes de color (enemigo élite, equipos) | `sparkloom recolor` |
| Niveles o mapas | `sparkloom-niveles` |
| Que Claude juegue mirando la pantalla, buscar fallos, balance | `sparkloom-jugar` (`play`, `explore`, `sim`) |
| ¿Funciona en el motor? | `sparkloom verify` (tras instalar cosas, siempre) |
| Un error que ya salió antes / qué suele fallar | `sparkloom fallos buscar` / `sparkloom fallos reglas` (skill `sparkloom-juego`) |
| Diseñar plataformas, top-down, tower defense, puzles de casillas o juegos de mucha interfaz | `sparkloom-juego` (guías en `generos/`) |
| Idiomas, subtítulos, daltonismo, tamaño de la build | `sparkloom-publicar` |
| Exportar, subir a itch o Steam, imágenes de tienda, kit de prensa | `sparkloom-publicar` |
| ¿Cómo va el juego? | `sparkloom status` (y abre `_estado.html`) |
| Probar el juego, ver si arranca, grabar, tráiler, vídeo corto | `sparkloom-jugar` |
| Publicar, créditos, declaración de IA, secretos | `sparkloom-publicar` |
| Proyecto de Claude-Code-Game-Studios, fichas de `/asset-spec` | `sparkloom-ccgs` |
| Empezar un juego nuevo | `sparkloom new "Nombre" --engine <motor>` (plantilla CCGS + Sparkloom; `--template ninguna` para un esqueleto mínimo). Si no dice motor, pregúntalo con AskUserQuestion; si no sabe si quiere CCGS, recomiéndalo para juegos con diseño y fases, y el esqueleto para prototipos rápidos |
| Usar en el juego algo ya generado | `sparkloom install <archivo>` (formato del motor del perfil) |
| "¿Cómo lo cargo en mi código?" | lee `sparkloom_manifest.json` de la carpeta de assets y el ayudante de `_sparkloom/` (JS web, C# Unity, Python Unreal) y escribe el código de carga en el lenguaje del juego |

Las skills `sparkloom-spritecast`, `sparkloom-nivel`, `sparkloom-anymove` y `sprite-stacking` van en el plugin aparte `sparkloom-extras` (para no cargar cada sesión): si no aparecen, léelas en `extras/skills/<nombre>/SKILL.md` del repo de Sparkloom, o actívalo con `/plugin install sparkloom-extras@sparkloom`.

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

Antes de nada, el estilo sale de sus referencias (sección 5b), no de una etiqueta. Luego pregunta con **AskUserQuestion** (una llamada) solo lo técnico:
1. Tipo de assets: 3D · pixel art 2D · ilustración 2D (lo visual lo dicen las referencias)
2. Vista 2D (si hay sprites): lateral · 3/4 RPG · isométrica · cenital (va a `[sprites] camera`)
3. Tamaño de sprite: 16 · 32 · 48 · 64 px
4. Paleta: la de sus referencias (recomendada) · sweetie16 · pico8 · una de lospec (dime cuál)

Luego pide en texto la carpeta del proyecto y una frase sobre el ambiente del juego. Si la carpeta ya existe, `sparkloom link <carpeta>` detecta el motor o framework y crea el perfil (carpeta de assets, nombres) y tú completas el estilo. Si no lo detecta o el juego aún no existe, pregunta el motor con AskUserQuestion: Godot · Web (Three.js / Phaser / PixiJS / Babylon) · Unity · Unreal (y "Otro" para Bevy, LÖVE, raylib, MonoGame, Defold, pygame...) y usa `--engine`. Cada motor recibe sus formatos: ver la tabla *Motores y frameworks* del README. Escribe `profiles/<juego>.toml` partiendo de `profiles/_ejemplo.toml` (los perfiles son personales y no se suben a git) y enséñaselo en 5 líneas.

## 5b. Estilo desde referencias

El estilo de cada juego sale de las imágenes que elige el usuario, no de un preset ni de palabras genéricas («cozy»,
«stylized», «dark fantasy»), que llevan al aspecto típico de la IA.
1. Pídele 3 a 8 referencias que le gusten (capturas de juegos, arte, fotos) en `references/` del juego. Si las buscas
   tú, pide permiso antes de descargar y que son solo para uso interno.
2. `sparkloom estilo referencias` → lámina, paleta común, medidas (saturación, brillo, contraste, detalle) y
   `design/estilo.md`. Mira la lámina con Read.
3. Pregúntale, **referencia por referencia**, qué se coge y qué no (paleta, luz, formas, nivel de detalle, materiales,
   encuadre) y repasa con él la lista «Evitar». Apunta sus palabras en `estilo.md`, sin adornarlas.
4. Escribe tú «En una frase» y «Para los prompts» con lo concreto que haya dicho (materiales, luz, formas, colores
   con nombre), nunca adjetivos de catálogo. Enséñaselo y copia esas líneas a `[style]` del perfil.
5. Paleta al perfil: `sparkloom link . --force` toma la de `estilo.md`.
6. Con cada asset nuevo, `sparkloom estilo comparar <imagen>`: si `encaja` es falso, dile qué se sale (fuera de la
   paleta, demasiado saturado, demasiado detalle…) antes de enseñárselo. Es una medida, no un veto: decide él.
`design/estilo.md` manda sobre los valores por defecto de las skills (bandas del toon, sombras, efectos…).
Shader del motor (`sparkloom estilo lista|aplicar`): solo si encaja con lo que ha dicho de sus referencias; no lo
propongas como punto de partida.

## 6. Revisión desde el móvil

`sparkloom --profile <juego> review` arranca una galería en la red de casa e imprime la URL (con código) para abrir en el móvil. Déjala corriendo en segundo plano y dale la URL al usuario. Él aprueba o pide rehacer con comentario. Después:
- `sparkloom --profile <juego> review --pending` → lista de aprobados y de "rehacer" con sus comentarios.
- Rehacer: traduce cada comentario a cambios (`refine` del concepto, otro `--pick`, otra variante, más/menos `--tris`) y vuelve a generar.
- Aprobados: instálalos en Godot si no lo estaban (`godot <final>`).

## 7. Estilo propio del juego (LoRA)

Cuando un perfil tenga **15 o más assets aprobados**, propónselo al usuario (una vez): "¿Entreno un LoRA con el estilo de lo aprobado? Tarda 1-2 h en la GPU".
1. `sparkloom --profile <juego> train-style` → prepara dataset y config (revisa el aviso si faltan imágenes).
2. `... train-style --run` (en segundo plano; avisa de que la GPU estará ocupada).
3. Pon en el perfil `[style] lora`, `lora_trigger` y comprueba que los workflows tienen el nodo `SPARKLOOM_LORA`.
4. Genera 3 assets de prueba con y sin LoRA (`lora_strength` 0 y 0.8) y enséñaselos lado a lado.

## 8. Comprobar siempre

Después de instalar assets en un proyecto: `sparkloom verify`. Si falla algo, arréglalo antes de seguir.

## 9. Aprender por el camino

Antes de algo que ya falló alguna vez, `sparkloom notes find "<tema>"`. Cuando descubras un fallo y su arreglo, o un ajuste que funciona, guárdalo con `sparkloom notes add` (skill `sparkloom-publicar`).
