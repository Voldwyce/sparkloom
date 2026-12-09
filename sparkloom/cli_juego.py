"""Comandos del juego en marcha: verificar, jugar, explorar, simular, niveles, ajuste, assets, mods y rendimiento.
Se registran en build_parser de cli.py a través de cli_extra.add_parsers."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import tomllib

from pathlib import Path

from . import ccgs, explore, extras, levels, optimize, pixel, play, playtest
from . import fallos, herramientas, review, sim, verify, webplay

from .cli_comun import C, godot_helper, project_info, res_of


# ------------------------------------------------------------------ verificar
def cmd_verify(cfg, a):
    root, sub, eid = project_info(cfg, a)
    if not root:
        raise SystemExit("Necesito el proyecto: --project o [godot] project en el perfil")
    res = verify.verify(root, sub, eid, cfg.get("godot", "exe") or "godot")
    C().say(res)
    return 0 if res["ok"] else 1


# ------------------------------------------------------------------ jugar paso a paso, explorar, simular
def play_dir(cfg) -> Path:
    return cfg.out_dir / "_play"


def cmd_play(cfg, a):
    out = play_dir(cfg)
    if a.action == "start":
        root, _, eid = project_info(cfg, a)
        if eid not in ("godot", "web"):
            raise SystemExit("El control paso a paso funciona con Godot y con juegos web")
        keys = tomllib.loads(Path(a.keys).read_text(encoding="utf-8")).get("keys", {}) if a.keys else {}
        res = play.start(eid, root, out / time.strftime("%Y%m%d-%H%M%S"), exe=cfg.get("godot", "exe") or "godot",
                         url=a.url or cfg.get("web", "url") or None, start=cfg.get("web", "start") or None,
                         resolution=a.resolution, keys=keys)
        (out / "actual.txt").parent.mkdir(parents=True, exist_ok=True)
        (out / "actual.txt").write_text(str(Path(res["sesion"]).parent), encoding="utf-8")
        C().say(res)
        return
    cur = out / "actual.txt"
    if not cur.is_file():
        raise SystemExit("No hay partida abierta: `sparkloom play start`")
    sdir = Path(cur.read_text(encoding="utf-8").strip())
    if a.action == "stop":
        C().say(play.stop(sdir))
        cur.unlink(missing_ok=True)
        return
    steps = []
    if a.action == "do":
        raw = a.steps or "[]"
        steps = json.loads(Path(raw).read_text(encoding="utf-8")) if Path(raw).is_file() else json.loads(raw)
        steps = steps if isinstance(steps, list) else [steps]
    C().say(play.request(sdir, {"steps": steps, "tag": a.tag or a.action}))


def cmd_explore(cfg, a):
    root, _, eid = project_info(cfg, a)
    out = cfg.out_dir / "_explorar" / time.strftime("%Y%m%d-%H%M%S")
    w, h = (int(x) for x in a.resolution.split("x"))
    if eid == "godot":
        actions = explore.godot_actions(root)
        steps = explore.random_steps(a.steps, actions, ["W", "A", "S", "D", "Space", "Enter", "Escape"], (w, h),
                                     a.every, a.seed)
        scen = {"steps": ([{"scene": a.scene}] if a.scene else []) + steps}
        res = playtest.run(cfg.get("godot", "exe") or "godot", root, scen, out, timeout=a.timeout,
                           resolution=a.resolution)
    elif eid == "web":
        keys = list(dict.fromkeys(a.keys or explore.WEB_KEYS))
        steps = explore.random_steps(a.steps, [], keys, (w, h), a.every, a.seed)
        if a.perf:
            steps = [{"wait": 1.5}, {"perf": {"target": a.target_fps}}] + steps
        res = webplay.run(root, {"steps": steps}, out, url=a.url or cfg.get("web", "url") or None,
                          start=cfg.get("web", "start") or None, resolution=a.resolution, timeout=a.timeout)
    else:
        raise SystemExit("El explorador funciona con Godot y con juegos web")
    fallos.annotate(res, root.name, eid)
    ana = explore.analyze_frames(res.get("capturas", []))
    res["problemas"] = ana["problemas"]
    res["caidas_fps"] = explore.fps_drops(res.get("fps", []), a.min_fps)
    perf = explore.performance(res.get("fps", []), a.target_fps)
    if perf:
        res["rendimiento"] = perf
    shots = [Path(p) for p in res.get("capturas", []) if Path(p).is_file()]
    if shots:
        res["hoja"] = str(pixel.contact_sheet(shots[:24], out / "_capturas.png", cols=4, cell=320, checker=False))
    res["ok"] = res.get("ok", False) and not res["problemas"] and not res["caidas_fps"]
    C().log(out, "explore", res)
    C().say(res)
    return 0 if res["ok"] else 1


def cmd_sim(cfg, a):
    params = {}
    for p in a.param or []:
        k, v = p.split("=", 1)
        params[k] = v.split(",")
    root, _, _ = project_info(cfg, a)
    out = cfg.out_dir / "_sim" / time.strftime("%Y%m%d-%H%M%S")
    C().say(sim.run(a.command, a.runs, out, params, Path(a.cwd) if a.cwd else root, a.workers, a.timeout))


# ------------------------------------------------------------------ niveles
def cmd_level(cfg, a):
    cli = C()
    name = a.name or cli.slugify(f"nivel {a.kind} {a.seed}")
    d = cli.workdir(cfg, name)
    lv = levels.generate(a.kind, a.width, a.height, a.seed, a.enemies, a.items)
    tpng = Path(a.tileset) if a.tileset else None
    res = {"nivel": name, "tipo": a.kind, "completable": lv["completable"], "semilla": lv["semilla"],
           **levels.save(lv, d, name, tpng)}
    if a.godot:
        files = [Path(res["json"])] + ([Path(res["tiled"]), tpng, tpng.with_suffix(".json")] if tpng else [])
        res["instalado"] = cli.install(cfg, files, "niveles", name, extra={"nivel": a.kind})
        res["cargador"] = godot_helper(cfg, "levels/sparkloom_level.gd")
    cli.log(d, "level", res)
    cli.say(res)


# ------------------------------------------------------------------ optimizar
def cmd_optimize(cfg, a):
    root, sub, eid = project_info(cfg, a)
    target = Path(a.folder) if a.folder else (root / sub if root else cfg.out_dir)
    web = a.platform == "web" or (a.platform is None and eid == "web")
    budget = a.budget or optimize.BUDGETS.get(a.platform or ("web" if web else "escritorio"))
    res = {"antes": optimize.report(target, budget),
           "texturas": optimize.textures(target, apply=a.apply),
           "modelos": optimize.models(target, web, apply=a.apply),
           "audio": optimize.audio_files(target, apply=a.apply)}
    if a.apply:
        res["despues"] = optimize.report(target, budget)
    C().say(res)


# ------------------------------------------------------------------ accesibilidad, variantes, estado, radar
def cmd_a11y(cfg, a):
    out = cfg.out_dir / "_accesibilidad"
    out.mkdir(parents=True, exist_ok=True)
    res = {}
    imgs = [Path(p) for p in a.images] if a.images else sorted((cfg.out_dir / "_playtest").rglob("[0-9][0-9]_*.png"))[-3:]
    for p in imgs:
        res[p.name] = extras.cvd_sheet(p, out / f"{p.stem}_daltonismo.png")
    pal = a.palette or cfg.get("pixel", "palette")
    if pal:
        cols = ["%02x%02x%02x" % tuple(int(v) for v in c) for c in pixel.load_palette(pal)]
        res["paleta_confusiones"] = extras.palette_confusions(cols)
    C().say(res)


def cmd_status(cfg, a):
    root, sub, _ = project_info(cfg)
    specs = ccgs.parse_specs(Path(cfg.get("ccgs", "root"))) if cfg.get("ccgs", "root") else None
    data = extras.status(cfg.out_dir, root, sub, specs, review.load(cfg.out_dir))
    page = extras.status_html(data, cfg.out_dir / "_estado.html", cfg.profile or "Sparkloom")
    data.pop("assets")
    if root:
        from . import assetlist
        if (root / assetlist.FILE).is_file():
            chk = assetlist.check(root, root / sub)
            data["lista_de_assets"] = {"resumen": chk["resumen"], "terminado": chk["terminado"]}
    C().say({**data, "pagina": str(page)})


# ------------------------------------------------------------------ ajuste en vivo
def cmd_tune(cfg, a):
    """tuning.json: los valores que definen cómo se juega, con sliders en vivo (F2)."""
    from . import playtest, tuning
    cli = C()
    root, sub, eid = project_info(cfg)
    if not root:
        raise SystemExit("Necesito un proyecto: sparkloom link <carpeta> o ejecútalo dentro de él")
    path = tuning.tuning_path(root, eid)
    data = tuning.load(path)
    out = {"archivo": str(path)}
    if a.action == "init":
        if not path.is_file():
            tuning.save(path, data)
        if eid == "godot":
            gd = godot_helper(cfg, "tune/sparkloom_tune.gd")
            res = res_of(cfg, "_sparkloom", "sparkloom_tune.gd")
            out["autoload"] = "Tune añadido" if playtest.add_autoload(root / "project.godot", "Tune", res) \
                else "Tune ya estaba"
            out["script"] = gd
            out["uso"] = 'Tune.value("player.jump", 420.0) cada vez que se use; Tune.changed para lo que se copia una vez'
        elif eid == "web":
            from . import engines
            engines.ensure_helpers(root, engines.get("web"), sub)
            vc = root / "vite.config.js"
            txt = vc.read_text(encoding="utf-8") if vc.is_file() else ""
            if "vite-plugin-sparkloom" in txt:
                out["vite"] = "ya tenía el plugin de Sparkloom"
            elif not txt or txt.strip().startswith("export default { build:"):
                from .newgame import VITE_CONFIG
                vc.write_text(VITE_CONFIG, encoding="utf-8")
                out["vite"] = "vite.config.js con el plugin de Sparkloom"
            else:
                out["vite"] = ("añade a vite.config.js: import sparkloom from './src/sparkloom/vite-plugin-sparkloom.js' y "
                               "plugins: [sparkloom()] (para que 'Guardar' escriba tuning.json)")
            out["uso"] = ("import { loadTuning, tune, onTune } from './sparkloom/tune.js'; await loadTuning(); "
                          "tune('player.jump') cada vez que se use. Panel: F2 o ?tune")
        else:
            out["uso"] = "lee tuning.json al arrancar (formato schemaVersion 1); Sparkloom solo trae panel para web y Godot"
    elif a.action == "add":
        if not a.id or a.value is None:
            raise SystemExit("sparkloom tune add <id> <valor> [--min --max --step --label]")
        data = tuning.add(data, a.id, tuning.parse_value(a.value), a.label, a.min, a.max, a.step)
        tuning.save(path, data)
        out["valor"] = next(v for v in data["values"] if v["id"] == a.id)
    elif a.action == "rm":
        data["values"] = [v for v in data["values"] if v["id"] != a.id]
        tuning.save(path, data)
        out["quitado"] = a.id
    else:
        out["valores"] = data["values"]
        errs = tuning.validate(data)
        if errs:
            out["errores"] = errs
    cli.say(out)


# ------------------------------------------------------------------ lista de assets
def cmd_assets(cfg, a):
    """Lista de assets del diseño frente a lo instalado y lo que usa el juego (definición de terminado)."""
    from . import assetlist
    root, sub, eid = project_info(cfg)
    if not root:
        raise SystemExit("Necesito un proyecto: sparkloom link <carpeta> o ejecútalo dentro de él")
    if a.action == "add":
        if not (a.id and a.tipo):
            raise SystemExit("sparkloom assets add <id> <tipo> [--rol --spec --fuente]")
        lst = assetlist.add(root, a.id, a.tipo, a.rol or "", a.spec or "", a.fuente or "")
        C().say({"lista": str(root / assetlist.FILE), "assets": len(lst)})
        return
    if a.action == "init":
        f = root / assetlist.FILE
        if not f.is_file():
            assetlist.save(root, [])
        C().say({"lista": str(f), "siguiente": "sparkloom assets add <id> <tipo> --rol ... por cada asset del diseño"})
        return
    res = assetlist.check(root, root / sub)
    C().say(res)


# ------------------------------------------------------------------ multijugador
MULTI_FILES = Path(__file__).resolve().parent.parent / "engine_files" / "multiplayer"


def cmd_multi(cfg, a):
    """Multijugador: servidor Colyseus + cliente en web; red ENet integrada en Godot; pruebas con varios jugadores."""
    from . import engines, playtest, webplay
    cli = C()
    root, sub, eid = project_info(cfg)
    if not root:
        raise SystemExit("Necesito un proyecto: sparkloom link <carpeta> o ejecútalo dentro de él")
    out = {}
    if a.action == "init":
        if eid == "web":
            srv = root / "server"
            if not srv.exists():
                shutil.copytree(MULTI_FILES / "server", srv)
                out["servidor"] = str(srv)
            else:
                out["servidor"] = "ya existía server/: no lo toco"
            ej = root / "src" / "multijugador.js"
            if (root / "src").is_dir() and not ej.exists():
                shutil.copy2(MULTI_FILES / "cliente" / "multijugador.js", ej)
                out["ejemplo"] = str(ej)
            pkg = root / "package.json"
            if pkg.is_file():
                data = json.loads(pkg.read_text(encoding="utf-8"))
                data.setdefault("dependencies", {}).setdefault("@colyseus/sdk", "^0.18.10")
                data.setdefault("scripts", {}).setdefault("servidor", "npm --prefix server start")
                pkg.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            engines.ensure_helpers(root, engines.get("web"), sub)
            out["siguiente"] = ("npm install && npm --prefix server install; reglas en server/sala.mjs; en el juego "
                                "conectar() de src/sparkloom/net.js (ejemplo en src/multijugador.js); npm run servidor + npm run dev")
        elif eid == "godot":
            gd = godot_helper(cfg, "net/sparkloom_net.gd")
            res = res_of(cfg, "_sparkloom", "sparkloom_net.gd")
            out["autoload"] = "Red añadido" if playtest.add_autoload(root / "project.godot", "Red", res) else "Red ya estaba"
            out["script"] = gd
            out["siguiente"] = ("Red.hospedar() / Red.unirse(ip); sincroniza con MultiplayerSpawner/Synchronizer y @rpc; "
                                "el anfitrión decide. Para Internet sin abrir puertos: servidor Colyseus (sparkloom multi init en "
                                "un proyecto web) con el SDK de Godot de Colyseus")
        else:
            out["siguiente"] = ("copia engine_files/multiplayer/server (Colyseus) y usa su SDK para tu motor "
                                "(Unity, Godot, Defold, GameMaker, C): https://docs.colyseus.io")
    elif a.action == "server":
        srv = root / "server"
        if not (srv / "index.mjs").is_file():
            raise SystemExit("No hay server/: sparkloom multi init")
        cli.say({"servidor": "ws://localhost:2567", "parar": "Ctrl+C"})
        subprocess.run(["node", "index.mjs"], cwd=srv)
        return
    else:
        scen = {"steps": [{"wait": 2}, {"sincronizado": 2}, {"screenshot": "inicio"}]}
        if a.scenario:
            sp_ = Path(a.scenario)
            scen = tomllib.loads(sp_.read_text(encoding="utf-8")) if sp_.suffix == ".toml" else json.loads(sp_.read_text(encoding="utf-8"))
        d = cli.workdir(cfg, "_multi")
        if eid == "web":
            srv = root / "server"
            if (srv / "node_modules").is_dir():
                p = subprocess.run([shutil.which("npm") or "npm", "test"], cwd=srv, capture_output=True, text=True, errors="replace",
                                   shell=os.name == "nt")
                tail = (p.stdout + p.stderr)[-1500:]
                out["reglas"] = {"ok": p.returncode == 0, "salida": tail}
            elif srv.is_dir():
                out["reglas"] = "sin probar: npm --prefix server install"
            out["partida"] = webplay.run_multi(root, scen, d, a.players, cfg.get("web", "url") or None,
                                               cfg.get("web", "start") or None, timeout=a.timeout,
                                               headless=not a.ver)
        elif eid == "godot":
            out["partida"] = playtest.run_multi(cfg.get("godot", "exe"), root, scen, d, a.players, a.port,
                                                timeout=a.timeout)
        else:
            raise SystemExit("sparkloom multi test funciona con proyectos web y Godot")
        out["ok"] = out["partida"]["ok"] and (not isinstance(out.get("reglas"), dict) or out["reglas"]["ok"])
    cli.say(out)


def cmd_optimizar(cfg, a):
    from . import optimizar  # noqa: PLC0415
    root, _, eid = project_info(cfg, a)
    if not root or eid != "godot":
        raise SystemExit("De momento solo Godot: configura [godot] project o usa --project")
    exe = cfg.get("godot", "exe") or os.environ.get("SPARKLOOM_GODOT") or "godot"
    try:
        res = optimizar.optimizar(exe, root, a.escena, aplicar=a.aplicar, fsr=a.fsr, minimo=a.minimo)
    except RuntimeError as e:
        raise SystemExit(str(e)) from e
    print(json.dumps(res, ensure_ascii=False, indent=2))


def cmd_mods(cfg, a):
    from . import mods  # noqa: PLC0415
    root, _, eid = project_info(cfg, a)
    if not root or eid != "godot":
        raise SystemExit("Solo Godot: configura [godot] project o usa --project")
    try:
        print(json.dumps(mods.instalar(root, a.autor), ensure_ascii=False, indent=2))
    except herramientas.HerramientaError as e:
        raise SystemExit(str(e)) from e


def add_parsers(sp):
    s = sp.add_parser("rendimiento", aliases=["optimizar"], help="rendimiento de una escena 3D de Godot: MultiMesh, distancias de dibujado, LOD, sombras, oclusores (--aplicar para arreglar lo seguro) (no es `peso`, que reduce el tamaño de los archivos)")
    s.add_argument("escena", help="escena .tscn (ruta o res://)")
    s.add_argument("--aplicar", action="store_true", help="aplica los arreglos seguros (deja <escena>.bak)")
    s.add_argument("--fsr", action="store_true", help="activa FSR al 77 %% (más FPS, algo menos nítido)")
    s.add_argument("--minimo", type=int, default=8, help="copias iguales a partir de las que se junta en MultiMesh")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.set_defaults(fn=cmd_optimizar)

    s = sp.add_parser("mods", help="prepara un juego de Godot para aceptar mods (Godot Mod Loader, CC0) con un mod de ejemplo")
    s.add_argument("accion", choices=["instalar"])
    s.add_argument("--autor", default="Sparkloom", help="espacio de nombres del mod de ejemplo")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.set_defaults(fn=cmd_mods)

    s = sp.add_parser("verify", help="comprueba que lo instalado se abre de verdad (y con Godot, si está)")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.set_defaults(fn=cmd_verify)

    s = sp.add_parser("play", help="partida paso a paso para que Claude juegue mirando la pantalla")
    s.add_argument("action", choices=["start", "do", "look", "stop"])
    s.add_argument("steps", nargs="?", help='do: paso o lista JSON, p. ej. \'{"key": "D", "hold": 0.5}\' o archivo')
    s.add_argument("--tag")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.add_argument("--url")
    s.add_argument("--keys", help="toml con [keys] acción = tecla (web)")
    s.add_argument("--resolution", default="1280x720")
    s.set_defaults(fn=cmd_play)

    s = sp.add_parser("explore", help="explorador automático: juega al azar buscando errores y atascos")
    s.add_argument("--steps", type=int, default=120)
    s.add_argument("--every", type=int, default=6, help="captura cada N pasos")
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--keys", nargs="*", help="web: teclas a usar")
    s.add_argument("--scene")
    s.add_argument("--min-fps", type=float, default=30)
    s.add_argument("--perf", action="store_true", help="mide FPS en cada nivel de calidad (plantilla three-aaa) y elige el mejor que llegue al objetivo")
    s.add_argument("--target-fps", type=float, default=55)
    s.add_argument("--project")
    s.add_argument("--engine")
    s.add_argument("--url")
    s.add_argument("--timeout", type=float, default=600)
    s.add_argument("--resolution", default="1280x720")
    s.set_defaults(fn=cmd_explore)

    s = sp.add_parser("sim", help="balance: corre la lógica del juego muchas veces y resume los números")
    s.add_argument("command", help='comando con {seed}; debe imprimir una línea JSON al final')
    s.add_argument("--runs", type=int, default=200)
    s.add_argument("--param", nargs="*", help="nombre=v1,v2,v3 (prueba cada combinación)")
    s.add_argument("--cwd")
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--timeout", type=float, default=120)
    s.add_argument("--project")
    s.set_defaults(fn=cmd_sim)

    s = sp.add_parser("level", aliases=["niveles"], help="nivel jugable generado y comprobado (para texturizar un nivel 3D ya hecho: `texturizar-nivel`): " + ", ".join(levels.KINDS))
    s.add_argument("kind", choices=list(levels.KINDS))
    s.add_argument("--width", type=int, default=48)
    s.add_argument("--height", type=int, default=32)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--enemies", type=int, default=6)
    s.add_argument("--items", type=int, default=6)
    s.add_argument("--tileset", help="PNG de un tileset de Sparkloom (para Tiled y la vista previa)")
    s.add_argument("--name")
    s.add_argument("--godot", "--instalar", dest="godot", action="store_true")
    s.set_defaults(fn=cmd_level)

    s = sp.add_parser("peso", aliases=["optimize"], help="tamaño: texturas, modelos y audio, con presupuesto por plataforma (no es `rendimiento`, que mira los FPS de una escena)")
    s.add_argument("folder", nargs="?")
    s.add_argument("--platform", choices=list(optimize.BUDGETS))
    s.add_argument("--budget", type=float, help="MB")
    s.add_argument("--apply", action="store_true", help="aplicar (si no, solo informa)")
    s.add_argument("--project")
    s.add_argument("--engine")
    s.set_defaults(fn=cmd_optimize)

    s = sp.add_parser("a11y", help="accesibilidad: daltonismo sobre capturas y colores que se confunden")
    s.add_argument("images", nargs="*")
    s.add_argument("--palette")
    s.set_defaults(fn=cmd_a11y)

    s = sp.add_parser("status", help="estado del juego: qué hay generado, revisado, instalado y pendiente")
    s.set_defaults(fn=cmd_status)

    s = sp.add_parser("tune", help="ajuste en vivo: tuning.json con sliders mientras el juego corre (F2)")
    s.add_argument("action", choices=["init", "add", "rm", "list"])
    s.add_argument("id", nargs="?")
    s.add_argument("value", nargs="?", help="número o true/false")
    s.add_argument("--label")
    s.add_argument("--min", type=float)
    s.add_argument("--max", type=float)
    s.add_argument("--step", type=float)
    s.set_defaults(fn=cmd_tune)

    s = sp.add_parser("assets", help="lista de assets del juego frente a lo instalado y lo que usa el código")
    s.add_argument("action", choices=["init", "add", "check"], nargs="?", default="check")
    s.add_argument("id", nargs="?")
    s.add_argument("tipo", nargs="?")
    s.add_argument("--rol")
    s.add_argument("--spec")
    s.add_argument("--fuente")
    s.set_defaults(fn=cmd_assets)

    s = sp.add_parser("multi", help="multijugador: servidor y cliente (web: Colyseus; Godot: ENet) y pruebas con varios jugadores")
    s.add_argument("action", choices=["init", "server", "test"])
    s.add_argument("--jugadores", dest="players", type=int, default=2)
    s.add_argument("--escenario", dest="scenario", help="pasos (TOML/JSON); \"jugador\": n para uno solo, {\"sincronizado\": 2} compara")
    s.add_argument("--port", type=int, default=7777, help="Godot: puerto del anfitrión")
    s.add_argument("--timeout", type=float, default=300)
    s.add_argument("--ver", action="store_true", help="web: muestra los navegadores")
    s.set_defaults(fn=cmd_multi)
