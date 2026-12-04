shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx, depth_draw_never;

// Original asphalt + procedural lane marking shader for Midnight Relay.
// UV.x = meters traveled along road; UV.y = 0..1 across road width.
uniform vec4 asphalt_tint : source_color = vec4(0.17, 0.18, 0.21, 1.0);
uniform float lane_count : hint_range(2.0, 4.0) = 2.0;
uniform float markings_enabled : hint_range(0.0, 1.0) = 1.0;
uniform float wetness : hint_range(0.0, 1.0) = 0.0;

float _hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float _noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = _hash21(i);
	float b = _hash21(i + vec2(1.0, 0.0));
	float c = _hash21(i + vec2(0.0, 1.0));
	float d = _hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

void fragment() {
	vec3 world_pos = (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float fine = _noise(world_pos.xz * 2.2) * 0.08;
	float macro = _noise(world_pos.xz * 0.14) * 0.05;
	vec3 col = asphalt_tint.rgb * (0.92 + fine + macro);
	col = mix(col, col * 0.62, wetness * 0.72);

	float rough = mix(0.90, 0.22, wetness * 0.85) + (fine - 0.04) * 0.3;

	if (markings_enabled > 0.5) {
		float uy = UV.y;
		// Edge white stripes
		float edge_l = 1.0 - smoothstep(0.010, 0.018, abs(uy - 0.05));
		float edge_r = 1.0 - smoothstep(0.010, 0.018, abs(uy - 0.95));
		float edge_mask = clamp(edge_l + edge_r, 0.0, 1.0);

		// Double yellow centerline at 0.482 and 0.518
		float yl = 1.0 - smoothstep(0.008, 0.014, abs(uy - 0.482));
		float yr = 1.0 - smoothstep(0.008, 0.014, abs(uy - 0.518));
		float center_mask = clamp(yl + yr, 0.0, 1.0);

		// Dashed white dividers at 0.265 and 0.735 on 4-lane boulevards
		float dash_mask = 0.0;
		if (lane_count > 3.0) {
			float dl = 1.0 - smoothstep(0.007, 0.013, abs(uy - 0.265));
			float dr = 1.0 - smoothstep(0.007, 0.013, abs(uy - 0.735));
			float dash_on = step(fract(UV.x / 9.0), 0.36);
			dash_mask = clamp(dl + dr, 0.0, 1.0) * dash_on;
		}

		vec3 white_paint = vec3(0.88, 0.89, 0.86);
		vec3 yellow_paint = vec3(0.92, 0.72, 0.16);
		col = mix(col, white_paint, edge_mask * 0.88);
		col = mix(col, white_paint, dash_mask * 0.82);
		col = mix(col, yellow_paint, center_mask * 0.92);
		rough = mix(rough, 0.65, max(center_mask, max(edge_mask, dash_mask)) * 0.5);
	}

	ALBEDO = col;
	ROUGHNESS = clamp(rough, 0.14, 0.98);
	METALLIC = 0.0;
}
