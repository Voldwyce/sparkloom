// Pruebas de las reglas con jugadores separados: node --test test/*.test.mjs
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { boot } from '@colyseus/testing';
import { server } from '../index.mjs';

let colyseus;
before(async () => { colyseus = await boot(server); });
after(async () => { await colyseus.shutdown(); });

test('dos jugadores entran, se ven y la partida empieza cuando están listos', async () => {
  await colyseus.cleanup();
  const sala = await colyseus.createRoom('juego', {});
  const a = await colyseus.connectTo(sala, { nombre: 'Ana' });
  const b = await colyseus.connectTo(sala, { nombre: 'Beto' });
  await sala.waitForNextPatch();
  assert.equal(sala.state.jugadores.size, 2);
  assert.equal(sala.state.fase, 'esperando');
  a.send('listo'); b.send('listo');
  await sala.waitForMessage('listo');
  await sala.waitForNextPatch();
  assert.equal(sala.state.fase, 'jugando');
});

test('el servidor manda: una petición de movimiento enorme se limita', async () => {
  await colyseus.cleanup();
  const sala = await colyseus.createRoom('juego', {});
  const a = await colyseus.connectTo(sala, { nombre: 'Ana' });
  const b = await colyseus.connectTo(sala, { nombre: 'Beto' });
  a.send('listo'); b.send('listo');
  await sala.waitForNextPatch();
  const antes = sala.state.jugadores.get(a.sessionId).x;
  a.send('mover', { dx: 9999, dy: 0 });
  await sala.waitForNextSimulationTick();
  await sala.waitForNextSimulationTick();
  const despues = sala.state.jugadores.get(a.sessionId).x;
  assert.ok(despues > antes && despues - antes < 30, `se movió ${despues - antes}`);
});

test('gana quien llega a los puntos y todos reciben el final', async () => {
  await colyseus.cleanup();
  const sala = await colyseus.createRoom('juego', { reglas: { puntosParaGanar: 3 } });
  const a = await colyseus.connectTo(sala, { nombre: 'Ana' });
  const b = await colyseus.connectTo(sala, { nombre: 'Beto' });
  a.send('listo'); b.send('listo');
  await sala.waitForNextPatch();
  let finB = null;
  b.onMessage('fin', (m) => { finB = m; });
  for (let i = 0; i < 3; i++) a.send('punto');
  await sala.waitForMessage('punto');
  await new Promise((r) => setTimeout(r, 100));
  assert.equal(sala.state.fase, 'fin');
  assert.equal(finB?.ganador, a.sessionId);
});
