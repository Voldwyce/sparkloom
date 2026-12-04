---
name: sparkloom-multijugador
description: Juegos multijugador con Sparkloom: salas y reglas en servidor Colyseus (web y otros motores) o red integrada de Godot (ENet), reconexión, y pruebas con varios jugadores a la vez. Úsala cuando el juego sea co-op, PvP, por turnos online o tenga salas, lobby o partidas entre varias personas.
---

# Multijugador

## Elegir la arquitectura

| Juego | Cómo |
|---|---|
| Web (Phaser, three.js, Pixi...) | **Colyseus** (MIT): `sparkloom multi init` crea `server/` (reglas) y el cliente `src/sparkloom/net.js` |
| Godot, co-op o partidas entre amigos en la misma red o por IP | **Red integrada de Godot** (ENet): `sparkloom multi init` añade el autoload `Red`, sin servidor aparte |
| Godot/Unity/Defold/GameMaker con salas por Internet, emparejamiento o PvP competitivo | El mismo servidor Colyseus con el SDK de ese motor |
| Juego por turnos (cartas, tablero) | Colyseus: el estado de la partida en el servidor; cada turno es un mensaje validado |

## Reglas que no se negocian

1. **El servidor decide.** Los clientes mandan **intención** (`mover {dx, dy}`, `jugar_carta {id}`), nunca resultados (posiciones, vida, puntos). El servidor valida (`¿es su turno?`, `¿tiene esa carta?`, límites de velocidad) y cambia el estado. En Godot el anfitrión hace de servidor: `rpc_id(1, ...)` para pedir, `multiplayer.is_server()` para decidir.
2. **Estado compartido mínimo**: en `server/estado.mjs` solo lo que los demás ven. Lo privado (mano de cartas), con `client.send` o vistas de Colyseus.
3. **Fases explícitas**: esperando → jugando → fin, con `lock()` al empezar. Qué pasa si alguien se va a mitad (aquí: gana el que queda si no hay mínimo).
4. **Desconexión y reconexión**: `onDrop` guarda la plaza 20 s; `net.js` reconecta solo al recargar. Prueba recargar a mitad de partida.
5. **Identidad**: cada navegador o ventana privada es un jugador; dos pestañas del mismo navegador comparten la plaza.
6. **Separar red y presentación**: el juego dibuja a partir del estado (`red.alEntrar/alCambiar/alSalir`), no guarda copias propias que se desincronicen. Interpolación para que el movimiento de los demás no salte.

## Flujo

1. `sparkloom multi init` en el proyecto. Web: `npm install && npm --prefix server install`.
2. Reglas del juego en `server/sala.mjs` (mensajes, tick, fases) y su estado en `server/estado.mjs`. Cliente: parte de `src/multijugador.js` (ejemplo) y llévalo a tu motor.
3. Pruebas de reglas en `server/test/` (Node, sin navegador): entra/sale, turnos, trampas rechazadas, ganar/perder. `npm --prefix server test`.
4. `sparkloom multi test --jugadores 2 [--escenario pasos.json]`: arranca el servidor y el juego, abre un navegador por jugador (identidades separadas) y ejecuta los pasos. `"jugador": n` manda el paso a uno solo; sin él, a todos. `{"sincronizado": 2}` comprueba que todos ven los mismos jugadores, la misma fase y las mismas posiciones (tolerancia en píxeles). Godot: lanza varias copias (`--sparkloom-net=host` / `join`).
5. Probar con lag: `LATENCIA=150 npm run servidor` (ms de ida y vuelta).
6. Publicar: el servidor va aparte del juego (VPS, Fly.io, Railway o Colyseus Cloud con Node y WebSockets); el cliente apunta a él con `VITE_SERVIDOR=wss://...` al compilar. Itch.io y Steam solo alojan el cliente.

## Definición de terminado (además de `sparkloom-juego`)

Probado con al menos 2 jugadores separados: entrar, ver al otro, acción principal sincronizada, fin de partida para todos, un jugador que se va y otro que recarga a mitad. Di qué no se probó (latencia real, muchos jugadores, NAT entre redes distintas).
