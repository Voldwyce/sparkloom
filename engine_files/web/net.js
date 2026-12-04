// Sparkloom · multijugador en el navegador con Colyseus (MIT). Servidor: carpeta server/ (sparkloom multi init).
//
//   import * as Colyseus from '@colyseus/sdk';
//   import { conectar } from './sparkloom/net.js';
//   const red = await conectar(Colyseus, { nombre: 'Ana' });
//   red.alEntrar((j, id) => crearSprite(id, j));      red.alSalir((j, id) => borrarSprite(id));
//   red.alCambiar((j, id) => moverSprite(id, j.x, j.y));
//   red.enviar('mover', { dx: 1, dy: 0 });            // intención, no posiciones: decide el servidor
//
// Recargar la página vuelve a la misma plaza durante 20 s (reconexión). Cada navegador o ventana privada es un
// jugador distinto; dos pestañas del mismo navegador comparten el token de reconexión.

export async function conectar(Colyseus, { url = null, sala = 'juego', nombre = 'Jugador', opciones = {} } = {}) {
  const endpoint = url || import.meta.env?.VITE_SERVIDOR || `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.hostname}:2567`;
  const client = new Colyseus.Client(endpoint);
  const clave = `sparkloom-red-${sala}`;
  let room = null;
  const token = sessionStorage.getItem(clave);
  if (token) {
    try { room = await client.reconnect(token); } catch { sessionStorage.removeItem(clave); }
  }
  if (!room) room = await client.joinOrCreate(sala, { nombre, ...opciones });
  sessionStorage.setItem(clave, room.reconnectionToken);
  const $ = Colyseus.Callbacks.get(room);
  const red = {
    room, cliente: client, yo: room.sessionId,
    get estado() { return room.state; },
    get jugadores() { return room.state.jugadores; },
    enviar(tipo, datos) { room.send(tipo, datos); },
    alEntrar(fn) { return $.onAdd('jugadores', fn); },   // también avisa de los que ya estaban
    alSalir(fn) { return $.onRemove('jugadores', fn); },
    alCambiar(fn) { cambios.add(fn); return () => cambios.delete(fn); },
    escuchar(prop, fn) { return $.listen(prop, fn); },        // p. ej. 'fase'
    alMensaje(tipo, fn) { return room.onMessage(tipo, fn); },
    salir() { sessionStorage.removeItem(clave); return room.leave(); },
  };
  const cambios = new Set();
  $.onAdd('jugadores', (j, id) => { $.onChange(j, () => cambios.forEach((c) => c(j, id))); });
  room.onLeave((code) => { if (code === 1000) sessionStorage.removeItem(clave); });
  // para el playtest multijugador de Sparkloom (sparkloom multi test): estado legible desde fuera
  window.__SPARKLOOM_RED__ = {
    get yo() { return room.sessionId; },
    snapshot() { return room.state.toJSON ? room.state.toJSON() : JSON.parse(JSON.stringify(room.state)); },
    enviar: red.enviar,
  };
  return red;
}
