// Sparkloom · post-proceso PSX (pantalla completa)
// Uso: CanvasLayer > ColorRect (Full Rect, Mouse Filter = Ignore) con un ShaderMaterial de este shader.
shader_type canvas_item;

uniform sampler2D screen_tex : hint_screen_texture, filter_nearest;
uniform float target_height = 240.0;   // resolución vertical simulada (PS1: 240)
uniform float color_levels = 32.0;
uniform bool dithering = true;

const float BAYER[16] = float[16](0.0, 8.0, 2.0, 10.0, 12.0, 4.0, 14.0, 6.0,
                                  3.0, 11.0, 1.0, 9.0, 15.0, 7.0, 13.0, 5.0);

void fragment() {
	vec2 res = vec2(target_height * SCREEN_PIXEL_SIZE.y / SCREEN_PIXEL_SIZE.x, target_height);
	vec2 uv = (floor(SCREEN_UV * res) + 0.5) / res;
	vec3 c = texture(screen_tex, uv).rgb;
	if (dithering) {
		ivec2 p = ivec2(floor(SCREEN_UV * res)) % 4;
		c += (BAYER[p.y * 4 + p.x] / 16.0 - 0.5) / color_levels;
	}
	COLOR = vec4(floor(c * color_levels + 0.5) / color_levels, 1.0);
}
