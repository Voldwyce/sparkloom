---
name: sparkloom-render
description: Renders, imágenes y vídeos con Blender desde Sparkloom (no solo para juegos): escenas con modelos, HDRI, suelo, niebla, desenfoque, giratorias en vídeo, versión pixel art, y geometría procedural de los addons instalados (edificios, ciudad, hiedra, terreno, cables). Úsala cuando pidan un render, una portada, un póster, un vídeo de un modelo, una escena montada o generar edificios/entornos procedurales.
---

# Renders y escenas con Sparkloom

## 0. Lo instalado

- `sparkloom addons lista`: generadores (.blend con nodos de geometría) y addons con lo que hace cada uno.
- Si el usuario descargó addons nuevos: `sparkloom addons instalar <carpeta>` (Blender + Aseprite). Lee la salida:
  addons con `ok: false`, .blend con `error` o licencias "revisar" → díselo.
- Operadores de cada addon: `externos/blender_assets/operadores.json`.

## 1. Render de un modelo o escena

```
sparkloom render modelo.glb [otro.glb | archivo.blend:Colección] \
  --hdri cielo.hdr | (sin hdri: estudio neutro con sol) \
  --suelo sombra|plano --motor eevee|cycles --muestras 64 --ancho 1920 --alto 1080 \
  --elevacion 20 --azimut 35 --lente 50 [--dof 2.8] [--niebla 0.02] [--contorno] \
  [--giratoria 120 --fps 24  → vídeo mp4] [--pixel 320 → también versión pixel art] \
  [--blend escena.blend → para retocar a mano en Blender]
```
- HDRI: búscalo antes en la biblioteca o en Poly Haven (`sparkloom biblioteca polyhaven "sunset" --tipo-ph hdris` → `importar <id> --tipo-ph hdris`).
- Cycles para calidad final (5080: 128–512 muestras); EEVEE para iterar rápido.
- Enseña siempre el resultado (Read sobre el PNG) antes de dar por bueno el encuadre.

## 2. Geometría procedural (sirve para renders y para juegos)

```
sparkloom generar <generador> --entradas            # qué parámetros tiene
sparkloom generar <generador> --param "Pisos=6" --param "Semilla=3" --tam 10 4 --out edificio.glb
sparkloom render --generador <generador> --param ... --suelo sombra   # render directo
```
`<generador>` es el nombre del .blend instalado (Buildify, Abandoned City, Ivy...) o `ruta.blend:Grupo`.
Para el juego, pasa el .glb por `sparkloom process` (LOD, colisiones). Revisa la licencia del generador antes
de usarlo en algo que se venda (`addons lista`).

## 3. Addons por operador

`--op '{"op":"bagapie.xxx","args":{...},"objeto":"Nombre"}'` ejecuta operadores de addons (BagaPie, Grungit,
GeoCables, Cloth Builder...) tras importar. Muchos addons esperan una ventana con vista 3D: si un operador falla
en modo sin ventana, guarda la escena con `--blend` y propón hacerlo con Blender abierto (computer use) o a mano.

## 3b. Guías de Blender (blender-skills, MIT)

Para lo que `sparkloom render` no cubre, sigue estas skills (traen scripts que corren con Blender sin ventana):
- `blender-lighting-lookdev`: iluminación de estudio y producto, giratorias, valores de exposición.
- `blender-stylized-npr`: toon, cel shading y contornos (renders estilizados, portadas de juego con look anime).
- `blender-time-of-day`: amanecer, mediodía, noche, niebla y volumétricos con valores reales.
- `blender-weather-fx`: lluvia, nieve, charcos, superficies mojadas y rayos.
Origen y versión: `docs/TERCEROS.md`.

## 4. Lo que no se usa

SSGI (Blender 4.1 modificado; EEVEE de Blender 5 ya trae GI), Post USSR Builder (solo Blender 2.93).
