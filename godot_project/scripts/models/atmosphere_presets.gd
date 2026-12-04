extends Resource

const TIME_ORDER: Array[String] = [
	"midnight_3am",
	"dawn_530",
	"morning",
	"golden_hour",
	"twilight",
]

const WEATHER_ORDER: Array[String] = [
	"clear",
	"coastal_mist",
	"light_rain",
	"foggy_gale",
]

const TIME_PRESETS := {
	"midnight_3am": {
		"label": "3:00 AM Stars",
		"sky_top": Color(0.03, 0.05, 0.12, 1.0),
		"sky_horizon": Color(0.08, 0.12, 0.22, 1.0),
		"ground_bottom": Color(0.02, 0.04, 0.08, 1.0),
		"ground_horizon": Color(0.06, 0.10, 0.18, 1.0),
		"ambient_energy": 0.35,
		"sun_color": Color(0.55, 0.68, 0.92, 1.0),
		"sun_energy": 0.35,
		"sun_pitch_deg": -25.0,
		"sun_yaw_deg": 35.0,
		"fog_color": Color(0.09, 0.13, 0.22, 1.0),
		"fog_density": 0.0055,
		"auto_headlights": true,
	},
	"dawn_530": {
		"label": "5:30 AM Dawn",
		"sky_top": Color(0.22, 0.24, 0.44, 1.0),
		"sky_horizon": Color(0.95, 0.62, 0.48, 1.0),
		"ground_bottom": Color(0.08, 0.14, 0.22, 1.0),
		"ground_horizon": Color(0.82, 0.55, 0.45, 1.0),
		"ambient_energy": 0.68,
		"sun_color": Color(1.0, 0.76, 0.60, 1.0),
		"sun_energy": 1.05,
		"sun_pitch_deg": -12.0,
		"sun_yaw_deg": 42.0,
		"fog_color": Color(0.86, 0.64, 0.58, 1.0),
		"fog_density": 0.0075,
		"auto_headlights": true,
	},
	"morning": {
		"label": "Bright Morning",
		"sky_top": Color(0.22, 0.52, 0.84, 1.0),
		"sky_horizon": Color(0.68, 0.84, 0.95, 1.0),
		"ground_bottom": Color(0.08, 0.22, 0.34, 1.0),
		"ground_horizon": Color(0.58, 0.76, 0.88, 1.0),
		"ambient_energy": 0.85,
		"sun_color": Color(1.0, 0.97, 0.90, 1.0),
		"sun_energy": 1.45,
		"sun_pitch_deg": -42.0,
		"sun_yaw_deg": 28.0,
		"fog_color": Color(0.70, 0.82, 0.92, 1.0),
		"fog_density": 0.0035,
		"auto_headlights": false,
	},
	"golden_hour": {
		"label": "Golden Hour",
		"sky_top": Color(0.14, 0.20, 0.42, 1.0),
		"sky_horizon": Color(0.94, 0.56, 0.36, 1.0),
		"ground_bottom": Color(0.07, 0.16, 0.26, 1.0),
		"ground_horizon": Color(0.76, 0.46, 0.36, 1.0),
		"ambient_energy": 0.85,
		"sun_color": Color(1.0, 0.84, 0.64, 1.0),
		"sun_energy": 1.50,
		"sun_pitch_deg": -36.0,
		"sun_yaw_deg": 42.0,
		"fog_color": Color(0.84, 0.60, 0.50, 1.0),
		"fog_density": 0.0045,
		"auto_headlights": false,
	},
	"twilight": {
		"label": "Twilight",
		"sky_top": Color(0.09, 0.10, 0.24, 1.0),
		"sky_horizon": Color(0.52, 0.32, 0.46, 1.0),
		"ground_bottom": Color(0.04, 0.08, 0.14, 1.0),
		"ground_horizon": Color(0.38, 0.26, 0.38, 1.0),
		"ambient_energy": 0.55,
		"sun_color": Color(0.82, 0.62, 0.78, 1.0),
		"sun_energy": 0.65,
		"sun_pitch_deg": -16.0,
		"sun_yaw_deg": 32.0,
		"fog_color": Color(0.36, 0.30, 0.42, 1.0),
		"fog_density": 0.0060,
		"auto_headlights": true,
	},
}

const WEATHER_PRESETS := {
	"clear": {
		"label": "Clear",
		"fog_multiplier": 0.16,
		"fog_tint": Color(1.0, 1.0, 1.0, 1.0),
		"tint_blend": 0.0,
		"sun_energy_mult": 1.05,
		"ambient_mult": 1.05,
		"force_headlights": false,
	},
	"coastal_mist": {
		"label": "Coastal Mist",
		"fog_multiplier": 1.85,
		"fog_tint": Color(0.72, 0.78, 0.82, 1.0),
		"tint_blend": 0.45,
		"sun_energy_mult": 0.85,
		"ambient_mult": 0.95,
		"force_headlights": true,
	},
	"light_rain": {
		"label": "Light Rain",
		"fog_multiplier": 2.20,
		"fog_tint": Color(0.45, 0.52, 0.60, 1.0),
		"tint_blend": 0.65,
		"sun_energy_mult": 0.65,
		"ambient_mult": 0.85,
		"force_headlights": true,
	},
	"foggy_gale": {
		"label": "Foggy Gale",
		"fog_multiplier": 3.40,
		"fog_tint": Color(0.66, 0.70, 0.75, 1.0),
		"tint_blend": 0.80,
		"sun_energy_mult": 0.45,
		"ambient_mult": 0.80,
		"force_headlights": true,
	},
}


static func get_time_label(time_id: String) -> String:
	var preset: Dictionary = TIME_PRESETS.get(time_id, TIME_PRESETS["golden_hour"])
	return str(preset["label"])


static func get_weather_label(weather_id: String) -> String:
	var preset: Dictionary = WEATHER_PRESETS.get(weather_id, WEATHER_PRESETS["clear"])
	return str(preset["label"])


static func get_combined_profile(time_id: String, weather_id: String) -> Dictionary:
	var t: Dictionary = TIME_PRESETS.get(time_id, TIME_PRESETS["golden_hour"])
	var w: Dictionary = WEATHER_PRESETS.get(weather_id, WEATHER_PRESETS["clear"])

	var tint_blend: float = float(w["tint_blend"])
	var fog_tint: Color = w["fog_tint"]
	var sky_top: Color = (t["sky_top"] as Color).lerp(fog_tint * 0.75, tint_blend * 0.55)
	var sky_horizon: Color = (t["sky_horizon"] as Color).lerp(fog_tint, tint_blend * 0.65)
	var ground_horizon: Color = (t["ground_horizon"] as Color).lerp(fog_tint, tint_blend * 0.65)
	var fog_color: Color = (t["fog_color"] as Color).lerp(fog_tint, tint_blend)

	return {
		"time_id": time_id if TIME_PRESETS.has(time_id) else "golden_hour",
		"weather_id": weather_id if WEATHER_PRESETS.has(weather_id) else "clear",
		"time_label": str(t["label"]),
		"weather_label": str(w["label"]),
		"sky_top": sky_top,
		"sky_horizon": sky_horizon,
		"ground_bottom": t["ground_bottom"],
		"ground_horizon": ground_horizon,
		"ambient_energy": float(t["ambient_energy"]) * float(w["ambient_mult"]),
		"sun_color": t["sun_color"],
		"sun_energy": float(t["sun_energy"]) * float(w["sun_energy_mult"]),
		"sun_pitch_deg": float(t["sun_pitch_deg"]),
		"sun_yaw_deg": float(t["sun_yaw_deg"]),
		"fog_color": fog_color,
		"fog_density": float(t["fog_density"]) * float(w["fog_multiplier"]),
		"auto_headlights": bool(t["auto_headlights"]) or bool(w["force_headlights"]),
	}
