# Qué comprar (todo local, licencias perpetuas)

Precios de diciembre de 2026, en euros con IVA. Pueden cambiar.

## Imprescindible

| Qué | Para qué | Precio |
|---|---|---|
| **Quad Remesher "For ALL softwares"**, licencia Pro perpetua (exoside.com) | Retopología de calidad (Claude la maneja vía blender-mcp) | **~155 €** (~146 € si pagas en dólares con Revolut) |
| **Aseprite** (Steam) | Claude lo maneja por CLI y MCP: empaqueta animaciones, retoca y exporta | **16,79 €** |

**Total: ~172 €**

Las licencias *Indie* de Quad Remesher son más baratas pero **no permiten uso comercial**.

## Opcional: 3D de alto nivel

Nada de esto es necesario (Forja ya hornea lightmaps y hace efectos sin ellos), pero ahorra mucho tiempo si vas a por gráficos "AAA":

| Qué | Para qué | Precio |
|---|---|---|
| **EmberGen** (JangaFX), licencia permanente indie | Fuego, humo y explosiones simulados en tiempo real y exportados como hojas de frames (flipbooks): `forja vfx --watch <carpeta>` instala solo cada hoja que exportes. Aún no se puede manejar por código (JangaFX promete API para el 1.er trimestre de 2027), así que el diseño del efecto es manual. Windows y Linux | **~300 $** pago único con 12 meses de actualizaciones (mantenimiento opcional después). Ingresos < 1 M$ |
| **Light Bake** (Superhive / Blender Market), opcional | Lightmaps **sin ruido** y **probes** (luz para personajes que se mueven por una escena horneada), con exportación glTF. Merece la pena en juegos three.js con escenas grandes horneadas; en Godot no hace falta (LightmapGI ya lo hace) | **25 $**, GPL, Blender 4.2 a 5.2 |

Alternativas gratis a EmberGen (ninguna igual de rápida): **Niagara Fluids + Niagara Baker** de Unreal (simulación en GPU y exporta la hoja de frames; revisa la EULA de Unreal si el juego no es de Unreal), **Mantaflow** de Blender (más lento) y hojas ya hechas con licencia CC0 (las de Unity y los VDB gratis de JangaFX). Todas entran con `forja vfx --from-frames`. Y sin salir de Forja: `forja vfx --motor blender` simula con Mantaflow o anima volúmenes de ruido en Blender, automáticamente.

Gratis y en la misma línea que Light Bake: **The Lightmapper** (addon de Blender con eliminación de ruido, pero parado en Blender 3.x) y **three.quarks** (MIT, editor visual de partículas para three.js).

## Ya no hace falta

- **Retro Diffusion**: su modelo local es de la generación SD 1.5 y nadie ha demostrado que supere a los motores gratis con el postprocesado de Forja. Lo sustituyen Z-Image Turbo y SDXL con LoRAs de pixel art.

- **Auto-Rig Pro**: lo sustituye Make-It-Animatable (gratis, Apache 2.0, esqueleto compatible con Mixamo, sin marcadores).
- **Image to 3D 3**: Forja ya hace lo mismo con ComfyUI.

## Gratis

- ComfyUI, TRELLIS.2 (MIT), Z-Image Turbo y FLUX.2 klein 4B (Apache 2.0)
- LoRAs de pixel art: `tarn59/pixel_art_style_lora_z_image_turbo`, `reverentelusarca/elusarca-pixel-art-style-lora-zimage-turbo`, `nerijs/pixel-art-xl`, `Limbicnation/pixel-art-lora` (revisa la licencia de cada una antes de vender)
- ComfyUI-BrainDead (Make-It-Animatable)
- Blender, blender-mcp, aseprite-live-mcp, Godot 4
- Mixamo (cuenta gratis de Adobe) para la biblioteca de animaciones
- 3D de alto nivel: three.js WebGPU (MIT), Spark (MIT, Gaussian splats en three.js), TripoSplat (MIT), Qwen 360 Diffusion (MIT), gltf-transform y KTX-Software (KTX2), Steam Audio (Apache 2.0, sonido espacial con oclusión; para Godot, godot-steam-audio, MIT)
- Sonido: ACE-Step 1.5 (MIT, música), Kokoro y Qwen3-TTS (Apache 2.0, voces), Chatterbox (MIT, clonado de voz), MOSS-SoundEffect v2.0 (Apache 2.0, efectos y ambientes), Stable Audio 3 Small (efectos; licencia comunitaria gratis por debajo de 1 M$ de ingresos al año, con registro en stability.ai)
- ffmpeg (sonido, grabaciones y tráilers)
- Multijugador: Colyseus (MIT, servidor y SDK para web, Godot, Unity...) y la red integrada de Godot (ENet)
- OhMyGame (Apache 2.0): integración opcional con `forja servir` y su plugin en `integrations/ohmygame/forja-local`

## No usar

- **Hunyuan3D** y otros modelos "Tencent Hunyuan": su licencia excluye la Unión Europea.
- **FLUX.2 klein 9B / FLUX.2 dev**: no permiten uso comercial.
- **MusicGen, AudioGen, XTTS v2, MMAudio y Woosh (pesos públicos)**: sus pesos no permiten uso comercial.

## Hardware

Nada más si tienes una GPU NVIDIA con 12 GB de VRAM o más (16 GB recomendados para TRELLIS.2 y la música).
