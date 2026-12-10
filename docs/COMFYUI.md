# ComfyUI: arranque rápido (`--fast`) o normal

En el PC del usuario, ComfyUI se arranca con `C:/ComfyUI/ComfyUI_local.bat`, que lleva `--fast` (acumulación
fp16). `sparkloom doctor` dice cómo está arrancado en `comfyui_modo`.

Medido el 2026-12-09 en la RTX 5080 (prueba C2): Z-Image Turbo pasa de 1,68 a 2,6 it/s (≈1 s menos por imagen de
1024², calidad igual a ojo). En 3D (Pixal3D / TRELLIS.2, int8) no cambia nada.

## Cuándo arrancar sin `--fast`

- **Reproducir exactamente una imagen** con la misma semilla y el mismo workflow (rehacer un asset aprobado, una
  variante que solo cambia un detalle). La acumulación fp16 redondea distinto: con la misma semilla la imagen puede
  cambiar un poco respecto a una hecha en modo normal, y al revés.
- **Comparar modelos o ajustes** (motores de pixel art, LoRA, pasos, cfg): que todos corran en el mismo modo, mejor el
  normal, para que la diferencia sea del modelo y no del redondeo.
- **Artefactos, ruido, bandas, colores quemados o imágenes negras** con algún modelo (sobre todo fp16/fp8 o modelos
  nuevos): repetir sin `--fast`; si en modo normal sale bien, el culpable es `--fast` y ese modelo se usa en normal.
- **Entrenar o probar un LoRA de estilo** (`train-style`): las imágenes de comprobación, en modo normal.

Para todo lo demás (lotes, conceptos, sprites, 3D) se queda `--fast`.

## Cómo cambiar de modo

1. Cierra ComfyUI (la ventana del `.bat`, o mata su `python.exe`; si no, «database in use» al rearrancar).
2. Modo normal: `C:/ComfyUI/ComfyUI_local_normal.bat` (igual que `ComfyUI_local.bat.antes-fast`, la copia
   de antes del cambio, pero con extensión `.bat` para abrirlo con doble clic). Modo rápido: `ComfyUI_local.bat`.
3. `sparkloom doctor` → `comfyui_modo` dice `normal` o `--fast`.

Si varias sesiones de Claude usan el mismo ComfyUI, avisa antes de reiniciarlo: los trabajos en cola se pierden.
