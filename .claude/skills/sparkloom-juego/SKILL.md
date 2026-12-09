---
name: sparkloom-juego
description: Cómo trabajar en un juego entero o en cambios que tocan varias partes (diseño, arte, sonido, código, pruebas): clasificar la tarea, hacer primero una porción jugable, llevar la lista de assets, ajustar en vivo y no dar nada por terminado sin comprobarlo. Úsala al crear un juego nuevo, al añadir una función grande o al pulir, junto con las skills de Sparkloom de cada parte.
---

# Hacer un juego con Sparkloom

Respeta el motor, la plantilla y las convenciones que el proyecto ya tenga (CCGS incluido). Si el juego aún no tiene
motor, elige por lo que pide la experiencia (2D/3D, plataforma, herramientas), no por comodidad.

## 1. Clasifica la tarea antes de tocar nada

- `crear`: un juego con el bucle completo: controles claros, progresión, ganar/perder, reiniciar, arte con intención y respuesta al jugador.
- `función`: localiza dónde vive el estado que cambia y por dónde entra; implementa y revisa lo que está al lado.
- `bug`: reprodúcelo o reúne pruebas, encuentra la causa, el arreglo mínimo, y repite el recorrido afectado.
  Antes de investigar, pasa el error por `sparkloom fallos buscar` (los resultados de `playtest` y `explore` ya traen
  `fallos_conocidos`). Si es nuevo, al arreglarlo apúntalo con `sparkloom fallos anotar` (firma, causa y arreglo
  comprobado): cuando salga en 2 proyectos pasará a regla. Antes de programar algo grande, mira `sparkloom fallos reglas`.
- `pulir`: cada cambio de arte, sonido, controles o rendimiento ligado a una mejora concreta que nota el jugador.
- `refactor`: mejora la estructura sin cambiar lo que se ve ni cómo se juega.

Una función o un bug **no** son una excusa para rediseñar el juego. Lo que el usuario pida explícitamente (solo diseño, solo maqueta gris, sin generar arte, arte procedural) manda sobre estos pasos.

## 2. Crear un juego

1. **Diseño en una página**: si el juego es de uno de estos géneros, lee antes su guía de diseño en `generos/`
   (mecánicas, diseño de niveles, sensaciones, errores típicos): `platformer.md` (plataformas), `top_down.md` (vista
   cenital, acción, roguelite), `tower_defense.md`, `grid_logic.md` (puzles y tableros por casillas), `ui_heavy.md`
   (cartas, gestión, novelas visuales, menús). Son guías de diseño, no de código: valen para cualquier motor. Fantasía del jugador, acciones principales, bucle, controles, progresión, ganar/perder/reiniciar, alcance de la primera versión y dirección visual. Si hay CCGS, en su documento de diseño.
2. **Lista de assets** (`sparkloom assets init`, luego `sparkloom assets add <id> <tipo> --rol "..." --spec "..."` por cada uno): qué necesita el juego y para qué. Usa como `id` el mismo nombre con el que Sparkloom lo instalará.
3. **Porción jugable pequeña primero**: input real, reglas, presentación y reinicio conectados, antes de producir contenido en masa. Prueba la suposición más arriesgada (si el arte o el sonido son el centro de la experiencia, con un asset representativo). Una maqueta gris demuestra su propósito, no que el juego divierta.
4. **Producción**: reutiliza lo que sirva y genera con Sparkloom el resto (personajes, enemigos, objetos, escenarios, efectos, interfaz, sonido). Mantén identidad, paleta, escala, anclas y tiempos coherentes (`sparkloom-pixel`, `sparkloom-3d`, `sparkloom-sonido`). Código para geometría simple, partículas y UI dinámica; arte de producción para lo que el jugador mira. Nunca sustituyas arte de producción por marcadores solo porque es más cómodo.
5. **Ajuste en vivo**: pasa a `tuning.json` los 5-10 valores que más definen cómo se juega (salto, gravedad, velocidad, daño, ritmo de aparición) con `sparkloom tune add`, y léelos en el código cada vez que se usen. El usuario los mueve con F2 mientras juega y guarda los que le gustan. Antes de tocar el balance, lee el archivo: ahí están sus valores.
6. **Sensación (game feel)**, en este orden, con los números en `tuning.json`:
   - latencia: de la pulsación a la reacción visible ≤ 100 ms (mejor en el mismo fotograma); el input se lee cada
     fotograma y ninguna animación bloquea el control;
   - curvas de respuesta: aceleración y frenada, coyote time ~80–120 ms, búfer de salto ~100 ms, salto variable;
   - en cada golpe, recogida o aterrizaje: hitstop 40–120 ms, destello de 1–2 fotogramas, retroceso, partículas y
     sonido con el tono al azar ±5–10 %;
   - cámara con anticipación y temblor por "trauma" (`temblor = trauma²`, que baja ~1–2/s, con tope);
   - sonido y efecto empiezan en el mismo fotograma.
   Lo que se ve nunca tapa la siguiente decisión, y en opciones van "menos temblor / menos destellos". Para contenido
   (niveles, oleadas, caminos de cámara), mejor un pequeño editor dentro del juego que iterar con prompts.
7. **Contrato de pruebas**: el juego expone su estado en texto (`estado_a_texto()` o `window.__game`), deja avanzar
   el tiempo de forma determinista (`avanzar(segundos)`, semilla fija) y tiene 3–5 invariantes que se comprueban en
   cada cambio ("el jugador nunca sale del mapa", "la vida nunca baja de 0"). Así `playtest` y `explore` prueban
   reglas, no solo píxeles.
8. **Comprobar** (abajo) y arreglar lo que falle, repitiendo solo lo afectado.
(6 y 7 adaptados de game-dev-pipeline, MIT.)

## 3. Definición de terminado

- `sparkloom assets check`: cada asset de la lista **instalado y usado** por el código o las escenas. Una maqueta, un archivo sin usar o una generación pendiente no cuentan. Lo que esté "fuera de la lista" o se quite, se apunta en la lista.
- Prueba real con input (`sparkloom-jugar`): `playtest`/`play` para recorrer acciones principales, progresión y ganar/perder/reiniciar; `explore` para buscar fallos; capturas para comparar con la dirección visual (`--perf` en 3D web).
- Un build que compila o una captura no son un playtest. Las métricas automáticas no demuestran que sea divertido, que suene bien ni que esté equilibrado: dilo así.
- Informa por separado qué se compiló, qué se simuló, qué se jugó con input, qué se vio en capturas y qué **no** se pudo comprobar. Nunca afirmes una comprobación que no hiciste.
- Si una herramienta de generación no está o falla, usa un sustituto coherente y di qué hueco queda. No repitas sin cambios una generación que falla.
- **Vídeo de prueba al cerrar cada hito**: graba 15–20 s del juego en marcha haciendo lo que el hito promete
  (`sparkloom record`), míralo con Read en sus `*_fotogramas.jpg` antes de decir que está hecho, y entrégalo con el
  hito. Se juzga el juego funcionando, no que compile: lo que se ve mal en el vídeo es la siguiente tarea.
- Con librerías o motores que cambian rápido (Bevy, addons recientes, APIs nuevas), lee el código o la documentación
  **instalados** en el proyecto antes de escribir contra ellos, no lo que recuerdas.
(Adaptado de godogen, MIT.)

## 3b. Mods (Godot)

Si el juego gana con contenido de la comunidad (cartas, enemigos, niveles, skins), decídelo pronto:
`sparkloom mods instalar` pone Godot Mod Loader (CC0) y un mod de ejemplo. Para que sirva, el contenido del juego
se define como **datos** (recursos o JSON en carpetas) y se registra por una función pública; así un mod añade
contenido sin tocar el código. Prueba siempre con el mod de ejemplo activo en `playtest`.

## 4. Progresión y economía

Antes de estimar cuánto se tarda en algo, comprueba que se puede llegar. Sigue juntos fuentes, sumideros, límites, desbloqueos y bonificaciones permanentes; compara principio, mitad y final con elecciones típicas del jugador, diciendo qué supones del azar. Un slider de ajuste expone parámetros: no demuestra que el juego esté equilibrado (`sparkloom sim` para simularlo).

## 5. Multijugador

Sigue `sparkloom-multijugador`: salas, quién ejecuta las reglas, desconexiones y reconexión, y pruebas con jugadores separados.

---
Las guías de `generos/` vienen de OpenGame (CUHK MMLab, commit c9bea37, Apache 2.0, ver `generos/LICENSE-OpenGame`), sin
cambios; el registro de fallos (`sparkloom fallos`) sigue la idea de su Debug Skill, con su semilla web traducida.

Adaptado de las skills `game-studio`, `game-qa`, `web-game-studio` y `game-tuning` de OhMyGame
(WhiteTowerAI/ohmygame-skills, Apache 2.0), reescritas para Sparkloom.
