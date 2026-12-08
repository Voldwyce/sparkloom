# Normas de Sparkloom

Este juego se creó con `sparkloom new`: es la plantilla CCGS más la capa de Sparkloom. Estas normas se suman a las de CCGS. Si chocan, mandan estas.

## Antes de empezar
- **Empieza por la skill `sparkloom-arranque`** (asistente inicial): idea, investigación, decisiones, y
  especificación con plan. Si el usuario pide `/prototype` o `/start` de CCGS, haz antes la investigación de
  `sparkloom-arranque`.
- **Investiga antes de diseñar.** Busca juegos parecidos, referencias visuales e inspiración, y apunta qué hacen bien y mal. Enséñale al usuario una lámina de referencias y una nota antes de escribir el brief.
- **Decide con el usuario antes de programar,** con opciones:
  - estilo y referencias;
  - alcance;
  - motor;
  - de dónde salen los assets;
  - presupuesto de rendimiento: FPS objetivo y GPU mínima;
  - controles y addons.
- De eso sale una especificación de una página y un plan por hitos con tareas pequeñas. El usuario lo aprueba antes de empezar.

## Cómo trabajar
- **Una tarea cada vez:**
  - propones cómo la harás;
  - el usuario la aprueba;
  - la haces y la compruebas tú: importar, ejecutar, leer errores y mirar capturas;
  - el usuario la prueba a mano;
  - se ajusta con lo que diga.
- **Primero que se juegue bien en gris, el arte después.** El rendimiento se mide desde el principio y no se añade nada que lo rompa.
- **Que las pruebas midan la sensación, no solo que no falle:** FPS mínimos y tirones, que la luz ilumine, que nada atraviese nada y que cada sonido suene en su momento.
- **Cuando el usuario da feedback, solo escucha y apunta.** No cambies nada hasta que lo pida.
- **Sin commits** si el usuario no los pide.

## Usa lo que ya existe
- **Addons y sistemas ya hechos** (controlador, interacción, coger objetos, puertas…) antes que programarlos. Antes de instalar, mira la licencia y apúntala.
- **Assets: buscar antes de crear,** según la regla de la sección "1c. Buscar o crear" de la skill `sparkloom`:
  - **lo genérico se busca:** props, muebles, decorado, texturas, HDRI y sonidos comunes. Primero lo que ya hay
    (`sparkloom find`, `sparkloom biblioteca buscar`), después bibliotecas gratis:
    `sparkloom biblioteca web "<en inglés>" --tipo modelo3d|textura|hdri|sonido --lamina` (Poly Haven, ambientCG,
    Sketchfab CC0/CC-BY, Poly Pizza, Freesound). Elige mirando la lámina, `biblioteca importar` y
    `biblioteca usar <id> --godot` (lo deja en el juego con su material, escala, colisión y crédito);
  - **lo que identifica al juego se crea:** protagonista, personajes y el objeto clave. Si es importante, de pago
    (Meshy), siempre confirmando antes el coste en créditos; si no, con la IA local.
- **Revisa cada asset de cerca, a la distancia del jugador,** antes de darlo por bueno: manchas, costuras y escala.

## Licencias
- **Permitidas** (se puede vender el juego): MIT, BSD, Apache 2.0, zlib, MPL 2.0, CC0 y CC-BY con atribución.
- **Pregunta antes:** GPL o AGPL, licencias "no comercial", o con límites de ingresos o de territorio.
- **Nunca** en la UE: Hunyuan3D, FLUX.2 klein 9B/dev, MusicGen, AudioGen ni XTTS.
