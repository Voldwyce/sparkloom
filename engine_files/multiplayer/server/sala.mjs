// Reglas del juego en el servidor (autoritativo): los clientes piden acciones y el servidor decide.
// Cambia los mensajes y el tick por las reglas de tu juego; deja la estructura (fases, reconexión, validación).
import { Room } from 'colyseus';
import { Estado, Jugador } from './estado.mjs';

export const REGLAS = { velocidad: 220, ancho: 960, alto: 540, puntosParaGanar: 10, minJugadores: 2 };

export class SalaJuego extends Room {
  maxClients = 4;
  state = new Estado();

  onCreate(opciones = {}) {
    this.maxClients = opciones.maxJugadores ?? 4;
    this.reglas = { ...REGLAS, ...(opciones.reglas || {}) };
    this.state.fase = 'esperando';
    this.state.tiempo = 0;
    this.entradas = new Map();   // última dirección pedida por cada jugador
    this.setSimulationInterval((dt) => this.tick(dt / 1000), 1000 / 30);
  }

  messages = {
    // los clientes mandan intención (dirección), nunca posiciones: así no se puede hacer trampa moviéndose a saltos
    mover: (client, msg) => {
      const dx = Math.max(-1, Math.min(1, Number(msg?.dx) || 0));
      const dy = Math.max(-1, Math.min(1, Number(msg?.dy) || 0));
      this.entradas.set(client.sessionId, { dx, dy });
    },
    listo: (client) => {
      const j = this.state.jugadores.get(client.sessionId);
      if (j && this.state.fase === 'esperando') j.listo = true;
      this.empezarSiTodosListos();
    },
    punto: (client) => {   // ejemplo de acción con regla: solo cuenta durante la partida
      const j = this.state.jugadores.get(client.sessionId);
      if (!j || this.state.fase !== 'jugando') return;
      j.puntos += 1;
      if (j.puntos >= this.reglas.puntosParaGanar) this.terminar(client.sessionId);
    },
  };

  onJoin(client, opciones = {}) {
    const j = new Jugador();
    j.nombre = String(opciones.nombre || `Jugador ${this.clients.length}`).slice(0, 20);
    j.x = 100 + Math.random() * (this.reglas.ancho - 200);
    j.y = 100 + Math.random() * (this.reglas.alto - 200);
    j.puntos = 0;
    j.listo = false;
    j.conectado = true;
    this.state.jugadores.set(client.sessionId, j);
  }

  // conexión perdida (recargar la página, cambio de red): se le guarda el sitio 20 s
  async onDrop(client) {
    const j = this.state.jugadores.get(client.sessionId);
    if (j) j.conectado = false;
    try {
      await this.allowReconnection(client, 20);
    } catch {
      // no volvió a tiempo o la sala se cerró: Colyseus llama después a onLeave
    }
  }

  onReconnect(client) {
    const j = this.state.jugadores.get(client.sessionId);
    if (j) j.conectado = true;
  }

  onLeave(client) {
    this.state.jugadores.delete(client.sessionId);
    this.entradas.delete(client.sessionId);
    if (this.state.fase === 'jugando' && this.state.jugadores.size < this.reglas.minJugadores) {
      const [ultimo] = this.state.jugadores.keys();
      this.terminar(ultimo || '');
    }
  }

  empezarSiTodosListos() {
    const js = [...this.state.jugadores.values()];
    if (js.length >= this.reglas.minJugadores && js.every((j) => j.listo)) {
      this.state.fase = 'jugando';
      this.lock();   // no entran más a una partida empezada
    }
  }

  terminar(ganador) {
    this.state.fase = 'fin';
    this.state.ganador = ganador;
    this.broadcast('fin', { ganador });
  }

  tick(dt) {
    if (this.state.fase !== 'jugando') return;
    this.state.tiempo += dt;
    const { velocidad, ancho, alto } = this.reglas;
    for (const [id, e] of this.entradas) {
      const j = this.state.jugadores.get(id);
      if (!j) continue;
      j.x = Math.max(0, Math.min(ancho, j.x + e.dx * velocidad * dt));
      j.y = Math.max(0, Math.min(alto, j.y + e.dy * velocidad * dt));
    }
  }
}
