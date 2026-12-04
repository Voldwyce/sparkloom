// Sparkloom · "juice" para juegos web (sin dependencias): sacudida, pausa al golpear, destello y aplastar.
//   import { Juice } from './juice.js';
//   const juice = new Juice();              // en tu bucle: const dt = juice.step(realDt); offset = juice.offset
//   juice.shake(8, 0.25); juice.hitstop(0.06);
// Three.js: camera.position.x += juice.offset.x * 0.01 ...   Phaser: usa this.cameras.main.shake() y juice.hitstop.

export class Juice {
  constructor() { this.trauma = 0; this.strength = 0; this.freeze = 0; this.offset = { x: 0, y: 0 }; this.t = 0; }

  shake(strength = 6, duration = 0.2) { this.strength = Math.max(this.strength, strength); this.trauma = Math.max(this.trauma, duration); }

  hitstop(duration = 0.05) { this.freeze = Math.max(this.freeze, duration); }

  /** Devuelve el dt que debe usar la lógica del juego (0 durante la pausa al golpear). */
  step(dt) {
    this.t += dt * 60;
    if (this.trauma > 0) {
      this.trauma -= dt;
      const k = this.strength * Math.min(1, Math.max(0, this.trauma * 5));
      this.offset.x = (Math.sin(this.t * 1.7) + Math.sin(this.t * 3.1)) * 0.5 * k;
      this.offset.y = (Math.cos(this.t * 2.3) + Math.sin(this.t * 1.3)) * 0.5 * k;
      if (this.trauma <= 0) { this.strength = 0; this.offset.x = this.offset.y = 0; }
    }
    if (this.freeze > 0) { this.freeze -= dt; return dt * 0.05; }
    return dt;
  }
}

/** Escala de "aplastar y estirar" para un instante t (0..1) del rebote. */
export function squash(t, amount = 0.25) {
  const k = Math.sin(Math.PI * Math.min(1, Math.max(0, t))) * amount * (1 - t);
  return { x: 1 + k, y: 1 - k };
}

/** Destello: color multiplicador que se desvanece (para tint / material.color). */
export function flash(t, color = [1, 1, 1]) {
  const k = Math.max(0, 1 - t) * 1.5;
  return color.map(c => 1 + (c * k));
}
