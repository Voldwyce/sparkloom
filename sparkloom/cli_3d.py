"""Comandos de 3D: personajes modulares, materiales, niveles texturizados, HDRI, lightmaps y splats.
Se registran en build_parser de cli.py a través de cli_extra.add_parsers."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

from pathlib import Path

from . import herramientas

from .cli_comun import C, godot_helper, project_info, res_of


# ------------------------------------------------------------------ parser
# ------------------------------------------------------------------ 3D de alto nivel
def _godot_dest(cfg, kind, name):
    root, sub, eid = project_info(cfg)
    return root / sub / kind / name


def cmd_hdri(cfg, a):
    """Entorno 360° (cielo + luz + reflejos) generado con IA o a partir de un panorama tuyo."""
    from . import aaa
    cli = C()
    name = a.name or cli.slugify("cielo " + (a.desc or Path(a.source or "panorama").stem)[:40])
    d = cli.workdir(cfg, name)
    if a.source:
        src = Path(a.source)
    else:
        if not a.desc:
            raise SystemExit("Describe el entorno (\"atardecer sobre un pantano\") o pasa --from panorama.png")
        if not cfg.has_workflow("hdri"):
            raise SystemExit("Falta workflows/hdri_api.json (plantilla oficial de ComfyUI de cielo HDR "
                             "equirectangular o Qwen-Image + LoRA 360; mira workflows/README.md)")
        c = cli.comfy_client(cfg)
        src = cli.run_wf(cfg, c, "hdri", d / "ia", (".png", ".jpg", ".webp", ".hdr"), "panorama",
                         prompt=aaa.HDRI_PROMPT.format(desc=a.desc), width=a.width, height=a.width // 2)[0]
    res = aaa.process_hdri(src, d, name, peak=a.peak, width=a.width)
    out = {"name": name, **res}
    if a.godot:
        root, sub, eid = project_info(cfg)
        files = [Path(res["hdr"]), Path(res["preview"])]
        out["instalado"] = cli.install(cfg, files, "entornos", name,
                                       extra={"entorno": f"entornos/{name}/{name}.hdr", "pico": res["pico"]})
        if eid == "godot":
            tres = _godot_dest(cfg, "entornos", name) / f"{name}_environment.tres"
            tres.write_text(aaa.godot_environment(res_of(cfg, "entornos", name, f"{name}.hdr")), encoding="utf-8")
            out["environment_godot"] = str(tres)
            out["uso"] = "WorldEnvironment > Environment = este .tres (cielo, luz ambiental y reflejos)"
        elif eid == "web":
            out["uso"] = "threeEnvironment(sparkloom, '" + name + "', scene, THREE, HDRLoader) en sparkloom.js, o g.setEnvironment(url)"
    cli.log(d, "hdri", out)
    cli.say(out)


def cmd_lightmap(cfg, a):
    """Hornea la luz de una escena (sombras suaves y rebotes) en una textura: luz de calidad que no cuesta FPS."""
    from . import aaa, blender
    cli = C()
    src = Path(a.scene).resolve()
    name = a.name or cli.slugify(src.stem + " horneada")
    d = cli.workdir(cfg, name)
    res = blender.run(cfg.get("blender", "exe"), "bake_lightmap.py",
                      {"input": str(src), "output": str(d / f"{name}.glb"), "lightmap": str(d / f"{name}_lightmap.png"),
                       "size": a.size or aaa.lightmap_plan(8, 512)["tam"], "samples": a.samples,
                       "hdri": str(Path(a.hdri).resolve()) if a.hdri else None, "sun": a.sun})
    out = {"name": name, **res}
    if a.godot:
        root, sub, eid = project_info(cfg)
        files = [Path(res["output"])] + ([] if eid == "godot" else [Path(res["lightmap_png"])])
        out["instalado"] = cli.install(cfg, files, "escenas", name,
                                       extra={"lightmap": f"escenas/{name}/{Path(res['lightmap_png']).name}",
                                              "lightmap_escala": res["escala_png"], "lightmap_uv": 1})
        out["uso"] = {
            "godot": "Godot hornea mejor con su LightmapGI: en el .glb importado pon Light Baking = Static Lightmaps "
                     "(ya trae UV2), añade un nodo LightmapGI y dale a Bake",
            "web": "threeApplyLightmap(sparkloom, '" + name + "', modelo, THREE) en sparkloom.js",
            "unity": "el FBX trae UV2: márcalo Contribute GI y hornea con Lightmapping (o usa el PNG como lightmap)",
            "unreal": "el FBX trae el canal de UV del lightmap: pon Light Map Coordinate Index = 1 y hornea con Lightmass",
        }.get(eid, "PNG de irradiancia: multiplícalo por el albedo usando el segundo juego de UV")
    cli.log(d, "lightmap", out)
    cli.say(out)


def cmd_splat(cfg, a):
    """Fondo/escena como Gaussian splat (aspecto fotográfico): imagen -> splat con TripoSplat en ComfyUI."""
    from . import aaa
    cli = C()
    name = a.name or cli.slugify("splat " + (a.desc or Path(a.image or a.source or "escena").stem)[:40])
    d = cli.workdir(cfg, name)
    if a.source:
        f = Path(a.source)
    else:
        if not cfg.has_workflow("splat"):
            raise SystemExit("Falta workflows/splat_api.json (plantilla oficial de ComfyUI 'TripoSplat'; "
                             "mira workflows/README.md) o pasa --from archivo.spz/.ply")
        c = cli.comfy_client(cfg)
        img = Path(a.image) if a.image else None
        if img is None:
            if not a.desc:
                raise SystemExit("Pasa una imagen, una descripción o --from")
            img = cli.run_wf(cfg, c, "concept", d / "concept", (".png", ".jpg", ".webp"), "concept",
                             prompt=f"{a.desc}, wide establishing shot, detailed environment, game scene")[0]
        f = cli.run_wf(cfg, c, "splat", d / "ia", aaa.SPLAT_EXTS, "splat", image=c.upload_image(img))[0]
    info = aaa.splat_info(f)
    out = {"name": name, **info}
    if info["mb"] > 60:
        out["aviso"] = "splat pesado para web: conviértelo a .spz o .sog (mucho más pequeños)"
    if a.godot:
        root, sub, eid = project_info(cfg)
        out["instalado"] = cli.install(cfg, [f], "splats", name, extra={"splat": f"splats/{name}/{f.name}"})
        out["uso"] = {
            "web": "npm i @sparkjsdev/spark; import * as Spark from '@sparkjsdev/spark'; threeLoadSplat(sparkloom, '" + name + "', scene, renderer, Spark). Solo con WebGLRenderer "
                   "(plantilla three, no three-aaa, que usa WebGPU)",
            "godot": "Godot no pinta splats de serie: usa un addon de Gaussian splatting de la Asset Library "
                     "(revisa su licencia) o conviértelo a malla (SplatToMesh en ComfyUI)",
            "unity": "UnityGaussianSplatting (aras-p, MIT) importa el .ply",
            "unreal": "usa un plugin de 3D Gaussian splatting para Unreal (revisa su licencia)",
        }.get(eid, "usa un visor/plug-in de Gaussian splats para tu motor")
    cli.log(d, "splat", out)
    cli.say(out)


def conjunto_inicial(prendas: list) -> list:
    """Una prenda por ranura (un cuerpo entero quita torso y piernas): el creador arranca con el personaje vestido."""
    por_ranura = {}
    for p in prendas:
        por_ranura.setdefault(p["ranura"], p["id"])
    if "cuerpo_entero" in por_ranura:
        por_ranura.pop("torso", None)
        por_ranura.pop("piernas", None)
    return list(por_ranura.values())


def _escena_creador(res_kit: str, res_pj: str, res_creador: str, nombre: str, res_luz: str,
                    puestas: list | None = None) -> str:
    inicio = ", ".join(f'"{x}"' for x in puestas or [])
    return f"""[gd_scene load_steps=5 format=3]

[ext_resource type="Script" path="{res_pj}" id="1"]
[ext_resource type="Script" path="{res_creador}" id="2"]
[ext_resource type="Script" path="{res_luz}" id="3"]

[sub_resource type="Environment" id="env"]
ambient_light_source = 2
ambient_light_color = Color(0.55, 0.55, 0.6, 1)
background_mode = 1
background_color = Color(0.16, 0.17, 0.2, 1)

[node name="Creador_{nombre}" type="Node3D"]

[node name="Personaje" type="Node3D" parent="."]
script = ExtResource("1")
kit_path = "{res_kit}"
puestas_al_inicio = PackedStringArray({inicio})

[node name="Camara" type="Camera3D" parent="."]
transform = Transform3D(1, 0, 0, 0, 0.995, 0.0998, 0, -0.0998, 0.995, 0.5, 1.15, 2.6)

[node name="Sol" type="DirectionalLight3D" parent="."]
transform = Transform3D(0.866, -0.25, 0.433, 0, 0.866, 0.5, -0.5, -0.433, 0.75, 0, 3, 0)

[node name="LuzPersonaje" type="DirectionalLight3D" parent="."]
script = ExtResource("3")
shadow_enabled = true
exclusiva = true

[node name="Entorno" type="WorldEnvironment" parent="."]
environment = SubResource("env")

[node name="UI" type="CanvasLayer" parent="."]

[node name="Creador" type="Control" parent="UI"]
layout_mode = 3
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0
script = ExtResource("2")
personaje_path = NodePath("../../Personaje")
"""


def instalar_personaje(cfg, kit_f: Path) -> dict | None:
    """Copia el kit al proyecto de Godot con el script del personaje y una escena de creador lista para probar."""
    root, sub, eid = project_info(cfg)
    if not root or eid != "godot":
        return None
    kit = json.loads(kit_f.read_text(encoding="utf-8"))
    dest = root / sub / "personajes" / kit["nombre"]
    dest.mkdir(parents=True, exist_ok=True)
    for nombre in [kit["base"], kit_f.name] + [p["archivo"] for p in kit.get("prendas", [])]:
        shutil.copy2(kit_f.parent / nombre, dest / nombre)
    pj = godot_helper(cfg, "sparkloom_personaje.gd")
    godot_helper(cfg, "sparkloom_tarjeta.gd")   # class_name que usa el personaje
    luz = godot_helper(cfg, "sparkloom_luz_personaje.gd")
    cr = godot_helper(cfg, "sparkloom_creador.gd")
    rel = lambda f: "res://" + Path(f).resolve().relative_to(root.resolve()).as_posix()  # noqa: E731
    escena = dest / f"{kit['nombre']}_creador.tscn"
    escena.write_text(_escena_creador(rel(dest / kit_f.name), rel(pj), rel(cr), kit["nombre"], rel(luz),
                                      conjunto_inicial(kit.get("prendas", []))), encoding="utf-8")
    return {"carpeta": str(dest), "creador": str(escena), "script": pj}


def cmd_personaje_tarjeta(cfg, a, out: Path):
    """Tarjeta PNG: leer una (`tarjeta x.png`) o crear la del kit con el retrato renderizado."""
    from . import blender, tarjeta  # noqa: PLC0415
    kit_f = out / f"{a.nombre}_kit.json"
    kit = json.loads(kit_f.read_text(encoding="utf-8")) if kit_f.is_file() else None
    try:
        if a.archivo:
            datos = tarjeta.leer(Path(a.archivo))
            if datos is None:
                raise SystemExit(f"{a.archivo} no lleva tarjeta de Sparkloom")
            datos, avisos = tarjeta.validar(datos, kit)
            print(json.dumps({"tarjeta": a.archivo, "datos": datos, "estado": tarjeta.a_estado(datos),
                              "avisos": avisos}, ensure_ascii=False, indent=2))
            return
        if kit is None:
            raise SystemExit(f"No hay kit '{a.nombre}' en {out}: créalo antes con `sparkloom personaje base` o `kit`")
        estado = json.loads(Path(a.estado).read_text(encoding="utf-8")) if a.estado else {}
        if "bloques" in estado:   # nos han pasado otra tarjeta ya leída
            estado = tarjeta.a_estado(estado)
        puestas = dict(estado.get("puestas", {}))
        por_id = {p["id"]: p["ranura"] for p in kit.get("prendas", [])}
        for pid in a.puestas or []:
            if pid not in por_id:
                raise SystemExit(f"'{pid}' no está en el kit; hay: {', '.join(por_id)}")
            puestas[por_id[pid]] = pid
        tintes = {**estado.get("tintes", {}), **tarjeta.parse_tintes(a.tintes)}
        datos, avisos = tarjeta.validar(tarjeta.desde_estado({"puestas": puestas, "tintes": tintes}, kit["nombre"]),
                                        kit)
    except tarjeta.TarjetaError as e:
        raise SystemExit(str(e)) from e
    est = tarjeta.a_estado(datos)
    r = blender.run(cfg.get("blender", "exe"), "personaje_vistas.py", {
        "kit": str(kit_f.resolve()), "out_dir": str((out / "preview").resolve()), "size": 704,
        "puestas": list(est["puestas"].values()), "tintes": est["tintes"], "solo_retrato": True})
    if "error" in r:
        raise SystemExit(r["error"])
    salida = Path(a.salida) if a.salida else out / f"{a.nombre}_tarjeta.png"
    tarjeta.escribir(Path(r["retrato"]), datos, salida)
    print(json.dumps({"tarjeta": str(salida), "estado": est, "avisos": avisos,
                      "siguiente": "mira el retrato con Read; en Godot: personaje.cargar_tarjeta(ruta)"},
                     ensure_ascii=False, indent=2))


def cmd_personaje(cfg, a):
    from . import blender, personaje  # noqa: PLC0415
    exe = cfg.get("blender", "exe")
    out = Path(a.out) if a.out else cfg.out_dir / "personajes" / a.nombre
    if a.accion == "tarjeta":
        return cmd_personaje_tarjeta(cfg, a, out)
    if a.accion == "base":
        args = personaje.args_base(a)
    elif a.accion == "kit":
        if not a.archivo:
            raise SystemExit("Dime el personaje riggeado: sparkloom personaje kit <archivo.glb|fbx>")
        args = {"modo": "kit", "input": str(Path(a.archivo).resolve()), "nombre": a.nombre}
    else:
        base = out / f"{a.nombre}_base.glb"
        if not base.is_file():
            raise SystemExit(f"No hay kit '{a.nombre}' en {out}: créalo antes con `sparkloom personaje base` o `kit`")
        if not a.archivo:
            raise SystemExit("Dime la prenda: sparkloom personaje vestir <archivo.glb> --nombre <kit>")
        args = {"modo": "vestir", "base": str(base.resolve()), "prenda": str(Path(a.archivo).resolve()),
                "nombre": a.nombre, "id": a.id, "ranura": a.ranura, "holgura": a.holgura,
                "encajar": "siempre" if a.encajar else "si_hace_falta", "ancho": a.ancho}
    args["out_dir"] = str(out.resolve())
    res = blender.run(exe, "personaje.py", args)
    if "error" in res:
        raise SystemExit(res["error"])
    kit_f = out / f"{a.nombre}_kit.json"
    if a.godot and kit_f.is_file():
        res["godot"] = instalar_personaje(cfg, kit_f)
    if kit_f.is_file():   # vestido y sin las zonas tapadas, como en el juego (también tras `vestir`)
        r = blender.run(exe, "personaje_vistas.py", {"kit": str(kit_f.resolve()),
                                                      "out_dir": str((out / "preview").resolve()), "size": 768})
        res["vistas"] = r.get("vistas", [])
        res["vestido"] = r.get("vestido")
    res["siguiente"] = ("mira las vistas con Read; prendas nuevas: genera la prenda (Meshy/TRELLIS) en la pose del "
                        "cuerpo base y `sparkloom personaje vestir <prenda.glb> --nombre "
                        f"{a.nombre} --ranura <ranura> --godot` (la coloca sola en su zona; un sombrero de ala ancha, "
                        f"--ancho 2.5); en Godot, abre {a.nombre}_creador.tscn")
    print(json.dumps(res, ensure_ascii=False, indent=2))


def _carpeta_material(cfg, ref: str) -> Path:
    """Una carpeta con los mapas, o el id de una textura de la biblioteca (ambientCG, Poly Haven, propia)."""
    p = Path(ref)
    if p.is_dir():
        return p.resolve()
    from . import biblioteca  # noqa: PLC0415
    f = next((x for x in biblioteca.cargar(cfg) if x["id"] == ref), None)
    if not f:
        raise SystemExit(f"'{ref}' no es una carpeta ni un id de la biblioteca: búscalo con "
                         f"`sparkloom biblioteca buscar <texto> --tipo textura` o impórtalo de ambientCG/Poly Haven")
    return biblioteca.carpeta(cfg, f).resolve()


def _veta(carpeta: Path) -> str | None:
    """Dirección de las vetas del mapa de color de un material de biblioteca ("x", "y" o None)."""
    from . import materials  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415
    exts = (".png", ".jpg", ".jpeg", ".tif", ".tiff")
    claves = ("_color", "basecolor", "base_color", "albedo", "_diff", "diffuse")
    fs = sorted((f for f in carpeta.rglob("*") if f.suffix.lower() in exts and any(k in f.name.lower() for k in claves)),
                key=lambda f: len(f.name))
    return materials.direccion_veta(Image.open(fs[0])) if fs else None


def _salida_material(cfg, src: Path) -> Path:
    """Junto al modelo, salvo que sea de la biblioteca: esa carpeta no se toca (va a out/<perfil>/<modelo>/)."""
    from . import biblioteca  # noqa: PLC0415
    try:
        src.relative_to(biblioteca.raiz(cfg).resolve())
    except (ValueError, OSError):
        return src.with_name(src.stem + "_mat.glb")
    return (cfg.out_dir / src.stem / f"{src.stem}_mat.glb").resolve()


def cmd_materiales(cfg, a):
    from . import blender  # noqa: PLC0415
    exe = cfg.get("blender", "exe")
    src = Path(a.modelo).resolve()
    if a.ver:
        print(json.dumps(blender.run(exe, "materiales_biblioteca.py", {"input": str(src), "ver": True}),
                         ensure_ascii=False, indent=2))
        return
    zonas = []
    for z in a.zona or []:
        if "=" not in z:
            raise SystemExit(f"--zona '{z}': usa <material o número o *>=<id o carpeta>[@metros]")
        slot, ref = z.split("=", 1)
        escala = 1.0
        if "@" in ref:
            ref, e = ref.rsplit("@", 1)
            escala = float(e)
        carpeta = _carpeta_material(cfg, ref.strip())
        zonas.append({"slot": slot.strip(), "carpeta": str(carpeta), "escala": escala,
                      "veta": _veta(carpeta) if a.veta == "auto" else (None if a.veta == "no" else a.veta)})
    if not zonas:
        raise SystemExit("Dime qué cambiar: --zona Tapa=Wood049@0.5 (mira los nombres con --ver)")
    out = Path(a.out).resolve() if a.out else _salida_material(cfg, src)
    res = blender.run(exe, "materiales_biblioteca.py", {"input": str(src), "out": str(out), "res": a.res,
                                                       "uv_nuevo": a.uv_nuevo, "zonas": zonas})
    if "error" in res:
        raise SystemExit(res["error"])
    d = res.get("px_por_metro")
    if d and d < 1024:
        res["aviso"] = f"{d} píxeles por metro: de cerca se verá blando; prueba --res {min(8192, a.res * 2)}"
    r = blender.run(exe, "vistas_cerca.py", {"input": str(out), "out_dir": str(out.parent / "preview"),
                                             "name": out.stem, "size": 512})
    res["vistas"] = r.get("vistas_cerca", [])
    res["siguiente"] = "mira las vistas con Read; si se estira, cambia la escala (@metros) o usa --uv-nuevo"
    print(json.dumps(res, ensure_ascii=False, indent=2))


def _bridge_thread(cfg, port: int):
    """Arranca el puente de Sparkloom en segundo plano (trompe le pide cada vista). Devuelve (servidor, puerto)."""
    import threading  # noqa: PLC0415
    from . import bridge  # noqa: PLC0415
    for p in (port, 0):
        try:
            srv = bridge.serve(p, config=str(cfg.path) if cfg.path else None)
            break
        except OSError:  # puerto ocupado (quizá ya corre `sparkloom servir`): uno libre
            continue
    else:
        raise SystemExit("No puedo abrir el puente de Sparkloom")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def cmd_nivel(cfg, a):
    """Texturiza un nivel entero (trompe) pintando con el ComfyUI local."""
    from . import patchgg  # noqa: PLC0415
    root = patchgg.trompe_dir()
    if not patchgg.trompe_installed(root):
        raise SystemExit("Instálalo antes: sparkloom herramienta trompe")
    if not a.plan and not a.seguir:
        if not (cfg.has_workflow("nivel_pintar") or cfg.has_workflow("edit")):
            raise SystemExit("Falta workflows/nivel_pintar_api.json o edit_api.json (workflows/README.md, sección trompe)")
        if not a.estilo:
            raise SystemExit("Di los materiales con --estilo, sin nombrar objetos: 'piedra caliza gastada y yeso ocre, tejas de barro'")
    src = Path(a.esbozo).resolve()
    if not src.is_file():
        raise SystemExit(f"No existe {src}")
    lv = root / "levels"
    lv.mkdir(exist_ok=True)
    shutil.copy(src, lv / src.name)
    rid = a.seguir or a.id or re.sub(r"[^\w.-]", "-", src.stem)
    args = ["--level", f"levels/{src.name}", "--id", rid, "--first", "local-edit", "--fill", "local-fill",
            "--views", str(a.vistas), "--spacing", str(a.separacion), "--aerial", str(a.aereas),
            "--roofs", str(a.tejados), "--holes", str(a.huecos), "--atlas", str(a.atlas),
            "--view-size", str(a.tam_vista)]
    if a.estilo:
        args += ["--style", a.estilo]
    if a.tejado:
        args += ["--roof-style", a.tejado]
    if a.luz:
        args += ["--lighting", a.luz]
    if a.plan:
        args.append("--plan-only")
    if a.seguir:
        args = [x for x in args if x not in ("--id", rid)] + ["--resume", a.seguir]
    srv, port = (None, None) if a.plan else _bridge_thread(cfg, int(cfg.get("review", "port") or 8765))
    env = {**os.environ}
    if port:
        env["SPARKLOOM_BRIDGE"] = f"http://127.0.0.1:{port}"
    node = shutil.which("node") or shutil.which("node.exe")
    if not node:
        raise SystemExit("Falta Node.js: winget install OpenJS.NodeJS.LTS")
    try:
        p = subprocess.run([node, "scripts/texture.mjs", *args], cwd=root, env=env)
    finally:
        if srv:
            srv.shutdown()
    if p.returncode != 0:
        raise SystemExit(p.returncode)
    run = root / "runs" / rid
    res = {"id": rid, "plan": bool(a.plan)}
    if not a.plan and (run / "level_textured.glb").exists():
        out = Path(a.out or Path(cfg.get("out_dir") or "out") / "nivel" / rid)
        out.mkdir(parents=True, exist_ok=True)
        for f in ("level_textured.glb", "texture.png", "sky.jpg", "run.json"):
            if (run / f).exists():
                shutil.copy(run / f, out / f)
        res.update({"glb": str(out / "level_textured.glb"), "textura": str(out / "texture.png"),
                    "vistas_guardadas": str(run),
                    "siguiente": "Míralo en el motor con luz real. Huecos o zonas pobres: sparkloom texturizar-nivel ... --seguir "
                                 f"{rid} --vistas 30 (pinta solo lo que falta)."})
    C().say(res)


def _git_bash() -> str | None:
    if os.name != "nt":
        return shutil.which("bash")
    sh = herramientas.find_git_sh()  # el bash de Git, no el de WSL (System32\bash.exe)
    if sh:
        b = Path(sh).with_name("bash.exe")
        return str(b if b.exists() else sh)
    return None


def cmd_anymove(cfg, a):
    """Ejecuta una herramienta de anymove con el vídeo local (ComfyUI) por defecto."""
    from . import patchgg  # noqa: PLC0415
    root = patchgg.anymove_dir()
    if not patchgg.anymove_installed(root):
        raise SystemExit("Instálalo antes: sparkloom herramienta anymove")
    env = {**os.environ, "SPARKLOOM_ROOT": str(herramientas.REPO), "ANYMOVE_VIDEO": os.environ.get("ANYMOVE_VIDEO", "local"),
           "PYTHONUTF8": "1"}
    if cfg.path:
        env["SPARKLOOM_CONFIG"] = str(cfg.path)
    bl = cfg.get("blender", "exe")
    if bl:
        env["BLENDER"] = bl
    args = list(a.args)
    if args and args[0] == "--":
        args = args[1:]
    vpy = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    py = str(vpy) if vpy.exists() else sys.executable
    tool = a.herramienta
    if tool in ("python", "py"):
        cmd = [py, *args]
    elif tool.endswith(".py") or (root / "tools" / f"{tool}.py").exists():
        cmd = [py, str(root / "tools" / (tool if tool.endswith(".py") else tool + ".py")), *args]
    elif (root / "tools" / f"{tool}.sh").exists():
        bash = _git_bash()
        if not bash:
            raise SystemExit("anymove necesita Git Bash (winget install Git.Git)")
        cmd = [bash, f"tools/{tool}.sh", *args]
    else:
        tools = sorted({p.stem for p in (root / "tools").iterdir() if p.suffix in (".sh", ".py") and not p.stem.startswith("_")})
        raise SystemExit(f"No existe la herramienta {tool}. Hay: {', '.join(tools)}, o 'python -m mocap.<módulo>'")
    raise SystemExit(subprocess.run(cmd, cwd=root, env=env).returncode)


def add_parsers(sp):
    s = sp.add_parser("texturizar-nivel", aliases=["nivel"], help="texturiza un nivel 3D entero desde su esbozo gris (trompe + tu ComfyUI) (para generar niveles jugables: `level`)")
    s.add_argument("esbozo", help=".glb con UVs, Y arriba y, mejor, materiales con nombre (muros, tejado, suelo...)")
    s.add_argument("--estilo", help="materiales, nunca objetos: 'piedra caliza gastada y yeso ocre, tejas de barro'")
    s.add_argument("--tejado", help="material de los tejados (pasadas de tejado)")
    s.add_argument("--vistas", type=int, default=60)
    s.add_argument("--separacion", type=float, default=4.0, help="metros entre puntos de cámara")
    s.add_argument("--tejados", type=int, default=0, help="vistas de dron sobre los tejados")
    s.add_argument("--aereas", type=int, default=0, help="vistas del anillo alto y del exterior")
    s.add_argument("--huecos", type=int, default=8, help="vistas para rellenar lo que no ha visto nadie")
    s.add_argument("--luz", choices=["overcast", "outdoor", "indoor"], help="overcast (por defecto): textura sin sombras")
    s.add_argument("--atlas", type=int, default=4096)
    s.add_argument("--tam-vista", type=int, default=1024)
    s.add_argument("--plan", action="store_true", help="solo planifica cámaras y dice cuántas vistas (no pinta)")
    s.add_argument("--seguir", metavar="ID", help="continúa una pasada: pinta solo lo que falta o quedó pobre")
    s.add_argument("--id")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_nivel)

    s = sp.add_parser("anymove", help="animaciones de criaturas desde un vídeo de dos cámaras (anymove + tu ComfyUI)")
    s.add_argument("herramienta", help="film, capture, prep, rig, train, pack... (tools/*.sh o *.py) o 'python'")
    s.add_argument("args", nargs=argparse.REMAINDER)
    s.set_defaults(fn=cmd_anymove)

    s = sp.add_parser("personaje", help="personaje modular: base (MPFB2/MakeHuman, CC0), kit (desde uno riggeado), vestir (prenda nueva al kit), tarjeta (PNG con el personaje dentro); ropa y pelo intercambiables en el juego")
    s.add_argument("accion", choices=["base", "kit", "vestir", "tarjeta"])
    s.add_argument("archivo", nargs="?", help="kit: personaje riggeado · vestir: prenda sin rig (GLB/OBJ/FBX) · "
                                              "tarjeta: PNG a leer (sin él, crea la del kit)")
    s.add_argument("--puestas", nargs="*", help="tarjeta: ids de las prendas puestas")
    s.add_argument("--tintes", nargs="*", help="tarjeta: colores, ranura=#rrggbb (pelo=#7a3b2e piel=#f2d0b8)")
    s.add_argument("--estado", help="tarjeta: JSON de SparkloomPersonaje.estado() u otra tarjeta leída")
    s.add_argument("--salida", help="tarjeta: PNG de salida (por defecto <out>/<nombre>_tarjeta.png)")
    s.add_argument("--nombre", default="personaje", help="nombre del kit")
    for k in ("genero", "edad", "peso", "musculo", "altura", "proporciones"):
        s.add_argument(f"--{k}", type=float, help="base: 0..1" + (" (0 mujer, 1 hombre)" if k == "genero" else ""))
    s.add_argument("--pelo", nargs="*", help="base: peinados de MPFB (long01, short02...)")
    s.add_argument("--ropa", nargs="*", help="base: prendas de MPFB (female_casualsuit01...)")
    s.add_argument("--piel", help="base: piel de MPFB (young_caucasian_female...)")
    s.add_argument("--sin-cara", action="store_true", help="base: sin ojos, cejas ni pestañas")
    s.add_argument("--id", help="vestir: nombre de la prenda")
    s.add_argument("--ranura", choices=["pelo", "torso", "piernas", "cuerpo_entero", "calzado", "manos", "cabeza", "accesorio"])
    s.add_argument("--holgura", type=float, default=0.006, help="vestir: separación de la tela (fracción de la altura)")
    s.add_argument("--encajar", action="store_true",
                   help="vestir: coloca la prenda en la zona de su ranura aunque parezca puesta (sin esto, solo si "
                        "está lejos o a otra escala, como lo que sale de Meshy o TRELLIS)")
    s.add_argument("--ancho", type=float,
                   help="vestir: ancho de la prenda / ancho de la zona al encajar (sombrero de ala ancha: 2.5)")
    s.add_argument("--out")
    s.add_argument("--godot", action="store_true", help="instálalo en el proyecto con el script y una escena de creador")
    s.set_defaults(fn=cmd_personaje)

    s = sp.add_parser("aplicar-material", aliases=["materiales"], help="cambia la textura de la IA por materiales PBR reales de biblioteca (madera, metal, piedra...) en las zonas que digas y lo hornea (para crear un material nuevo: `material`)")
    s.add_argument("modelo", help="GLB/FBX")
    s.add_argument("--zona", nargs="*", help="<material|número|*>=<id de biblioteca o carpeta>[@metros por repetición]")
    s.add_argument("--ver", action="store_true", help="lista los materiales (zonas) del modelo")
    s.add_argument("--res", type=int, default=2048)
    s.add_argument("--uv-nuevo", action="store_true", help="rehace las UV (si las del generador son malas)")
    s.add_argument("--veta", default="auto", choices=["auto", "x", "y", "no"],
                   help="vetas de la textura (madera): auto las detecta y las pone a lo largo de cada pieza "
                        "(patas en vertical, tablero a lo largo); no = proyección en caja sin orientar")
    s.add_argument("--out", help="GLB de salida (por defecto junto al modelo; si es de la biblioteca, en out/)")
    s.set_defaults(fn=cmd_materiales)

    s = sp.add_parser("hdri", help="entorno 360° HDR (cielo, luz y reflejos) con IA o desde tu panorama")
    s.add_argument("desc", nargs="?")
    s.add_argument("--from", dest="source", help="panorama equirectangular propio (.png/.jpg/.hdr)")
    s.add_argument("--name")
    s.add_argument("--width", type=int, default=4096)
    s.add_argument("--peak", type=float, default=16.0, help="brillo máximo del sol/luces al pasar a HDR")
    s.add_argument("--godot", "--instalar", action="store_true", dest="godot")
    s.set_defaults(fn=cmd_hdri)

    s = sp.add_parser("lightmap", help="hornea luz y sombras de una escena en una textura (Blender/Cycles)")
    s.add_argument("scene", help=".glb/.gltf/.fbx/.blend")
    s.add_argument("--name")
    s.add_argument("--size", type=int)
    s.add_argument("--samples", type=int, default=128)
    s.add_argument("--hdri", help="cielo .hdr (p. ej. de sparkloom hdri)")
    s.add_argument("--sun", action="store_true", help="añade un sol aunque la escena ya tenga luces")
    s.add_argument("--godot", "--instalar", action="store_true", dest="godot")
    s.set_defaults(fn=cmd_lightmap)

    s = sp.add_parser("splat", help="escena/fondo como Gaussian splat (TripoSplat) para verse fotográfico")
    s.add_argument("image", nargs="?")
    s.add_argument("--desc")
    s.add_argument("--from", dest="source", help="splat ya hecho (.spz/.ply/.splat/.sog)")
    s.add_argument("--name")
    s.add_argument("--godot", "--instalar", action="store_true", dest="godot")
    s.set_defaults(fn=cmd_splat)
