---
name: sparkloom-nivel
description: Texturiza un nivel 3D entero (pueblo, patio, nave, taller, calle) a partir de su esbozo gris, con trompe (patch.gg, Apache 2.0) pintando con el ComfyUI local en vez de fal.ai. Úsala cuando el usuario tenga la geometría de un escenario y quiera texturas coherentes en todo él, para juegos en tercera persona o cenitales, tráilers, fondos grandes o una primera vista del nivel.
---

# Niveles texturizados con trompe

trompe pone cámaras donde puede estar el jugador, pide a un modelo de imagen que pinte lo que ve cada una, lo proyecta
sobre el nivel y hornea **una** textura. Pinta con luz nublada, así que sale como albedo y el motor lo ilumina con
sombras reales. Sparkloom desvía cada vista al ComfyUI local: sin clave, sin coste por vista.

## Cuándo sí y cuándo no
- **Sí:** edificios y escenarios **realistas** vistos desde unos metros: tercera persona, cenital, tráilers, fondos.
- **No:** estilos estilizados, cartoon o pixel art (es un pintor de fotos: añade suciedad y color irregular).
  **No** para el suelo a los pies del jugador en primera persona: sale borroso, todo el nivel comparte una textura.
- Para PSX: texturiza a 512–1024 y pasa la textura por la paleta y el filtro PSX del juego; avisa de que el resultado
  de partida es realista.

## Antes de empezar
1. `sparkloom herramienta trompe` (una vez; necesita Node.js).
2. Workflows: `nivel_pintar_api.json` (o, si no existe, `edit_api.json`) y `nivel_rellenar_api.json` (o `inpaint_api.json`).
   Sección *trompe* de `workflows/README.md`.
3. El `.glb` del nivel: **con UVs, Y arriba** y, mucho mejor, **materiales con nombre** ("house walls", "tiled roof",
   "stone stairs", "wooden barrels"): trompe los lee para el prompt de cada vista. Sin nombres funciona peor.
   Si el esbozo lo haces tú en Blender, nombra los materiales así y desenvuelve dando más espacio a lo que el jugador ve de cerca.

## Cómo
```bash
sparkloom texturizar-nivel esbozo.glb --plan                                   # gratis: cuántas vistas planifica
sparkloom texturizar-nivel esbozo.glb --estilo "weathered limestone and ochre plaster walls, terracotta roofs" \
    --vistas 60 --tejados 12 --aereas 8 --huecos 8 --atlas 4096
sparkloom texturizar-nivel esbozo.glb --seguir <id> --vistas 30                # solo lo que falta o quedó pobre
```
- **`--estilo` son materiales, nunca objetos.** Lo que nombres (una fuente, un puesto) acaba pintado en las paredes.
  Escríbelo en inglés: los modelos lo siguen mejor.
- Empieza con pocas vistas (20–40) para ver el estilo; luego sube o usa `--seguir`.
- Cada vista son 10–60 s en tu GPU según el modelo: 60 vistas pueden ser media hora o más. Dilo antes de lanzar.
- Resultado en `out/nivel/<id>/level_textured.glb` y `texture.png`; las vistas sueltas en `externos/trompe/runs/<id>/`.

## Revisar e instalar
Abre el `.glb` en el motor con luz real. Mira: costuras entre vistas, zonas grises sin pintar (→ `--seguir`), objetos
inventados pintados en las paredes (→ quita objetos de `--estilo`), suelo borroso de cerca. Instálalo con
`sparkloom install` y apúntalo en la lista de assets.

Origen: [patch-gg/trompe](https://github.com/patch-gg/trompe), Apache 2.0, commit ba9ef76; Sparkloom solo añade el
proveedor local (`src/providers/sparkloom.ts`) y el proxy al puente.
