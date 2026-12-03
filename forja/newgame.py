"""`forja new`: un juego nuevo listo para trabajar con Claude Code.

Con plantilla (por defecto, Claude-Code-Game-Studios): la clona, le quita su historial y empieza
uno nuevo, activa el plugin de Forja solo para esta máquina y crea el perfil. El motor lo configura
luego CCGS con /setup-engine (que en web ofrece Three.js, Phaser o PixiJS).
Sin plantilla: crea un esqueleto mínimo del motor (Godot o web con Vite) que ya arranca.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

CCGS_URL = "https://github.com/Donchitos/Claude-Code-Game-Studios.git"
FORJA_HOME = Path(__file__).resolve().parent.parent

# versiones comprobadas en npm (dic 2026); `npm install` acepta las menores compatibles
WEB_DEPS = {"three": {"three": "^0.187.0"}, "phaser": {"phaser": "^4.2.1"}, "pixi": {"pixi.js": "^8.23.0"},
            "babylon": {"@babylonjs/core": "^9.38.1", "@babylonjs/loaders": "^9.38.1"}, "vanilla": {}}
VITE = "^8.4.1"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "juego"


def clone_template(template: str, dest: Path) -> None:
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"{dest} ya existe y no está vacía")
    src = Path(template).expanduser()
    if src.is_dir() and not (src / ".git").exists():
        shutil.copytree(src, dest, dirs_exist_ok=True)
    else:
        r = subprocess.run(["git", "clone", "--depth", "1", "-q", template, str(dest)], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"No pude clonar la plantilla ({template}): {r.stderr.strip()[:300]}")
    shutil.rmtree(dest / ".git", ignore_errors=True)   # el juego empieza con su propio historial


def git_init(dest: Path) -> bool:
    if shutil.which("git") is None:
        return False
    return subprocess.run(["git", "init", "-q"], cwd=dest).returncode == 0


GAMEDEV_BUNDLE = {"godot": "godot", "unity": "unity", "unreal": "unreal", "web": "web-engines"}


def enable_plugin(dest: Path, engine: str | None = None, gamedev_skills: bool = True) -> Path:
    """Activa el plugin de Forja en este proyecto, solo en esta máquina (settings.local.json, fuera de git):
    Claude Code pedirá confirmación la primera vez que abras el proyecto."""
    f = dest / ".claude" / "settings.local.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    data.setdefault("extraKnownMarketplaces", {})["forja"] = {
        "source": {"source": "directory", "path": FORJA_HOME.as_posix()}}
    data.setdefault("enabledPlugins", {})["forja@forja"] = True
    if gamedev_skills:   # guías de código de juego (Apache-2.0): juice, UI/UX, audio, procedural, por motor
        data["extraKnownMarketplaces"]["awesome-gamedev-agent-skills"] = {
            "source": {"source": "github", "repo": "gamedev-skills/awesome-gamedev-agent-skills"}}
        data["enabledPlugins"]["router@awesome-gamedev-agent-skills"] = True
        data["enabledPlugins"][f"{GAMEDEV_BUNDLE.get(engine or '', 'other-engines')}@awesome-gamedev-agent-skills"] = True
    f.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    gi = dest / ".gitignore"
    text = gi.read_text(encoding="utf-8") if gi.is_file() else ""
    if "settings.local.json" not in text:
        gi.write_text(text.rstrip("\n") + "\n.claude/settings.local.json\n", encoding="utf-8")
    return f


# ------------------------------------------------------------------ esqueletos sin plantilla
def scaffold_godot(dest: Path, title: str, dim: str = "3d") -> list[str]:
    node = "Node3D" if dim == "3d" else "Node2D"
    files = {
        "project.godot": ("; Proyecto creado por `forja new`\nconfig_version=5\n\n[application]\n\n"
                          f'config/name="{title}"\nrun/main_scene="res://main.tscn"\n'
                          'config/features=PackedStringArray("4.5")\n\n[rendering]\n\n'
                          + ("textures/canvas_textures/default_texture_filter=0\n" if dim == "2d" else "")),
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


WEB_MAIN = {
    "three": """import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { loadManifest, threeLoadModel } from './forja/forja.js';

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

// estado visible para el playtest de Forja (expect = "js:window.__game.ready")
window.__game = { ready: true, scene };

// Cuando Forja instale modelos: const forja = await loadManifest('/assets/forja');
// const { scene: model } = await threeLoadModel(forja, 'mi-modelo', new GLTFLoader()); scene.add(model);
void loadManifest; void threeLoadModel; void GLTFLoader;

renderer.setAnimationLoop(() => { cube.rotation.y += 0.01; renderer.render(scene, camera); });
""",
    "phaser": """import Phaser from 'phaser';
import { loadManifest, phaserPreload, phaserCreateAnims } from './forja/forja.js';

let forja = { assets: {} };
try { forja = await loadManifest('/assets/forja'); } catch { /* aún no hay assets de Forja */ }

class Main extends Phaser.Scene {
  preload() { phaserPreload(this, forja); }
  create() {
    phaserCreateAnims(this, forja);
    this.add.text(16, 16, 'Juego creado con forja new', { fontSize: '16px', color: '#ffffff' });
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
import { loadManifest } from './forja/forja.js';

const app = new Application();
await app.init({ resizeTo: window, background: '#1d2229', antialias: false });
document.body.appendChild(app.canvas);
const player = new Graphics().rect(-8, -8, 16, 16).fill(0xe0a030);
player.position.set(200, 150);
app.stage.addChild(player, new Text({ text: 'Juego creado con forja new', style: { fill: 0xffffff, fontSize: 16 } }));
const keys = {};
addEventListener('keydown', e => { keys[e.code] = true; });
addEventListener('keyup', e => { keys[e.code] = false; });
app.ticker.add(() => {
  player.x += ((keys.KeyD ? 1 : 0) - (keys.KeyA ? 1 : 0)) * 3;
  player.y += ((keys.KeyS ? 1 : 0) - (keys.KeyW ? 1 : 0)) * 3;
});
window.__game = { ready: true, app };
// Assets de Forja: const forja = await loadManifest('/assets/forja'); y pixiLoadSheet(...)
void loadManifest;
""",
    "babylon": """import { Engine, Scene, ArcRotateCamera, HemisphericLight, MeshBuilder, Vector3, Color4 } from '@babylonjs/core';
import '@babylonjs/loaders/glTF';
import { loadManifest, babylonLoadModel } from './forja/forja.js';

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
// Assets de Forja: const forja = await loadManifest('/assets/forja'); await babylonLoadModel(forja, 'mi-modelo', BABYLON, scene);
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
                       'canvas{display:block;image-rendering:pixelated}</style>\n</head>\n<body>\n'
                       '<script type="module" src="/src/main.js"></script>\n</body>\n</html>\n'),
        "src/main.js": WEB_MAIN[fw],
        "vite.config.js": "export default { build: { target: 'es2022' }, server: { port: 5173 } };\n",
        ".gitignore": "node_modules/\ndist/\n",
        "public/assets/forja/.gitkeep": "",
    }
    (dest / "src").mkdir(parents=True, exist_ok=True)
    for rel, txt in files.items():
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt, encoding="utf-8")
    # el ayudante de Forja tiene que existir ya: main.js lo importa
    from . import engines
    engines.ensure_helpers(dest, engines.get("web"), "public/assets/forja")
    return list(files)


def scaffold_note(dest: Path, label: str) -> list[str]:
    (dest / "LEEME_FORJA.md").write_text(
        f"# {label}\n\nForja ya tiene el perfil de este juego. Crea aquí el proyecto con la herramienta del motor "
        f"({label}) y Forja dejará los assets en su carpeta de assets con el formato que lee.\n", encoding="utf-8")
    return ["LEEME_FORJA.md"]
