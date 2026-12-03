// Estado compartido de la sala: lo que el servidor sincroniza solo con todos los jugadores (binario y por cambios).
// Pon aquí SOLO lo que los demás necesitan ver; lo privado de cada jugador, con client.send().
import { schema, t } from '@colyseus/schema';

export const Jugador = schema({
  nombre: t.string(),
  x: t.number(),
  y: t.number(),
  puntos: t.number(),
  listo: t.boolean(),
  conectado: t.boolean(),
}, 'Jugador');

export const Estado = schema({
  fase: t.string(),            // esperando · jugando · fin
  jugadores: t.map(Jugador),
  ganador: t.string(),
  tiempo: t.number(),          // segundos de partida
}, 'Estado');
