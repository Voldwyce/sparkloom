# Workflows de ComfyUI

Sparkloom no trae los workflows dentro: los exportas tú desde tu ComfyUI, así siempre coinciden con tus nodos y modelos. Se hace una vez (o pídeselo a Claude con la skill `sparkloom-setup`).

## Cómo exportar (todos)

1. Abre el workflow en ComfyUI y comprueba que funciona dándole a *Run*.
2. Pon **títulos** a los nodos que Sparkloom tiene que cambiar (clic derecho en el nodo > *Title*):

| Título | Nodo | Cuándo |
|---|---|---|
| `SPARKLOOM_PROMPT` | CLIP Text Encode del prompt positivo | texto -> imagen |
| `SPARKLOOM_NEG` | CLIP Text Encode negativo | si existe |
| `SPARKLOOM_IMAGE` | Load Image de entrada (vista frontal) | solo si hay más de un Load Image |
| `SPARKLOOM_IMAGE_SIDE` / `SPARKLOOM_IMAGE_BACK` | Load Image de las vistas lateral y trasera | `trellis2_mv` |
| `SPARKLOOM_MESH` | nodo que carga la malla (Load 3D o similar) | rigging |
| `SPARKLOOM_IMAGE_2` | segunda imagen de referencia | `edit` (opcional) |
| `SPARKLOOM_LORA` | LoraLoader del estilo de tu juego | opcional: si el perfil no tiene LoRA, Sparkloom lo pone a fuerza 0 |
| `SPARKLOOM_MASK` | Load Image de la máscara | `inpaint` |
| `SPARKLOOM_SEED` | nodo de semilla | opcional |
| `SPARKLOOM_SIZE` | Empty Latent Image (width/height) | opcional |
| `SPARKLOOM_DURATION` | nodo con los segundos (latente de audio vacío) | sonido |
| `SPARKLOOM_LYRICS` | nodo con la letra | música, si la letra va en un nodo aparte |
| `SPARKLOOM_VOICE_DESC` | texto que describe la voz | voces (diseño) |
| `SPARKLOOM_AUDIO` | Load Audio con la voz de referencia | voces (clonado) |

3. *Workflow > Export (API)* y guárdalo aquí con el nombre de la tabla.
4. `sparkloom doctor`.

## Qué workflows

| Archivo | Para qué | Obligatorio |
|---|---|---|
| `concept_api.json` | texto -> imagen de concepto (3D) | sí |
| `edit_api.json` | referencia + texto, refinado ("igual pero con capucha") y vistas lateral/trasera | recomendado |
| `trellis2_mv_api.json` | varias vistas -> malla 3D | no |
| `trellis2_api.json` | imagen -> malla 3D | sí |
| `pixel_zimage_api.json` | pixel art con Z-Image Turbo | al menos un `pixel_*` |
| `pixel_flux_api.json` | pixel art con FLUX.2 klein 4B | no |
| `pixel_sdxl_api.json` | pixel art con SDXL + Pixel Art XL | recomendado |
| `pixel_zimage_alt_api.json` | pixel art con Z-Image Turbo y otro LoRA (elusarca) | no |
| `pixel_retro_api.json` | pixel art con Retro Diffusion (SD 1.5, viene hecho) | no: solo si tienes su checkpoint |
| `inpaint_api.json` | retoque de texturas con IA (`fix-texture`) | no (sin él, retoque local) |
| `rig_mia_api.json` | rig automático de humanoides | para personajes |
| `rig_unirig_api.json` | rig automático de criaturas | para criaturas |
| `hdri_api.json` | cielo/entorno 360° (`sparkloom hdri`) | para 3D |
| `splat_api.json` | imagen -> Gaussian splat (`sparkloom splat`) | no |

Sparkloom usa **todos** los `pixel_*` que existan (menos los que piden un modelo que tu ComfyUI no tiene): genera con cada uno y te los pone juntos para elegir (`--engines zimage,flux` para limitar).

### `trellis2_api.json` (imagen -> 3D)
- ComfyUI actualizado (TRELLIS.2 nativo desde la v0.34).
- *Templates* > **"Pixal3D & TRELLIS.2: Image to Model"**. Da igual cómo dejes el nodo **Boolean (Switch to Trellis2)**:
  Sparkloom lo pone según `[comfy] motor_3d` (por defecto `pixal3d`, o `model3d --motor trellis2`). Con TRELLIS.2 la
  textura sale oscura y cambia de tono en zonas claras (piel marrón o roja en personajes); Pixal3D (MIT) la respeta.
- Título `SPARKLOOM_IMAGE` en el *Load Image*.
- Si Sparkloom no encuentra el GLB, pon la carpeta `output` de ComfyUI en `sparkloom.toml > [comfy] output_dir`.

### `concept_api.json`
- Plantilla de texto a imagen con **Z-Image Turbo** (Apache 2.0, rápido en 16 GB). Alternativa: FLUX.2 klein **4B** (Apache 2.0). Ojo: FLUX.2 klein 9B y FLUX.2 dev **no** permiten uso comercial.
- 1024x1024, sin LoRAs. Títulos `SPARKLOOM_PROMPT` (y `SPARKLOOM_SIZE`).

### `pixel_zimage_api.json` (recomendado)
- Z-Image Turbo + LoRA `tarn59/pixel_art_style_lora_z_image_turbo` (archivo `pixel_art_style_z_image_turbo.safetensors` en `models/loras/`). ComfyUI tiene una plantilla oficial que ya lo usa: parte de ella.
- Título `SPARKLOOM_PROMPT`.

### `pixel_flux_api.json` (opcional)
- FLUX.2 klein 4B + LoRA `Limbicnation/pixel-art-lora` (su repo trae `comfyui_workflow.json`). Suele dar fondo transparente.

### `pixel_sdxl_api.json` (recomendado)
- SDXL 1.0 base + LoRA `nerijs/pixel-art-xl`. El clásico de la comunidad: en comparativas, SDXL da píxeles más auténticos que FLUX, que tiende a suavizar.

### `pixel_zimage_alt_api.json`
- Igual que `pixel_zimage`, pero con el LoRA `reverentelusarca/elusarca-pixel-art-style-lora-zimage-turbo` (sin palabra clave: basta con "pixel art" en el prompt, que Sparkloom ya pone). Según su autor, Z-Image ya sabe hacer pixel art y este LoRA añade detalle.

### `rig_mia_api.json` (rig automático)
Lo usan `sparkloom rig` y `character` para humanoides: esqueleto **compatible con Mixamo** (22 huesos `mixamorig:*`,
sin dedos) y la malla en pose T, en GLB con su textura. Make-It-Animatable: código MIT, pesos Apache-2.0.
- Pack **ComfyUI_Make-It-Animatable** (speige, MIT): `git clone https://github.com/speige/ComfyUI_Make-It-Animatable
  custom_nodes/comfyui_make-it-animatable`. Corre en su propio entorno de Python 3.11 (`Make_It_Animatable/venv311`).
- Necesita los esqueletos de referencia `bones*.fbx` del dataset **jasongzy/Mixamo** de Hugging Face, de acceso
  restringido: el usuario acepta sus condiciones en la web y hace login (`python -c "from huggingface_hub import login;
  login()"` con el Python de ComfyUI; en el portable, `hf.exe` viene roto).
- En Windows, tres arreglos (comprobados con una RTX 5080):
  - el Python base del entorno debe estar fuera de `AppData` (p. ej. `C:\ComfyUI\python311`): si ComfyUI
    se arranca desde la terminal de la app, no ve el Python que uv deja en `AppData\Roaming` ("No Python at ...");
  - `pytorch3d` debe ir compilado para su torch 2.7 cu128 (rueda `pytorch3d-0.7.9+pt2.7.0cu128` de
    MiroPsota/torch_packages_builder), no la `pt2.1.2cu121` de su requirements;
  - en `nodes.py`, el ejecutable `venv311/Scripts/python.exe` con `.exe`.
- Workflow: el nodo *Make-It-Animatable (Auto-Rig Mesh)* con título `SPARKLOOM_MESH` y un *Preview Any* como salida.
  Sparkloom le pasa la ruta absoluta de la malla subida a `input/3d/` (campo `input_model_path`).
- Revisa siempre el resultado con una pose de prueba antes de animar.
- Para criaturas no humanoides existe **ComfyUI-UniRig** (UniRig); revisa su licencia antes de usarlo comercialmente.

### `edit_api.json` (referencia + texto, refinado y vistas)
- Un modelo de **edición de imagen** que acepte una imagen de referencia y una instrucción: FLUX.2 klein 4B (edición con referencia, Apache 2.0) o Qwen-Image-Edit (revisa su licencia).
- *Load Image* (`SPARKLOOM_IMAGE`, y opcionalmente `SPARKLOOM_IMAGE_2`) > modelo de edición > *Save Image*. Prompt (`SPARKLOOM_PROMPT`): Sparkloom escribe la instrucción (vista trasera, "igual pero con capucha" o la descripción completa si partes de una referencia).
- Lo usan `views`, `refine` y `concept/make3d --ref`.
- Revisa siempre que la vista generada sea el mismo objeto: si inventa cosas, mejor no usarla.

### `spritecast_api.json` (SpriteCast: dibujar sobre la guía 3D, opcional)
Lo usa `sparkloom spritecast` (skill `sparkloom-spritecast`). Edición con **varias referencias**: la 1 es siempre la guía (maniquí,
bloques o modelo renderizado con la cámara del juego) y las siguientes, el diseño del personaje y el estilo.
- Modelo: **Qwen-Image-Edit-2511** (Apache 2.0; hasta 3 referencias con `TextEncodeQwenImageEditPlus`, mejor consistencia
  de personaje; con la LoRA Lightning de 4 pasos va rápido) o **FLUX.2 klein 4B** (Apache 2.0; hasta 4 referencias, cabe
  en ~13 GB). **No** FLUX.2 klein 9B ni FLUX.2 dev: licencia no comercial.
- Nodos: `SPARKLOOM_PROMPT` en el texto, `SPARKLOOM_IMAGE`, `SPARKLOOM_IMAGE_2`, `SPARKLOOM_IMAGE_3` (y `SPARKLOOM_IMAGE_4` si el modelo
  admite 4) en los *Load Image*, `SPARKLOOM_SIZE` en el latente vacío y `SPARKLOOM_SEED` en el sampler. Si SpriteCast manda más
  imágenes que huecos, Sparkloom junta las sobrantes en la última; si manda menos, repite la guía.
- Sin `SPARKLOOM_NEG`: los prompts de SpriteCast ya dicen lo que no debe aparecer.

### `nivel_pintar_api.json` y `nivel_rellenar_api.json` (trompe: niveles enteros, opcionales)
Los usa `sparkloom texturizar-nivel` (skill `sparkloom-nivel`). Si no existen, usa `edit_api.json` y `inpaint_api.json`.
- **nivel_pintar**: edición de una vista entera. Le llega el render gris del nivel (o con parte ya pintada) y una
  descripción de cómo debe quedar. **FLUX.2 klein 4B** (Apache 2.0) en modo edición: `SPARKLOOM_IMAGE`,
  `SPARKLOOM_PROMPT`, `SPARKLOOM_SIZE` (cuadrado, 1024) y `SPARKLOOM_SEED`.
- **nivel_rellenar**: inpainting. Lo mismo más *Load Image (as Mask)* canal rojo con título `SPARKLOOM_MASK` (blanco =
  pintar). FLUX.2 klein 4B con *InpaintModelConditioning* o un modelo de inpaint SDXL.
- Que el modelo **no mueva los bordes**: trompe proyecta cada píxel sobre la geometría y un borde desplazado deja
  costuras. Si los ves, baja la *denoise* del relleno o sube los pasos.

### `anymove_video_api.json` (anymove: vídeo de dos cámaras, opcional)
Lo usa `sparkloom anymove film` (skill `sparkloom-anymove`). Si no existe, usa `vfx_video_api.json`.
- Plantilla oficial *Wan 2.2 14B Image to Video* (Apache 2.0; con GGUF Q4/Q5 si tienes 12–16 GB) o *Wan 2.2 5B TI2V*.
- `SPARKLOOM_IMAGE` en el Load Image, `SPARKLOOM_PROMPT` en el texto, `SPARKLOOM_SEED` en el sampler y
  `SPARKLOOM_SIZE` en el nodo *WanImageToVideo*: Sparkloom pone ancho, alto (el aspecto del fotograma de referencia,
  832 de ancho) y la duración (5 s × fps + 1). Si la duración va en otro nodo, ponle `SPARKLOOM_FRAMES`.
- fps en `sparkloom.toml > [anymove] fps`: 16 para la 14B, 24 para la 5B. Ancho en `[anymove] width`.
- Termina en *Save Video* / *Video Combine* (MP4).
- Desactiva cualquier LoRA de velocidad que cambie el encuadre: las dos cámaras deben quedarse quietas.

### `trellis2_mv_api.json` (varias vistas, opcional)
- Solo si tu nodo de TRELLIS en ComfyUI admite varias imágenes de entrada (el TRELLIS original tenía modo multi-imagen; compruébalo en el nodo que instales). Tres *Load Image*: `SPARKLOOM_IMAGE`, `SPARKLOOM_IMAGE_SIDE`, `SPARKLOOM_IMAGE_BACK`.
- Si no existe, Sparkloom usa `trellis2` con la vista frontal y las otras vistas solo sirven para revisar.

### `rig_unirig_api.json` (criaturas)
Lo usan `sparkloom rig --kind creature` y `character --kind creature`: esqueleto propio para cuadrúpedos, pájaros y
monstruos (UniRig, código y pesos MIT). Las animaciones de Mixamo no sirven para criaturas: se animan aparte.
- Pack **ComfyUI-UniRig** (PozzettiAndrea, GPL-3; la licencia del nodo no afecta a tus modelos): `git clone` en
  `custom_nodes`, `pip install -r requirements.txt` con el Python de ComfyUI y `python install.py` (crea con `comfy-env`
  un entorno aislado con su propio Blender y las ruedas de CUDA).
- Workflow: *UniRigLoadMesh* (título `SPARKLOOM_MESH`) > *UniRigLoadModel* > *UniRigAutoRig* con el esqueleto
  `articulationxl` > *Preview Any*. Sale un FBX; Sparkloom lo deja además en GLB con los pies en el suelo y la altura
  de la malla de entrada (UniRig la centra y la escala ×2).
- *UniRigLoadMesh* elige la malla de un desplegable que se fija al arrancar ComfyUI: Sparkloom sube siempre
  `input/3d/sparkloom_rig.glb`. La primera vez te pedirá reiniciar ComfyUI (y, si sigue sin verla, borrar
  `.metadata_cache.pkl` del entorno de comfy-env).
- En Windows, `comfy-env` 0.4.1 descartaba los nodos porque el proceso de escaneo revienta al cerrarse (DLL de torch)
  con el resultado ya escrito: se parchea `comfy_env/isolation/metadata.py` para aceptar el resultado si se puede leer.

### LoRA de estilo de tu juego (opcional)
Cuando entrenes uno con `sparkloom train-style`, añade un *Load LoRA* titulado `SPARKLOOM_LORA` en `concept`, `edit` y los `pixel_*` (entre el modelo y el sampler) y vuelve a exportarlos. Sparkloom pone el archivo y la fuerza del perfil, o fuerza 0 si el perfil no tiene LoRA.

### `textura_api.json` (materiales repetibles, opcional)
Lo usa `sparkloom material` (si falta, usa `concept` y funde los bordes, que deja "fantasmas").
- Copia de `concept_api.json` con dos nodos de Sparkloom (`comfy_nodes/sparkloom-tiling`, MIT; instálalos con
  `sparkloom herramienta nodos` y reinicia ComfyUI): *Modelo en mosaico* entre el modelo y el KSampler, y
  *Decodificar VAE en mosaico* en lugar del VAE Decode. Vale para cualquier modelo (Z-Image, FLUX, SDXL): desplaza el
  latente al azar en cada paso, así la imagen sale continua de un borde al opuesto.

### `inpaint_api.json` (retoque de texturas con IA, opcional)
- Plantilla de inpainting de ComfyUI con un modelo que lo soporte (FLUX.2 klein 4B o SDXL inpaint).
- *Load Image* de la textura (`SPARKLOOM_IMAGE`), *Load Image (as Mask)* canal rojo (`SPARKLOOM_MASK`), prompt (`SPARKLOOM_PROMPT`) > *Save Image*.
- Sin este workflow, `fix-texture` rellena la zona difundiendo los colores del borde: vale para manchas y costuras pequeñas.

## Sonido

Todos opcionales: crea los que vayas a usar. Sparkloom recorta, normaliza, hace bucles y convierte a OGG por su cuenta (con ffmpeg), así que el workflow solo tiene que generar.

| Archivo | Modelo recomendado | Licencia |
|---|---|---|
| `audio_sfx_api.json` | **MOSS-SoundEffect v2.0** (recomendado) o Stable Audio 3 Small SFX | Apache 2.0 / Stability Community (gratis < 1 M$/año, registro) |
| `audio_ambience_api.json` | el mismo de efectos con más segundos (si no existe, Sparkloom usa `audio_sfx`) | igual |
| `audio_music_api.json` | ACE-Step 1.5 (plantilla oficial de ComfyUI) | MIT |
| `audio_voice_api.json` | Qwen3-TTS (diseño por texto) o Chatterbox (clonado) o Kokoro (rápido) | Apache / MIT / Apache |

### `audio_music_api.json`
Plantilla oficial de ACE-Step 1.5. `SPARKLOOM_PROMPT` en el nodo de texto (los *tags*: género, instrumentos, ánimo, bpm); si la letra está en ese mismo nodo, Sparkloom la rellena sola (`[instrumental]` por defecto). `SPARKLOOM_DURATION` en el latente de audio vacío. `SPARKLOOM_SEED` en el sampler.

### `audio_sfx_api.json`
**Recomendado: MOSS-SoundEffect v2.0** (OpenMOSS, Apache 2.0, 48 kHz, hasta 30 s, sin registro ni límite de ingresos). En ComfyUI Manager busca "MOSS SoundEffect v2" (nodos de HuizhiXu): *Loader* > *Generate* > *Unload* (libera unos 11 GB de VRAM) > *Save Audio*. Pesos de `OpenMOSS-Team/MOSS-SoundEffect-v2.0` en `ComfyUI/models/moss-soundeffect-v2/`. Pon `SPARKLOOM_PROMPT` y `SPARKLOOM_DURATION` en el nodo *Generate* (el negativo del mismo nodo lo rellena Sparkloom solo) y `SPARKLOOM_SEED` si tiene semilla. Ojo: tarda casi lo mismo pidas 2 s o 30 s.

Alternativa:
Workflow de Stable Audio con el checkpoint de efectos. `SPARKLOOM_PROMPT`, `SPARKLOOM_NEG` (si hay), `SPARKLOOM_DURATION` (segundos) y `SPARKLOOM_SEED`. Cada variación usa otra semilla.

### `audio_voice_api.json`
El que trae Sparkloom usa los nodos propios *Qwen3-TTS diseñar/clonar voz* (`comfy_nodes/sparkloom-qwen3tts`): corren en su propio entorno con transformers 4.57, porque el de ComfyUI (5.x) rompe Qwen3-TTS. `sparkloom herramienta nodos` los copia y crea ese entorno; los modelos van en `models/tts/Qwen3TTS/` (Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign y -Base, Apache-2.0). Vale también otro nodo de TTS de la comunidad (Chatterbox, Kokoro). `SPARKLOOM_PROMPT` en el texto a decir. Para fijar una voz por personaje:
- **Diseño** (Qwen3-TTS VoiceDesign): `SPARKLOOM_VOICE_DESC` en el campo de instrucciones de la voz.
- **Clonado** (Chatterbox, Qwen3-TTS Base): `SPARKLOOM_AUDIO` en el Load Audio de referencia.
Si el workflow tiene ambos, `sparkloom cast --desc` diseña la voz una vez y luego todas las líneas se clonan de esa muestra, así suena igual siempre.

**No uses** MusicGen, AudioGen ni XTTS: sus pesos no permiten uso comercial.

## Efectos visuales con IA (opcional)

### `vfx_video_api.json` (Wan 2.2 imagen a vídeo, Apache 2.0)
Plantilla oficial de ComfyUI *Wan 2.2 14B Image to Video* (o la 5B si tienes menos VRAM). `SPARKLOOM_IMAGE` en el Load Image de la imagen inicial, `SPARKLOOM_PROMPT` en el texto, `SPARKLOOM_SEED` en el sampler. Que termine en un nodo que guarde el vídeo (Save Video / Video Combine). Sparkloom genera antes la imagen clave del efecto sobre fondo negro, saca los fotogramas, convierte el negro en transparencia y lo pasa a pixel art.

Hay un LoRA de Wan 2.2 para animar sprites en pixel art (`styly-agents/Wan2-2-pixel-animate`), pero su ficha no aclara la licencia del adaptador: úsalo solo si lo confirmas.

El motor recomendado para efectos de pixel art no es la IA sino **spritefx** (MIT): lo instala `scripts/setup.ps1` en `externos/spritefx`.

### `hdri_api.json` (cielo y entorno 360°)
- Opción A: *Templates* > **"Equirectangular HDR Skybox Generator"** (plantilla oficial de ComfyUI).
- Opción B: Qwen-Image (el original de 20B, Apache 2.0; **no** Qwen-Image 2.1, que es solo para investigación) + LoRA **Qwen 360 Diffusion** (`ProGamerGov/qwen-360-diffusion`, MIT). Lienzo **2:1** (2048x1024); Sparkloom ya pone "equirectangular 360 degree panorama" en el prompt.
- Títulos `SPARKLOOM_PROMPT` y `SPARKLOOM_SIZE`. Guarda **PNG** (o `.hdr`): Sparkloom cierra la costura izquierda/derecha, suaviza los polos y lo pasa a HDR (`.hdr`) con el sol y las luces por encima de 1 para que iluminen y reflejen.
- Sin IA: `sparkloom hdri --from tu_panorama.png` (o un `.hdr` de Poly Haven, CC0).

### `splat_api.json` (imagen -> Gaussian splat)
- *Templates* > **"TripoSplat: Image to Gaussian Splat"** (ComfyUI ≥ 0.23; TripoSplat es MIT). Para personajes y props estilizados, la variante **"Idol"** usa los mismos nodos.
- Título `SPARKLOOM_IMAGE` en el *Load Image*. Sparkloom recoge el `.spz` (o `.ply`) que guarda la plantilla.
- Para escenas enteras recorribles (panorama -> vuelo de cámara -> splat) existe ComfyUI-SplatKit; revisa las licencias de sus nodos antes de vender.

### `pixel_retro_api.json` (Retro Diffusion, opcional)
- Viene hecho. Copia **un** checkpoint de Retro Diffusion (de pago) a `ComfyUI/models/checkpoints`; el
  workflow usa `RetroDiffusion24x-64xModel.safetensors` (SD 1.5, 512 px, sprites de ~32 px). Para otro tamaño cambia
  `ckpt_name` (16x o 128x).
- Lleva un negativo fijo «sin suelo ni escena»: sin él, a veces pinta el barril encima de una mesa.
- Solo con permiso escrito del autor (su EULA no permite uso comercial); los `.safetensors` no se suben a git ni van en el zip.
