---
name: sparkloom-sonido
description: Crea en local el sonido de un juego (efectos con variaciones, ambientes en bucle, música y voces de personajes con reparto fijo) y lo deja listo en el motor. Úsala cuando el usuario pida sonidos, efectos, música, ambiente, voces o diálogos.
---

# Sparkloom Sonido

Todo local con `sparkloom` (ComfyUI + ffmpeg). Cada comando devuelve JSON con medidas y avisos. **No puedes oír**: te guías por las medidas (`avisos`, `costura_bucle`, `bpm_aprox`), la forma de onda (`_ondas.png`, ábrela con Read) y, si está instalada, la escucha de earshot (abajo). La última palabra es del usuario en `sparkloom galeria` (tiene reproductor).

## Orden para un efecto

1. Biblioteca propia (`find`) → 2. Freesound (abajo) → 3. **earshot** (`sparkloom oido hacer`, gratis, CPU, al
momento) → 4. generado en ComfyUI (`sfx`) → 5. ElevenLabs (pago, solo si es importante y lo anterior no basta).

## earshot (efectos en código y oídos)

Instalación: `sparkloom herramienta earshot` (solo hacer) o `--escuchar` (añade los modelos de escucha, ~2 GB, CPU).
- Efecto: `sparkloom oido hacer "wooden door creak" --n 3 --godot` (`--mono` si va posicionado en 3D). Si devuelve
  `aviso` (su catálogo no cubre algo de la petición), pasa al paso 4.
- Juego de golpe: `sparkloom oido conjunto ui|game|arcade|film` (menús, monedas, saltos, golpes, victoria...).
- Escuchar: `sparkloom oido escuchar efecto.ogg "heavy door slam"` → qué suena y cuánto encaja con lo pedido.
  Devuelve `suena_a` (lo que oye), `encaja` (strong, plausible, weak, no match) y el detalle en `<archivo>.escucha.json`.
  El veredicto solo vale para sonidos de algo físico (puerta, agua, pasos, golpes): su vocabulario no tiene «menú» ni
  «subir de nivel», y ahí sale «no match» aunque estén bien. Con grabaciones reales acierta; con sonidos
  estilizados se queda corto. `oido conjunto ... --revisar` escucha todo el conjunto (unos 25 s por sonido) y deja
  `_ondas.png`. En la prueba del 2026-12-09 la puerta y el paso del conjunto `game` no sonaban a eso: mejor
  `oido hacer "a wooden door creaking open"` (sale «strong») o la biblioteca.
  Úsalo en lo que generes (también con `sfx` o ElevenLabs) antes de enseñárselo al usuario, y descarta las tomas
  que no encajen.
- Banda sonora o vídeo: `sparkloom oido repasar mezcla.wav [--video video.mp4]` → eventos, volumen, ritmo, sincronía.
- Licencia: MIT; lo que genera se puede vender sin crédito (sale de grabaciones de dominio público).

## Qué usar

| Petición | Comando |
|---|---|
| Golpe, paso, puerta, disparo, explosión... | `sfx "<descripción en inglés>" --n 4 --godot` (4 variaciones: en Godot un AudioStreamRandomizer; en otros motores, listadas en `sparkloom_manifest.json`, y en web `soundUrl`/`phaserPlay` de `_sparkloom/sparkloom.js` eligen una al azar) |
| Clic, hover, confirmar, error de menú | `sfx "..." --ui --seconds 0.6` |
| Lluvia, viento, zumbido, bosque, cueva | `ambience "..." --seconds 30 --godot` (bucle sin corte) |
| Música de nivel o menú | `music "<género, instrumentos, ánimo, bpm>" --loop --seconds 90 --godot` |
| Tema con letra | `music "..." --lyrics letra.txt` |
| Voces | reparto + `voice` (abajo) |

Escribe los prompts en inglés y concretos: material, acción, distancia y espacio ("heavy wooden door slam in a small tiled bathroom, close"). Para música: género, tempo, instrumentos y emoción, sin nombres de artistas.

## Música que cambia con el juego

- `sparkloom music-layers tema.ogg --godot` → capas calma / tensión / combate, sincronizadas y en compases completos (Demucs si está instalado; si no, por bandas). En Godot: `AudioStreamSynchronized` + `SparkloomMusic.set_intensity(0..1)`; en web: `layeredMusic(...).setIntensity()`.
- Piezas cortas (victoria, derrota, cofre, subir de nivel): `sparkloom music "<descripción>" --stinger`.
- Variantes del mismo tema (exploración y combate): mismo prompt con el mismo bpm y la tonalidad, cambiando solo la energía.

## Voces (reparto fijo)

1. Una voz por personaje, una vez: `cast "Nombre" --desc "anciana ronca, habla despacio"` (la diseña con el modelo de voz y guarda una muestra) o `cast "Nombre" --ref audio.wav` (clona; **solo con permiso de quien habla**). `cast --list` enseña el reparto.
2. Diálogos: `voice "Nombre" "texto"` o, para muchos, un `dialogos.toml` con `[[linea]]` (`personaje`, `texto`, `id`) y `voice --script dialogos.toml --godot`. Deja `dialogos.json` (id → archivo y texto) para que el juego lo cargue.
3. Cada línea sale con sus bocas (`<id>_labios.json`, formato Rhubarb): Rhubarb Lip Sync (MIT) si está instalado, si no por volumen. Fuera del inglés usa su reconocedor fonético (`[project] idioma`, por defecto `es`), que acierta mucho más. En Godot, `SparkloomLipsync` las aplica a un AnimatedSprite2D con las bocas A-H y X. Subtítulos de una escena: `sparkloom subs <ids...> [--names]` → SRT y VTT.
4. Si una voz suena distinta entre líneas, repite `cast` con `--ref` de su mejor línea: fija el timbre.

Formatos: OGG; en web también M4A (Safari); en Unreal, WAV. Los bucles van marcados en el manifiesto (`bucle: true`) y en Godot con la importación en bucle.

## Revisar

- `avisos` vacío y `rms_db` cerca del objetivo (efectos -18, música -20, ambientes -24 dB) = bien medido.
- Bucles: `costura_bucle` < 3 no se nota el salto. Si es mayor, repite con otra semilla o más `--seconds`.
- Música: comprueba `bpm_aprox` contra lo pedido.
- Al terminar, arranca `sparkloom galeria` y dale la URL al usuario para escucharlo. Los "rehacer", con su comentario traducido a prompt.

## Licencias (díselo si va a vender el juego)

ACE-Step (música) MIT; Kokoro, Qwen3-TTS y Chatterbox (voces) Apache/MIT; MOSS-SoundEffect v2.0 (efectos) Apache 2.0; Stable Audio (alternativa) gratis por debajo de 1 M$ al año y con registro. **Nunca** MusicGen, AudioGen, MMAudio, Woosh (pesos públicos) ni XTTS (no comerciales). `publish-check` lo resume.

## Juegos 3D

- Efectos que suenan **en un sitio del mundo** (pasos, disparos, puertas, enemigos): `sparkloom sfx "..." --3d --godot`. Salen en **mono** (el motor los posiciona; en estéreo no se oyen bien en 3D) y, en Godot, con `<n>_3d.tscn` (AudioStreamPlayer3D con atenuación y Doppler). Web: `threePositionalSound(sparkloom, '<n>', objeto, listener, THREE)`.
- Música, ambientes generales e interfaz: sin `--3d` (estéreo, no posicionados). Un ambiente localizado (un río, una máquina) sí va con `--3d` en bucle.
- Oclusión y reverberación realistas (paredes que apagan el sonido): **Steam Audio** (Apache 2.0, plugins para Unity, Unreal, FMOD y Wwise; en Godot, godot-steam-audio, MIT). Recomiéndalo si el juego 3D depende del sonido (terror, sigilo).

## ElevenLabs (pago)

Para música y voces importantes (regla en `sparkloom` §1c). Lo común, en local o de la biblioteca.
- `sparkloom eleven saldo` · `sparkloom eleven voces`
- Efecto: `sparkloom eleven efecto "puerta de hierro oxidada que chirría" --segundos 2 [--bucle]`
- Música: `sparkloom eleven musica "dark ambient, slow, 80 bpm" --segundos 90` (instrumental; `--con-voz` para letra)
- Voz: `sparkloom eleven voz "texto" --voz <id>`
- Sin `--si` no gasta: pregunta antes. Revisa que el plan del usuario cubra el uso comercial de la música.

Cómo pedirlo (sirve también para `sfx` local y earshot):
- Efectos: describe **el sonido**, no la historia. Mal: "el jugador salta". Bien: "salto corto y elástico de 8 bits,
  tono que sube, 0,3 s". Mal: "muere un enemigo". Bien: "chapoteo retro con un pitido que baja, seco, sin reverb".
- Mismas palabras de estilo en todo el juego (`8-bit`, `chiptune`, `16-bit SNES-style`, `orchestral foley`, `lo-fi`,
  `dry`/`no reverb`): guárdalas en el perfil y ponlas en cada prompt.
- Sonidos frecuentes (pasos, golpes): 2–3 variantes y que el motor elija al azar (`--godot` ya monta el randomizer).
- Música: género + tempo + ánimo + instrumentos + estructura ("chiptune boss battle, 150 bpm, urgent, square leads and
  noise drums, seamless loop"). Para el juego, instrumental; 30–90 s en bucle bastan para una porción jugable.
- Voces: una voz por personaje y fija; una frase por archivo; la puntuación marca la entrega ("No… otra vez no!").
- Volumen de referencia: música −16 a −14 LUFS, efectos con picos ~−3 dBFS, diálogo ~−16 LUFS. El reparto final,
  en los buses de audio del motor.
(Adaptado de PixelStrata, Apache-2.0.)

## Efectos ya hechos (Freesound)

Antes de generar un efecto común: `sparkloom biblioteca web "door creak" --tipo sonido` → `importar <id> --fuente freesound`.
Solo CC0 y CC BY (crédito automático). Baja la previsualización de alta calidad; si un efecto es importante y suena pobre,
genéralo o pide el original a mano.
