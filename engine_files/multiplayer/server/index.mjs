// Servidor multijugador (Colyseus, MIT). Local: npm start (puerto 2567). Para publicar: cualquier host con Node
// y WebSockets (un VPS, Fly.io, Railway...) o Colyseus Cloud.
import { defineServer, defineRoom } from 'colyseus';
import { SalaJuego } from './sala.mjs';

export const server = defineServer({
  rooms: { juego: defineRoom(SalaJuego) },
});

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split(/[\\/]/).pop())) {
  const puerto = Number(process.env.PORT || 2567);
  if (process.env.LATENCIA) server.simulateLatency(Number(process.env.LATENCIA));  // probar con lag
  await server.listen(puerto);
  console.log(`[sparkloom] servidor multijugador en ws://localhost:${puerto}`);
}
