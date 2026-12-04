extends Node

@onready var world_env: WorldEnvironment = get_node_or_null("../WorldEnvironment")
@onready var sun_light: DirectionalLight3D = get_node_or_null("../SunLight")


func _ready() -> void:
	GameState.environment_changed.connect(_apply_environment)
	GameState.settings_changed.connect(_apply_environment)
	_apply_environment()


func _apply_environment() -> void:
	var profile: Dictionary = GameState.get_atmosphere_profile()
	var tod: String = GameState.session.time_of_day
	var wx: String = GameState.session.weather

	if world_env and world_env.environment:
		var env: Environment = world_env.environment
		env.ambient_light_energy = float(profile["ambient_energy"])
		env.fog_enabled = GameState.settings.fog_enabled
		env.fog_light_color = profile["fog_color"]
		env.fog_density = float(profile["fog_density"])

		if env.sky and env.sky.sky_material is ShaderMaterial:
			var sm: ShaderMaterial = env.sky.sky_material
			sm.set_shader_parameter("sky_top_color", profile["sky_top"])
			sm.set_shader_parameter("sky_horizon_color", profile["sky_horizon"])
			sm.set_shader_parameter("ground_color", profile["ground_bottom"])
			sm.set_shader_parameter("sun_color", profile["sun_color"])
			var clouds := 0.28 if wx == "clear" else (0.72 if wx == "coastal_mist" else 0.90)
			sm.set_shader_parameter("cloud_density", clouds)
			var night := 1.0 if tod == "midnight_3am" else (0.55 if tod == "twilight" else (0.35 if tod == "dawn_530" else 0.0))
			sm.set_shader_parameter("night_factor", night)
		elif env.sky and env.sky.sky_material is ProceduralSkyMaterial:
			var sky_mat: ProceduralSkyMaterial = env.sky.sky_material
			sky_mat.sky_top_color = profile["sky_top"]
			sky_mat.sky_horizon_color = profile["sky_horizon"]
			sky_mat.ground_bottom_color = profile["ground_bottom"]
			sky_mat.ground_horizon_color = profile["ground_horizon"]

	if sun_light:
		sun_light.light_color = profile["sun_color"]
		sun_light.light_energy = float(profile["sun_energy"])
		sun_light.rotation_degrees = Vector3(
			float(profile["sun_pitch_deg"]),
			float(profile["sun_yaw_deg"]),
			0.0
		)
