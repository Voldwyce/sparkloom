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

// ================================================================ 3D de alto nivel (three.js)

/** Modelo con sus LOD (si Forja los generó): devuelve un THREE.LOD que cambia de malla con la distancia.
 *  `distances`: a partir de qué distancia se usa cada LOD (el original siempre en 0). */
export async function threeLoadModelLOD(forja, key, loader, THREE, distances = [12, 30]) {
  const e = entry(forja, key);
  const base = await threeLoadModel(forja, key, loader);
  if (!e.lods || !e.lods.length) return base;
  const lod = new THREE.LOD();
  lod.addLevel(base.scene, 0);
  for (let i = 0; i < e.lods.length; i++) {
    const g = await loader.loadAsync(url(forja, e.lods[i].archivo));
    lod.addLevel(g.scene, distances[i] ?? distances[distances.length - 1] * (i + 1));
  }
  return { ...base, scene: lod };
}

/** GLTFLoader para modelos optimizados por Forja (meshopt + texturas KTX2). Pásale las clases:
 *  import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
 *  import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
 *  import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
 *  `transcoderPath`: carpeta con basis_transcoder.js/.wasm (cópiala de three/examples/jsm/libs/basis/ a public/basis/). */
export async function threeOptimizedLoader(renderer, { GLTFLoader, KTX2Loader, MeshoptDecoder }, transcoderPath = '/basis/') {
  const ktx2 = new KTX2Loader().setTranscoderPath(transcoderPath);
  if (ktx2.detectSupportAsync) await ktx2.detectSupportAsync(renderer); else ktx2.detectSupport(renderer);
  return new GLTFLoader().setKTX2Loader(ktx2).setMeshoptDecoder(MeshoptDecoder);
}

/** Pone el lightmap horneado por `forja lightmap` en todas las mallas de la escena (segundo juego de UV). */
export async function threeApplyLightmap(forja, key, root, THREE, intensity = null) {
  const e = entry(forja, key);
  if (!e.lightmap) throw new Error(`Forja: "${key}" no tiene lightmap`);
  const tex = await new THREE.TextureLoader().loadAsync(url(forja, e.lightmap));
  tex.flipY = false;
  tex.channel = 1;
  tex.colorSpace = THREE.LinearSRGBColorSpace;
  const k = intensity ?? (1 / (e.lightmap_escala || 1));
  root.traverse((o) => {
    if (!o.isMesh) return;
    for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
      m.lightMap = tex; m.lightMapIntensity = k; m.needsUpdate = true;
    }
  });
  return tex;
}

/** Entorno HDR 360° (de `forja hdri`): ilumina, refleja y, si quieres, hace de cielo. */
export async function threeEnvironment(forja, key, scene, THREE, HDRLoader, { background = true, intensity = 1, blur = 0 } = {}) {
  // import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
  const tex = await new HDRLoader().loadAsync(url(forja, entry(forja, key).entorno));
  tex.mapping = THREE.EquirectangularReflectionMapping;
  scene.environment = tex;
  scene.environmentIntensity = intensity;
  if (background) { scene.background = tex; scene.backgroundBlurriness = blur; }
  return tex;
}

/** Gaussian splat (de `forja splat`) con Spark (MIT): `npm i @sparkjsdev/spark` y
 *  import * as Spark from '@sparkjsdev/spark'; threeLoadSplat(forja, key, scene, renderer, Spark). Con WebGLRenderer. */
export async function threeLoadSplat(forja, key, scene, renderer, { SplatMesh, SparkRenderer }) {
  if (renderer.isWebGPURenderer) {
    throw new Error('Forja: los splats (Spark) necesitan THREE.WebGLRenderer; la plantilla three-aaa usa WebGPU. '
      + 'Usa la plantilla "three" para escenas con splats o crea un WebGLRenderer aparte para ellas.');
  }
  if (!scene.userData.forjaSpark) {
    const spark = new SparkRenderer({ renderer });
    scene.add(spark);
    scene.userData.forjaSpark = spark;
  }
  const splat = new SplatMesh({ url: url(forja, entry(forja, key).splat) });
  scene.add(splat);
  await splat.initialized;
  return splat;
}

/** Efecto de `forja vfx` en 3D: un billboard que reproduce la hoja de frames (aditivo, mira siempre a cámara).
 *  Llama a fx.update(dt) cada frame; fx.done es true al acabar si no es en bucle. */
export async function threeFlipbook(forja, key, THREE, { size = 1, additive = true, fps = null } = {}) {
  const e = entry(forja, key);
  if (!e.sprites) throw new Error(`Forja: "${key}" no es una hoja de frames`);
  const tex = await new THREE.TextureLoader().loadAsync(url(forja, e.sprites));
  tex.colorSpace = THREE.SRGBColorSpace;
  const pixelArt = e.frame[0] <= 128;
  tex.magFilter = pixelArt ? THREE.NearestFilter : THREE.LinearFilter;
  const cols = Math.round(tex.image.width / e.frame[0]), rows = Math.round(tex.image.height / e.frame[1]);
  const frames = Object.values(e.animaciones || {})[0] || cols;
  tex.repeat.set(1 / cols, 1 / rows);
  const mat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false,
    blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.setScalar(size);
  let t = 0;
  const rate = fps || e.fps || 12, loop = e.bucle ?? false;  // la fila 0 es la animación del efecto
  const fx = { object: sprite, done: false, update(dt) {
    t += dt;
    let f = Math.floor(t * rate);
    if (f >= frames) { if (loop) f %= frames; else { fx.done = true; sprite.visible = false; return; } }
    tex.offset.set((f % cols) / cols, 1 - 1 / rows);
  } };
  fx.update(0);
  return fx;
}

/** Partículas 3D sencillas con la textura de un efecto (mismos parámetros que el emisor de Phaser/Godot).
 *  Para efectos complejos con editor visual usa three.quarks (MIT). */
export function threeBurst(THREE, texture, { count = 24, speed = 3, life = 0.8, gravity = -4, size = 0.25,
  additive = true } = {}) {
  const geo = new THREE.BufferGeometry();
  const pos = new Float32Array(count * 3), vel = [];
  for (let i = 0; i < count; i++) {
    const d = new THREE.Vector3(Math.random() * 2 - 1, Math.random(), Math.random() * 2 - 1).normalize();
    vel.push(d.multiplyScalar(speed * (0.5 + Math.random() * 0.5)));
  }
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const mat = new THREE.PointsMaterial({ map: texture, size, transparent: true, depthWrite: false,
    blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending });
  const points = new THREE.Points(geo, mat);
  let t = 0;
  const fx = { object: points, done: false, update(dt) {
    t += dt;
    for (let i = 0; i < count; i++) {
      vel[i].y += gravity * dt;
      pos[i * 3] += vel[i].x * dt; pos[i * 3 + 1] += vel[i].y * dt; pos[i * 3 + 2] += vel[i].z * dt;
    }
    geo.attributes.position.needsUpdate = true;
    mat.opacity = Math.max(0, 1 - t / life);
    if (t >= life) { fx.done = true; points.visible = false; }
  } };
  return fx;
}

/** Sonido en el espacio 3D (se oye según dónde esté respecto a la cámara). Los efectos de Forja con --3d van en mono. */
export async function threePositionalSound(forja, key, object, listener, THREE, { refDistance = 2, volume = 1 } = {}) {
  const buf = await new THREE.AudioLoader().loadAsync(soundUrl(forja, key));
  const s = new THREE.PositionalAudio(listener);
  s.setBuffer(buf); s.setRefDistance(refDistance); s.setVolume(volume);
  s.setDistanceModel('inverse');
  object.add(s);
  return s;
}
