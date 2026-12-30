"""`sparkloom new`: un juego nuevo listo para trabajar con Claude Code.

Con plantilla (por defecto, Claude-Code-Game-Studios): la clona, le quita su historial y empieza
uno nuevo, activa el plugin de Sparkloom solo para esta máquina y crea el perfil. El motor lo configura
luego CCGS con /setup-engine (que en web ofrece Three.js, Phaser o PixiJS).
Sin plantilla: crea un esqueleto mínimo del motor (Godot o web con Vite) que ya arranca.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import tomllib
from pathlib import Path

CCGS_URL = "https://github.com/Donchitos/Claude-Code-Game-Studios.git"
SPARKLOOM_HOME = Path(__file__).resolve().parent.parent
# CCGS no va copiado dentro de Sparkloom: `sparkloom new` lo trae de su repositorio en la versión fijada aquí
# (etiqueta + commit). `sparkloom ccgs actualizar` comprueba una versión nueva y, si se aplica, cambia este archivo.
CCGS_PIN = SPARKLOOM_HOME / "plantillas" / "ccgs.toml"
# Copia de cada versión ya descargada, fuera del repo (así Claude Code no carga sus skills al trabajar en
# Sparkloom) y para crear juegos sin internet después de la primera vez.
CCGS_CACHE = Path.home() / ".cache" / "sparkloom" / "ccgs"
# Los archivos de la capa de Sparkloom (plantillas/ccgs-sparkloom/archivos) se guardan con "_" en vez de "."
# para que Claude Code no los cargue dentro de Sparkloom; al crear el juego recuperan su nombre real.
OCULTOS_QUE_SE_QUEDAN = {".gitkeep", ".gdignore", ".git"}


def _borrar(ruta: Path) -> None:
    """Borra una carpeta entera. En Windows git deja sus objetos en solo lectura y rmtree a secas no puede con ellos."""
    for raiz, _, nombres in os.walk(ruta):
        for n in nombres:
            try:
                os.chmod(os.path.join(raiz, n), stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass
    shutil.rmtree(ruta, ignore_errors=True)


def nombre_guardado(nombre: str) -> str:
    if nombre == "CLAUDE.md":
        return "_CLAUDE.md"
    if nombre.startswith(".") and nombre not in OCULTOS_QUE_SE_QUEDAN:
        return "_" + nombre[1:]
    return nombre


def nombre_real(nombre: str) -> str:
    if nombre == "_CLAUDE.md":
        return "CLAUDE.md"
    return "." + nombre[1:] if nombre.startswith("_") else nombre


def ccgs_pin(pin: Path | None = None) -> dict:
    """Versión de CCGS fijada: url, version (etiqueta), commit, fecha, licencia."""
    f = pin or CCGS_PIN
    if not f.is_file():
        raise SystemExit(f"Falta {f}: no sé qué versión de CCGS usar")
    data = tomllib.loads(f.read_text(encoding="utf-8"))
    data.setdefault("url", CCGS_URL)
    return data


def _git_out(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    if shutil.which("git") is None:
        raise SystemExit("Hace falta git para traer Claude-Code-Game-Studios")
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def ccgs_local(pin: Path | None = None, cache: Path | None = None) -> Path:
    """Carpeta con CCGS en la versión fijada: la de la caché o, si no está, la descarga y comprueba el commit."""
    org = ccgs_pin(pin)
    version, commit = org["version"], str(org.get("commit", ""))
    dest = (cache or CCGS_CACHE) / version
    if (dest / ".ccgs-ok").is_file():
        return dest
    _borrar(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = _git_out("clone", "--depth", "1", "--branch", version, "-q", org["url"], str(dest))
    if r.returncode != 0:
        _borrar(dest)
        raise SystemExit(f"No pude traer CCGS {version} de {org['url']} (¿sin internet?): {r.stderr.strip()[:300]}")
    real = _git_out("rev-parse", "HEAD", cwd=dest).stdout.strip()
    if commit and not real.startswith(commit):
        _borrar(dest)
        raise SystemExit(f"La etiqueta {version} de CCGS ya no apunta al commit fijado ({commit}, ahora {real[:7]}). "
                         "Revísalo con `sparkloom ccgs actualizar` antes de usarla.")
    _borrar(dest / ".git")
    (dest / ".ccgs-ok").write_text(real + "\n", encoding="utf-8")
    return dest


CAPA_SPARKLOOM = SPARKLOOM_HOME / "plantillas" / "ccgs-sparkloom"
MARCA_CAPA = "<!-- sparkloom -->"


def aplicar_capa(dest: Path, capa: Path | None = None) -> list[str]:
    """Pone encima de un juego CCGS nuestra capa: copia `archivos/` (con los nombres reales) y añade
    los textos de `anexos.toml` sin reescribir nada de CCGS. Devuelve lo que ha tocado."""
    capa = capa or CAPA_SPARKLOOM
    if not capa.is_dir():
        return []
    hecho = []
    archivos = capa / "archivos"
    if archivos.is_dir():
        for f in sorted(archivos.rglob("*")):
            if f.is_file():
                rel = Path(*[nombre_real(x) for x in f.relative_to(archivos).parts])
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest / rel)
                hecho.append(rel.as_posix())
    anexos = capa / "anexos.toml"
    for a in (tomllib.loads(anexos.read_text(encoding="utf-8")).get("anexo", []) if anexos.is_file() else []):
        f = dest / a["archivo"]
        if not f.is_file():
            raise SystemExit(f"La capa de Sparkloom no encaja con esta versión de CCGS: falta {a['archivo']} "
                             f"(revisa {anexos})")
        texto = f.read_text(encoding="utf-8")
        if MARCA_CAPA in texto and MARCA_CAPA in a["texto"]:
            continue   # ya aplicada
        ancla = a.get("ancla")
        if ancla:
            if texto.count(ancla) != 1:
                raise SystemExit(f"La capa de Sparkloom no encaja con esta versión de CCGS: en {a['archivo']} "
                                 f"el ancla {ancla.strip()!r} aparece {texto.count(ancla)} veces (revisa {anexos})")
            texto = texto.replace(ancla, ancla + a["texto"])
        else:
            texto = texto.rstrip("\n") + "\n" + a["texto"]
        f.write_text(texto, encoding="utf-8")
        hecho.append(a["archivo"] + " (añadido)")
    return hecho


def plantilla(template: str | None) -> str:
    """'ccgs' (o nada) = CCGS en la versión fijada en plantillas/ccgs.toml; si no, una URL o carpeta."""
    return "ccgs" if template in (None, "", "ccgs") else template

# versiones comprobadas en npm (dic 2026); `npm install` acepta las menores compatibles
WEB_DEPS = {"three": {"three": "^0.187.0"}, "three-aaa": {"three": "^0.187.0"}, "phaser": {"phaser": "^4.2.1"}, "pixi": {"pixi.js": "^8.23.0"},
            "babylon": {"@babylonjs/core": "^9.38.1", "@babylonjs/loaders": "^9.38.1"}, "vanilla": {}}
VITE = "^8.4.1"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "juego"


def clone_template(template: str, dest: Path) -> None:
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"{dest} ya existe y no está vacía")
    src = Path(template).expanduser()
    if template == "ccgs":
        shutil.copytree(ccgs_local(), dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".ccgs-ok", ".git"))
    elif src.is_dir() and not (src / ".git").exists():
        shutil.copytree(src, dest, dirs_exist_ok=True)
    else:
        r = subprocess.run(["git", "clone", "--depth", "1", "-q", template, str(dest)], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"No pude clonar la plantilla ({template}): {r.stderr.strip()[:300]}")
    _borrar(dest / ".git")   # el juego empieza con su propio historial


def git_init(dest: Path) -> bool:
    if shutil.which("git") is None:
        return False
    return subprocess.run(["git", "init", "-q"], cwd=dest).returncode == 0


GAMEDEV_BUNDLE = {"godot": "godot", "unity": "unity", "unreal": "unreal", "web": "web-engines"}
# Paquetes de awesome-gamedev-agent-skills 3.x que sirven en cualquier motor: disciplinas (game-feel, UI/UX, IA,
# procedural, guardado, audio, shaders...), géneros (roguelike, RPG, plataformas...) y flujos (Steam, itch, jam).
GAMEDEV_COMUNES = ("disciplines", "genres", "workflows")
# Plugin oficial de Epic (MIT) en el marketplace oficial de Claude Code: controla el Unreal Editor por MCP.
UNREAL_PLUGIN = "unreal-engine-skills-for-claude-code@claude-plugins-official"
ROUTER_LINEA = ("For any game-development task, load the `router` skill first and follow the skill it points to.")


def linea_router(dest: Path) -> bool:
    """Añade al CLAUDE.md del juego la línea que recomienda awesome-gamedev 3.x para que el router arranque solo.
    Solo añade (nunca reescribe) y no la duplica. Devuelve True si la ha escrito."""
    f = dest / "CLAUDE.md"
    text = f.read_text(encoding="utf-8") if f.is_file() else ""
    if ROUTER_LINEA in text:
        return False
    bloque = ("<!-- awesome-gamedev -->\n## Guías de código de juego\n\n" + ROUTER_LINEA +
              "\nSi chocan con las normas o el flujo de CCGS, manda CCGS: Game Loop solo si el usuario lo pide.\n"
              "<!-- /awesome-gamedev -->\n")
    f.write_text((text.rstrip("\n") + "\n\n" if text.strip() else "") + bloque, encoding="utf-8")
    return True


def enable_plugin(dest: Path, engine: str | None = None, gamedev_skills: bool = True) -> Path:
    """Activa el plugin de Sparkloom en este proyecto, solo en esta máquina (settings.local.json, fuera de git):
    Claude Code pedirá confirmación la primera vez que abras el proyecto."""
    f = dest / ".claude" / "settings.local.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    data.setdefault("extraKnownMarketplaces", {})["sparkloom"] = {
        "source": {"source": "directory", "path": SPARKLOOM_HOME.as_posix()}}
    data.setdefault("enabledPlugins", {})["sparkloom@sparkloom"] = True
    if gamedev_skills:   # guías de código de juego (Apache-2.0): juice, UI/UX, audio, procedural, por motor
        data["extraKnownMarketplaces"]["awesome-gamedev-agent-skills"] = {
            "source": {"source": "github", "repo": "gamedev-skills/awesome-gamedev-agent-skills"}}
        data["enabledPlugins"]["router@awesome-gamedev-agent-skills"] = True
        data["enabledPlugins"][f"{GAMEDEV_BUNDLE.get(engine or '', 'other-engines')}@awesome-gamedev-agent-skills"] = True
        for paquete in GAMEDEV_COMUNES:
            data["enabledPlugins"][f"{paquete}@awesome-gamedev-agent-skills"] = True
        if engine == "unreal":   # el marketplace oficial ya viene en Claude Code: no hace falta declararlo
            data["enabledPlugins"][UNREAL_PLUGIN] = True
        # pixelfx (MIT, código y efectos): 244 efectos de pixel art hechos con código, con su propia skill
        data["extraKnownMarketplaces"]["pixelfx"] = {"source": {"source": "github", "repo": "patch-gg/pixelfx"}}
        data["enabledPlugins"]["pixelfx@pixelfx"] = True
    f.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    gi = dest / ".gitignore"
    text = gi.read_text(encoding="utf-8") if gi.is_file() else ""
    if "settings.local.json" not in text:
        gi.write_text(text.rstrip("\n") + "\n.claude/settings.local.json\n", encoding="utf-8")
    return f


THREEJS_SKILLS = "majidmanzarpour/threejs-game-skills"   # MIT: director + 9 especialistas para juegos Three.js


def skills_threejs(dest: Path, run=subprocess.run) -> bool:
    """Instala en el proyecto (no global) las skills de juegos Three.js. Sin Node o sin red, no pasa nada."""
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx:
        return False
    try:
        r = run([npx, "--yes", "skills", "add", THREEJS_SKILLS, "--skill", "*", "-a", "claude-code", "-y"],
                cwd=dest, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


# ------------------------------------------------------------------ esqueletos sin plantilla
def version_godot(exe: str | None, run=None) -> str | None:
    """«4.7» del Godot instalado (`godot --version` da «4.7.2.stable.official.…»), o None si no se puede saber."""
    import re  # noqa: PLC0415
    import shutil  # noqa: PLC0415
    import subprocess  # noqa: PLC0415
    if not exe or not (shutil.which(exe) or Path(exe).is_file()):
        return None
    try:
        out = (run or subprocess.run)([exe, "--version"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.match(r"\s*(\d+)\.(\d+)", out or "")
    return f"{m.group(1)}.{m.group(2)}" if m else None


def scaffold_godot(dest: Path, title: str, dim: str = "3d", version: str | None = None) -> list[str]:
    """Esqueleto de Godot para la versión dada (la del Godot instalado; si no se sabe, 4.5)."""
    node = "Node3D" if dim == "3d" else "Node2D"
    files = {
        "project.godot": ("; Proyecto creado por `sparkloom new`\nconfig_version=5\n\n[application]\n\n"
                          f'config/name="{title}"\nrun/main_scene="res://main.tscn"\n'
                          f'config/features=PackedStringArray("{version or "4.5"}")\n\n[rendering]\n\n'
                          + ("textures/canvas_textures/default_texture_filter=0\n" if dim == "2d" else
                             # Jolt (MIT, incluido en Godot 4.4+): físicas 3D más estables y rápidas que las de serie
                             '\n[physics]\n\n3d/physics_engine="Jolt Physics"\n')),
        "main.tscn": f'[gd_scene format=3]\n\n[node name="Main" type="{node}"]\n',
        ".gitignore": ".godot/\n*.import.tmp\nexport/\n",
    }
    if dim == "3d":
        files["main.tscn"] += ('\n[node name="Camera3D" type="Camera3D" parent="."]\n'
                               "transform = Transform3D(1, 0, 0, 0, 0.94, 0.34, 0, -0.34, 0.94, 0, 2, 5)\n"
                               '\n[node name="Sun" type="DirectionalLight3D" parent="."]\n'
                               "transform = Transform3D(1, 0, 0, 0, 0.5, 0.87, 0, -0.87, 0.5, 0, 5, 0)\n")
    for rel, txt in files.items():
        (dest / rel).write_text(txt, encoding="utf-8")
    return list(files)


GRAFICOS_JS = r"""// Sparkloom · gráficos "AAA" para three.js (WebGPU con respaldo WebGL2): post-procesado por nodos (TSL),
// oclusión ambiental GTAO, bloom, antialiasing temporal (TRAA), grano y viñeta, sombras suaves, entorno HDR
// y calidad adaptativa según los FPS reales. Basado en los ejemplos oficiales de three.js (r187, MIT).
import * as THREE from 'three/webgpu';
import { pass, mrt, output, normalView, velocity, packNormalToRGB, unpackRGBToNormal, sample, screenUV,
  builtinAOContext, uniform, vec2, vec4, float, length, smoothstep, mix } from 'three/tsl';
import { ao } from 'three/addons/tsl/display/GTAONode.js';
import { bloom } from 'three/addons/tsl/display/BloomNode.js';
import { traa } from 'three/addons/tsl/display/TRAANode.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

// Looks: ajusta exposición, bloom, grano, viñeta y tinte. Añade los tuyos.
export const LOOKS = {
  cinematico: { exposure: 1.0, bloom: [0.35, 0.5, 0.85], grain: 0.03, vignette: 0.35, tint: [1.0, 0.98, 0.95] },
  terror: { exposure: 0.7, bloom: [0.2, 0.3, 0.9], grain: 0.08, vignette: 0.6, tint: [0.85, 0.95, 0.9] },
  estilizado: { exposure: 1.1, bloom: [0.5, 0.6, 0.7], grain: 0.0, vignette: 0.15, tint: [1.0, 1.0, 1.0] },
  limpio: { exposure: 1.0, bloom: [0.15, 0.3, 0.95], grain: 0.0, vignette: 0.0, tint: [1.0, 1.0, 1.0] },
};
// Calidades: 0 bajo · 1 medio · 2 alto · 3 ultra
const QUALITY = [
  { ratio: 0.6, ao: false, aa: false, bloom: false, shadows: 512 },
  { ratio: 0.8, ao: false, aa: true, bloom: true, shadows: 1024 },
  { ratio: 1.0, ao: true, aa: true, bloom: true, shadows: 2048 },
  { ratio: 1.25, ao: true, aa: true, bloom: true, shadows: 4096 },
];

export async function createGraphics({ look = 'cinematico', quality = 2, targetFps = 55, adaptive = true } = {}) {
  const renderer = new THREE.WebGPURenderer({ antialias: false });
  renderer.setSize(innerWidth, innerHeight);
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.VSMShadowMap;
  document.body.appendChild(renderer.domElement);
  await renderer.init();

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(55, innerWidth / innerHeight, 0.05, 500);
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

  const L = { ...LOOKS[look] };
  const uGrain = uniform(L.grain), uVignette = uniform(L.vignette), uTint = uniform(new THREE.Vector3(...L.tint));
  const uTime = uniform(0);
  const pipeline = new THREE.RenderPipeline(renderer);
  let level = quality;

  function build() {
    const Q = QUALITY[level];
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2) * Q.ratio);
    renderer.toneMappingExposure = L.exposure;
    const scenePass = pass(scene, camera);
    let color = scenePass.getTextureNode('output');
    if (Q.ao || Q.aa) {
      const pre = pass(scene, camera);
      pre.setMRT(mrt({ output: packNormalToRGB(normalView), velocity }));
      pre.getTexture('output').type = THREE.UnsignedByteType;
      const depth = pre.getTextureNode('depth');
      const normals = sample((uv) => unpackRGBToNormal(pre.getTextureNode().sample(uv)));
      if (Q.ao) {
        const aoPass = ao(depth, normals, camera);
        scenePass.contextNode = builtinAOContext(aoPass.getTextureNode().sample(screenUV).r);
      }
      if (Q.aa) color = traa(scenePass, depth, pre.getTextureNode('velocity'), camera);
    }
    let out = color;
    if (Q.bloom) out = out.add(bloom(color, ...L.bloom));
    // tinte, viñeta y grano (grading barato y con mucho efecto)
    const d = length(screenUV.sub(0.5));
    const vig = mix(float(1), smoothstep(0.85, 0.25, d), uVignette);
    const noise = screenUV.add(uTime).dot(vec2(12.9898, 78.233)).sin().mul(43758.5453).fract();
    out = vec4(out.rgb.mul(uTint).mul(vig).add(noise.sub(0.5).mul(uGrain)), 1);
    pipeline.outputNode = out;
    pipeline.needsUpdate = true;
    scene.traverse((o) => { if (o.isLight && o.shadow) { o.shadow.mapSize.set(Q.shadows, Q.shadows); o.shadow.map?.dispose(); o.shadow.map = null; } });
  }
  build();

  // calidad adaptativa: baja si no llega a los FPS objetivo, sube si va sobrado
  let frames = 0, t0 = performance.now(), fps = 60;
  const state = { renderer, scene, camera, pipeline, pmrem, THREE,
    get fps() { return fps; }, get quality() { return level; },
    setQuality(q) { level = Math.max(0, Math.min(QUALITY.length - 1, q)); build(); },
    setLook(name) { Object.assign(L, LOOKS[name]); uGrain.value = L.grain; uVignette.value = L.vignette; uTint.value.set(...L.tint); build(); },
    async setEnvironment(url, { background = true, intensity = 1 } = {}) {
      const hdr = await new HDRLoader().loadAsync(url);
      hdr.mapping = THREE.EquirectangularReflectionMapping;
      scene.environment = hdr; scene.environmentIntensity = intensity;
      if (background) scene.background = hdr;
    },
    render(dt = 0) {
      uTime.value += dt;
      pipeline.render();
      frames++;
      const now = performance.now();
      if (now - t0 > 2000) {
        fps = frames * 1000 / (now - t0); frames = 0; t0 = now;
        if (adaptive && fps < targetFps - 8 && level > 0) state.setQuality(level - 1);
        else if (adaptive && fps > targetFps + 25 && level < QUALITY.length - 1) state.setQuality(level + 1);
      }
    },
  };
  addEventListener('resize', () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });
  return state;
}
"""

VITE_CONFIG = """import sparkloom from './src/sparkloom/vite-plugin-sparkloom.js';

// el plugin de Sparkloom solo actúa en desarrollo (guarda tuning.json desde el panel de ajuste en vivo, F2)
export default { plugins: [sparkloom()], build: { target: 'es2022' }, server: { port: 5173 } };
"""

WEB_MAIN = {
    "three-aaa": """import { createGraphics } from './graficos.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { loadManifest } from './sparkloom/sparkloom.js';

const g = await createGraphics({ look: 'cinematico', quality: 2 });
const { THREE, scene, camera } = g;
camera.position.set(4, 2.2, 6);
camera.lookAt(0, 0.8, 0);

const sun = new THREE.DirectionalLight(0xfff1dd, 3);
sun.position.set(5, 8, 3);
sun.castShadow = true;
scene.add(sun);
const floor = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.MeshStandardMaterial({ color: 0x6b6f75, roughness: 0.9 }));
floor.rotation.x = -Math.PI / 2;
floor.receiveShadow = true;
scene.add(floor);
const hero = new THREE.Mesh(new THREE.TorusKnotGeometry(0.7, 0.25, 160, 32),
  new THREE.MeshStandardMaterial({ color: 0xe0a030, metalness: 0.8, roughness: 0.25 }));
hero.position.y = 1.2;
hero.castShadow = true;
scene.add(hero);
const glow = new THREE.Mesh(new THREE.SphereGeometry(0.15), new THREE.MeshStandardMaterial({ emissive: 0x66ccff, emissiveIntensity: 20 }));
glow.position.set(-1.5, 0.5, 1);
scene.add(glow);

// Assets de Sparkloom: entorno HDR y modelos instalados
try {
  const sparkloom = await loadManifest('/assets/sparkloom');
  const env = Object.values(sparkloom.assets).find((e) => e.entorno);
  if (env) await g.setEnvironment(sparkloom.base + '/' + env.entorno);
  void GLTFLoader;
} catch { /* aún no hay assets de Sparkloom */ }

window.__game = { get ready() { return true; }, graphics: g, get fps() { return g.fps; }, get quality() { return g.quality; },
  setQuality: (q) => g.setQuality(q), setLook: (l) => g.setLook(l) };
let last = performance.now();
g.renderer.setAnimationLoop(() => {
  const now = performance.now();
  const dt = (now - last) / 1000; last = now;
  hero.rotation.y += dt * 0.6;
  g.render(dt);
});
""",
    "three": """import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { loadManifest, threeLoadModel } from './sparkloom/sparkloom.js';

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setSize(innerWidth, innerHeight);
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x1d2229);
scene.add(new THREE.HemisphereLight(0xffffff, 0x404040, 2.5));
const camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, 0.05, 200);
camera.position.set(3, 2, 5);
camera.lookAt(0, 0.5, 0);
const cube = new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshStandardMaterial({ color: 0xe0a030 }));
cube.position.y = 0.5;
scene.add(cube);
addEventListener('resize', () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });

// estado visible para el playtest de Sparkloom (expect = "js:window.__game.ready")
window.__game = { ready: true, scene };

// Cuando Sparkloom instale modelos: const sparkloom = await loadManifest('/assets/sparkloom');
// const { scene: model } = await threeLoadModel(sparkloom, 'mi-modelo', new GLTFLoader()); scene.add(model);
void loadManifest; void threeLoadModel; void GLTFLoader;

renderer.setAnimationLoop(() => { cube.rotation.y += 0.01; renderer.render(scene, camera); });
""",
    "phaser": """import Phaser from 'phaser';
import { loadManifest, phaserPreload, phaserCreateAnims } from './sparkloom/sparkloom.js';

let sparkloom = { assets: {} };
try { sparkloom = await loadManifest('/assets/sparkloom'); } catch { /* aún no hay assets de Sparkloom */ }

class Main extends Phaser.Scene {
  preload() { phaserPreload(this, sparkloom); }
  create() {
    phaserCreateAnims(this, sparkloom);
    this.add.text(16, 16, 'Juego creado con sparkloom new', { fontSize: '16px', color: '#ffffff' });
    this.player = this.add.rectangle(160, 120, 16, 16, 0xe0a030);
    this.keys = this.input.keyboard.addKeys('W,A,S,D');
    window.__game = { ready: true, scene: this };
  }
  update() {
    const k = this.keys, p = this.player;
    p.x += (k.D.isDown - k.A.isDown) * 2;
    p.y += (k.S.isDown - k.W.isDown) * 2;
  }
}

new Phaser.Game({ type: Phaser.AUTO, width: 320, height: 180, pixelArt: true, backgroundColor: '#1d2229', scene: Main,
  scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_BOTH } });
""",
    "pixi": """import { Application, Graphics, Text } from 'pixi.js';
import { loadManifest } from './sparkloom/sparkloom.js';

const app = new Application();
await app.init({ resizeTo: window, background: '#1d2229', antialias: false });
document.body.appendChild(app.canvas);
const player = new Graphics().rect(-8, -8, 16, 16).fill(0xe0a030);
player.position.set(200, 150);
app.stage.addChild(player, new Text({ text: 'Juego creado con sparkloom new', style: { fill: 0xffffff, fontSize: 16 } }));
const keys = {};
addEventListener('keydown', e => { keys[e.code] = true; });
addEventListener('keyup', e => { keys[e.code] = false; });
app.ticker.add(() => {
  player.x += ((keys.KeyD ? 1 : 0) - (keys.KeyA ? 1 : 0)) * 3;
  player.y += ((keys.KeyS ? 1 : 0) - (keys.KeyW ? 1 : 0)) * 3;
});
window.__game = { ready: true, app };
// Assets de Sparkloom: const sparkloom = await loadManifest('/assets/sparkloom'); y pixiLoadSheet(...)
void loadManifest;
""",
    "babylon": """import { Engine, Scene, ArcRotateCamera, HemisphericLight, MeshBuilder, Vector3, Color4 } from '@babylonjs/core';
import '@babylonjs/loaders/glTF';
import { loadManifest, babylonLoadModel } from './sparkloom/sparkloom.js';

const canvas = document.createElement('canvas');
canvas.style.width = '100vw'; canvas.style.height = '100vh';
document.body.appendChild(canvas);
const engine = new Engine(canvas, true);
const scene = new Scene(engine);
scene.clearColor = new Color4(0.11, 0.13, 0.16, 1);
new ArcRotateCamera('cam', Math.PI / 4, Math.PI / 3, 6, Vector3.Zero(), scene).attachControl(canvas, true);
new HemisphericLight('luz', new Vector3(0, 1, 0), scene);
MeshBuilder.CreateBox('caja', {}, scene);
window.__game = { ready: true, scene };
// Assets de Sparkloom: const sparkloom = await loadManifest('/assets/sparkloom'); await babylonLoadModel(sparkloom, 'mi-modelo', BABYLON, scene);
void loadManifest; void babylonLoadModel;
engine.runRenderLoop(() => scene.render());
addEventListener('resize', () => engine.resize());
""",
    "vanilla": """const canvas = document.createElement('canvas');
canvas.width = 640; canvas.height = 360;
document.body.appendChild(canvas);
const g = canvas.getContext('2d');
const keys = {};
addEventListener('keydown', e => { keys[e.code] = true; });
addEventListener('keyup', e => { keys[e.code] = false; });
const p = { x: 320, y: 180 };
window.__game = { ready: true, player: p };
(function loop() {
  p.x += ((keys.KeyD ? 1 : 0) - (keys.KeyA ? 1 : 0)) * 3;
  p.y += ((keys.KeyS ? 1 : 0) - (keys.KeyW ? 1 : 0)) * 3;
  g.fillStyle = '#1d2229'; g.fillRect(0, 0, 640, 360);
  g.fillStyle = '#e0a030'; g.fillRect(p.x - 8, p.y - 8, 16, 16);
  requestAnimationFrame(loop);
})();
""",
}


def scaffold_web(dest: Path, title: str, framework: str) -> list[str]:
    fw = framework if framework in WEB_MAIN else "vanilla"
    pkg = {"name": slug(title), "private": True, "version": "0.1.0", "type": "module",
           "scripts": {"dev": "vite", "build": "vite build", "preview": "vite preview"},
           "dependencies": WEB_DEPS[fw], "devDependencies": {"vite": VITE}}
    files = {
        "package.json": json.dumps(pkg, indent=2) + "\n",
        "index.html": (f'<!doctype html>\n<html lang="es">\n<head>\n<meta charset="utf-8">\n'
                       f'<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{title}</title>\n'
                       '<style>html,body{margin:0;height:100%;background:#000;overflow:hidden}'
                       'canvas{display:block' + (';image-rendering:pixelated' if fw in ('phaser', 'pixi', 'vanilla') else '') + '}</style>\n</head>\n<body>\n'
                       '<script type="module" src="/src/main.js"></script>\n</body>\n</html>\n'),
        "src/main.js": WEB_MAIN[fw],
        "vite.config.js": VITE_CONFIG,
        ".gitignore": "node_modules/\ndist/\n",
        "public/assets/sparkloom/.gitkeep": "",
    }
    (dest / "src").mkdir(parents=True, exist_ok=True)
    if fw == "three-aaa":
        files["src/graficos.js"] = GRAFICOS_JS
    # ajuste en vivo (F2): los valores de juego viven en public/tuning.json (sparkloom tune add <id> <valor>)
    files["src/main.js"] = ("import { loadTuning, tune } from './sparkloom/tune.js';\n\n"
                            "await loadTuning();  // tune('player.jump', 420) cada vez que se use; panel con F2\n"
                            "void tune;\n\n" + files["src/main.js"])
    files["public/tuning.json"] = '{\n  "schemaVersion": 1,\n  "values": []\n}\n'
    for rel, txt in files.items():
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt, encoding="utf-8")
    # el ayudante de Sparkloom tiene que existir ya: main.js lo importa
    from . import engines
    engines.ensure_helpers(dest, engines.get("web"), "public/assets/sparkloom")
    return list(files)


def scaffold_note(dest: Path, label: str) -> list[str]:
    (dest / "LEEME_SPARKLOOM.md").write_text(
        f"# {label}\n\nSparkloom ya tiene el perfil de este juego. Crea aquí el proyecto con la herramienta del motor "
        f"({label}) y Sparkloom dejará los assets en su carpeta de assets con el formato que lee.\n", encoding="utf-8")
    return ["LEEME_SPARKLOOM.md"]
