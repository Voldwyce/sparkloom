// Print & Paint FX - Halftone (screen effect)
// Comic-book and newspaper printing: the image is rebuilt from rotated grids of
// ink dots. Three modes: full CMYK process colour, single-ink mono, and duotone.
// Works in 2D and 3D, in Forward+, Mobile and Compatibility.
shader_type canvas_item;
render_mode unshaded;

#include "ppfx_common.gdshaderinc"

uniform sampler2D screen_tex : hint_screen_texture, filter_linear, repeat_disable;

group_uniforms screen;
/** CMYK = four process inks. Mono = one ink. Duotone = dark ink dots over a light ink. */
uniform int mode : hint_enum("CMYK", "Mono", "Duotone") = 0;
/** Distance between dot centres in pixels. */
uniform float dot_spacing : hint_range(2.0, 32.0, 0.1) = 7.0;
/** Screen angle in degrees. In CMYK mode, C/M/Y/K use this +15/+75/+0/+45. */
uniform float angle : hint_range(-90.0, 90.0, 1.0) = 0.0;
/** Dot size multiplier. Above 1 lets dots merge in the shadows like real print. */
uniform float dot_gain : hint_range(0.5, 1.6, 0.01) = 1.08;
/** Edge softness of each dot in pixels. */
uniform float dot_softness : hint_range(0.0, 3.0, 0.05) = 0.9;

group_uniforms inks;
/** Paper colour. */
uniform vec4 paper_color : source_color = vec4(0.98, 0.96, 0.90, 1.0);
/** Cyan ink (CMYK mode). */
uniform vec4 cyan_ink : source_color = vec4(0.0, 0.62, 0.89, 1.0);
/** Magenta ink (CMYK mode). */
uniform vec4 magenta_ink : source_color = vec4(0.90, 0.10, 0.52, 1.0);
/** Yellow ink (CMYK mode). */
uniform vec4 yellow_ink : source_color = vec4(1.0, 0.90, 0.05, 1.0);
/** Key / black ink (CMYK, Mono and the dark ink in Duotone). */
uniform vec4 key_ink : source_color = vec4(0.11, 0.10, 0.13, 1.0);
/** Light flat ink under the dots (Duotone mode). */
uniform vec4 duotone_ink : source_color = vec4(0.95, 0.55, 0.45, 1.0);
/** How much black is pulled out of CMY (under-colour removal). */
uniform float black_generation : hint_range(0.0, 1.0, 0.01) = 0.5;

group_uniforms tone;
/** Contrast applied before screening. */
uniform float contrast : hint_range(0.5, 2.5, 0.01) = 1.1;
/** Mono/Duotone: above 1 keeps mid-tones lighter (fewer, smaller dots). */
uniform float tone_gamma : hint_range(0.5, 3.0, 0.01) = 1.4;
/** Misregistration between ink plates in pixels (CMYK only). */
uniform float misregistration : hint_range(0.0, 4.0, 0.05) = 0.6;

group_uniforms output;
/** Blend between the original image (0) and the effect (1). */
uniform float amount : hint_range(0.0, 1.0, 0.01) = 1.0;
/** Sizes are given in 720p pixels and scale with the window height. */
uniform bool scale_with_resolution = true;
group_uniforms;

vec3 scene_at(vec2 px_screen, vec2 pixel_size) {
	vec3 c = texture(screen_tex, px_screen * pixel_size).rgb;
	return clamp((c - 0.5) * contrast + 0.5, 0.0, 1.0);
}

// Returns a vec3: xy = cell centre in screen pixels, z = distance from fragment to centre
// in screen pixels.
vec3 dot_cell(vec2 frag, float angle_deg, float spacing) {
	mat2 r = ppfx_rot(radians(angle_deg));
	mat2 ri = ppfx_rot(-radians(angle_deg));
	vec2 p = r * frag;
	vec2 cell = (floor(p / spacing) + 0.5) * spacing;
	vec2 centre = ri * cell;
	return vec3(centre, length(p - cell));
}

// Coverage of one ink at frag. value 0..1 = ink amount.
float dot_coverage(float value, float dist, float spacing, float soft) {
	// Area-correct: a dot of radius sqrt(v / PI) * spacing covers v of its cell.
	float radius = sqrt(clamp(value, 0.0, 1.0) / PPFX_PI) * spacing * dot_gain;
	return 1.0 - smoothstep(radius - soft * 0.5 - 0.001, radius + soft * 0.5, dist);
}

vec4 rgb_to_cmyk(vec3 c) {
	// Black first (under-colour removal), then solve how much of each actual ink
	// colour is needed, so custom inks still reproduce the scene's hues.
	float k = (1.0 - max(c.r, max(c.g, c.b))) * black_generation;
	vec3 lifted = clamp(c / max(1.0 - k, 0.001), 0.0, 1.0);
	vec3 p = paper_color.rgb;
	mat3 m = mat3(p * (1.0 - cyan_ink.rgb), p * (1.0 - magenta_ink.rgb), p * (1.0 - yellow_ink.rgb));
	vec3 cmy = inverse(m) * (p - lifted);
	return vec4(clamp(cmy, 0.0, 1.0), k);
}

void fragment() {
	float k = ppfx_px_scale(SCREEN_PIXEL_SIZE, scale_with_resolution);
	vec2 frag = FRAGCOORD.xy;
	float spacing = dot_spacing * k;
	float soft = dot_softness * k;
	vec3 original = texture(screen_tex, SCREEN_UV).rgb;
	vec3 col = paper_color.rgb;

	if (mode == 0) {
		float angles[4] = float[4](15.0, 75.0, 0.0, 45.0);
		vec2 offsets[4] = vec2[4](vec2(1.0, 0.3), vec2(-0.6, 0.8), vec2(0.0, -1.0), vec2(0.0));
		vec4 inks[4] = vec4[4](cyan_ink, magenta_ink, yellow_ink, key_ink);
		for (int i = 0; i < 4; i++) {
			vec2 f = frag + offsets[i] * misregistration * k;
			vec3 c = dot_cell(f, angle + angles[i], spacing);
			vec4 cmyk = rgb_to_cmyk(scene_at(c.xy, SCREEN_PIXEL_SIZE));
			float v = i == 0 ? cmyk.x : (i == 1 ? cmyk.y : (i == 2 ? cmyk.z : cmyk.w));
			float cov = dot_coverage(v, c.z, spacing, soft);
			// Inks multiply like transparent process inks on paper.
			col *= mix(vec3(1.0), inks[i].rgb, cov * inks[i].a);
		}
	} else {
		vec3 c = dot_cell(frag, angle + 45.0, spacing);
		float v = pow(1.0 - ppfx_luma(scene_at(c.xy, SCREEN_PIXEL_SIZE)), tone_gamma);
		float cov = dot_coverage(v, c.z, spacing, soft);
		if (mode == 2) {
			// Light flat ink where the scene is not near-white, dark dots on top.
			float base = smoothstep(0.02, 0.12, v);
			col = mix(col, col * duotone_ink.rgb, base * duotone_ink.a);
		}
		col = mix(col, key_ink.rgb, cov * key_ink.a);
	}
	COLOR = vec4(mix(original, col, amount), 1.0);
}
