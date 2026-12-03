---
name: forja-publicar
description: Comprueba un juego antes de publicarlo (secretos, archivos que no deben salir, nombres, ajustes de exportación) y prepara créditos de las herramientas y la declaración de IA de Steam; también guarda y consulta las notas de campo de Forja. Úsala antes de subir a Steam, itch.io o una tienda, o cuando se aprenda algo que conviene recordar.
---

# Publicar y notas de campo

## Chequeo antes de publicar

`forja publish-check [--project <carpeta>] [--game "Nombre"]`
- `secretos`: claves o tokens en el código. Bloquea: quítalos y, si estuvieron en git, que el usuario los revoque.
- `prohibidos`: `.env`, certificados, `export_credentials.cfg`, copias de Blender...
- `nombres_incorrectos`: si el proyecto usa nombres en minúsculas con guion bajo (CCGS).
- `godot`: falta de nombre, icono, escena principal o presets de exportación.
- `modelos` y `licencias_problema`: qué modelos de IA se usaron (según los workflows) y si alguno no permite uso comercial.
- Escribe `out/<perfil>/_publicar/CREDITOS.md` y `steam_ia.txt` (borrador de la declaración de contenido generado con IA). Repásalos con el usuario: Steam pide describir lo pregenerado y lo generado en directo.
No es asesoría legal: resume lo que Forja sabe; ante dudas, que lea la licencia del modelo.

## Notas de campo

Lo que se aprende usándolo (un fallo y su arreglo, un ajuste que funciona) se guarda para no repetirlo.
- Antes de una tarea en la que algo ya falló alguna vez: `forja notes find "<palabras>"`.
- Cuando descubras algo útil y general: `forja notes add "título" --text "qué pasa y cómo se arregla" --tags a,b`. Breve y concreto.
- `--compartir` la deja en `notas/base/` (va a git); sin él, queda solo en esta máquina.
