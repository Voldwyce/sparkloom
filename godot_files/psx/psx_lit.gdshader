// Sparkloom · material PSX para Godot 4
// Temblor de vértices, texturas afines (deformación típica de PS1), filtrado nearest,
// iluminación por vértice y reducción de color con dithering.
shader_type spatial;
render_mode diffuse_lambert, specular_disabled, vertex_lighting;

uniform sampler2D albedo_tex : source_color, filter_nearest, repeat_enable;
uniform vec4 tint : source_color = vec4(1.0);
uniform float snap_resolution = 120.0; // menos = más temblor (PS1 ~ 120-240)
uniform bool affine_mapping = true;
uniform float affine_strength : hint_range(0.0, 1.0) = 1.0;
uniform float color_levels = 32.0;      // 32 = 5 bits por canal, como la PS1
uniform bool dithering = true;

varying vec3 affine_uvw;

const float BAYER[16] = float[16](0.0, 8.0, 2.0, 10.0, 12.0, 4.0, 14.0, 6.0,
                                  3.0, 11.0, 1.0, 9.0, 15.0, 7.0, 13.0, 5.0);

void vertex() {
	vec4 clip = PROJECTION_MATRIX * MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
	vec2 grid = vec2(snap_resolution * VIEWPORT_SIZE.x / VIEWPORT_SIZE.y, snap_resolution);
	vec3 ndc = clip.xyz / clip.w;
	ndc.xy = floor(ndc.xy * grid * 0.5 + 0.5) / (grid * 0.5);
	POSITION = vec4(ndc * clip.w, clip.w);
	affine_uvw = vec3(UV * clip.w, clip.w);
}

void fragment() {
	vec2 uv_affine = affine_uvw.xy / affine_uvw.z;
	vec2 uv = affine_mapping ? mix(UV, uv_affine, affine_strength) : UV;
	vec4 tex = texture(albedo_tex, uv) * tint;
	vec3 c = tex.rgb;
	if (dithering) {
		ivec2 p = ivec2(FRAGCOORD.xy) % 4;
		float d = (BAYER[p.y * 4 + p.x] / 16.0 - 0.5) / color_levels;
		c += d;
	}
	ALBEDO = floor(c * color_levels + 0.5) / color_levels;
	ALPHA_SCISSOR_THRESHOLD = 0.5;
	ALPHA = tex.a;
}
