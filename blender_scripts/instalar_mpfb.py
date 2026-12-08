"""Instala MPFB2 (MakeHuman para Blender: código GPL-3, assets CC0) como extensión y, opcionalmente, paquetes de
assets (ropa, pelo, pieles) desde sus zips. Args JSON: {"zip": ruta del zip de la extensión, "paquetes": [zips]}"""
import importlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import sparkloom_common as fc  # noqa: E402


def _mpfb(clave, nombre):
    for m in list(sys.modules):
        if m.endswith(clave):
            return getattr(importlib.import_module(m), nombre)
    raise RuntimeError("MPFB2 no se cargó")


def run(a: dict) -> dict:
    res = {"extension": None, "paquetes": []}
    if a.get("zip"):
        r = bpy.ops.extensions.package_install_files(filepath=a["zip"], repo="user_default", enable_on_install=True)
        res["extension"] = sorted(r)[0]
        bpy.ops.wm.save_userpref()
    else:
        import addon_utils  # noqa: PLC0415
        for mod in addon_utils.modules():
            if mod.__name__.endswith(".mpfb"):
                addon_utils.enable(mod.__name__, default_set=True)
    AS = _mpfb("mpfb.services.assetservice", "AssetService")
    LS = _mpfb("mpfb.services.locationservice", "LocationService")
    destino = LS.get_user_data()
    for z in a.get("paquetes", []):
        ok, error, arreglado = AS.install_asset_pack_zip(z, destino, "FIX")
        res["paquetes"].append({"zip": z, "ok": ok, "error": error, "arreglado": arreglado})
    if a.get("paquetes"):
        AS.update_all_asset_lists()
    res["datos"] = destino
    res["assets_de_sistema"] = AS.system_assets_pack_is_installed()
    return res


if __name__ == "__main__":
    fc.main_guard(run)
