# Workflows de ComfyUI

Forja no trae los workflows dentro: los exportas tú desde tu ComfyUI, así siempre coinciden con tus nodos y modelos. Se hace una vez (o pídeselo a Claude con la skill `forja-setup`).

## Cómo exportar (todos)

1. Abre el workflow en ComfyUI y comprueba que funciona dándole a *Run*.
2. Pon **títulos** a los nodos que Forja tiene que cambiar (clic derecho en el nodo > *Title*):

| Título | Nodo | Cuándo |
|---|---|---|
| `FORJA_PROMPT` | CLIP Text Encode del prompt positivo | texto -> imagen |
| `FORJA_NEG` | CLIP Text Encode negativo | si existe |
| `FORJA_IMAGE` | Load Image de entrada | solo si hay más de un Load Image |
| `FORJA_MESH` | nodo que carga la malla (Load 3D o similar) | rigging |
| `FORJA_SEED` | nodo de semilla | opcional |
| `FORJA_SIZE` | Empty Latent Image (width/height) | opcional |

3. *Workflow > Export (API)* y guárdalo aquí con el nombre de la tabla.
4. `python -m forja doctor`.

## Qué workflows

| Archivo | Para qué | Obligatorio |
|---|---|---|
| `concept_api.json` | texto -> imagen de concepto (3D) | sí |
| `trellis2_api.json` | imagen -> malla 3D | sí |
| `pixel_zimage_api.json` | pixel art con Z-Image Turbo | al menos un `pixel_*` |
| `pixel_flux_api.json` | pixel art con FLUX.2 klein 4B | no |
| `pixel_sdxl_api.json` | pixel art con SDXL + Pixel Art XL | no |
| `pixel_rd_api.json` | pixel art con el modelo de Retro Diffusion | solo si lo compras |
| `rig_mia_api.json` | rig automático de humanoides | para personajes |

Forja usa **todos** los `pixel_*` que existan: genera con cada uno y te los pone juntos para elegir (`--engines zimage,flux` para limitar).

### `trellis2_api.json` (imagen -> 3D)
- ComfyUI actualizado (TRELLIS.2 nativo desde la v0.34).
- *Templates* > **"Pixal3D & TRELLIS.2: Image to Model"** > nodo **Boolean (Switch to Trellis2)** = `true`.
- Título `FORJA_IMAGE` en el *Load Image*.
- Si Forja no encuentra el GLB, pon la carpeta `output` de ComfyUI en `forja.toml > [comfy] output_dir`.

### `concept_api.json`
- Plantilla de texto a imagen con **Z-Image Turbo** (Apache 2.0, rápido en 16 GB). Alternativa: FLUX.2 klein **4B** (Apache 2.0). Ojo: FLUX.2 klein 9B y FLUX.2 dev **no** permiten uso comercial.
- 1024x1024, sin LoRAs. Títulos `FORJA_PROMPT` (y `FORJA_SIZE`).

### `pixel_zimage_api.json` (recomendado)
- Z-Image Turbo + LoRA `tarn59/pixel_art_style_lora_z_image_turbo` (archivo `pixel_art_style_z_image_turbo.safetensors` en `models/loras/`). ComfyUI tiene una plantilla oficial que ya lo usa: parte de ella.
- Título `FORJA_PROMPT`.

### `pixel_flux_api.json`
- FLUX.2 klein 4B + LoRA `Limbicnation/pixel-art-lora` (su repo trae `comfyui_workflow.json`). Suele dar fondo transparente.

### `pixel_sdxl_api.json`
- SDXL 1.0 base + LoRA `nerijs/pixel-art-xl`. El clásico de la comunidad; útil como tercera opinión.

### `pixel_rd_api.json` (solo si compras Retro Diffusion)
- En Aseprite: *Help > Retro Diffusion Tools > Download Models*. Copia el checkpoint a `ComfyUI/models/checkpoints/`.
- Workflow básico de SD 1.5: *Load Checkpoint* (ese modelo) > *CLIP Text Encode* (`FORJA_PROMPT`) > *KSampler* > *VAE Decode* > *Save Image*. 512x512.
- Su licencia: lo que generes es tuyo (uso comercial permitido); el modelo no se puede redistribuir. No uses copias del modelo subidas por terceros.

### `rig_mia_api.json` (rig automático)
- Instala por *ComfyUI Manager* el pack **ComfyUI-BrainDead** (nodo *BD AutoRig (Make-It-Animatable)*): convierte una malla humanoide en un FBX con esqueleto **compatible con Mixamo**. Make-It-Animatable es Apache 2.0.
- Workflow: nodo que carga la malla (título `FORJA_MESH`) > *BD AutoRig (Make-It-Animatable)* (activa `no_fingers` si no vas a animar dedos) > guardar FBX.
- Forja sube la malla a `ComfyUI/input/3d/` y pone esa ruta en el nodo `FORJA_MESH`. Si tu nodo espera otro formato de ruta, cambia `[comfy] mesh_subfolder`.
- Para criaturas no humanoides existe **ComfyUI-UniRig** (UniRig); revisa su licencia antes de usarlo comercialmente.
