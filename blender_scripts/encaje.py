"""Colocar una prenda suelta (Meshy, TRELLIS: sale en el origen y a cualquier tamaño) sobre la zona del cuerpo de un
kit antes de vestirla. Solo cuentas con tuplas (x, y, z), sin bpy: lo usa personaje.py y se prueba sin Blender.
Ejes de Blender: Z arriba, X de lado a lado (el ancho del cuerpo)."""

# ranura -> zonas del cuerpo que la prenda tiene que tapar
ZONAS_RANURA = {"cabeza": ("cabeza",), "pelo": ("cabeza",), "torso": ("torso", "brazos"),
                "cuerpo_entero": ("torso", "brazos", "piernas"), "piernas": ("piernas",), "calzado": ("pies",),
                "manos": ("manos",), "accesorio": ("torso",)}
# ancho de la prenda / ancho de la zona, si no se dice otro (un sombrero de ala ancha necesita --ancho 2.5 o más)
ANCHO = {"cabeza": 1.2, "pelo": 1.1, "torso": 1.15, "cuerpo_entero": 1.15, "piernas": 1.1, "calzado": 1.15,
         "manos": 1.15, "accesorio": 1.0}


def _pct(vals: list, q: float) -> float:
    s = sorted(vals)
    return s[min(len(s) - 1, max(0, round(q * (len(s) - 1))))]


def caja(pts: list, bajo: float = 0.0, alto: float = 1.0) -> tuple:
    """Caja (mín, máx) por percentiles: un mechón suelto o la punta de una espada no la estiran."""
    return (tuple(_pct([p[i] for p in pts], bajo) for i in range(3)),
            tuple(_pct([p[i] for p in pts], alto) for i in range(3)))


def z_mas_ancho(pts: list, cortes: int = 24) -> float:
    """Altura del corte horizontal más ancho (el ala de un sombrero, el borde de un casco); si empatan, el más bajo."""
    zs = [p[2] for p in pts]
    z0, z1 = min(zs), max(zs)
    paso = max((z1 - z0) / cortes, 1e-9)
    cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
    radio = [0.0] * cortes
    for p in pts:
        i = min(cortes - 1, int((p[2] - z0) / paso))
        radio[i] = max(radio[i], (p[0] - cx) ** 2 + (p[1] - cy) ** 2)
    mejor = max(range(cortes), key=lambda i: (round(radio[i], 9), -i))
    return z0 + (mejor + 0.5) * paso


def craneo(zona: list, eje: tuple | None = None, alto: float | None = None) -> list:
    """Los vértices del cráneo. Con eje (x, y, z del arranque del hueso de la cabeza) y la altura del cuerpo: los que
    quedan por encima de ese punto y a menos de 0,12 alturas en horizontal (fuera coletas, moños y pelo largo).
    Sin eje: el 35 % de arriba de la zona."""
    if eje and alto:
        r2 = (0.12 * alto) ** 2
        sel = [p for p in zona if p[2] >= eje[2] and (p[0] - eje[0]) ** 2 + (p[1] - eje[1]) ** 2 <= r2]
        if len(sel) >= 8:
            return sel
    (zmn, zmx) = caja(zona, 0.03, 0.97)
    return [p for p in zona if p[2] >= zmx[2] - 0.35 * (zmx[2] - zmn[2])] or zona


def encaje(zona: list, prenda: list, ranura: str, ancho: float | None = None, eje: tuple | None = None,
           alto: float | None = None) -> tuple:
    """Escala uniforme y desplazamiento (después de escalar desde el origen) que llevan la prenda a la zona.
    Cabeza y pelo: se toma el cráneo (la parte alta de la cabeza, sin coleta ni cuello) y la prenda se apoya con su
    borde de abajo a media frente; el resto: centrada en la zona. Devuelve (escala, (dx, dy, dz))."""
    if not zona or not prenda:
        raise ValueError("encaje: zona o prenda sin vértices")
    ancho = ancho or ANCHO.get(ranura, 1.0)
    (zmn, zmx) = caja(zona, 0.03, 0.97)
    cabeza = ranura in ("cabeza", "pelo")
    if cabeza:   # la zona trae cuello, coleta y a veces el pelo largo: solo el cráneo
        (zmn, zmx) = caja(craneo(zona, eje, alto), 0.05, 0.95)
    (pmn, pmx) = caja(prenda)
    if cabeza:   # se apoya por el ala o el borde (su corte más ancho), no por cordones o cintas que cuelgan
        pmn = (pmn[0], pmn[1], z_mas_ancho(prenda))
    ancho_prenda = max(pmx[0] - pmn[0], 1e-6)
    s = ancho * (zmx[0] - zmn[0]) / ancho_prenda
    cx, cy = (zmn[0] + zmx[0]) / 2, (zmn[1] + zmx[1]) / 2
    pcx, pcy = s * (pmn[0] + pmx[0]) / 2, s * (pmn[1] + pmx[1]) / 2
    if cabeza:
        dz = (zmn[2] + 0.55 * (zmx[2] - zmn[2])) - s * pmn[2]   # el ala a media frente
    else:
        dz = (zmn[2] + zmx[2]) / 2 - s * (pmn[2] + pmx[2]) / 2
    return s, (cx - pcx, cy - pcy, dz)


def hace_falta(zona: list, prenda: list, ranura: str = "") -> bool:
    """La prenda no está ya puesta en su sitio: su centro cae fuera de la caja de la zona o su tamaño no se parece.
    Un accesorio (pendiente, bolsa, colgante) puede ir en cualquier parte y a cualquier tamaño: solo con --encajar."""
    if ranura == "accesorio" or not zona or not prenda:
        return False
    (zmn, zmx), (pmn, pmx) = caja(zona, 0.03, 0.97), caja(prenda)
    centro = [(pmn[i] + pmx[i]) / 2 for i in range(3)]
    dentro = all(zmn[i] - 0.05 <= centro[i] <= zmx[i] + 0.05 for i in range(3))
    r = (pmx[0] - pmn[0]) / max(zmx[0] - zmn[0], 1e-6)
    return not (dentro and 0.5 < r < 4.0)
