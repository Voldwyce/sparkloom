---
name: sparkloom-motion
description: Vídeos hechos como código con Sparkloom: motion graphics, explicativos, intros, títulos animados, visualizaciones de datos, escenas 3D en Three.js, vídeos verticales para TikTok/Reels/Shorts, tráilers con texto y música. Claude escribe la animación en un index.html (Canvas, SVG, GSAP, Three.js, shaders, Web Audio) y Sparkloom la graba a MP4 fotograma a fotograma. Úsala cuando pidan un vídeo animado, un explicativo, un motion graphic, una intro o un vídeo para redes.
---

# Motion graphics como código

Banco de ideas: 703 prompts reales de vídeos hechos así (`referencias/videos.json`, MIT, ver ORIGEN.md).

## 1. Entender el encargo (pregunta solo lo que falte, con AskUserQuestion)

- Formato: vertical 9:16 (redes, por defecto si dicen TikTok/Reels/Shorts), 16:9 (YouTube, tráiler), 1:1, 4:5.
- Duración (si no la dicen: 15–30 s en redes, 60–120 s un explicativo).
- Sonido: sin sonido · sintetizado en la página (Web Audio) · música/voz de ElevenLabs o local (`sparkloom-sonido`).
- Estilo y marca: colores, tipografía, si sale el juego o un asset de Sparkloom (render, sprites, capturas).

## 1b. Película con estilo (Lemo-Opuscar)

Si piden una película con un estilo visual reconocible (óleo, acuarela, ukiyo-e, anime de los 80, maqueta, plano
técnico, noticiario, satélite, despiece de producto...) o un explicativo cuidado de 30–90 s, usa la biblioteca de
estilos de Lemo-Opuscar en vez de partir de cero. Instalación una vez: `sparkloom herramienta opuscar` (va a
`externos/lemo-opuscar`, no se sube a git; pide Node 20+, **ffmpeg 7+** y Python 3.11+).

1. `sparkloom motion estilos ["<tema o estilo>"]` → slug, categoría, usos y si dibuja con un generador de imágenes (✦).
   Propón 2–3 que encajen con el tema y su STYLE.md.
2. Sigue `externos/lemo-opuscar/AGENTS.md` con `LIB` = esa carpeta, como dice su skill (`plugin/skills/lemo-opuscar/SKILL.md`):
   tratamiento, producción con sus herramientas (`node core/render/...`) y entrega (DIRECTOR.md §11). La carpeta
   del proyecto, en `out/<perfil>/motion/<nombre>/`.
3. Cambios de Sparkloom sobre su guía:
   - **Estilos ✦ (imágenes)**: no hay Codex; haz las imágenes con `sparkloom concept "<su prompt>"` (ComfyUI local)
     y guárdalas con los nombres que piden sus scripts. Si el estilo no queda, propón otro.
   - **Voz**: Kokoro/Qwen3-TTS locales (`sparkloom voice`) o ElevenLabs (pago: pregunta). No uses Edge TTS ni Doubao.
   - **Efectos y música**: `sparkloom oido hacer` (gratis), `sparkloom music` o ElevenLabs. Revisa la mezcla
     con `sparkloom oido repasar pelicula.mp4` si está la escucha instalada.
4. Licencia: las películas son del usuario, también para vender, sin crédito. Las guías y STYLE.md (CC BY-NC 4.0 con
   permiso para hacer películas propias y de clientes) **no se copian a Sparkloom ni se reparten**; si Sparkloom se
   vende como producto o servicio, hace falta su licencia comercial. Lo que se use de terceros (fuentes, música,
   imágenes) lleva su propia licencia: apúntala.

## 2. Buscar ideas antes de escribir

`sparkloom motion ideas "<tema en inglés>" [--categoria motion|explainer|3d|interactive] [--tecnica canvas|svg|threejs|gsap|shader|audio] [--completos]`
Léelos para sacar estructura, ritmo y técnica; no copies un prompt entero sin decirlo. Si te inspiras en uno
concreto, cita al autor y su publicación (vienen en el resultado).

## 3. Escribir la animación con el contrato de Sparkloom

Empieza con `sparkloom motion nuevo <carpeta> --plantilla canvas|gsap|threejs --formato 9x16 --duracion 20`
y reescribe el código. Reglas (las mismas que repiten los mejores prompts del banco):
- **Un solo index.html autónomo**; sin recursos externos salvo librerías por CDN (three, gsap) o archivos de la
  misma carpeta (renders, sprites, audio de Sparkloom).
- **Una sola línea de tiempo manda sobre todo**: `window.SPARKLOOM = { duration, seek(t), audio(ctx) }`.
  `seek(t)` dibuja exactamente el instante t (sin estado acumulado ni aleatorio sin semilla): así se puede
  saltar con `?t=12`, grabar a cualquier fps y repetir igual.
- **Sonido sincronizado**: `audio(ctx)` programa los sonidos en el AudioContext que recibe, con los mismos
  tiempos que las escenas. Nada de `new AudioContext()` dentro de seek.
- **Escenas con principio y fin** (`[inicio, fin, dibujar(p)]`) y curvas de easing; el texto, legible a la
  resolución final (mínimo ~4 % del ancho en vertical) y con márgenes seguros (10 % arriba y abajo en vertical).
- **Aleatorio con semilla** (p. ej. mulberry32) para partículas, ruido y estrellas.
- Three.js: `preserveDrawingBuffer: true` y renderizar dentro de `seek`. GSAP: timeline en pausa y `tl.seek(t)`.
Si la página no cumple el contrato, `grabar` congela igualmente el reloj (requestAnimationFrame, performance.now,
Date, setTimeout y animaciones CSS), pero el contrato es lo fiable.

## 4. Grabar y revisar

`sparkloom motion grabar <carpeta|index.html> --formato 9x16 --fps 30 [--audio musica.mp3]`
Devuelve el MP4, los fotogramas y `<nombre>_hoja.png` (12 fotogramas repartidos). **Mira siempre la hoja (Read)**
y los `errores_js`; si algo falla, corrige y vuelve a grabar. Para iterar rápido: `--fps 10` y formato pequeño
(`--ancho 540 --alto 960`); la versión final a 30 o 60 fps. Entrega el MP4 al usuario.

## 5. Combinar con el resto de Sparkloom

- Renders (`sparkloom render`), sprites (`sparkloom limpiar`), capturas del juego (`sparkloom play`) como imágenes
  de la carpeta del vídeo.
- Música/voz/efectos: `sparkloom eleven ...` (pago, pregunta antes) o `sparkloom-sonido` local, y `--audio`.
- Tráiler a partir de gameplay grabado: `sparkloom trailer` (montaje de clips); motion para títulos y créditos.
