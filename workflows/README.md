# Workflows de ComfyUI

Forja no trae los workflows dentro: los exportas tú desde tu ComfyUI, así siempre coinciden con tus nodos y modelos. Se hace una vez.

## Cómo exportar (para los tres)

1. Abre el workflow en ComfyUI y comprueba que funciona dándole a *Run*.
2. Pon **títulos** a los nodos que Forja tiene que cambiar (clic derecho en el nodo > *Title*):

| Título | Nodo | Obligatorio |
|---|---|---|
| `FORJA_PROMPT` | CLIP Text Encode del prompt positivo | sí (concept, pixel) |
| `FORJA_NEG` | CLIP Text Encode negativo | no |
| `FORJA_IMAGE` | Load Image de entrada | solo si hay más de un Load Image |
| `FORJA_SEED` | nodo de semilla | no (si no está, se cambian todas las `seed`) |
| `FORJA_SIZE` | Empty Latent Image (width/height) | no |

3. *Workflow > Export (API)* y guárdalo con el nombre de abajo en esta carpeta.
4. Comprueba con `python -m forja doctor`.

## 1. `trellis2_api.json` (imagen -> 3D)

- Actualiza ComfyUI (la integración nativa de TRELLIS.2 llegó en la v0.34).
- *Templates* > busca **"Pixal3D & TRELLIS.2: Image to Model"**.
- Pon el nodo **Boolean (Switch to Trellis2)** en `true`.
- Descarga los modelos que pide la plantilla (el propio ComfyUI te avisa).
- Título `FORJA_IMAGE` en el *Load Image*.
- El GLB se guarda en `ComfyUI/output/3d/`. Si Forja no lo encuentra por la API, pon esa carpeta de salida en `forja.toml > [comfy] output_dir`.

TRELLIS.2 es MIT. Pixal3D (el otro modo de la plantilla) es de TencentARC: revisa su licencia antes de usarlo en algo comercial desde la UE.

## 2. `concept_api.json` (texto -> imagen de concepto)

- Plantilla de texto a imagen con **FLUX.2 klein** (o FLUX.1 dev si lo prefieres).
- 1024x1024, sin LoRAs.
- Títulos: `FORJA_PROMPT`, `FORJA_NEG` si tiene negativo, `FORJA_SIZE` en el latent.

## 3. `pixel_api.json` (texto -> pixel art)

- Igual que el de concepto, con FLUX.2 klein 4B.
- Añade un **Load LoRA** con `Limbicnation/pixel-art-lora` (descárgalo a `ComfyUI/models/loras/`). Su repo trae un workflow de ejemplo que puedes usar de base.
- 1024x1024 o 768x768. El LoRA suele dar fondo transparente; si no, Forja quita el fondo.
- Títulos: `FORJA_PROMPT` (y `FORJA_NEG` si hay).

Para pixel art de la máxima calidad usa también **Retro Diffusion** dentro de Aseprite y pasa sus resultados por `forja pixelize` si quieres unificar paleta y contorno.
