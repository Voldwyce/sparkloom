// Sparkloom - Contorno anime (personajes). Código propio de Sparkloom. Casco invertido con ancho en píxeles de
// pantalla, ancho y color GLOBALES (los mismos para todos los personajes) por un factor de cada material (la cara
// más fina) y una máscara de línea opcional (negro = sin línea). Respeta el recorte del pelo para no dibujar el
// borde de las tarjetas. Va como next_pass del material anime.
shader_type spatial;
render_mode unshaded, cull_front, shadows_disabled, depth_draw_opaque;

global uniform float anime_linea_ancho;   // píxeles a 720p
global uniform vec4 anime_linea_color;

uniform float grosor = 1.0;
uniform sampler2D mascara_linea : hint_default_white, filter_linear;
uniform sampler2D albedo_texture : source_color, hint_default_white;
uniform float recorte = 0.0;
/** Cuánto toma la línea del color del material (0 = color global puro). */
uniform float tinte_material = 0.35;
uniform vec4 albedo : source_color = vec4(1.0);

void vertex() {
	float m = textureLod(mascara_linea, UV, 0.0).r;
	vec4 clip = PROJECTION_MATRIX * MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	vec3 n = mat3(MODELVIEW_MATRIX) * NORMAL;
	vec2 dir = (PROJECTION_MATRIX * vec4(n, 0.0)).xy * VIEWPORT_SIZE;
	float len = length(dir);
	dir = len > 1e-5 ? dir / len : vec2(0.0);
	float px = anime_linea_ancho * grosor * m * VIEWPORT_SIZE.y / 720.0;
	clip.xy += dir * px * 2.0 / VIEWPORT_SIZE * clip.w;
	POSITION = clip;
}

void fragment() {
	vec4 c = albedo * texture(albedo_texture, UV);
	ALBEDO = mix(anime_linea_color.rgb, anime_linea_color.rgb * c.rgb * 1.6, tinte_material);
	if (c.a < recorte) {
		discard;
	}
}
