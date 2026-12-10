"""Presets de calidad, tipos de asset y plantillas de prompt (en inglés: los modelos responden mejor)."""

# Presupuestos pensados para Godot 4 en PC. tris = triángulos finales.
# collision: none | convex (objetos sueltos) | trimesh (edificios, escenario estático)
# origin: base (suelo) | center | grip (empuñadura de armas)
# keep_parts: separa piezas con su propio pivote (ruedas, puertas...)
MESH_PRESETS = {
    "prop":        {"tris": 3000,  "tex": 1024, "retopo": "decimate",   "normal_bake": True,  "psx_tex": 0, "collision": "convex", "qr_sharp": 35},
    "hero":        {"tris": 15000, "tex": 2048, "retopo": "decimate",   "normal_bake": True,  "psx_tex": 0, "collision": "convex", "qr_sharp": 35},
    "item":        {"tris": 1500,  "tex": 512,  "retopo": "decimate",   "normal_bake": True,  "psx_tex": 0, "collision": "convex", "qr_sharp": 35},
    "weapon":      {"tris": 4000,  "tex": 1024, "retopo": "decimate",   "normal_bake": True,  "psx_tex": 0, "collision": "convex", "origin": "grip", "qr_sharp": 35},
    "vehicle":     {"tris": 12000, "tex": 2048, "retopo": "decimate",   "normal_bake": True,  "psx_tex": 0, "collision": "convex", "keep_parts": True, "qr_sharp": 35},
    "building":    {"tris": 20000, "tex": 2048, "retopo": "decimate",   "normal_bake": True,  "psx_tex": 0, "collision": "trimesh", "qr_sharp": 35},
    "character":   {"tris": 8000,  "tex": 2048, "retopo": "auto", "normal_bake": True,  "psx_tex": 0, "height": 1.75, "collision": "none"},
    "creature":    {"tris": 8000,  "tex": 2048, "retopo": "auto", "normal_bake": True,  "psx_tex": 0, "collision": "none"},
    # estética PS1: pocos polígonos, textura pequeña y filtrado "nearest"
    "psx":           {"tris": 500,  "tex": 512, "retopo": "voxel",      "normal_bake": False, "psx_tex": 128, "voxel_res": 128, "collision": "convex"},
    "psx_item":      {"tris": 250,  "tex": 256, "retopo": "voxel",      "normal_bake": False, "psx_tex": 64,  "voxel_res": 96,  "collision": "convex"},
    "psx_weapon":    {"tris": 400,  "tex": 256, "retopo": "decimate",   "normal_bake": False, "psx_tex": 128, "collision": "convex", "origin": "grip"},
    "psx_vehicle":   {"tris": 1500, "tex": 512, "retopo": "decimate",   "normal_bake": False, "psx_tex": 256, "collision": "convex", "keep_parts": True},
    "psx_building":  {"tris": 2000, "tex": 512, "retopo": "decimate",   "normal_bake": False, "psx_tex": 256, "collision": "trimesh"},
    "psx_character": {"tris": 1200, "tex": 512, "retopo": "auto", "normal_bake": False, "psx_tex": 256, "height": 1.75, "voxel_res": 160, "collision": "none"},
    "psx_creature":  {"tris": 1200, "tex": 512, "retopo": "auto", "normal_bake": False, "psx_tex": 256, "voxel_res": 160, "collision": "none"},
    # piezas de kit modular: medidas exactas de rejilla (fit_dims) y bordes ajustados
    "module":        {"tris": 1500, "tex": 1024, "retopo": "decimate",  "normal_bake": True,  "psx_tex": 0,   "collision": "trimesh", "qr_sharp": 35},
    "psx_module":    {"tris": 300,  "tex": 512,  "retopo": "decimate",  "normal_bake": False, "psx_tex": 128, "collision": "trimesh"},
}

# Piezas de kit: (descripción, medidas en función de rejilla g, altura h, grosor t)
KIT_PIECES = {
    "suelo":         ("square floor slab tile", lambda g, h, t: [g, g, t]),
    "pared":         ("straight flat wall segment", lambda g, h, t: [g, t, h]),
    "pared_puerta":  ("wall segment with an empty doorway opening", lambda g, h, t: [g, t, h]),
    "pared_ventana": ("wall segment with a window opening", lambda g, h, t: [g, t, h]),
    "pilar":         ("square corner pillar", lambda g, h, t: [t * 2, t * 2, h]),
    "escalera":      ("straight staircase with solid sides", lambda g, h, t: [g, g * 2, h]),
    "techo":         ("flat ceiling slab tile", lambda g, h, t: [g, g, t]),
}
DEFAULT_KIT = ("suelo", "pared", "pared_puerta", "pared_ventana", "pilar")

KINDS = ("prop", "item", "weapon", "vehicle", "building", "character", "creature", "module")
DEFAULT_PRESET = {k: k for k in KINDS}
RIG_WORKFLOW = {"character": "rig_mia", "creature": "rig_unirig"}


def preset_for(kind: str, style: str = "hd", profile_kinds: dict | None = None) -> str:
    if profile_kinds and kind in profile_kinds:
        return profile_kinds[kind]
    if style == "psx":
        cand = "psx" if kind == "prop" else f"psx_{kind}"
        if cand in MESH_PRESETS:
            return cand
    return DEFAULT_PRESET.get(kind, "prop")


STYLE_3D = {
    "hd": "realistic proportions, detailed PBR materials",
    "psx": "simple chunky shapes, readable silhouette, muted colors, 1990s survival horror game asset",
    "stylized": "stylized hand-painted look, clean shapes, bold readable silhouette",
}

CONCEPT_TEMPLATE = (
    "{desc}, single isolated {noun}, entire {noun} fully visible and centered, {view}, "
    "plain light gray seamless background, soft even studio lighting, no cast shadows, "
    "clean silhouette, 3D game asset reference, {style}"
)
CONCEPT = {
    "prop":      ("object",    "three-quarter front view, slightly from above"),
    "item":      ("object",    "three-quarter view, slightly from above"),
    "weapon":    ("weapon",    "side view, lying horizontally, handle on the left"),
    "vehicle":   ("vehicle",   "three-quarter front view, wheels clearly visible, whole vehicle in frame"),
    "building":  ("building",  "three-quarter view of the whole exterior from slightly above, ground level visible"),
    "character": ("character", "full body, front view, standing in A-pose with arms slightly away from the body, "
                               "symmetrical, feet visible, neutral expression"),
    "creature":  ("creature",  "full body, three-quarter side view, standing, all limbs and tail visible"),
    "module":    ("architectural piece", "straight front view, slightly from above, single modular game level piece, "
                                         "straight clean edges, flat sides"),
}
MATERIAL_TEMPLATE = ("seamless tileable texture of {desc}, flat surface viewed straight from above, fills the whole "
                     "image edge to edge, uniform diffuse lighting, no shadows, no perspective, no objects, "
                     "photographic material scan, {style}")
VIEW_EDITS = {
    "side": "same {noun}, identical design, colors and proportions, seen exactly from the side, same background",
    "back": "same {noun}, identical design, colors and proportions, seen exactly from behind, same background",
}
CONCEPT_NEGATIVE = ("multiple objects, cropped, cut off, text, watermark, logo, busy background, "
                    "scene, environment, cast shadow, motion blur, depth of field, extreme perspective")

PIXEL_TEMPLATE = ("pixel art sprite, {desc}, game asset, {view}, transparent background, "
                  "clean dark outline, limited color palette, crisp pixels, {style}")
PIXEL_VIEWS = {
    "side": "side view facing right",
    "front": "front view",
    "34": "three-quarter top-down view, RPG style",
    "iso": "isometric view",
    "icon": "inventory item icon, centered, single object",
    "tile": "seamless tileable texture, top-down, flat, no objects, no border",
    "card": "full body portrait, centered, card illustration",
}
PIXEL_STYLES = {
    "16bit": "16-bit SNES era style",
    "8bit": "8-bit NES era style, very few colors",
    "modern": "modern indie pixel art, rich shading",
    "dark": "dark moody palette, horror atmosphere",
}
PIXEL_NEGATIVE = "blurry, anti-aliasing, gradient, photo, 3d render, text, watermark, multiple characters, noise"


# Captura objetivo: cómo se verá el juego terminado (skill sparkloom-arranque, 2b). Es una escena, no un objeto:
# la plantilla de objetos pedía "single isolated object, plain gray background" y prohibía "scene, environment".
CAPTURA_TEMPLATE = ("in-game screenshot of a finished indie video game, {desc}, full scene with environment, "
                    "game camera view, readable composition, minimal clean game HUD, polished lighting and "
                    "atmosphere, {style}")
CAPTURA_NEGATIVE = ("photo, real photograph, concept sheet, multiple panels, split screen, collage, watermark, "
                    "logo, blurry, lowres, deformed, cropped UI, unreadable text")
STYLE_CAPTURA = {
    "hd": "realistic 3D graphics",
    "psx": "low-poly 1990s PlayStation graphics, dithering, low-resolution textures",
    "stylized": "stylized 3D graphics, hand-painted textures, soft colors",
}


def concept_prompt(desc: str, kind: str = "prop", style: str = "hd", extra: str = "") -> str:
    if kind == "captura":
        p = CAPTURA_TEMPLATE.format(desc=desc, style=STYLE_CAPTURA.get(style, style))
        return f"{p}, {extra}" if extra else p
    noun, view = CONCEPT.get(kind, CONCEPT["prop"])
    p = CONCEPT_TEMPLATE.format(desc=desc, noun=noun, view=view, style=STYLE_3D.get(style, style))
    return f"{p}, {extra}" if extra else p


def material_prompt(desc: str, style: str = "hd", extra: str = "") -> str:
    p = MATERIAL_TEMPLATE.format(desc=desc, style=STYLE_3D.get(style, style))
    return f"{p}, {extra}" if extra else p


def view_prompt(kind: str, view: str) -> str:
    return VIEW_EDITS[view].format(noun=CONCEPT.get(kind, CONCEPT["prop"])[0])


def pixel_prompt(desc: str, view: str = "side", style: str = "16bit", extra: str = "") -> str:
    p = PIXEL_TEMPLATE.format(desc=desc, view=PIXEL_VIEWS.get(view, view), style=PIXEL_STYLES.get(style, style))
    return f"{p}, {extra}" if extra else p


# ------------------------------------------------------------------ cámaras de sprites (3D -> 2D)
# elev: grados sobre el horizonte · yaw: giro extra del modelo · dirs: direcciones por defecto
CAMERAS = {
    "tresquartos": {"elev": 30, "yaw": 0, "dirs": 8, "help": "RPG/acción vista desde arriba en diagonal (por defecto)"},
    "lateral": {"elev": 0, "yaw": 0, "dirs": 2, "help": "plataformas y side-scroller: mirando a derecha e izquierda"},
    "frontal": {"elev": 8, "yaw": 0, "dirs": 1, "help": "retratos, enemigos de combate por turnos, cartas"},
    "cenital": {"elev": 90, "yaw": 0, "dirs": 8, "help": "top-down puro (shooters, coches, naves)"},
    "iso": {"elev": 30, "yaw": 45, "dirs": 8, "help": "isométrica de pixel art 2:1 (tiles de 2x1)"},
    "isoreal": {"elev": 35.264, "yaw": 45, "dirs": 8, "help": "isométrica matemática (ángulos iguales en los 3 ejes)"},
    "estrategia": {"elev": 42, "yaw": 0, "dirs": 8, "help": "RTS clásico: unidades vistas bastante desde arriba"},
    "giro": {"elev": 20, "yaw": 0, "dirs": 24, "help": "vuelta completa (24 vistas) para escaparates o selección"},
}


def camera(name: str | None) -> dict:
    if not name:
        return dict(CAMERAS["tresquartos"])
    if name not in CAMERAS:
        raise SystemExit(f"Cámara desconocida: {name}. Opciones: {', '.join(CAMERAS)}")
    return dict(CAMERAS[name])
