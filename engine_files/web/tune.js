// Sparkloom · ajuste en vivo: los valores que definen cómo se juega (salto, gravedad, daño...) viven en tuning.json y
// se cambian con sliders mientras el juego corre, sin reiniciar ni perder el estado.
// Formato compatible con el panel Tune de OhMyGame (schemaVersion 1) y con su window.__OHMYGAME_TUNING__.
//
//   import { loadTuning, tune } from './sparkloom/tune.js';
//   await loadTuning();                 // lee /tuning.json (public/tuning.json)
//   player.vy = -tune('player.jump');   // léelo CADA vez que se use, no lo copies una vez
//   onTune('world.gravity', (v) => physics.gravity = v);  // para lo que se copia una vez
//
// Panel: F2 o ?tune en la URL (solo en desarrollo). "Guardar" escribe tuning.json con el plugin de Vite de Sparkloom.

const values = {};
const defs = new Map();
const listeners = new Map();
let fileUrl = 'tuning.json';

export function tune(id, fallback) {
  return id in values ? values[id] : fallback;
}

export function onTune(id, fn) {
  if (!listeners.has(id)) listeners.set(id, new Set());
  listeners.get(id).add(fn);
  if (id in values) fn(values[id]);
  return () => listeners.get(id).delete(fn);
}

export function setTune(id, value) {
  values[id] = value;
  for (const fn of listeners.get(id) || []) fn(value);
}

export async function loadTuning(url = null) {
  fileUrl = url || (import.meta.env?.BASE_URL || '/') + 'tuning.json';
  try {
    const file = await (await fetch(fileUrl, { cache: 'no-store' })).json();
    for (const item of file.values || []) { defs.set(item.id, item); setTune(item.id, item.value); }
  } catch (e) {
    console.warn('[sparkloom] sin tuning.json: se usan los valores por defecto del código', e);
  }
  // OhMyGame (y las pruebas de Sparkloom) cambian valores con esto
  window.__OHMYGAME_TUNING__ = { set: setTune };
  window.__SPARKLOOM_TUNING__ = { set: setTune, get: (id) => values[id], all: () => ({ ...values }) };
  const dev = import.meta.env ? import.meta.env.DEV : true;
  if (dev) {
    addEventListener('keydown', (e) => { if (e.code === 'F2') togglePanel(); });
    if (new URLSearchParams(location.search).has('tune')) togglePanel();
  }
  return values;
}

let panel = null;
function togglePanel() {
  if (panel) { panel.remove(); panel = null; return; }
  panel = document.createElement('div');
  panel.id = 'sparkloom-tune';
  panel.style.cssText = 'position:fixed;top:8px;right:8px;z-index:99999;width:260px;max-height:90vh;overflow:auto;'
    + 'background:#14161cee;color:#e8e8ee;font:12px system-ui,sans-serif;padding:10px;border-radius:8px;'
    + 'box-shadow:0 4px 18px #0008';
  panel.innerHTML = '<b>Ajuste en vivo</b> <small>(F2)</small>';
  for (const [id, d] of defs) {
    const row = document.createElement('label');
    row.style.cssText = 'display:block;margin-top:8px';
    const name = document.createElement('div');
    const show = () => { name.textContent = `${d.label || id}: ${values[id]}`; };
    show();
    const input = document.createElement('input');
    if (typeof d.value === 'boolean') {
      input.type = 'checkbox';
      input.checked = values[id];
      input.oninput = () => { setTune(id, input.checked); show(); };
    } else {
      input.type = 'range';
      Object.assign(input, { min: d.min, max: d.max, step: d.step ?? (d.max - d.min) / 100, value: values[id] });
      input.style.width = '100%';
      input.oninput = () => { setTune(id, Number(input.value)); show(); };
    }
    input.dataset.id = id;
    row.append(name, input);
    panel.append(row);
  }
  const save = document.createElement('button');
  save.textContent = 'Guardar en tuning.json';
  save.style.cssText = 'margin-top:10px;width:100%';
  save.onclick = async () => {
    const body = { schemaVersion: 1, values: [...defs.values()].map((d) => ({ ...d, value: values[d.id] })) };
    try {
      const r = await fetch('/__sparkloom/tuning', { method: 'POST', body: JSON.stringify(body) });
      save.textContent = r.ok ? 'Guardado ✓' : 'No se pudo guardar';
    } catch {
      await navigator.clipboard?.writeText(JSON.stringify(body, null, 2));
      save.textContent = 'Copiado al portapapeles';
    }
  };
  panel.append(save);
  document.body.append(panel);
}
