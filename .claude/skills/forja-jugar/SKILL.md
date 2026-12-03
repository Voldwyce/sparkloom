---
name: forja-jugar
description: Prueba el juego solo (playtest automático con capturas y errores, en Godot o en juegos web como Three.js, Phaser o PixiJS), graba partidas y monta tráilers o vídeos cortos al ritmo de la música. Úsala cuando el usuario pida probar el juego, comprobar que arranca, grabar gameplay, un tráiler, un vídeo para Steam o para TikTok/Reels/Shorts.
---

# Forja Jugar: probar, grabar y montar

- **Godot 4**: dentro del propio motor (un autoload que no hace nada salvo que se lance con `--forja-playtest`). Requiere `[godot] exe`.
- **Web** (Three.js, Babylon, PlayCanvas, Phaser, PixiJS...): navegador real con Playwright. Usa `[web] url` si el juego ya está arrancado, o `[web] start` (p. ej. `npm run dev`, y `url` con su dirección) para que Forja lo arranque; sin nada, sirve la carpeta (o `dist/`) con `index.html`. En web no hay Input Map: pon en el escenario una tabla `[keys]` (acción → tecla) o usa `key`. `expect` acepta un selector CSS o `js:expresión` (p. ej. `js:window.game.scene.isActive('Juego')`) y `eval` ejecuta JS.
- **Unity, Unreal y otros**: aún no. Graba con OBS y usa `forja trailer` con esos vídeos.
- Vídeo: ffmpeg.

## Probar

- Humo rápido: `forja playtest --seconds 8` (arranca, captura cada segundo, recoge errores del motor). Lee `errores_motor`, `fallos` y abre `hoja` con Read.
- Con un escenario: `forja playtest escenario.toml`. Pasos (`[[steps]]`): `scene`, `wait`, `action` (+`hold`), `key`, `click`, `move`, `screenshot`, `expect` (nodo que debe existir), `call` (método), `log`. Ejemplo en `godot_files/playtest/ejemplo.toml`.
- Escribe tú el escenario a partir del juego: en Godot, lee el Input Map de `project.godot` y la escena principal; en web, mira en el código qué teclas escucha y qué expone en `window` para comprobar el estado (si no expone nada, propón al usuario añadir un `window.__game` de depuración). Cubre el camino feliz (menú → jugar → mover → interactuar) con capturas en cada punto.
- Si hay errores, arréglalos en el código del juego si el usuario lo ha pedido; si no, resúmelos (archivo y línea).
- `ok: true` exige: código 0, sin errores del motor, sin fallos de pasos y sin tiempo agotado.

## Grabar

`forja record escenario.toml` graba con el Movie Maker de Godot (cada fotograma, fluido aunque el PC vaya lento) y lo pasa a MP4. Para tráilers, escenarios con acción: recorridos de cámara, combates, momentos vistosos. Graba varios clips.

## Tráiler

`forja trailer [clips...] --music tema.ogg --title "Nombre" --end "Añádelo a tu lista de deseos" --format 16x9 9x16 --seconds 45`
- Sin clips usa las grabaciones de `record`. Música: una de `forja music` o la que dé el usuario.
- Corta en los golpes de la música y elige las ventanas con más movimiento de cada clip. 9:16 rellena con la imagen desenfocada, sin bandas negras.
- Revisa `fotogramas` (hoja de 12 fotogramas) con Read y entrégale el MP4 con SendUserFile o en `review`.
- Steam: tráiler de 30-60 s, lo mejor en los primeros 5 s, sin logos largos al principio. Vertical: 15-30 s.
