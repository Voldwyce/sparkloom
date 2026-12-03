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

## 2. Qué es (ruta)

Clasifica tú; solo pregunta si de verdad es ambiguo (p. ej. "un enemigo" en un juego que mezcla 3D y 2D).

| Petición | Skill y comando |
|---|---|
| Objeto, arma, vehículo, edificio, personaje o criatura **3D** | `forja-3d` (`make3d --kind ...`) |
| Sprite, retrato, icono, tileset, cartas, animación **2D** | `forja-pixel` |
| Personaje 2D animado de calidad | `forja-3d` (personaje + rig) y luego `forja-pixel` (`sprites3d`) |
| Varios assets o "déjalo generando" | `forja-lote` |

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
