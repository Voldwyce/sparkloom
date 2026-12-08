// Sparkloom - Anime (personajes). Código propio de Sparkloom; idea estudiada en creadores de personajes anime.
// Sombra en bandas con una rampa GLOBAL (la misma para todos los personajes), color de sombra global, luz de borde,
// cara "plana" (sin sombras proyectadas y con normales suavizadas hacia la cámara), brillo de pelo en banda y ojos,
// cejas y pestañas que se ven por delante del flequillo. Los valores globales los pone el autoload SparkloomEstilo
// (receta cartoon-tinta, sección [personajes]); cámbialos en juego con SparkloomEstilo.anime("anime_sombra", color).
shader_type spatial;
render_mode cull_disabled, depth_draw_opaque;

global uniform sampler2D anime_rampa : filter_linear, repeat_disable;   // x: 0 de espaldas a la luz, 1 de cara
global uniform vec4 anime_sombra;        // color de la zona en sombra (multiplica)
global uniform float anime_borde;        // luz de borde (0 = nada)
global uniform float anime_cara_plana;   // 0 = cara como el cuerpo, 1 = cara sin sombras ni relieve
global uniform float anime_brillo_pelo;  // banda de brillo del pelo

/** 0 general, 1 piel, 2 cara, 3 pelo, 4 cejas y pestañas, 5 ojos. Lo pone SparkloomEstilo según la malla. */
uniform int parte = 0;
uniform vec4 albedo : source_color = vec4(1.0);
uniform sampler2D albedo_texture : source_color, filter_linear_mipmap_anisotropic, hint_default_white;
/** Alfa por debajo del cual no se pinta (pelo, pestañas). 0 = opaco. */
uniform float recorte : hint_range(0.0, 1.0) = 0.0;
/** Sombras y brillos pintados a mano: R = 0 siempre en sombra, G = brillo. Blanco = sin pintar. */
uniform sampler2D mascara_detalle : hint_default_white;
/** Cejas y pestañas: cuánto se adelantan hacia la cámara para verse por delante del flequillo (metros). */
uniform float adelanto_ojos = 0.04;

varying float v_sombra_pintada;

void vertex() {
	// Si un shader escribe POSITION, Godot ya no la calcula: hay que hacerlo siempre, no solo para los ojos.
	vec3 v = (MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
	if (parte == 4) {
		// se acerca a la cámara a lo largo del rayo de vista: misma posición en pantalla, menos profundidad
		float d = length(v);
		v *= max(d - adelanto_ojos, 0.01) / d;
	}
	POSITION = PROJECTION_MATRIX * vec4(v, 1.0);
}

void fragment() {
	vec4 c = albedo * texture(albedo_texture, UV);
	if (c.a < recorte) {
		discard;   // recorte sin pasar al pase transparente (que no escribe profundidad)
	}
	ALBEDO = c.rgb;
	if (!FRONT_FACING) {
		NORMAL = -NORMAL;   // tarjetas de pelo y prendas de una cara
	}
	if (parte == 2) {
		NORMAL = normalize(mix(NORMAL, VIEW, anime_cara_plana * 0.6));
	}
	vec4 det = texture(mascara_detalle, UV);
	v_sombra_pintada = det.r;
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
	// luz de borde recortada, del color del propio material
	float borde = smoothstep(0.62, 0.68, 1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0));
	EMISSION = c.rgb * borde * anime_borde * (parte >= 4 ? 0.0 : 1.0);
	EMISSION += c.rgb * det.g * 0.25;
}

void light() {
	float ndl = dot(NORMAL, LIGHT);
	float plano = (parte == 2) ? anime_cara_plana : ((parte >= 4) ? 1.0 : 0.0);
	float atenuacion = mix(ATTENUATION, 1.0, plano);
	float x = clamp(ndl * 0.5 + 0.5, 0.0, 1.0) * atenuacion * v_sombra_pintada;
	if (parte >= 4) {
		x = max(x, 0.8);
	}
	float luz = texture(anime_rampa, vec2(x, 0.5)).r;
	vec3 tono = mix(anime_sombra.rgb, vec3(1.0), luz);
	DIFFUSE_LIGHT += tono * LIGHT_COLOR / PI;
	if (parte == 3) {
		vec3 h = normalize(LIGHT + VIEW);
		float s = pow(max(dot(NORMAL, h), 0.0), 48.0);
		// la textura del mechón rompe la banda (en tarjetas planas iluminaría la tarjeta entera)
		float mechon = smoothstep(0.15, 0.6, dot(ALBEDO, vec3(0.333)) * 2.5);
		SPECULAR_LIGHT += smoothstep(0.45, 0.5, s) * mechon * anime_brillo_pelo * luz * LIGHT_COLOR / PI;
	}
}
