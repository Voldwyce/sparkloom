// ppfx_hash12 and ppfx_hash22 are from "Hash without Sine" by David Hoskins
// (https://www.shadertoy.com/view/4djSRW), MIT License, Copyright (c) 2014 David Hoskins.
// The full notice is in LICENSE (free sampler) or LICENSE.txt Appendix B (full pack).

// Print & Paint FX - shared helpers.
// Included by every shader in the pack. Pure math, no textures, so it runs
// the same in Forward+, Mobile and Compatibility (GLES3 / WebGL2).

#define PPFX_PI 3.14159265359

// Rec. 709 luminance.
float ppfx_luma(vec3 c) {
	return dot(c, vec3(0.2126, 0.7152, 0.0722));
}

// Cheap 2D -> 1D hash in [0, 1).
float ppfx_hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

// 2D -> 2D hash in [0, 1).
vec2 ppfx_hash22(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.xx + p3.yz) * p3.zy);
}

// Smooth value noise in [0, 1).
float ppfx_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = ppfx_hash12(i);
	float b = ppfx_hash12(i + vec2(1.0, 0.0));
	float c = ppfx_hash12(i + vec2(0.0, 1.0));
	float d = ppfx_hash12(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// Three octaves of value noise in [0, 1).
float ppfx_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.5;
	for (int i = 0; i < 3; i++) {
		v += a * ppfx_noise(p);
		p = p * 2.03 + vec2(17.1, 9.2);
		a *= 0.5;
	}
	return v / 0.875;
}

// 2x2 rotation matrix (radians).
mat2 ppfx_rot(float a) {
	float s = sin(a);
	float c = cos(a);
	return mat2(vec2(c, s), vec2(-s, c));
}

// Ordered (Bayer) dither threshold for an 8x8 matrix, in [0, 1).
float ppfx_bayer2(vec2 a) {
	a = floor(a);
	return fract(a.x / 2.0 + a.y * a.y * 0.75);
}
float ppfx_bayer4(vec2 a) {
	return ppfx_bayer2(0.5 * a) * 0.25 + ppfx_bayer2(a);
}
float ppfx_bayer8(vec2 a) {
	return ppfx_bayer4(0.5 * a) * 0.25 + ppfx_bayer2(a);
}

// Hand-drawn "line boil": a random offset that changes `fps` times per second.
// Returns a stable seed per step so effects jitter like redrawn animation frames.
float ppfx_boil_seed(float time, float fps) {
	return fps > 0.0 ? floor(time * fps) : 0.0;
}

// Pixel size multiplier. With `scale` on, sizes are authored in 720p pixels and
// grow with the viewport height so a look matches at 1080p, 1440p and 4K.
float ppfx_px_scale(vec2 screen_pixel_size, bool scale) {
	return scale ? max((1.0 / screen_pixel_size.y) / 720.0, 0.25) : 1.0;
}

// Saturation adjust (0 = grey, 1 = unchanged, >1 = boosted).
vec3 ppfx_saturate(vec3 c, float s) {
	return mix(vec3(ppfx_luma(c)), c, s);
}
