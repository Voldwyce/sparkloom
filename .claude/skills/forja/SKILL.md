---
name: forja
description: Punto de entrada de Forja. Úsala cuando el usuario pida cualquier asset para un juego (modelo 3D, personaje, sprite, icono, tileset, cartas, lista de assets) o un perfil de juego nuevo: entiende la petición, pregunta solo lo que falta con opciones y lanza la skill correcta.
---

# Forja: entender la petición antes de generar

Generar cuesta minutos de GPU; una pregunta bien hecha cuesta segundos. Pero el usuario quiere hacer lo mínimo: pregunta **solo lo que cambie el resultado** y que no puedas deducir.

## 1. Qué juego (perfil)

- Lista los perfiles: `python -m forja doctor` (campo `perfiles_disponibles`) o mira `profiles/`.
- Si la petición o la conversación deja claro el juego, usa ese perfil sin preguntar.
- Si no, pregunta con **AskUserQuestion**: una opción por perfil existente + "Ninguno (genérico)". Si quiere uno nuevo, ve al paso 5.

## 1b. ¿Ya existe?

Antes de generar un asset concreto, búscalo: `python -m forja find <palabras en inglés y en español>`. Si hay algo parecido (sobre todo `aprobado`), enséñale la miniatura y ofrece con AskUserQuestion: "Reutilizar" / "Reutilizar adaptado a este juego" / "Generar uno nuevo". Reutilizar: `reuse <id> --godot` (adaptado: `--reprocess`, que lo vuelve a procesar con los presets del perfil). Si no hay nada parecido, sigue sin decir nada.

## 2. Qué es (ruta)

Clasifica tú; solo pregunta si de verdad es ambiguo (p. ej. "un enemigo" en un juego que mezcla 3D y 2D).

| Petición | Skill y comando |
|---|---|
| Objeto, arma, vehículo, edificio, personaje o criatura **3D** | `forja-3d` (`make3d --kind ...`) |
| Sprite, retrato, icono, tileset, cartas, animación **2D** | `forja-pixel` |
| Personaje 2D animado de calidad | `forja-3d` (personaje + rig) y luego `forja-pixel` (`sprites3d`) |
| Varios assets o "déjalo generando" | `forja-lote` |
| Piezas para construir niveles (paredes, suelos, puertas) | `forja-3d` → `kit` |
| Textura/material de suelo, pared, madera, metal para 3D | `forja-3d` → `material` |
| "Así no, más X" sobre un concepto | `forja-3d` → `refine` |
| Tiene una imagen de referencia | `--ref imagen` en `make3d`/`concept` |
| Revisar lo generado / desde el móvil | `review` (ver abajo) |
| "Quiero verlo en Godot" | `demo` (escena con todo lo instalado) |
| Una mancha o zona fea en la textura | `forja-3d` → `fix-texture` |
| "Que todo tenga el mismo estilo" | LoRA de estilo (ver abajo) |

## 3. Lo que falta, en UNA pregunta con opciones

Usa **AskUserQuestion** (hasta 4 preguntas en una sola llamada, con 2-4 opciones cada una y la recomendada primera). Solo lo que el perfil no fije ya:

- **Tipo** (3D), si no está claro: objeto / arma / vehículo / edificio / personaje / criatura.
- **Tamaño real** (3D): ofrece valores típicos del tipo ("~0,9 m (silla)", "~2 m (puerta)", "~1,75 m (persona)").
- **Tamaño del sprite** (2D) si no hay perfil: 16 / 32 / 48 / 64 px.
- **Extras** cuando apliquen: "¿Riggeado y con animaciones?", "¿Vistas lateral y trasera? (mejor espalda, +2 min)", "¿Directo a Godot?".

No preguntes: estilo ni paleta (los fija el perfil), número de variantes, presets, triángulos ni nada técnico. Elige tú con los valores por defecto de cada skill.

Si el usuario está ausente (lote, tarea programada), no preguntes: decide con lo más razonable y apúntalo en el resumen.

## 4. Plan en una línea y adelante

Ejemplo: *"Hago un hacha de bombero (arma, perfil terror-psx), elijo el mejor de 4 conceptos y la dejo en Godot."* Y ejecuta sin esperar confirmación.

Al terminar, enseña la imagen de revisión y ofrece con **AskUserQuestion**: "Me vale" / "Otra variante" / "Cambiar algo (dime qué)". Si pide cambios vagos ("más siniestro"), tradúcelos tú a prompt.

## 5. Perfil nuevo

Pregunta con **AskUserQuestion** (una llamada):
1. Estética: PS1/PSX · realista · estilizado · pixel art 2D
2. Vista 2D (si hay sprites): lateral · 3/4 RPG · isométrica · cenital
3. Tamaño de sprite: 16 · 32 · 48 · 64 px
4. Paleta: libre · sweetie16 · pico8 · una de lospec (dime cuál)

Luego pide en texto la carpeta del proyecto de Godot y una frase sobre el ambiente del juego. Escribe `profiles/<juego>.toml` partiendo de `profiles/_ejemplo.toml` (los perfiles son personales y no se suben a git) y enséñaselo en 5 líneas.

## 6. Revisión desde el móvil

`python -m forja --profile <juego> review` arranca una galería en la red de casa e imprime la URL (con código) para abrir en el móvil. Déjala corriendo en segundo plano y dale la URL al usuario. Él aprueba o pide rehacer con comentario. Después:
- `python -m forja --profile <juego> review --pending` → lista de aprobados y de "rehacer" con sus comentarios.
- Rehacer: traduce cada comentario a cambios (`refine` del concepto, otro `--pick`, otra variante, más/menos `--tris`) y vuelve a generar.
- Aprobados: instálalos en Godot si no lo estaban (`godot <final>`).

## 7. Estilo propio del juego (LoRA)

Cuando un perfil tenga **15 o más assets aprobados**, propónselo al usuario (una vez): "¿Entreno un LoRA con el estilo de lo aprobado? Tarda 1-2 h en la GPU".
1. `python -m forja --profile <juego> train-style` → prepara dataset y config (revisa el aviso si faltan imágenes).
2. `... train-style --run` (en segundo plano; avisa de que la GPU estará ocupada).
3. Pon en el perfil `[style] lora`, `lora_trigger` y comprueba que los workflows tienen el nodo `FORJA_LORA`.
4. Genera 3 assets de prueba con y sin LoRA (`lora_strength` 0 y 0.8) y enséñaselos lado a lado.
