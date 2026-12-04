"""Informa de los addons útiles para Sparkloom instalados en este Blender."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402  (bpy antes que addon_utils)
import addon_utils  # noqa: E402

import sparkloom_common as fc  # noqa: E402

WANTED = {"quad_remesher": "Quad Remesher", "auto_rig_pro": "Auto-Rig Pro",
          "blender_mcp": "Blender MCP", "image_to_3d": "Image to 3D"}


def qr_available() -> bool:
    try:
        bpy.ops.qremesher.remesh.get_rna_type()
        return True
    except (AttributeError, KeyError, RuntimeError):
        return False


def qremeshify_available() -> bool:
    try:
        bpy.ops.qremeshify.remesh.get_rna_type()
        return True
    except (AttributeError, KeyError, RuntimeError):
        return False


def run(_a):
    found = {}
    for mod in addon_utils.modules():
        name = mod.__name__.lower()
        label = mod.bl_info.get("name", mod.__name__) if hasattr(mod, "bl_info") else mod.__name__
        for key, nice in WANTED.items():
            if key in name.replace("-", "_") or nice.lower() in str(label).lower():
                found[nice] = "activado" if addon_utils.check(mod.__name__)[1] else "instalado, sin activar"
    return {"blender": bpy.app.version_string,
            "addons": {nice: found.get(nice, "no encontrado") for nice in WANTED.values()},
            "quad_remesher_operador": qr_available(),
            "qremeshify_extension": qremeshify_available()}


if __name__ == "__main__":
    fc.main_guard(run)
