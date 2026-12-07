"""Instala addons y extensiones en el Blender del usuario y deja la lista de lo instalado.

args: items: [{instalar: ruta, como: "extension"|"addon", nombre}], blends: [rutas .blend]
Resultado: por cada item, si quedó activo y qué operadores nuevos aparecen; por cada .blend,
sus grupos de nodos de geometría y colecciones (para `sparkloom generar`).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import addon_utils  # noqa: E402  (después de bpy: en el bpy de pip solo existe tras importarlo)

import sparkloom_common as fc  # noqa: E402


def _ops() -> set:
    out = set()
    for cat in dir(bpy.ops):
        if cat.startswith("_"):
            continue
        try:
            for op in dir(getattr(bpy.ops, cat)):
                out.add(f"{cat}.{op}")
        except Exception:  # noqa: BLE001
            pass
    return out


def _instalar_extension(ruta):
    antes = {m.__name__ for m in addon_utils.modules()}
    bpy.ops.extensions.package_install_files(filepath=ruta, repo="user_default", enable_on_install=True)
    return [m.__name__ for m in addon_utils.modules() if m.__name__ not in antes]


def _instalar_addon(ruta):
    antes = {m.__name__ for m in addon_utils.modules()}
    bpy.ops.preferences.addon_install(filepath=ruta, overwrite=True)
    nuevos = [m.__name__ for m in addon_utils.modules(refresh=True) if m.__name__ not in antes]
    for n in nuevos:
        addon_utils.enable(n, default_set=True, persistent=True)
    return nuevos


def run(a):
    res = {"addons": [], "blends": []}
    for it in a.get("items", []):
        antes = _ops()
        fila = {"nombre": it.get("nombre"), "archivo": it["instalar"], "como": it["como"]}
        try:
            mods = _instalar_extension(it["instalar"]) if it["como"] == "extension" else _instalar_addon(it["instalar"])
            fila["modulos"] = mods
            fila["operadores"] = sorted(_ops() - antes)[:80]
            fila["ok"] = True
        except Exception as e:  # noqa: BLE001
            fila["ok"] = False
            fila["error"] = f"{type(e).__name__}: {e}"
        res["addons"].append(fila)
    try:
        bpy.ops.wm.save_userpref()
    except Exception:  # noqa: BLE001
        pass
    for b in a.get("blends", []):
        fila = {"blend": b}
        try:
            with bpy.data.libraries.load(b, link=False) as (src, _dst):
                fila["grupos_nodos"] = list(src.node_groups)
                fila["colecciones"] = list(src.collections)
                fila["objetos"] = len(src.objects)
                fila["materiales"] = len(src.materials)
        except Exception as e:  # noqa: BLE001
            fila["error"] = f"{type(e).__name__}: {e}"
        res["blends"].append(fila)
    res["version"] = bpy.app.version_string
    return res


fc.main_guard(run)
