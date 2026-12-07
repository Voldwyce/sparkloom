"""Motion graphics, explicativos y escenas animadas escritas como código (HTML/Canvas/SVG/Three.js/GSAP),
grabadas a vídeo fotograma a fotograma.

Contrato de una animación Sparkloom (index.html autónomo):
    window.SPARKLOOM = {
      duration: 30,                 // segundos
      seek(t) { ... },              // opcional: dibuja el instante t (lo ideal: todo sale de una línea de tiempo)
      audio: async (ctx) => { ... } // opcional: programa el sonido en un (Offline)AudioContext dado
    }
y `?t=12` en la URL salta a ese instante para revisar.

`grabar()` congela el reloj del navegador (requestAnimationFrame, performance.now, Date, setTimeout y
animaciones CSS/WAAPI) y lo avanza exactamente 1/fps entre capturas: el vídeo sale perfecto aunque la
escena sea pesada, y siempre igual. Si la página define SPARKLOOM.audio, el sonido se renderiza aparte
(OfflineAudioContext) y se mezcla en el MP4; también se puede añadir un audio externo (--audio).

`ideas()` busca en 703 prompts reales de vídeos hechos así (awesome-opus5-5-videos, MIT).
"""
from __future__ import annotations

import base64
import functools
import http.server
import json
import re
import shutil
import socketserver
import subprocess
import threading
from pathlib import Path

from .config import REPO

DATOS = REPO / ".claude" / "skills" / "sparkloom-motion" / "referencias" / "videos.json"
FORMATOS = {"9x16": (1080, 1920), "16x9": (1920, 1080), "1x1": (1080, 1080), "4x5": (1080, 1350),
            "4k": (3840, 2160)}

RELOJ_VIRTUAL = r"""
(() => {
  if (window.__slAdvance) return;
  let now = 0;
  const start = Date.now();
  const raf = new Map(); let rid = 0;
  window.requestAnimationFrame = cb => { rid++; raf.set(rid, cb); return rid; };
  window.cancelAnimationFrame = i => raf.delete(i);
  const perf = window.performance;
  perf.now = () => now;
  const RDate = Date;
  Date.now = () => start + now;
  const timers = []; let tid = 0;
  window.setTimeout = (f, ms = 0, ...a) => { tid++; timers.push({id: tid, t: now + (+ms || 0), f, a, rep: 0}); return tid; };
  window.setInterval = (f, ms = 0, ...a) => { tid++; const r = Math.max(+ms || 0, 1); timers.push({id: tid, t: now + r, f, a, rep: r}); return tid; };
  window.clearTimeout = window.clearInterval = i => { const k = timers.findIndex(x => x.id === i); if (k >= 0) timers.splice(k, 1); };
  window.__slNow = () => now;
  window.__slAdvance = (ms) => {
    const target = now + ms;
    for (let guard = 0; guard < 10000; guard++) {
      timers.sort((x, y) => x.t - y.t);
      const tm = timers[0];
      if (!tm || tm.t > target) break;
      now = tm.t;
      if (tm.rep) tm.t += tm.rep; else timers.shift();
      try { typeof tm.f === 'function' ? tm.f(...tm.a) : null; } catch (e) { console.error(e); }
    }
    now = target;
    const S = window.SPARKLOOM;
    if (S && typeof S.seek === 'function') { try { S.seek(now / 1000); } catch (e) { console.error(e); } }
    const q = [...raf.values()]; raf.clear();
    for (const cb of q) { try { cb(now); } catch (e) { console.error(e); } }
    try { for (const an of document.getAnimations()) { an.pause(); an.currentTime = now; } } catch (e) {}
    return now;
  };
})();
"""

AUDIO_JS = r"""
async ([dur, sr]) => {
  const S = window.SPARKLOOM;
  if (!S || typeof S.audio !== 'function') return null;
  const ctx = new OfflineAudioContext(2, Math.ceil(dur * sr), sr);
  await S.audio(ctx);
  const buf = await ctx.startRendering();
  const n = buf.length, ch = buf.numberOfChannels;
  const dv = new DataView(new ArrayBuffer(44 + n * ch * 2));
  const w = (o, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); };
  w(0, 'RIFF'); dv.setUint32(4, 36 + n * ch * 2, true); w(8, 'WAVE'); w(12, 'fmt ');
  dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, ch, true); dv.setUint32(24, sr, true);
  dv.setUint32(28, sr * ch * 2, true); dv.setUint16(32, ch * 2, true); dv.setUint16(34, 16, true);
  w(36, 'data'); dv.setUint32(40, n * ch * 2, true);
  const data = []; for (let c = 0; c < ch; c++) data.push(buf.getChannelData(c));
  let o = 44;
  for (let i = 0; i < n; i++) for (let c = 0; c < ch; c++) {
    const v = Math.max(-1, Math.min(1, data[c][i])); dv.setInt16(o, v < 0 ? v * 0x8000 : v * 0x7fff, true); o += 2;
  }
  const bytes = new Uint8Array(dv.buffer); let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}
"""


# ------------------------------------------------------------------ ideas
@functools.lru_cache(maxsize=1)
def _datos() -> list[dict]:
    return json.loads(DATOS.read_text(encoding="utf-8")) if DATOS.is_file() else []


def ideas(texto: str = "", *, categoria: str | None = None, tecnica: str | None = None,
          limite: int = 8, completos: bool = False) -> list[dict]:
    """categoria: motion, explainer, 3d, interactive. tecnica: canvas, svg, threejs, shader, gsap, css, audio..."""
    palabras = [w for w in re.split(r"\W+", texto.lower()) if len(w) > 1]
    res = []
    for v in _datos():
        if categoria and v["category"] != categoria:
            continue
        if tecnica and tecnica not in v["tech_tags"]:
            continue
        if completos and v.get("prompt_partial"):
            continue
        hay = (v["prompt"] + " " + v["slug"] + " " + " ".join(v["tech_tags"])).lower()
        p = sum(hay.count(w) for w in palabras)
        if palabras and not p:
            continue
        res.append((p, v.get("has_remake", False), v))
    res.sort(key=lambda t: (-t[0], not t[1]))
    return [{"slug": v["slug"], "categoria": v["category"], "tecnicas": v["tech_tags"], "autor": v["author"],
             "original": v["post_url"], "remake": v.get("skillry_url") if v.get("has_remake") else None,
             "parcial": v.get("prompt_partial", False), "prompt": v["prompt"]} for *_, v in res[:limite]]


# ------------------------------------------------------------------ plantillas
_BASE = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>{titulo}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>html,body{{margin:0;height:100%;background:#000;overflow:hidden}}
#c{{display:block;width:100vw;height:100vh}}</style>
{cabecera}</head><body>
{cuerpo}
<script{tipo}>
// ---- Contrato Sparkloom: una sola línea de tiempo manda sobre imagen y sonido ----
const W = {ancho}, H = {alto}, DUR = {duracion};
{codigo}
// ?t=12 salta a ese segundo para revisar; sin grabar, se reproduce en tiempo real.
const q = new URLSearchParams(location.search);
let t0 = performance.now() - (parseFloat(q.get('t') || '0') * 1000);
function bucle(now) {{ SPARKLOOM.seek(((now - t0) / 1000) % DUR); requestAnimationFrame(bucle); }}
requestAnimationFrame(bucle);
</script></body></html>
"""

_CANVAS = """const c = document.getElementById('c'); c.width = W; c.height = H;
const g = c.getContext('2d');
const ease = x => x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
// escenas: [inicio, fin, dibujar(p, t)] con p de 0 a 1 dentro de la escena
const escenas = [
  [0, DUR * .5, (p) => { g.fillStyle = '#0b0d14'; g.fillRect(0, 0, W, H);
      g.fillStyle = '#ffd166'; const r = 40 + ease(p) * Math.min(W, H) * .25;
      g.beginPath(); g.arc(W / 2, H / 2, r, 0, Math.PI * 2); g.fill(); }],
  [DUR * .5, DUR, (p) => { g.fillStyle = '#0b0d14'; g.fillRect(0, 0, W, H);
      g.fillStyle = '#fff'; g.font = `bold ${Math.round(W * .08)}px system-ui`; g.textAlign = 'center';
      g.globalAlpha = ease(clamp(p * 2)); g.fillText('Sparkloom', W / 2, H / 2); g.globalAlpha = 1; }],
];
window.SPARKLOOM = {
  duration: DUR,
  seek(t) { for (const [a, b, f] of escenas) if (t >= a && t < b) return f((t - a) / (b - a), t); escenas.at(-1)[2](1, t); },
  async audio(ctx) {  // sonido sintetizado y sincronizado con la misma línea de tiempo
    const o = ctx.createOscillator(), v = ctx.createGain(); o.frequency.value = 220;
    v.gain.setValueAtTime(0, 0); v.gain.linearRampToValueAtTime(.2, DUR * .5); v.gain.linearRampToValueAtTime(0, DUR);
    o.connect(v).connect(ctx.destination); o.start(0); o.stop(DUR);
  },
};"""

_THREE = """import * as THREE from 'three';
const r = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
r.setSize(W, H, false); r.domElement.id = 'c'; document.body.appendChild(r.domElement);
const escena = new THREE.Scene(); escena.background = new THREE.Color('#0b0d14');
const cam = new THREE.PerspectiveCamera(40, W / H, .1, 100);
escena.add(new THREE.HemisphereLight('#bcd', '#203', 1.2));
const sol = new THREE.DirectionalLight('#fff', 2); sol.position.set(3, 5, 2); escena.add(sol);
const m = new THREE.Mesh(new THREE.TorusKnotGeometry(1, .32, 200, 32), new THREE.MeshStandardMaterial({ color: '#ffd166', roughness: .35 }));
escena.add(m);
window.SPARKLOOM = {
  duration: DUR,
  seek(t) {
    const a = t / DUR * Math.PI * 2;
    cam.position.set(Math.sin(a) * 6, 2, Math.cos(a) * 6); cam.lookAt(0, 0, 0);
    m.rotation.set(t * .4, t * .7, 0);
    r.render(escena, cam);
  },
};"""

_GSAP = """const tl = gsap.timeline({ paused: true });
tl.from('#titulo', { y: 80, opacity: 0, duration: 1.2, ease: 'power3.out' })
  .from('#sub', { y: 40, opacity: 0, duration: .8 }, '-=.5')
  .to('#titulo', { scale: 1.15, duration: DUR - 3, ease: 'none' }, '+=.2')
  .to(['#titulo', '#sub'], { opacity: 0, duration: .8 }, DUR - .8);
window.SPARKLOOM = { duration: DUR, seek(t) { tl.seek(Math.min(t, DUR)); } };"""

PLANTILLAS = {
    "canvas": {"cabecera": "", "cuerpo": '<canvas id="c"></canvas>', "tipo": "", "codigo": _CANVAS},
    "threejs": {"cabecera": '<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js"}}</script>',
                "cuerpo": "", "tipo": ' type="module"', "codigo": _THREE},
    "gsap": {"cabecera": '<script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>'
                         '<style>body{display:grid;place-items:center;color:#fff;font-family:system-ui}'
                         '#titulo{font-size:12vw;font-weight:800}#sub{font-size:4vw;opacity:.7}</style>',
             "cuerpo": '<div><div id="titulo">Sparkloom</div><div id="sub">motion graphics como código</div></div>',
             "tipo": "", "codigo": _GSAP},
}


def nuevo(dest: Path, plantilla: str = "canvas", ancho: int = 1080, alto: int = 1920, duracion: float = 10,
          titulo: str = "Sparkloom motion") -> Path:
    p = PLANTILLAS[plantilla]
    dest.mkdir(parents=True, exist_ok=True)
    f = dest / "index.html"
    f.write_text(_BASE.format(titulo=titulo, ancho=ancho, alto=alto, duracion=duracion, **p), encoding="utf-8")
    return f


# ------------------------------------------------------------------ grabar
class _Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def _servir(carpeta: Path):
    h = functools.partial(_Silencioso, directory=str(carpeta))
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), h)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _ffmpeg() -> str:
    ff = shutil.which("ffmpeg")
    if not ff:
        raise SystemExit("Falta ffmpeg (winget install Gyan.FFmpeg)")
    return ff


def grabar(html: Path, salida: Path, *, fps: int = 30, duracion: float | None = None, ancho: int = 1080,
           alto: int = 1920, audio: Path | None = None, audio_pagina: bool = True, frames_dir: Path | None = None,
           calidad: int = 18, chrome: str | None = None, espera_ms: int = 300) -> dict:
    from playwright.sync_api import sync_playwright
    html = html.resolve()
    frames_dir = frames_dir or salida.with_suffix("").parent / (salida.stem + "_frames")
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    srv, base = _servir(html.parent)
    errores: list[str] = []
    try:
        with sync_playwright() as p:
            kw = {"headless": True, "args": ["--use-gl=angle", "--enable-unsafe-swiftshader", "--autoplay-policy=no-user-gesture-required"]}
            if chrome:
                kw["executable_path"] = chrome
            nav = p.chromium.launch(**kw)
            pag = nav.new_page(viewport={"width": ancho, "height": alto}, device_scale_factor=1)
            pag.on("pageerror", lambda e: errores.append(str(e)))
            pag.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
            pag.add_init_script(RELOJ_VIRTUAL)
            pag.goto(f"{base}/{html.name}", wait_until="load")
            pag.wait_for_timeout(espera_ms)          # tiempo real para cargar fuentes/módulos
            try:
                pag.evaluate("document.fonts && document.fonts.ready")
            except Exception:  # noqa: BLE001
                pass
            dur = duracion or pag.evaluate("window.SPARKLOOM && window.SPARKLOOM.duration") or 10
            n = int(round(float(dur) * fps))
            paso = 1000.0 / fps
            pag.evaluate("window.__slAdvance(0)")
            for i in range(n):
                pag.screenshot(path=str(frames_dir / f"{i:05d}.png"), type="png")
                pag.evaluate(f"window.__slAdvance({paso})")
            wav = None
            if audio_pagina:
                b64 = pag.evaluate(AUDIO_JS, [float(dur), 48000])
                if b64:
                    wav = salida.with_suffix(".wav")
                    wav.write_bytes(base64.b64decode(b64))
            nav.close()
    finally:
        srv.shutdown()
    ff = _ffmpeg()
    cmd = [ff, "-y", "-framerate", str(fps), "-i", str(frames_dir / "%05d.png")]
    pistas = [x for x in (wav, audio) if x]
    for x in pistas:
        cmd += ["-i", str(x)]
    if len(pistas) == 2:
        cmd += ["-filter_complex", "[1:a][2:a]amix=inputs=2:duration=first:normalize=0[a]", "-map", "0:v", "-map", "[a]"]
    elif pistas:
        cmd += ["-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(calidad), "-pix_fmt", "yuv420p"]
    if pistas:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += [str(salida)]
    salida.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"ffmpeg falló:\n{r.stderr[-1500:]}")
    return {"video": str(salida), "fotogramas": n, "fps": fps, "duracion": float(dur), "resolucion": [ancho, alto],
            "audio": [str(x) for x in pistas], "frames": str(frames_dir), "errores_js": errores[:20]}


def hoja(frames_dir: Path, salida: Path, n: int = 12, ancho_celda: int = 270) -> Path:
    """Hoja de contacto con n fotogramas repartidos: para revisar el vídeo de un vistazo."""
    from PIL import Image
    fr = sorted(frames_dir.glob("*.png"))
    if not fr:
        raise SystemExit(f"No hay fotogramas en {frames_dir}")
    sel = [fr[round(i * (len(fr) - 1) / max(1, n - 1))] for i in range(n)]
    ims = [Image.open(f).convert("RGB") for f in sel]
    h = round(ims[0].height * ancho_celda / ims[0].width)
    cols = 4 if ims[0].height > ims[0].width else 3
    filas = (len(ims) + cols - 1) // cols
    L = Image.new("RGB", (cols * ancho_celda, filas * h), (20, 20, 24))
    for i, im in enumerate(ims):
        L.paste(im.resize((ancho_celda, h)), ((i % cols) * ancho_celda, (i // cols) * h))
    L.save(salida)
    return salida
