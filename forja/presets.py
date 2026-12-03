"""Presets de calidad y plantillas de prompt (en inglés: los modelos responden mejor)."""

# Presupuestos pensados para Godot 4 en PC. tris = triángulos finales.
MESH_PRESETS = {
    # objeto del escenario normal (mueble, caja, arma en el suelo)
    "prop":        {"tris": 3000,  "tex": 1024, "retopo": "decimate",   "normal_bake": True,  "psx_tex": 0},
    # objeto protagonista o que se ve de cerca
    "hero":        {"tris": 15000, "tex": 2048, "retopo": "decimate",   "normal_bake": True,  "psx_tex": 0},
    # personaje para riggear: quads limpios (QuadriFlow; Quad Remesher en vivo si lo tienes)
    "character":   {"tris": 8000,  "tex": 2048, "retopo": "quadriflow", "normal_bake": True,  "psx_tex": 0, "height": 1.75},
    # estética PS1: pocos polígonos, textura pequeña y filtrado "nearest"
    "psx":         {"tris": 500,   "tex": 512,  "retopo": "voxel",      "normal_bake": False, "psx_tex": 128, "voxel_res": 128},
    "psx_character": {"tris": 1200, "tex": 512, "retopo": "quadriflow", "normal_bake": False, "psx_tex": 256, "height": 1.75, "voxel_res": 160},
}

STYLE_3D = {
    "hd": "realistic proportions, detailed PBR materials",
    "psx": "simple chunky shapes, readable silhouette, muted colors, 1990s survival horror game asset",
    "stylized": "stylized hand-painted look, clean shapes, bold readable silhouette",
}

CONCEPT_TEMPLATE = (
    "{desc}, single isolated {kind}, entire object fully visible and centered, {view}, "
    "plain light gray seamless background, soft even studio lighting, no cast shadows, "
    "clean silhouette, 3D game asset reference, {style}"
)
CONCEPT_VIEWS = {
    "prop": "three-quarter front view, slightly from above",
    "character": "full body, front view, standing in A-pose with arms slightly away from the body, "
                 "symmetrical, feet visible, neutral expression",
}
CONCEPT_NEGATIVE = ("multiple objects, cropped, cut off, text, watermark, logo, busy background, "
                    "scene, environment, cast shadow, motion blur, depth of field, extreme perspective")

PIXEL_TEMPLATE = ("pixel art sprite, {desc}, game asset, {view}, transparent background, "
                  "clean dark outline, limited color palette, crisp pixels, {style}")
PIXEL_VIEWS = {
    "side": "side view facing right",
    "front": "front view",
    "34": "three-quarter top-down view, RPG style",
    "icon": "inventory item icon, centered",
    "tile": "seamless tileable texture, top-down",
}
PIXEL_STYLES = {
    "16bit": "16-bit SNES era style",
    "8bit": "8-bit NES era style, very few colors",
    "modern": "modern indie pixel art, rich shading",
    "dark": "dark moody palette, horror atmosphere",
}
PIXEL_NEGATIVE = "blurry, anti-aliasing, gradient, photo, 3d render, text, watermark, multiple characters, noise"


def concept_prompt(desc: str, kind: str = "prop", style: str = "hd") -> str:
    return CONCEPT_TEMPLATE.format(desc=desc, kind="character" if kind.endswith("character") else "object",
                                   view=CONCEPT_VIEWS["character" if "character" in kind else "prop"],
                                   style=STYLE_3D.get(style, style))


def pixel_prompt(desc: str, view: str = "side", style: str = "16bit") -> str:
    return PIXEL_TEMPLATE.format(desc=desc, view=PIXEL_VIEWS.get(view, view),
                                 style=PIXEL_STYLES.get(style, style))
