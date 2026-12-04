shader_type sky;

// Lightweight coastal sky shader for GL Compatibility (integrated & mobile GPUs).
uniform vec4 sky_top_color : source_color = vec4(0.14, 0.22, 0.46, 1.0);
uniform vec4 sky_horizon_color : source_color = vec4(0.95, 0.58, 0.38, 1.0);
uniform vec4 ground_color : source_color = vec4(0.08, 0.16, 0.26, 1.0);
uniform vec4 sun_color : source_color = vec4(1.0, 0.86, 0.62, 1.0);
uniform float cloud_density : hint_range(0.0, 1.0) = 0.42;
uniform float night_factor : hint_range(0.0, 1.0) = 0.0;

float _h21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float _n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(_h21(i), _h21(i + vec2(1.0, 0.0)), f.x),
		mix(_h21(i + vec2(0.0, 1.0)), _h21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

void sky() {
	vec3 dir = normalize(EYEDIR);
	float up = clamp(dir.y, 0.0, 1.0);
	float down = clamp(-dir.y, 0.0, 1.0);

	vec3 sky_col = mix(sky_horizon_color.rgb, sky_top_color.rgb, pow(up, 0.48));
	sky_col = mix(sky_col, ground_color.rgb, pow(down, 0.4));

	// Drifting soft layered coastal clouds above horizon
	if (dir.y > 0.02 && cloud_density > 0.01) {
		vec2 uv = dir.xz / (dir.y + 0.18) * 1.45;
		float c1 = _n2(uv + vec2(TIME * 0.012, TIME * 0.004));
		float c2 = _n2(uv * 2.3 - vec2(TIME * 0.008, 0.0)) * 0.5;
		float cloud = smoothstep(0.68, 1.18, c1 + c2);
		float horizon_fade = smoothstep(0.02, 0.22, dir.y);
		vec3 cloud_tint = mix(sky_horizon_color.rgb * 1.15, vec3(1.0, 0.97, 0.92), 1.0 - night_factor * 0.72);
		sky_col = mix(sky_col, cloud_tint, cloud * horizon_fade * cloud_density * 0.65);
	}

	// Sun or moon glow from DirectionalLight3D LIGHT0
	if (LIGHT0_ENABLED) {
		float sun_dot = max(dot(dir, normalize(LIGHT0_DIRECTION)), 0.0);
		float halo = pow(sun_dot, 12.0) * 0.42 + pow(sun_dot, 90.0) * 0.55;
		float disk = smoothstep(0.9982, 0.9994, sun_dot) * 1.4;
		sky_col += sun_color.rgb * (halo + disk) * (1.0 - night_factor * 0.45);
	}

	// Subtle stars at twilight / 3:00 AM
	if (night_factor > 0.35 && dir.y > 0.06) {
		vec2 star_cell = floor(dir.xz / (dir.y + 0.35) * 95.0);
		float s = _h21(star_cell);
		float star_on = step(0.993, s) * smoothstep(0.06, 0.28, dir.y);
		sky_col += vec3(0.85, 0.90, 1.0) * star_on * (night_factor - 0.35) * 1.3;
	}

	COLOR = sky_col;
}
