extends Resource

@export var handling_preset: String = "smooth_cruise"
@export var steering_method: String = "buttons_and_slider"
@export var steering_sensitivity: float = 1.0
@export var default_auto_gas: bool = false
@export var camera_mode: int = 0

@export var time_of_day: String = "golden_hour"
@export var weather: String = "clear"

@export var master_volume: float = 0.85
@export var ambient_volume: float = 0.80
@export var radio_volume: float = 0.70
@export var bg_music_enabled: bool = false
@export var radio_station_idx: int = 0
@export var exhaust_pop_mode: String = "sport"  # "stock", "sport", "race"
@export var spotify_aux_mode: bool = false
@export var hidden_atc_enabled: bool = false

@export var show_touch_slider: bool = false
@export var mobile_controls_mode: String = "auto"  # "auto", "on", "off"
@export var fog_enabled: bool = true


func _init() -> void:
	show_touch_slider = OS.has_feature("mobile") or OS.has_feature("android") or OS.has_feature("ios") or OS.has_feature("web_android") or OS.has_feature("web_ios")


func is_mobile_hud_active() -> bool:
	if mobile_controls_mode == "on":
		return true
	if mobile_controls_mode == "off":
		return false
	return OS.has_feature("mobile") or OS.has_feature("android") or OS.has_feature("ios") or OS.has_feature("web_android") or OS.has_feature("web_ios")


func save_to_config(path: String = "user://settings.cfg") -> Error:
	var cfg := ConfigFile.new()

	cfg.set_value("controls", "handling_preset", handling_preset)
	cfg.set_value("controls", "steering_method", steering_method)
	cfg.set_value("controls", "steering_sensitivity", clamp(steering_sensitivity, 0.5, 1.5))
	cfg.set_value("controls", "default_auto_gas", default_auto_gas)
	cfg.set_value("controls", "camera_mode", clampi(camera_mode, 0, 3))

	cfg.set_value("atmosphere", "time_of_day", time_of_day)
	cfg.set_value("atmosphere", "weather", weather)

	cfg.set_value("audio", "master_volume", clamp(master_volume, 0.0, 1.0))
	cfg.set_value("audio", "ambient_volume", clamp(ambient_volume, 0.0, 1.0))
	cfg.set_value("audio", "radio_volume", clamp(radio_volume, 0.0, 1.0))
	cfg.set_value("audio", "bg_music_enabled", bg_music_enabled)
	cfg.set_value("audio", "radio_station_idx", maxi(radio_station_idx, 0))
	cfg.set_value("audio", "exhaust_pop_mode", exhaust_pop_mode)
	cfg.set_value("audio", "spotify_aux_mode", spotify_aux_mode)
	cfg.set_value("audio", "hidden_atc_enabled", hidden_atc_enabled)

	cfg.set_value("graphics", "show_touch_slider", show_touch_slider)
	cfg.set_value("controls", "mobile_controls_mode", mobile_controls_mode)
	cfg.set_value("graphics", "fog_enabled", fog_enabled)

	return cfg.save(path)


func load_from_config(path: String = "user://settings.cfg") -> Error:
	var cfg := ConfigFile.new()
	var err: Error = cfg.load(path)
	if err != OK:
		return err

	handling_preset = str(cfg.get_value("controls", "handling_preset", handling_preset))
	if handling_preset != "smooth_cruise" and handling_preset != "classic_arcade":
		handling_preset = "smooth_cruise"

	steering_method = str(cfg.get_value("controls", "steering_method", steering_method))
	steering_sensitivity = clamp(float(cfg.get_value("controls", "steering_sensitivity", steering_sensitivity)), 0.5, 1.5)
	default_auto_gas = bool(cfg.get_value("controls", "default_auto_gas", default_auto_gas))
	camera_mode = clampi(int(cfg.get_value("controls", "camera_mode", camera_mode)), 0, 3)

	time_of_day = str(cfg.get_value("atmosphere", "time_of_day", time_of_day))
	weather = str(cfg.get_value("atmosphere", "weather", weather))

	master_volume = clamp(float(cfg.get_value("audio", "master_volume", master_volume)), 0.0, 1.0)
	ambient_volume = clamp(float(cfg.get_value("audio", "ambient_volume", ambient_volume)), 0.0, 1.0)
	radio_volume = clamp(float(cfg.get_value("audio", "radio_volume", radio_volume)), 0.0, 1.0)
	bg_music_enabled = bool(cfg.get_value("audio", "bg_music_enabled", bg_music_enabled))
	radio_station_idx = maxi(int(cfg.get_value("audio", "radio_station_idx", radio_station_idx)), 0)
	exhaust_pop_mode = str(cfg.get_value("audio", "exhaust_pop_mode", exhaust_pop_mode))
	if exhaust_pop_mode not in ["stock", "sport", "race"]:
		exhaust_pop_mode = "sport"
	spotify_aux_mode = bool(cfg.get_value("audio", "spotify_aux_mode", spotify_aux_mode))
	hidden_atc_enabled = bool(cfg.get_value("audio", "hidden_atc_enabled", hidden_atc_enabled))

	show_touch_slider = bool(cfg.get_value("graphics", "show_touch_slider", show_touch_slider))
	mobile_controls_mode = str(cfg.get_value("controls", "mobile_controls_mode", mobile_controls_mode))
	if mobile_controls_mode not in ["auto", "on", "off"]:
		mobile_controls_mode = "auto"
	fog_enabled = bool(cfg.get_value("graphics", "fog_enabled", fog_enabled))

	return OK
