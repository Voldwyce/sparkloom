// Print & Paint FX - Ink Hull Outline (3D material, use as Next Pass)
// Classic inverted-hull outline with a constant on-screen pen width, optional
// width variation (thick-thin "brush" lines) and hand-drawn boil.
// Setup: on your mesh's material, set Next Pass to a ShaderMaterial using this shader.
// Hard-edged meshes (cubes, low-poly) can show gaps at corners because their
// normals are split: raise Corner Fix to push vertices out from the object centre instead.
// Works in Forward+, Mobile and Compatibility.
shader_type spatial;
render_mode unshaded, cull_front, shadows_disabled, depth_draw_opaque;

#include "ppfx_common.gdshaderinc"

/** Outline colour. */
uniform vec4 outline_color : source_color = vec4(0.07, 0.06, 0.08, 1.0);
/** Line width in screen pixels (at 720p when Scale With Resolution is on). */
uniform float outline_width : hint_range(0.0, 12.0, 0.05) = 3.0;
/** 0 = use vertex normals, 1 = push out from the object centre. Fixes gaps on cubes. */
uniform float corner_fix : hint_range(0.0, 1.0, 0.01) = 0.0;
/** Thick-thin variation along the line, like a brush pen. 0 = uniform. */
uniform float width_variation : hint_range(0.0, 1.0, 0.01) = 0.35;
/** Size of the thick-thin pattern in object units. Smaller = faster variation. */
uniform float variation_scale : hint_range(0.05, 10.0, 0.01) = 1.5;
/** Redraws per second for hand-drawn boil (0 = static). */
uniform float boil_fps : hint_range(0.0, 24.0, 1.0) = 0.0;
/** Thinner lines far from the camera (0 = constant screen width). */
uniform float distance_fade : hint_range(0.0, 1.0, 0.01) = 0.3;
/** Width is authored at 720p and scales with the viewport height. */
uniform bool scale_with_resolution = true;

void vertex() {
	vec3 dir = normalize(mix(NORMAL, normalize(VERTEX + vec3(1e-5)), corner_fix));
	vec4 clip = PROJECTION_MATRIX * MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	vec3 view_dir = mat3(MODELVIEW_MATRIX) * dir;
	// Direction in pixel space (so the width is the same horizontally and vertically).
	vec2 screen_dir = (PROJECTION_MATRIX * vec4(view_dir, 0.0)).xy * VIEWPORT_SIZE;
	float len = length(screen_dir);
	screen_dir = len > 1e-5 ? screen_dir / len : vec2(0.0);

	float seed = ppfx_boil_seed(TIME, boil_fps);
	float n = ppfx_noise(VERTEX.xy / variation_scale + VERTEX.z * 1.7 / variation_scale + seed * 3.3);
	float width = outline_width * (1.0 - width_variation + width_variation * 2.0 * n);
	float k = scale_with_resolution ? VIEWPORT_SIZE.y / 720.0 : 1.0;
	// Optional distance thinning: lines lose up to half their width far away.
	float fade = mix(1.0, clamp(4.0 / max(clip.w, 0.001), 0.5, 1.0), distance_fade);

	clip.xy += screen_dir * width * k * fade * 2.0 / VIEWPORT_SIZE * clip.w;
	POSITION = clip;
}

void fragment() {
	ALBEDO = outline_color.rgb;
}
