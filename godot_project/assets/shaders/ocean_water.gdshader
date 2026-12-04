shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

// Lightweight ocean water ripple shader for GL Compatibility.
uniform vec4 deep_color : source_color = vec4(0.05, 0.19, 0.30, 1.0);
uniform vec4 shallow_color : source_color = vec4(0.11, 0.34, 0.44, 1.0);
uniform vec4 sun_highlight : source_color = vec4(1.0, 0.85, 0.64, 1.0);

void fragment() {
	vec3 world_pos = (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float w1 = sin(world_pos.x * 0.16 + TIME * 1.2) * cos(world_pos.z * 0.14 - TIME * 0.9);
	float w2 = sin((world_pos.x + world_pos.z) * 0.28 - TIME * 1.6);
	float wave = (w1 * 0.6 + w2 * 0.4);

	float fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 2.5);
	vec3 col = mix(deep_color.rgb, shallow_color.rgb, clamp(0.42 + wave * 0.18 + fresnel * 0.45, 0.0, 1.0));
	col += sun_highlight.rgb * smoothstep(0.65, 1.0, wave) * 0.08;

	ALBEDO = col;
	ROUGHNESS = clamp(0.18 - wave * 0.04, 0.10, 0.30);
	METALLIC = 0.08;
}
