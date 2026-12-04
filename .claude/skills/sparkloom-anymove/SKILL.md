---
name: sparkloom-anymove
description: Animaciones para criaturas no humanas (dragón, lobo, araña, demonio, ogro, mecha) a partir de un vídeo con dos cámaras, con anymove (patch.gg, Apache 2.0) y el vídeo generado en el ComfyUI local (Wan 2.2) en vez de MiniMax en fal. Úsala cuando un juego necesite rugidos, golpes, alzarse, despegar, caminar o trotar de una criatura con esqueleto propio, donde Mixamo no sirve.
---

# Animar criaturas con anymove (vídeo local)

anymove filma la criatura con dos cámaras en un mismo fotograma (frente a la izquierda, lado a la derecha), entrena un
lector de articulaciones solo para esa criatura, encuentra cada articulación en las dos vistas, ajusta el esqueleto
fotograma a fotograma y exporta un GLB. Sparkloom cambia **solo el modelo de vídeo**: `local` (Wan 2.2 en tu ComfyUI).

## Lee primero sus skills
Están en `externos/anymove/skills/` (anymove, anymove-rig, anymove-film, anymove-reader, anymove-capture,
anymove-pack). Síguelas paso a paso; esta skill solo dice qué cambia en Sparkloom.

## Antes de empezar
1. `sparkloom herramienta anymove` (clona, engancha y crea su entorno con PyTorch CUDA: varios GB).
2. GPU NVIDIA: 12 GB para entrenar el lector (24 GB más seguro). Git Bash (viene con Git) y Blender 5.x.
3. Workflow `anymove_video_api.json` (o `vfx_video_api.json`): Wan 2.2 imagen a vídeo. Sección *anymove* de
   `workflows/README.md`.

## Qué cambia respecto a sus skills
- **Ejecuta sus herramientas con `sparkloom anymove <herramienta> ...`** (p. ej. `sparkloom anymove film dragon roar`,
  `sparkloom anymove capture dragon runs/dragon/videos/roar/s1/local.mp4 roar_s1`,
  `sparkloom anymove python -m mocap.exam ...`). Pone `ANYMOVE_VIDEO=local`, Blender y la configuración.
- **El modelo de vídeo por defecto es `local`**, sin coste. Ignora las cuentas en dólares de su skill para el vídeo.
  Puedes pedir varios seeds (`sparkloom anymove film dragon roar local 1,2,3,4`) sin gastar nada: compensa.
- **La criatura (modelo 3D):** no uses su `tools/make_mesh.py` (fal, de pago). Haz la criatura con Sparkloom
  (`sparkloom make3d` con TRELLIS.2), cuenta las patas en la malla y cópiala a `externos/anymove/assets/<c>/model.glb`.
  El rig lo hace su skill `anymove-rig`.
- **Sin su LoRA de MiniMax** (`anymove-lora`): es para el modelo de pago. Sin LoRA, los colores de las patas pueden
  intercambiarse entre vistas: revisa más clips y desecha esos.
- **Experimental:** Wan 2.2 mantiene peor que MiniMax H3 las dos vistas sincronizadas. La puerta real es la
  `paw agreement` de la captura (anymove-capture): si los clips locales no pasan de forma repetida, díselo al
  usuario y ofrece usar `h3max` en fal para ese movimiento (≈0,26 $ por clip, con su clave en `.env`, nunca guardada
  por ti).
- Mejores casos: gestos grandes (rugir, golpear, alzarse, despegar) y caminar a 2 o 4 patas. Malos: 8 patas
  caminando, tumbarse, alas de pájaro, coletazos, carreras rápidas.

## Entregar
El paquete final (`anymove-pack`) es un GLB con todas las animaciones en bucle y movimiento de raíz. Las criaturas
generadas son pesadas (55–60 mil triángulos, texturas 4K): pásalas por `sparkloom optimize` o `--web-model` antes de
un juego web, e instálalas con `sparkloom install`.

Origen: [patch-gg/anymove](https://github.com/patch-gg/anymove), Apache 2.0, commit 8b42c48 (método de @CanItCode).
Sparkloom solo añade el modelo `local` en `mocap/generate.py`, `sparkloomvideo.py` y el valor por defecto de `film.sh`.
