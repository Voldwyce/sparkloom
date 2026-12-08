// Print & Paint FX - Paper Finish (screen effect)
// A finishing grade that makes any image sit on paper: fibre and tooth texture,
// warm paper tint in the highlights, ink fade, film-like grain, a soft vignette
// and optional page-edge burn. Stack it on top of any other effect in the pack
// (put a BackBufferCopy node between them), or use it on its own.
// Works in 2D and 3D, all renderers.
shader_type canvas_item;
render_mode unshaded;

#include "ppfx_common.gdshaderinc"

uniform sampler2D screen_tex : hint_screen_texture, filter_linear, repeat_disable;

group_uniforms paper;
/** Paper colour. Highlights are pulled toward it. */
uniform vec4 paper_color : source_color = vec4(0.96, 0.92, 0.83, 1.0);
/** How strongly the paper colour tints the image (multiply). */
uniform float paper_tint : hint_range(0.0, 1.0, 0.01) = 0.6;
/** Fibre and tooth texture strength. */
uniform float texture_strength : hint_range(0.0, 1.0, 0.01) = 0.5;
/** Size of the paper texture in pixels. */
uniform float texture_scale : hint_range(0.25, 4.0, 0.01) = 1.0;
/** Large, faint stains and uneven sizing in the paper. */
uniform float mottling : hint_range(0.0, 1.0, 0.01) = 0.3;

group_uniforms ink;
/** Lifts blacks like faded ink (0 = true black). */
uniform float ink_fade : hint_range(0.0, 1.0, 0.01) = 0.6;
/** Colour of the darkest ink after fading. */
uniform vec4 ink_color : source_color = vec4(0.12, 0.10, 0.12, 1.0);
/** Desaturates toward an aged print (0 = unchanged). */
uniform float age : hint_range(0.0, 1.0, 0.01) = 0.15;

group_uniforms finish;
/** Animated grain amount. */
uniform float grain : hint_range(0.0, 0.3, 0.005) = 0.04;
/** Grain refresh rate (0 = static grain). */
uniform float grain_fps : hint_range(0.0, 30.0, 1.0) = 12.0;
/** Corner darkening. */
uniform float vignette : hint_range(0.0, 1.0, 0.01) = 0.35;
/** Brown burn at the page edges. */
uniform float edge_burn : hint_range(0.0, 1.0, 0.01) = 0.2;

group_uniforms output;
/** Blend between the original image (0) and the effect (1). */
uniform float amount : hint_range(0.0, 1.0, 0.01) = 1.0;
/** Sizes are given in 720p pixels and scale with the window height. */
uniform bool scale_with_resolution = true;
group_uniforms;

void fragment() {
	float k = ppfx_px_scale(SCREEN_PIXEL_SIZE, scale_with_resolution);
	vec2 px = FRAGCOORD.xy / (k * texture_scale);
	vec3 original = texture(screen_tex, SCREEN_UV).rgb;
	vec3 col = original;

	// Ageing: slight desaturation and warm shift.
	col = mix(col, vec3(ppfx_luma(col)) * vec3(1.05, 1.0, 0.88), age);

	// Paper multiply, strongest in the highlights.
	col *= mix(vec3(1.0), paper_color.rgb, paper_tint);

	// Ink fade: blacks lift toward the ink colour instead of pure black.
	vec3 lifted = mix(ink_color.rgb, vec3(1.0), col);
	col = mix(col, lifted, ink_fade);

	// Paper fibres (two directions) and tooth.
	float fibre_a = ppfx_noise(px * vec2(1.4, 0.09));
	float fibre_b = ppfx_noise(px * vec2(0.11, 1.2) + 31.0);
	float tooth = ppfx_hash12(floor(px * 1.5));
	float tex = (fibre_a + fibre_b) * 0.5 * 0.7 + tooth * 0.3;
	col *= 1.0 - texture_strength * (tex - 0.5) * 0.14;

	// Mottling: big, soft blotches.
	float mot = ppfx_fbm(px * 0.003 + 4.0);
	col *= 1.0 - mottling * (mot - 0.4) * 0.12;

	// Grain.
	float gseed = ppfx_boil_seed(TIME, grain_fps);
	float g = ppfx_hash12(FRAGCOORD.xy + gseed * 37.0) - 0.5;
	col += g * grain;

	// Vignette and edge burn.
	vec2 d = SCREEN_UV - 0.5;
	float r = length(d * vec2(1.0, 0.85));
	col *= 1.0 - vignette * smoothstep(0.35, 0.85, r);
	float edge = max(abs(d.x), abs(d.y)) * 2.0;
	float burn = smoothstep(0.86, 1.0, edge + (ppfx_fbm(px * 0.02) - 0.5) * 0.08);
	col = mix(col, col * vec3(0.72, 0.55, 0.38), burn * edge_burn);

	COLOR = vec4(mix(original, clamp(col, 0.0, 1.0), amount), 1.0);
}
