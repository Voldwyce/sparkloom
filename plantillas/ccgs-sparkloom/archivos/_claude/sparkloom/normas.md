# Normas de Sparkloom

Este juego se creó con `sparkloom new`: es la plantilla CCGS más la capa de Sparkloom. **Mandan las normas y el
flujo de CCGS** (`/prototype`, `/start`, historias, checkpoints, commits). Sparkloom se ocupa de los assets: crearlos,
buscarlos, revisarlos, probarlos en el juego y prepararlos para publicar. Si algo de aquí choca con CCGS, manda CCGS.

## Arranque (opcional)
- La skill `sparkloom-arranque` (investigar juegos parecidos, lámina de referencias, decisiones, plan por hitos) se usa
  solo si el usuario la pide o si la idea es grande y sin definir. Para `/prototype` y `/start`, sigue CCGS tal cual.

## Estilo
- El estilo sale de las **referencias del usuario**, no de un preset: `sparkloom estilo referencias` (skill `sparkloom`,
  sección «Estilo desde referencias»). Lo que se apunta en `design/estilo.md` manda sobre cualquier valor por defecto
  de las skills de Sparkloom.

## Assets
- **Buscar antes de crear,** según la sección «1c. Buscar o crear» de la skill `sparkloom`: lo genérico (props, muebles,
  decorado, texturas, HDRI, sonidos comunes) se busca primero en lo que ya hay (`sparkloom find`,
  `sparkloom biblioteca buscar`) y en bibliotecas gratis (`sparkloom biblioteca web ... --lamina`); lo que identifica
  al juego (protagonista, personajes, objeto clave) se crea.
- **Local o de pago lo decide el usuario.** Propón la opción con su motivo y su coste (créditos de Meshy, PixelLab o
  ElevenLabs) y espera su respuesta antes de gastar.
- **Revisa cada asset de cerca, a la distancia del jugador,** antes de darlo por bueno: manchas, costuras y escala.
- Al probar el juego con `sparkloom-jugar`, mide también la sensación: FPS mínimos y tirones, que la luz ilumine,
  que nada atraviese nada y que cada sonido suene en su momento.

## Licencias
- **Permitidas** (se puede vender el juego): MIT, BSD, Apache 2.0, zlib, MPL 2.0, CC0 y CC-BY con atribución.
- **Pregunta antes:** GPL o AGPL, licencias "no comercial", o con límites de ingresos o de territorio.
- **Nunca** en la UE: Hunyuan3D, FLUX.2 klein 9B/dev, MusicGen, AudioGen ni XTTS.
- Nunca pidas ni guardes contraseñas o claves.
