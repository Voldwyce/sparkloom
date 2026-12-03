// Forja · ayudante para juegos web (sin dependencias). Lo copia Forja a <assets>/_forja/forja.js.
// Lee forja_manifest.json y da lo necesario para Three.js, Babylon.js, Phaser o PixiJS.
//
//   import { loadManifest, soundUrl, threeLoadModel, phaserPreload, phaserCreateAnims } from './_forja/forja.js';
//   const forja = await loadManifest('/assets/forja');   // la carpeta servida (en Vite, la que está en public/)

export async function loadManifest(base = '/__FORJA_ASSETS__'.replace(/^\/?public\//, '/')) {
  const url = base.replace(/\/$/, '') + '/forja_manifest.json';
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Forja: no encuentro ${url}`);
  const data = await res.json();
  data.base = base.replace(/\/$/, '');
  return data;
}

export function entry(forja, key) {
  const e = forja.assets[key] || Object.entries(forja.assets).find(([k]) => k.endsWith('/' + key))?.[1];
  if (!e) throw new Error(`Forja: no hay ningún asset "${key}"`);
  return e;
}

// las rutas del manifiesto son relativas a su carpeta
export const url = (forja, rel) => forja.base + '/' + rel;

// ---------------------------------------------------------------- sonido
const audioProbe = typeof Audio !== 'undefined' ? new Audio() : null;
function playable(files) {
  // cada variación trae varios formatos (ogg y m4a): el primero que el navegador sepa reproducir
  if (!audioProbe) return files[0];
  return files.find(f => audioProbe.canPlayType(f.endsWith('.ogg') ? 'audio/ogg; codecs="vorbis"' : 'audio/mp4')) || files[0];
}

/** URL de una variación al azar de un efecto (o la única de una música/ambiente). */
export function soundUrl(forja, key) {
  const vars = entry(forja, key).audio || [];
  if (!vars.length) throw new Error(`Forja: "${key}" no es un sonido`);
  return url(forja, playable(vars[Math.floor(Math.random() * vars.length)]));
}

/** Pequeña variación de tono para que un efecto no suene siempre igual (como AudioStreamRandomizer). */
export const randomRate = (spread = 0.08) => 1 + (Math.random() * 2 - 1) * spread;

// ---------------------------------------------------------------- Three.js
/** loader = new GLTFLoader() de 'three/addons/loaders/GLTFLoader.js'. Devuelve { scene, animations, collision }. */
export async function threeLoadModel(forja, key, loader) {
  const e = entry(forja, key);
  const gltf = await loader.loadAsync(url(forja, e.modelo));
  let collision = null;
  if (e.colision && e.colision.endsWith('.glb')) {
    collision = (await loader.loadAsync(url(forja, e.colision))).scene;  // mallas para tu motor de física
    collision.traverse(o => { o.visible = false; });
  }
  return { scene: gltf.scene, animations: gltf.animations, collision, shapes: e.formas || {} };
}

// ---------------------------------------------------------------- Babylon.js
/** BABYLON.SceneLoader.ImportMeshAsync con la ruta del modelo de Forja. */
export async function babylonLoadModel(forja, key, BABYLON, scene) {
  const e = entry(forja, key);
  const full = url(forja, e.modelo);
  const i = full.lastIndexOf('/');
  return BABYLON.SceneLoader.ImportMeshAsync('', full.slice(0, i + 1), full.slice(i + 1), scene);
}

// ---------------------------------------------------------------- Phaser 3
/** En preload(): carga atlas, imágenes, sonidos y tilesets del manifiesto. */
export function phaserPreload(scene, forja) {
  for (const [key, e] of Object.entries(forja.assets)) {
    const k = key.split('/').pop();
    if (e.atlas && e.sprites) scene.load.atlas(k, url(forja, e.sprites), url(forja, e.atlas));
    for (const img of e.imagenes || []) scene.load.image(k, url(forja, img));
    (e.audio || []).forEach((files, i) => scene.load.audio(e.audio.length > 1 ? `${k}_${i + 1}` : k, files.map(f => url(forja, f))));
    if (e.imagen && e.tile) scene.load.image(k + '_tiles', url(forja, e.imagen));
  }
}

/** En create(): una animación de Phaser por cada animación de cada hoja ("<asset>:<anim>"). */
export function phaserCreateAnims(scene, forja) {
  for (const [key, e] of Object.entries(forja.assets)) {
    if (!e.animaciones || !e.atlas) continue;
    const k = key.split('/').pop();
    for (const [anim, n] of Object.entries(e.animaciones)) {
      scene.anims.create({
        key: `${k}:${anim}`, frameRate: e.fps || 8, repeat: -1,
        frames: Array.from({ length: n }, (_, i) => ({ key: k, frame: `${anim}_${String(i).padStart(3, '0')}` })),
      });
    }
  }
}

/** Reproduce una variación al azar de un efecto en Phaser. */
export function phaserPlay(scene, forja, key, config = {}) {
  const e = entry(forja, key);
  const k = key.split('/').pop();
  const n = (e.audio || []).length;
  return scene.sound.play(n > 1 ? `${k}_${1 + Math.floor(Math.random() * n)}` : k, { rate: randomRate(), ...config });
}

// ---------------------------------------------------------------- PixiJS v7/v8
/** Devuelve el Spritesheet con sus animaciones: new AnimatedSprite(sheet.animations['walk_s']). */
export async function pixiLoadSheet(forja, key, PIXI) {
  const e = entry(forja, key);
  return PIXI.Assets.load(url(forja, e.atlas));
}

// ---------------------------------------------------------------- música por capas (Web Audio)
/** Capas sincronizadas de `forja music-layers`. const m = await layeredMusic(forja, 'tema'); m.start(); m.setIntensity(1) */
export async function layeredMusic(forja, key, ctx = new (window.AudioContext || window.webkitAudioContext)()) {
  const e = entry(forja, key);
  const files = (e.audio || []).map(group => playable(group));
  const buffers = await Promise.all(files.map(async f => ctx.decodeAudioData(await (await fetch(url(forja, f))).arrayBuffer())));
  const gains = buffers.map((_, i) => { const g = ctx.createGain(); g.gain.value = i === 0 ? 1 : 0; g.connect(ctx.destination); return g; });
  let sources = [];
  return {
    ctx,
    start() {
      const t = ctx.currentTime + 0.05;
      sources = buffers.map((b, i) => { const s = ctx.createBufferSource(); s.buffer = b; s.loop = true; s.connect(gains[i]); s.start(t); return s; });
    },
    stop() { sources.forEach(s => s.stop()); sources = []; },
    setIntensity(v, fade = 1.5) {
      const n = gains.length;
      gains.forEach((g, i) => {
        const start = i / Math.max(1, n - 1) - 0.5 / Math.max(1, n - 1);
        const k = i === 0 ? 1 : Math.min(1, Math.max(0, (v - start) * (n - 1)));
        g.gain.setTargetAtTime(k, ctx.currentTime, fade / 3);
      });
    },
  };
}
