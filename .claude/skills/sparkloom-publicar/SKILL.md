---
name: sparkloom-publicar
description: Lleva un juego hasta la tienda: verificar en el motor, idiomas, accesibilidad, tamaño, builds, subida a itch.io y Steam, imágenes de tienda, kit de prensa, créditos y declaración de IA; también notas de campo y radar de modelos. Úsala antes de publicar, al traducir, al preparar la página de la tienda o cuando se aprenda algo que conviene recordar.
---

# Publicar y notas de campo

## Orden recomendado antes de publicar

1. `sparkloom verify` (todo carga en el motor) y `sparkloom explore --steps 300` (sin errores ni atascos).
2. Idiomas (abajo), `sparkloom a11y` sobre capturas (daltonismo; nada importante solo por color) y contraste de la interfaz.
3. `sparkloom optimize --platform web|escritorio` (informe) y, si se pasa del presupuesto, `--apply`.
4. `sparkloom build` (o `--dry-run` para ver los comandos). Godot necesita los presets de exportación creados una vez.
5. `sparkloom store-art --title "Nombre" [--art arte.png]` → cápsulas de Steam (920×430, 462×174, 1232×706, 748×896, biblioteca 600×900, héroe 3840×1240, logo), portada de itch (630×500) y capturas a 1080p elegidas de los playtests. Revisa la hoja: el logo se debe leer en la cápsula pequeña.
6. Tráiler (`sparkloom-jugar`) y `sparkloom presskit info.toml` (página de prensa con todo).
7. `sparkloom publish-check` (secretos, licencias, créditos y declaración de IA).
8. Subir: `sparkloom publish-itch <carpeta> usuario/juego windows --version 1.0` (butler, con su propio inicio de sesión) y Steam con `sparkloom steam --app <id> --depot <id>=<carpeta>` (escribe los .vdf; el usuario ejecuta steamcmd con su cuenta). **Nunca** pidas ni guardes contraseñas o claves.

## Idiomas

1. `sparkloom i18n extract --base es --langs en fr de` → `i18n/textos.csv` con todos los textos del juego (código, escenas y diálogos). En el código, los textos visibles tienen que pasar por `tr()` (Godot) o `t()` (web): si no, propón el cambio.
2. Traduce tú las columnas vacías del CSV (tono del juego, longitud parecida a la original, sin tocar `{marcadores}` ni etiquetas).
3. `sparkloom i18n check` (marcadores perdidos) y `sparkloom i18n status`.
4. `sparkloom i18n export` → en Godot registra las traducciones en el proyecto; en web, un JSON por idioma y `i18n.js`.
5. Voces en otros idiomas: `sparkloom cast` con `--lang` y `sparkloom voice` con el texto traducido.

## Chequeo antes de publicar

`sparkloom publish-check [--project <carpeta>] [--game "Nombre"]`
- `secretos`: claves o tokens en el código. Bloquea: quítalos y, si estuvieron en git, que el usuario los revoque.
- `prohibidos`: `.env`, certificados, `export_credentials.cfg`, copias de Blender...
- `nombres_incorrectos`: si el proyecto usa nombres en minúsculas con guion bajo (CCGS).
- `godot`: falta de nombre, icono, escena principal o presets de exportación.
- `modelos` y `licencias_problema`: qué modelos de IA se usaron (según los workflows) y si alguno no permite uso comercial.
- Escribe `out/<perfil>/_publicar/CREDITOS.md` y `steam_ia.txt` (borrador de la declaración de contenido generado con IA). Repásalos con el usuario: Steam pide describir lo pregenerado y lo generado en directo.
No es asesoría legal: resume lo que Sparkloom sabe; ante dudas, que lea la licencia del modelo.

## Notas de campo

Lo que se aprende usándolo (un fallo y su arreglo, un ajuste que funciona) se guarda para no repetirlo.
- Antes de una tarea en la que algo ya falló alguna vez: `sparkloom notes find "<palabras>"`.
- Cuando descubras algo útil y general: `sparkloom notes add "título" --text "qué pasa y cómo se arregla" --tags a,b`. Breve y concreto.
- `--compartir` la deja en `notas/base/` (va a git); sin él, queda solo en esta máquina.

## Estado y radar

- `sparkloom status` → qué hay generado, revisado, instalado y qué fichas de CCGS faltan (`_estado.html`).
- `sparkloom radar --days 30` → modelos nuevos y populares por tarea (3D, imagen, audio, voz) con su licencia. Si hay alguno con licencia permisiva y mejor que el actual, propón probarlo y anótalo en las notas de campo.
