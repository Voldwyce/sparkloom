# Qué comprar

Precios de diciembre de 2026, en euros con IVA. Pueden cambiar.

## Servicios de pago que usa Sparkloom (desde la 4.2)

Solo para lo importante y único; lo demás se busca en la biblioteca o se genera en local (regla en la skill `sparkloom`).
Ninguno guarda la clave en el repo: van en variables de entorno de tu PC (`setx MESHY_API_KEY "..."`, `PIXELLAB_API_KEY`, `ELEVENLABS_API_KEY`).

| Servicio | Para qué | Plan | Licencia de lo generado |
|---|---|---|---|
| **Meshy** | Modelos 3D importantes, retexturizado, rig y animación por API | Pro (desde ~20 €/mes; mira las ofertas anuales) | De pago: tuyo, uso comercial. La comunidad publica en CC0 |
| **PixelLab** | Personajes pixel art, rotaciones a 4/8 direcciones y animaciones por API | Tier 1, 12 $/mes, mensual (pausar los meses sin pixel art) | Uso comercial; no se puede usar para entrenar modelos |
| **ElevenLabs** | Voces, efectos y música (Eleven Music) por API | Starter o superior | Comercial según plan; cine, TV y grandes estudios piden Enterprise |

`sparkloom creditos` dice cuánto queda, cuánto caduca y cuándo, y propone usar lo que se va a perder con la `cola` de mejoras.

**Retro Diffusion (extensión de Aseprite, 65 $, opcional):** su EULA prohíbe modificarla, combinarla con otro
software y usar el software o los modelos con fines comerciales. Úsala **solo a mano dentro de Aseprite** y pasa lo
exportado por `sparkloom limpiar`; el motor `retro` de ComfyUI necesita permiso escrito del autor.

## Imprescindible (local)

**Nada: 0 €.** Lo que antes era de pago tiene sustituto gratis que Sparkloom instala o compila por ti:

| Antes (de pago) | Ahora (gratis) | Cómo | Diferencia |
|---|---|---|---|
| Quad Remesher (~155 €) | **QRemeshify** (GPL-3, QuadWild Bi-MDF) | `sparkloom herramienta qremeshify`; desde entonces `--kind character/creature` lo usa solo (`--retopo auto`) | Parecida. Mejor en piezas con agujeros y aristas duras; peor en formas en espiral. Si falla, Sparkloom cae a QuadriFlow |
| Aseprite (16,79 €) | **Aseprite compilado** desde su código oficial | `sparkloom herramienta aseprite` (en Windows, `--deps` instala Git, CMake, Ninja y VS Build Tools con winget) | Ninguna: es el mismo programa. Su EULA permite compilarlo para ti y vender lo que hagas; **no** permite pasar el ejecutable a nadie |
| UVPackmaster | Empaquetador moderno de Blender (forma cóncava exacta + rotación libre), ya usado por `sparkloom process` y `sparkloom lightmap` | Automático | Algo menos denso. Para apurar a mano: **Packer-IO** (gratis, uso comercial) con **UnwrellaConnect** (MIT, Blender 4.2+) |

Compra solo si notas la diferencia con tus modelos: **Quad Remesher Pro perpetua (~155 €)** para personajes que QRemeshify no deje bien (las licencias *Indie* no permiten uso comercial), o **Aseprite en Steam (16,79 €)** si prefieres actualizaciones automáticas y apoyar a sus autores.

## Opcional: 3D de alto nivel

No hace falta: `sparkloom lightmap` ya hornea sin ruido (OIDN) y `sparkloom vfx --motor blender` hace fuego, humo y explosiones. Solo si un juego concreto lo pide:

| Qué | Para qué | Precio |
|---|---|---|
| **EmberGen** (JangaFX), licencia permanente indie | Fuego, humo y explosiones simulados en tiempo real y exportados como hojas de frames (flipbooks): `sparkloom vfx --watch <carpeta>` instala solo cada hoja que exportes. Aún no se puede manejar por código (JangaFX promete API para el 1.er trimestre de 2027), así que el diseño del efecto es manual. Windows y Linux | **~300 $** pago único con 12 meses de actualizaciones (mantenimiento opcional después). Ingresos < 1 M$ |
| **Light Bake** (Superhive / Blender Market), opcional | Lightmaps **sin ruido** y **probes** (luz para personajes que se mueven por una escena horneada), con exportación glTF. Merece la pena en juegos three.js con escenas grandes horneadas; en Godot no hace falta (LightmapGI ya lo hace) | **25 $**, GPL, Blender 4.2 a 5.2 |

Alternativas gratis a EmberGen (ninguna igual de rápida): **Niagara Fluids + Niagara Baker** de Unreal (simulación en GPU y exporta la hoja de frames; revisa la EULA de Unreal si el juego no es de Unreal), **Mantaflow** de Blender (más lento) y hojas ya hechas con licencia CC0 (las de Unity y los VDB gratis de JangaFX). Todas entran con `sparkloom vfx --from-frames`. Y sin salir de Sparkloom: `sparkloom vfx --motor blender` simula con Mantaflow o anima volúmenes de ruido en Blender, automáticamente.

Gratis y en la misma línea que Light Bake: **The Lightmapper** (addon de Blender con eliminación de ruido, pero parado en Blender 3.x) y **three.quarks** (MIT, editor visual de partículas para three.js).

## Ya no hace falta

- **Auto-Rig Pro**: lo sustituye Make-It-Animatable (gratis, Apache 2.0, esqueleto compatible con Mixamo, sin marcadores).
- **Image to 3D 3**: Sparkloom ya hace lo mismo con ComfyUI.

## Gratis

- ComfyUI, TRELLIS.2 (MIT), Z-Image Turbo y FLUX.2 klein 4B (Apache 2.0)
- LoRAs de pixel art: `tarn59/pixel_art_style_lora_z_image_turbo`, `reverentelusarca/elusarca-pixel-art-style-lora-zimage-turbo`, `nerijs/pixel-art-xl`, `Limbicnation/pixel-art-lora` (revisa la licencia de cada una antes de vender)
- ComfyUI-BrainDead (Make-It-Animatable)
- Blender, blender-mcp, aseprite-live-mcp, Godot 4
- QRemeshify (GPL-3; Sparkloom lo usa como programa aparte, no lo incluye), Packer-IO y UnwrellaConnect (MIT)
- SpriteCast (MIT; se instala aparte en `externos/`), sprite-stacking (MIT), guías y semilla de fallos de OpenGame (Apache 2.0), Qwen-Image-Edit-2511 y FLUX.2 klein 4B (Apache 2.0)
- trompe y anymove (Apache 2.0, patch.gg; se instalan aparte en `externos/`), Wan 2.2 (Apache 2.0)
- Opcional de pago: MiniMax H3 Max en fal para anymove (~0,26 $ por clip de 5 s) si Wan 2.2 no sincroniza las dos vistas de un movimiento
- Descartados: la API de OpenAI y Tripo/Meshy que usa SpriteCast por defecto, fal para trompe (se pinta en local), crowdbricks (corre en Python/TensorRT, no se exporta a los motores) (de pago, en la nube); FLUX.2 klein 9B y dev (no comerciales)
- Mixamo (cuenta gratis de Adobe) para la biblioteca de animaciones
- 3D de alto nivel: three.js WebGPU (MIT), Spark (MIT, Gaussian splats en three.js), TripoSplat (MIT), Qwen 360 Diffusion (MIT), gltf-transform y KTX-Software (KTX2), Steam Audio (Apache 2.0, sonido espacial con oclusión; para Godot, godot-steam-audio, MIT)
- Sonido: ACE-Step 1.5 (MIT, música), Kokoro y Qwen3-TTS (Apache 2.0, voces), Chatterbox (MIT, clonado de voz), MOSS-SoundEffect v2.0 (Apache 2.0, efectos y ambientes), Stable Audio 3 Small (efectos; licencia comunitaria gratis por debajo de 1 M$ de ingresos al año, con registro en stability.ai)
- ffmpeg (sonido, grabaciones y tráilers)
- Multijugador: Colyseus (MIT, servidor y SDK para web, Godot, Unity...) y la red integrada de Godot (ENet)
- OhMyGame (Apache 2.0): integración opcional con `sparkloom servir` y su plugin en `integrations/ohmygame/sparkloom-local`

## No usar

- **Hunyuan3D** y otros modelos "Tencent Hunyuan": su licencia excluye la Unión Europea.
- **FLUX.2 klein 9B / FLUX.2 dev**: no permiten uso comercial.
- **MusicGen, AudioGen, XTTS v2, MMAudio y Woosh (pesos públicos)**: sus pesos no permiten uso comercial.

## Hardware

Nada más si tienes una GPU NVIDIA con 12 GB de VRAM o más (16 GB recomendados para TRELLIS.2 y la música).

## Addons gratis descargados (Gumroad)

`sparkloom addons instalar <carpeta>` los instala en Blender y Aseprite y apunta qué hace cada uno (`sparkloom addons lista`).
GPL/MIT/CC0 (sin problema): BagaPie, Anti-Seam, Texel Density Checker, GeoCables, BY-GEN (contenido oficial CC0),
Easy HDRI, Cloth Builder, Pixel Art Rendering, Clean Rotate, Texture Preview, Block Preview; AdoptPixels y K-Centroid
(CC BY 4.0: crédito al autor). Buildify: gratis también en comercial (no revender el archivo). El resto de .blend
(ciudad abandonada, desierto, edificios anime, hiedra, musgo, terreno, lluvia) y Grungit, Game Rig Tools, Fire Scatter,
Crowds, Water y Tiny Eye: **revisar la licencia de su página antes de vender** algo hecho con ellos.
Descartados: Post USSR Builder (solo Blender 2.93) y SSGI (Blender 4.1 modificado; EEVEE de Blender 5 ya trae GI).

## Bibliotecas gratis conectadas (4.4)

| Fuente | Qué | Licencia | Clave |
|---|---|---|---|
| Poly Haven | Modelos, texturas, HDRIs | CC0 | No |
| ambientCG | Más de 2.000 materiales PBR, HDRIs, modelos | CC0 | No |
| Poly Pizza | Más de 10.000 modelos low poly | CC0 / CC-BY (crédito automático) | Gratis: `setx POLYPIZZA_API_KEY ...` (poly.pizza/settings/api), plan gratis de 3.000 peticiones al mes. Sus condiciones solo piden pagar el uso comercial de la API a quien gana más de 50.000 $ al año; por debajo, gratis también vendiendo juegos |
| Freesound | Efectos de sonido | Solo CC0 y CC BY (las NC se rechazan) | Gratis: `setx FREESOUND_API_KEY ...` (freesound.org/apiv2/apply). Se baja la previsualización HQ; límite de 500 descargas al día |
| Kenney, Quaternius, KayKit | Paquetes de modelos, sonidos y sprites | CC0 | No: se bajan a mano y `sparkloom biblioteca paquete <zip>` |

Rokoko Studio Live (LGPL-3.0): `sparkloom herramienta rokoko` → `sparkloom retarget`.
