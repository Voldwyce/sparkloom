---
name: sparkloom-arranque
description: Asistente inicial de un juego nuevo. Antes de diseñar o programar nada, investiga juegos parecidos y monta una lámina de referencias; luego decide con el usuario estilo, alcance, motor, controles, de dónde salen los assets, el presupuesto de rendimiento y los addons; y termina con una especificación y un plan por hitos que el usuario aprueba. Úsala cuando el usuario la pida, cuando la idea sea grande y sin definir, o en un juego sin plantilla que no tenga especificación ni plan. En un juego CCGS, `/prototype` y `/start` siguen su propio flujo: no los frenes con este asistente.
---

# Arranque de un juego: investigar, decidir y planear antes de programar

Una demo hecha "de golpe" sale peor que un prototipo en gris hecho por tareas pequeñas. Este
asistente existe para que todo juego empiece como el segundo.

Cuatro pasos. **Cada paso termina con la aprobación del usuario; no pases al siguiente sin ella.** No escribas código
ni generes assets durante el arranque. Responde en el idioma del usuario y con frases cortas.

Si el juego tiene CCGS (`project.yaml` y `.claude/` en la raíz), úsalo en vez de duplicarlo: su `/brainstorm` para
elegir concepto y su formato de `design/game-brief.md`. Lo que CCGS no hace (investigar, presupuesto, assets, addons,
plan por hitos) lo hace este asistente.

## 1. La idea

- Escribe la idea **con las palabras del usuario**, tal cual. No la reescribas.
- Sin concepto claro: con CCGS, propón `/brainstorm`; sin CCGS, propón 2 o 3 conceptos de una línea y que elija.
- Pregunta solo lo que falte para buscar referencias: género, plataforma, a quién va dirigido y si tiene juegos en
  mente. "Tú eliges" es una respuesta válida.
- Guarda la idea en `design/idea.md`.

## 2. Investigación

Objetivo: saber qué existe, qué funciona y qué critica la gente, **antes** de decidir nada.

1. Busca en la web 5 a 8 juegos parecidos (Steam, itch.io, reseñas, análisis, vídeos de gameplay). Incluye los que
   nombró el usuario. Mezcla éxitos y algún fracaso instructivo.
2. De cada uno apunta:
   - qué hace bien;
   - qué critica la gente en las reseñas (cítalas con enlace);
   - sus mecánicas clave y el bucle;
   - su estilo visual y técnico (2D/3D, paleta, cámara, rendimiento si se comenta);
   - el precio y el tamaño aproximado del equipo si constan.
   Cada dato con su fuente. Sin fuente, di "no comprobado". **Nunca inventes cifras de ventas ni de jugadores.**
3. **Lámina de referencias:**
   - pide permiso al usuario antes de descargar nada: qué imágenes, de qué páginas y que son solo para referencia
     interna, sin publicarlas;
   - con su sí, guarda en `references/` 1 o 2 capturas por juego, con nombre `juego-que-muestra.jpg`, y las que el
     usuario aporte;
   - monta la lámina con `sparkloom lamina references` y mírala con Read antes de enseñarla;
   - si el usuario no quiere descargas, la lámina se hace con sus imágenes o se sustituye por enlaces.
   Si el usuario tiene instalado alguno de los referentes y hay un sistema concreto que importa (puntuación, economía,
   inventario, cámara, un efecto), estúdialo con la skill `sparkloom-estudiar` (ideas y fórmulas, nunca su código
   ni sus assets) y lleva lo aprendido a la tabla.
4. Escribe `design/investigacion.md`:
   - una tabla por juego;
   - "lo que nos llevamos" (3 a 5 ideas concretas);
   - "lo que evitamos" (los fallos repetidos en las reseñas);
   - el hueco que puede ocupar este juego.
5. Enseña la lámina y el resumen. **Espera su aprobación.**

## 2b. Capturas objetivo (antes de cualquier asset)

Claude solo acierta con un aspecto que puede ver. Con la investigación aprobada, haz 2–4 **capturas falsas del juego
terminado** (la misma cámara, interfaz y escala que tendrá), con `sparkloom nanobanana` (Nano Banana 3) o
`sparkloom concept "<escena>" --kind captura --style <estilo>` en local (16:9, escena con interfaz; sin `--kind
captura` sale un objeto suelto sobre fondo gris), y guárdalas en `art/target/`. Enséñalas: el usuario elige y corrige hasta aprobarlas.
Desde ahí, son la vara de medir: ningún asset generado ni pulido visual antes de tener capturas aprobadas (o, si el
usuario no las quiere, 1–3 juegos de referencia con nombre). El código de prueba con cajas grises sí puede empezar.
(Adaptado de game-dev-pipeline, MIT.)

## 3. Decisiones

Rondas de preguntas con la herramienta de preguntas. Cada pregunta da opciones, una marcada como recomendada y con el
porqué sacado de la investigación. Pregunta solo lo que cambie el resultado.

1. **Estilo y referencias:** dirección visual (de la lámina), cámara y tono. Si el arte es el centro del juego,
   propón una prueba representativa para más adelante, no ahora. Propón también la **receta de estilo** del motor
   (`sparkloom estilo lista`: cartoon con tinta, realista PBR, PSX…) que encaje, o ninguna. La receta solo cambia cómo
   se ve el juego en el motor (shader, contorno): no condiciona lo que se genera y se cambia o se quita cuando se
   quiera. Se aplica al crear el juego, para ver el estilo desde el prototipo en gris:
   `sparkloom estilo aplicar <receta> [--variante X] [--desde <zip>]`.
2. **Alcance:** qué entra en la primera versión jugable y qué es la idea completa. Como mucho 7 funciones en la
   primera versión; lo demás va a "fuera de alcance".
3. **Motor y controles:** el motor según lo que pide la experiencia, no por comodidad (`sparkloom/engines.py` lista
   los que soporta Sparkloom). Teclado y ratón, mando, táctil.
4. **De dónde salen los assets:** sigue la regla de la sección "1c. Buscar o crear" de la skill `sparkloom`.
   Lo genérico (props, muebles, texturas, HDRI, sonidos comunes) se busca en bibliotecas con
   `sparkloom biblioteca web ... --lamina`. Lo que identifica al juego (protagonista, personajes, objeto clave) se crea:
   de pago (Meshy) si es importante, **cada uso con el coste en créditos confirmado**, o con la IA local. Haz una lista
   con qué sale de cada sitio y decide también el método de texturas.
5. **Personajes:** si el juego deja cambiar ropa, pelo o aspecto, o tiene creador de personajes, decide ahora el
   camino (skill `sparkloom-3d`, "Personajes modulares"): cuerpo MakeHuman (CC0, más realista y genérico) o
   personaje propio convertido en kit. Cambiarlo después obliga a rehacer prendas y animaciones.
6. **Presupuesto de rendimiento:** FPS objetivo (por ejemplo, 60 estables sin bajar de 50) y GPU mínima. Pregunta qué
   GPU tiene el usuario. De esto salen límites concretos: luces con sombra, resolución de espejos o reflejos,
   iluminación horneada o en tiempo real, número de triángulos. En Godot 3D, `sparkloom rendimiento` comprueba cada
   escena contra ese presupuesto en cada hito (skill `sparkloom-jugar`, "Rendimiento").
7. **Sonido:** música y voces de ElevenLabs o locales; efectos primero de biblioteca y earshot (gratis), y earshot
   también para revisar que cada sonido encaja (skill `sparkloom-sonido`).
8. **Addons:** antes de proponer, busca en la Asset Library del motor y en GitHub sistemas ya hechos para lo que pide
   el juego (controlador, interacción, inventario, diálogo, red…). Para cada candidato: qué cubre, mantenimiento
   (última actualización, estrellas) y **licencia comprobada en su repositorio**. Solo MIT, BSD, Apache 2.0, zlib,
   MPL 2.0 o CC0; GPL, AGPL y "no comercial", solo si el usuario lo acepta sabiéndolo.

Apunta cada decisión con su motivo en `design/decisiones.md`.

## 4. Especificación y plan

Escribe y enséñale, en este orden:

1. **`design/game-brief.md`:** con CCGS, en su formato (`.claude/docs/templates/game-brief.md`), para que
   `/create-stories` y el resto sigan funcionando. Sin CCGS, el mismo contenido: pitch, bucle, objetivo y fallo,
   funciones, fuera de alcance, evitar.
2. **`docs/especificacion.md`:** una página con números, por ejemplo:
   - escala (alturas, distancias, tamaños);
   - controles completos;
   - movimiento y físicas (velocidades, pesos);
   - cámara y presupuesto de rendimiento;
   - fuentes de assets y addons elegidos con su licencia.
3. **`docs/plan-hito1.md`:**
   - el objetivo del hito y los criterios de éxito, medibles cuando se pueda;
   - tareas numeradas (1.1, 1.2…), cada una pequeña. Para cada tarea:
     - qué se hace;
     - cómo la compruebas tú: prueba automática, captura o medida;
     - cómo la prueba el usuario a mano.
   - Primero la base jugable en gris y el rendimiento medido; el arte, después.
4. **`docs/ESTADO.md`:** las secciones "Datos fijos", "En curso", "Siguiente paso", "Hecho", "Problemas conocidos" y
   "Decisiones", con este protocolo:
   - anotar cada tarea antes de empezarla;
   - marcarla al terminar, con lo que se probó y lo que no;
   - escribir el siguiente paso exacto;
   - commit solo si el usuario lo pide.

**No se programa nada hasta que el usuario apruebe el plan.** Después, cada tarea sigue el ciclo de las normas:
propones, el usuario aprueba, lo haces y lo compruebas, el usuario lo prueba y se ajusta.

Si existe el vault de Obsidian de Sparkloom, crea la ficha del juego con la idea, las decisiones y un enlace al plan.
