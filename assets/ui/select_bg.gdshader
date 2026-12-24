shader_type canvas_item;

// Select-screen backdrop: a slow arena haze. Warm glow behind the fighter preview,
// faint gold stripes drifting up-left, fine scanlines for the arcade-cabinet feel,
// and a vignette pulling the eye to the centre. Purely decorative.
void fragment() {
	vec2 uv = UV;
	// Base: deep blue-charcoal, slightly lighter toward the top.
	vec3 col = mix(vec3(0.028, 0.032, 0.052), vec3(0.058, 0.064, 0.095), uv.y);
	// Warm spotlight glow behind the preview (centre-right of the screen).
	vec2 g = (uv - vec2(0.56, 0.42)) * vec2(1.45, 1.0);
	col += vec3(0.16, 0.12, 0.05) * exp(-dot(g, g) * 5.5);
	// Cool rim glow on the opposite side, very faint.
	vec2 c = (uv - vec2(0.12, 0.75)) * vec2(1.4, 1.0);
	col += vec3(0.02, 0.05, 0.09) * exp(-dot(c, c) * 4.0);
	// Drifting diagonal stripes, barely there.
	float s = sin((uv.x * 1.15 + uv.y * 0.85) * 42.0 - TIME * 0.35);
	col += vec3(0.95, 0.78, 0.25) * smoothstep(0.90, 1.0, s) * 0.016;
	// Fine scanlines.
	col *= 1.0 - 0.045 * step(0.5, fract(uv.y * 540.0));
	// Vignette.
	float v = smoothstep(1.30, 0.40, length((uv - 0.5) * vec2(1.75, 1.05)));
	col *= 0.52 + 0.48 * v;
	COLOR = vec4(col, 1.0);
}