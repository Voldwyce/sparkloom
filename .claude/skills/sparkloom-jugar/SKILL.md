---
name: sparkloom-jugar
description: Prueba el juego (playtest con guion, partida paso a paso mirando la pantalla, explorador automático que busca fallos y simulaciones de balance), graba partidas y monta tráilers. Godot y juegos web (Three.js, Phaser, PixiJS...). Úsala para probar el juego, buscar bugs, equilibrar números, grabar gameplay o hacer un tráiler.
---

# Sparkloom Jugar: probar, grabar y montar

- **Godot 4**: dentro del propio motor (un autoload que no hace nada salvo que se lance con `--sparkloom-playtest`). Requiere `[godot] exe`.
- **Web** (Three.js, Babylon, PlayCanvas, Phaser, PixiJS...): navegador real con Playwright. Usa `[web] url` si el juego ya está arrancado, o `[web] start` (p. ej. `npm run dev`, y `url` con su dirección) para que Sparkloom lo arranque; sin nada, sirve la carpeta (o `dist/`) con `index.html`. En web no hay Input Map: pon en el escenario una tabla `[keys]` (acción → tecla) o usa `key`. `expect` acepta un selector CSS o `js:expresión` (p. ej. `js:window.game.scene.isActive('Juego')`) y `eval` ejecuta JS.
- **Unity, Unreal y otros**: aún no. Graba con OBS y usa `sparkloom trailer` con esos vídeos. En Unreal, con el plugin oficial de Epic (lo activa `sparkloom new --engine unreal`), Claude puede lanzar las pruebas de automatización del editor por su MCP.
- **Pruebas de GDScript sin ventana** (CI o `godot --headless`): sigue la skill `godot-gdscript-headless-testing` de awesome-gamedev. Godot sale con código 0 aunque haya `SCRIPT ERROR`: el lanzador tiene que contar los fallos y pasarlos a `quit()`.
- **Web, alternativa ligera**: la skill `web-game-playtest` de awesome-gamedev repite teclas, clics y arrastres en un sitio local o un HTML suelto. Para escenarios, `expect` y grabación, sigue usando `sparkloom playtest`.
- Vídeo: ffmpeg.

## Probar

- Humo rápido: `sparkloom playtest --seconds 8` (arranca, captura cada segundo, recoge errores del motor). Lee `errores_motor`, `fallos` y abre `hoja` con Read.
- Con un escenario: `sparkloom playtest escenario.toml`. Pasos (`[[steps]]`): `scene`, `wait`, `action` (+`hold`), `key`, `click`, `move`, `screenshot`, `expect` (nodo que debe existir), `call` (método), `log`. Ejemplo en `godot_files/playtest/ejemplo.toml`.
- Escribe tú el escenario a partir del juego: en Godot, lee el Input Map de `project.godot` y la escena principal; en web, mira en el código qué teclas escucha y qué expone en `window` para comprobar el estado (si no expone nada, propón al usuario añadir un `window.__game` de depuración). Cubre el camino feliz (menú → jugar → mover → interactuar) con capturas en cada punto.
- Si hay errores, arréglalos en el código del juego si el usuario lo ha pedido; si no, resúmelos (archivo y línea).
- `ok: true` exige: código 0, sin errores del motor, sin fallos de pasos y sin tiempo agotado.

## Jugar tú mirando la pantalla (el probador con criterio)

Para comprobar algo concreto o buscar fallos como lo haría una persona:
1. `sparkloom play start` → abre el juego y devuelve la primera captura (ábrela con Read).
2. Decide la siguiente acción mirando la imagen y `sparkloom play do '[{"action": "jump", "hold": 0.2}, {"key": "D", "hold": 1}]'` → hace los pasos y devuelve captura nueva, `errores_nuevos` y FPS. También: `{"get": "/root/Main/Player", "props": ["position", "health"]}` (Godot) o `{"eval": "window.__game.player.x"}` (web) para leer el estado, y `{"actions": true}` para ver los controles.
3. Repite. Apunta lo raro con su captura: se queda atascado, algo se ve mal, un texto se corta, un número no cuadra.
4. `sparkloom play stop` al terminar. Resume al usuario los problemas encontrados, cada uno con la captura.

## Explorador automático (sin mirar)

`sparkloom explore --steps 200` pulsa los controles al azar (en Godot, las acciones del Input Map; en web, `--keys`) y avisa de errores del motor o de la consola, pantallas negras, imagen congelada y caídas de FPS. Úsalo después de cambios grandes y antes de publicar. Mira `hoja` y las capturas de cada problema.

Juegos 3D web: `sparkloom explore --perf --target-fps 60` mide los FPS en cada nivel de calidad (plantilla `three-aaa`, o cualquier juego que exponga `window.__game.setQuality(n)` y `quality`) y deja puesta la mejor que llega al objetivo: mira `rendimiento.calidad_recomendada` y `aviso`. En la máquina del usuario (GPU real) da números reales; en un servidor sin GPU salen muy bajos.

## Balance (simulaciones)

`sparkloom sim "<comando con {seed}>" --runs 500 [--param dificultad=1,2,3]`: el comando ejecuta la lógica del juego sin gráficos y escribe al final una línea JSON con lo que se mide (`{"gana": true, "turnos": 14}`). Si el juego no tiene ese punto de entrada, escríbelo (un script de simulación que use las mismas reglas/datos del juego). Lee medias, p5/p95 y tasas, y propone cambios concretos de números.

## Bucle de visión (que el juego se parezca a las capturas objetivo)

Cuando toca pulir el aspecto:
1. Pregunta una vez el presupuesto de vueltas (3 por defecto; cada vuelta cuesta tiempo y tokens) y si quiere revisar
   tras cada tanda o que sigas hasta el final.
2. Fija 4–8 vistas con nombre (cámara y momento) que correspondan a `art/target/*.png`, siempre las mismas.
3. Cada vuelta: captura las vistas → un **subagente nuevo de solo lectura** compara a ciegas captura y objetivo, puntúa
   y da defectos medibles (M1..Mn) → arreglas → compruebas FPS (`sparkloom rendimiento` / `playtest`) → commit.
   El crítico nunca es quien arregla.
4. Dentro del presupuesto no pares a preguntar ni bajes el listón; al final, hoja de capturas junto a los objetivos,
   puntuaciones por vuelta y prueba del usuario jugando (el aspecto lo juzga el bucle; la sensación, el usuario).
Estado en `docs/vision/ESTADO.md` (vuelta k/N, puntuaciones, defectos abiertos) para que sobreviva a sesiones nuevas.
(Adaptado de game-dev-pipeline, MIT.)

## Rendimiento (Godot 3D)

`sparkloom rendimiento <escena.tscn>` dice qué cuesta: mallas, superficies (≈ llamadas de dibujo), triángulos, luces
con sombra, objetos repetidos y pequeños, oclusores, texturas enormes y modelos importados sin LOD.
`--aplicar` arregla lo seguro (deja `<escena>.bak`): repetidos → MultiMesh por celdas de 24 m (también las escenas
de atrezo instanciadas, un GLB repetido: solo mallas, sin scripts, cuerpos ni luces, se sustituyen enteras),
pequeños → dejan de dibujarse a 40–90 m con fundido, LOD encendido en los .import. `--fsr` activa FSR al 77 % (más FPS, algo menos nítido: pregunta).
Lo que pide criterio, propónlo: dejar la sombra solo en las luces importantes, oclusores en interiores y ciudades
(OccluderInstance3D + "Bake Occluders" en el editor), luz horneada (`sparkloom lightmap`) y bajar texturas.
Mide siempre antes y después con `sparkloom playtest` (rendimiento) y enseña los números al usuario. Si la GPU
está ocupada (ComfyUI generando), el FPS sale ruidoso: compara `objetos_dibujados`, `llamadas_dibujo` y
`triangulos_dibujados`, que no dependen de eso. Godot 4.7 ya agrupa por su cuenta las mallas iguales, así que el
MultiMesh baja sobre todo objetos y triángulos, no tanto llamadas de dibujo.
Godot ya hace solo el frustum culling (no dibuja lo que está fuera de cámara) y el LOD automático de mallas.

## Grabar

`sparkloom record escenario.toml` graba con el Movie Maker de Godot (cada fotograma, fluido aunque el PC vaya lento) y lo pasa a MP4. Para tráilers, escenarios con acción: recorridos de cámara, combates, momentos vistosos. Graba varios clips.

## Tráiler

`sparkloom trailer [clips...] --music tema.ogg --title "Nombre" --end "Añádelo a tu lista de deseos" --format 16x9 9x16 --seconds 45`
- Sin clips usa las grabaciones de `record`. Música: una de `sparkloom music` o la que dé el usuario.
- Corta en los golpes de la música y elige las ventanas con más movimiento de cada clip. 9:16 rellena con la imagen desenfocada, sin bandas negras.
- Revisa `fotogramas` (hoja de 12 fotogramas) con Read y entrégale el MP4 con SendUserFile o en `review`.
- Steam: tráiler de 30-60 s, lo mejor en los primeros 5 s, sin logos largos al principio. Vertical: 15-30 s.
