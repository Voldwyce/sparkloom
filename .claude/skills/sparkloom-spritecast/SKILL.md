---
name: sparkloom-spritecast
description: Sprites 2D a la cámara exacta del juego dibujados sobre una guía 3D (maniquí posado, bloques o modelo), con SpriteCast (MIT) dibujando con el ComfyUI local en vez de la API de OpenAI. Úsala para personajes que caminan en 8 o 4 direcciones desde una ilustración, acciones (correr, atacar, lanzar, 86 movimientos incluidos), monstruos y NPC sobre maniquí sin modelo 3D, personajes sentados en tus muebles, objetos isométricos con su sombra, y pixel art de todo ello, cuando el juego necesita que todo comparta ángulo y escala.
---

# SpriteCast en Sparkloom

SpriteCast (Sunghwan Baek, MIT) pone un maniquí 3D en cada pose con la cámara del juego y pide a un modelo de
edición de imagen que dibuje el personaje encima; luego recorta, encaja, añade la sombra del 3D y exporta.
Sparkloom lo instala en `externos/spritecast` y desvía **todas** sus peticiones de dibujo al ComfyUI local.

## Antes de empezar
1. `sparkloom herramienta spritecast` (una vez) y `pip install scipy onnxruntime`.
2. `workflows/spritecast_api.json` exportado (workflows/README.md, sección SpriteCast). Sin él, para.
3. Lee `externos/spritecast/skills/spritecast/SKILL.md` y la `reference/*.md` del flujo que toque **antes del primer paso**:
   esa skill dice qué preguntar, en qué orden y cómo revisar cada guía. Esta solo cambia cómo se dibuja.

## Cómo lanzar sus scripts
Siempre con `sparkloom spritecast <script> <args...>` desde la carpeta de assets del juego:
```bash
sparkloom spritecast isoprop render mesa.json
sparkloom spritecast isoprop draw mesa.json --yes
sparkloom spritecast charpipe ...      # personaje que camina
sparkloom spritecast creature ...      # monstruo / NPC sobre maniquí, sin modelo 3D
sparkloom spritecast pixelart ...      # pixel art
sparkloom spritecast export ...        # Godot, Phaser, Unity, Aseprite
```
`sparkloom spritecast` pone `SPRITECAST_DRAW=manual` + `SPRITECAST_BACKEND=sparkloom`: nada se cobra, no hace falta clave y los
mensajes que dicen "by hand in the ChatGPT app" o un precio en dólares **no aplican**: lo dibuja tu GPU.
Pasa `--yes` a los pasos que lo pidan (no gastan nada). No llames a sus scripts con `python` directamente.

## Lo que cambia respecto a su skill
- **Ignora la regla de dinero** de su SKILL.md cuando el dibujo va por Sparkloom: no hay coste que confirmar. Sí sigue
  mostrando la guía gratis (render) antes de dibujar y revisando cada resultado.
- **Tripo/Meshy (modelo 3D propio de cada personaje) son de pago y en la nube.** Prefiere siempre las rutas **sobre
  maniquí** (`creature.py`, los flujos "mannequin"), que no lo necesitan. Si el usuario quiere el modelo propio,
  díselo y ofrece la alternativa local de Sparkloom (`sparkloom model` + `sparkloom rig`), avisando de que SpriteCast espera el
  rig de Tripo y puede no aceptar otro.
- **Calidad:** un modelo local respeta peor la pose que el de OpenAI. Revisa cada hoja: piernas cruzadas, manos y la
  pierna que va delante. Para un fotograma malo usa su editor (`bodyedit.py`, gratis) o vuelve a dibujar solo ese
  (`charpipe.py frame`). Si una pose falla siempre, sube de modelo en el workflow (Qwen-Image-Edit-2511 en vez de
  FLUX.2 klein 4B) antes de cambiar la guía.
- **Pixel art:** pasa el resultado por la paleta del juego (`sparkloom pixel` / perfil) si su `pixelart.py` no la clava.
- Los movimientos de Mixamo que el usuario le dé **no** se suben a ningún repositorio público (licencia de Adobe).

## Entregar
Instala lo exportado con `sparkloom install` como cualquier sprite (anclas y sombras ya vienen en `sprite.json`), apúntalo
en la lista de assets (`sparkloom assets add`) y comprueba con `sparkloom-jugar` que la escala y el ángulo casan con el resto.
