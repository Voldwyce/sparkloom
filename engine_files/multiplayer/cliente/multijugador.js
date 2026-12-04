// Ejemplo mínimo de cliente multijugador (Sparkloom): cada jugador es un cuadrado; flechas para moverse, Enter = listo.
// Úsalo como punto de partida y pásalo a tu motor (Phaser, three.js...): la parte de red es la misma.
//   import { iniciarMultijugador } from './multijugador.js';  await iniciarMultijugador();
import * as Colyseus from '@colyseus/sdk';
import { conectar } from './sparkloom/net.js';

export async function iniciarMultijugador(nombre = 'Jugador') {
  const canvas = Object.assign(document.createElement('canvas'), { width: 960, height: 540 });
  document.body.append(canvas);
  const ctx = canvas.getContext('2d');
  const red = await conectar(Colyseus, { nombre });
  const teclas = new Set();
  addEventListener('keydown', (e) => { teclas.add(e.code); if (e.code === 'Enter') red.enviar('listo'); });
  addEventListener('keyup', (e) => teclas.delete(e.code));
  let ultima = '';
  setInterval(() => {   // manda la intención solo cuando cambia
    const dx = (teclas.has('ArrowRight') ? 1 : 0) - (teclas.has('ArrowLeft') ? 1 : 0);
    const dy = (teclas.has('ArrowDown') ? 1 : 0) - (teclas.has('ArrowUp') ? 1 : 0);
    const k = `${dx},${dy}`;
    if (k !== ultima) { red.enviar('mover', { dx, dy }); ultima = k; }
  }, 50);
  (function dibujar() {
    requestAnimationFrame(dibujar);
    if (!red.jugadores) return;   // el primer estado llega justo después de entrar
    ctx.fillStyle = '#1d2229'; ctx.fillRect(0, 0, 960, 540);
    ctx.fillStyle = '#fff'; ctx.font = '16px sans-serif';
    ctx.fillText(`fase: ${red.estado.fase}  ·  jugadores: ${red.jugadores.size}  ·  Enter = listo`, 12, 24);
    red.jugadores.forEach((j, id) => {
      ctx.fillStyle = id === red.yo ? '#e0a030' : (j.conectado ? '#4aa3ff' : '#666');
      ctx.fillRect(j.x - 12, j.y - 12, 24, 24);
      ctx.fillStyle = '#fff'; ctx.fillText(j.nombre + (j.listo ? ' ✓' : ''), j.x - 20, j.y - 18);
    });
  })();
  window.__game = { ready: true, red };
  return red;
}
