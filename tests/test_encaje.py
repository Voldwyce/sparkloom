"""Colocar una prenda suelta sobre su zona del cuerpo (blender_scripts/encaje.py: sin bpy)."""
import importlib.util
import math
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "encaje", Path(__file__).resolve().parent.parent / "blender_scripts" / "encaje.py")
encaje = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(encaje)


def esfera(c, r, n=12):
    return [(c[0] + r * math.sin(t) * math.cos(f), c[1] + r * math.sin(t) * math.sin(f), c[2] + r * math.cos(t))
            for t in (math.pi * i / n for i in range(n + 1)) for f in (2 * math.pi * j / n for j in range(n))]


def cono(radio, alto, cordon=True):
    """Un sombrero de paja en el origen: ala en z=-alto/2, punta arriba, y un cordón que cuelga (muchos vértices)."""
    pts = [(radio * (1 - k / 10) * math.cos(a), radio * (1 - k / 10) * math.sin(a), -alto / 2 + alto * k / 10)
           for k in range(11) for a in (2 * math.pi * j / 24 for j in range(24))]
    if cordon:
        pts += [(0.02 * math.cos(i), 0.02, -alto / 2 - 0.3 * i / 60) for i in range(60)]
    return pts


def test_sombrero_se_apoya_por_el_ala_en_el_craneo_sin_la_coleta():
    craneo = esfera((0.0, -0.12, 1.45), 0.1)
    coleta = [(0.0, 0.15 + 0.01 * i, 1.55 - 0.01 * i) for i in range(40)]   # detrás y hacia abajo
    cuello = [(0.0, -0.12, 1.25 + 0.005 * i) for i in range(20)]
    zona = craneo + coleta + cuello
    sombrero = cono(0.47, 0.6)
    s, (dx, dy, dz) = encaje.encaje(zona, sombrero, "cabeza", ancho=2.6, eje=(0.0, -0.12, 1.27), alto=1.6)
    puesto = [(x * s + dx, y * s + dy, z * s + dz) for x, y, z in sombrero]
    ancho = max(p[0] for p in puesto) - min(p[0] for p in puesto)
    assert 2.6 * 0.15 < ancho < 2.6 * 0.2                          # 2,6 veces el cráneo (sin pelos sueltos)
    cy = (max(p[1] for p in puesto[:264]) + min(p[1] for p in puesto[:264])) / 2
    assert abs(cy - (-0.12)) < 0.02                                 # centrado en el cráneo, no tirado hacia atrás
    ala = min(p[2] for p in puesto[:264])
    assert 1.42 < ala < 1.52                                        # el ala a media frente, no por el cordón


def test_prenda_ya_puesta_no_se_mueve_y_la_del_origen_si():
    torso = [(x / 10 - 0.16, y / 10 - 0.1, 0.9 + z / 10) for x in range(4) for y in range(3) for z in range(5)]
    camiseta = [(x * 1.1, y * 1.1, z) for x, y, z in torso]
    assert not encaje.hace_falta(torso, camiseta, "torso")
    meshy = [(x - 0.0, y + 0.1, z - 1.1) for x, y, z in torso]      # en el origen
    assert encaje.hace_falta(torso, meshy, "torso")
    assert not encaje.hace_falta(torso, meshy, "accesorio")          # un accesorio solo con --encajar
    s, (dx, dy, dz) = encaje.encaje(torso, meshy, "torso")
    zs = [z * s + dz for _, _, z in meshy]
    assert math.isclose((min(zs) + max(zs)) / 2, 1.1, abs_tol=0.03)


def test_z_mas_ancho_es_el_ala():
    assert math.isclose(encaje.z_mas_ancho(cono(0.5, 1.0)), -0.5, abs_tol=0.06)
