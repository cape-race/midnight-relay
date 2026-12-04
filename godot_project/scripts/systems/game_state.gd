extends Node

signal settings_changed
signal environment_changed
signal session_changed

const SettingsModel = preload("res://scripts/models/game_settings_data.gd")
const AtmospherePresets = preload("res://scripts/models/atmosphere_presets.gd")
const SessionModel = preload("res://scripts/models/drive_session_data.gd")

const APP_VERSION := "v1.0.0-beta.1"
const FEEDBACK_URL := "https://github.com/cape-race/midnight-relay/issues/new"
const MAPS_PATH := "res://data/maps.json"
const OUTINGS_PATH := "res://data/drives/outings.json"
const SCRAPBOOK_PATH := "res://data/scrapbook/items.json"

var settings = SettingsModel.new()
var session = SessionModel.new()

var maps: Array = []
var outings: Array = []
var scrapbook: Array = []


func _ready() -> void:
	if get_tree() != null:
		get_tree().quit_on_go_back = false
	maps = _load_json_array(MAPS_PATH)
	outings = _load_json_array(OUTINGS_PATH)
	scrapbook = _load_json_array(SCRAPBOOK_PATH)

	settings.load_from_config()

	session.map_id = "pacific_bay"
	session.outing_id = "pacific_bay_free_roam"
	session.outing_title = "Pacific Bay Coastal Cruise"
	session.time_of_day = settings.time_of_day
	session.weather = settings.weather
	session.uses_comfort_meter = false
	session.comfort_score = 100.0

	if not outings.is_empty():
		var first_outing: Dictionary = outings[0]
		session.outing_id = str(first_outing.get("id", "pacific_bay_free_roam"))
		session.outing_title = str(first_outing.get("title", "Pacific Bay Coastal Cruise"))
		session.map_id = str(first_outing.get("district_id", "pacific_bay"))
		session.uses_comfort_meter = bool(first_outing.get("uses_comfort_meter", false))


func is_map_bundle_available(_map_id: String) -> bool:
	return true


func get_build_tier_label() -> String:
	return "Pacific Bay Streamlined Build"


func get_safe_insets(vp_size: Vector2) -> Dictionary:
	var out := {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}
	if DisplayServer.get_name() == "headless":
		return out
	var win_sz: Vector2i = DisplayServer.window_get_size()
	if win_sz.x <= 0 or win_sz.y <= 0 or vp_size.x <= 0.0 or vp_size.y <= 0.0:
		return out
	var safe: Rect2i = DisplayServer.get_display_safe_area()
	if safe.size.x <= 0 or safe.size.y <= 0:
		return out
	var sx: float = vp_size.x / float(win_sz.x)
	var sy: float = vp_size.y / float(win_sz.y)
	out["left"] = clampf(float(safe.position.x) * sx, 0.0, 72.0)
	out["top"] = clampf(float(safe.position.y) * sy, 0.0, 72.0)
	out["right"] = clampf(float(win_sz.x - (safe.position.x + safe.size.x)) * sx, 0.0, 72.0)
	out["bottom"] = clampf(float(win_sz.y - (safe.position.y + safe.size.y)) * sy, 0.0, 72.0)
	return out


func _load_json_array(path: String) -> Array:
	if not FileAccess.file_exists(path):
		push_warning("Missing catalog JSON: " + path)
		return []
	var text := FileAccess.get_file_as_string(path)
	var parsed = JSON.parse_string(text)
	if parsed is Array:
		return parsed
	push_warning("Invalid JSON array in: " + path)
	return []


func apply_and_save_settings() -> void:
	settings.save_to_config()
	settings_changed.emit()


func set_handling_preset(preset_id: String) -> void:
	if preset_id != "smooth_cruise" and preset_id != "classic_arcade":
		preset_id = "smooth_cruise"
	settings.handling_preset = preset_id
	settings.save_to_config()
	settings_changed.emit()


func set_environment(time_id: String, weather_id: String) -> void:
	session.time_of_day = time_id
	session.weather = weather_id
	settings.time_of_day = time_id
	settings.weather = weather_id
	settings.save_to_config()
	environment_changed.emit()


func select_outing(outing_id: String) -> void:
	for entry in outings:
		if str(entry.get("id", "")) == outing_id:
			session.outing_id = outing_id
			session.outing_title = str(entry.get("title", "Free-Roam Cruise"))
			session.map_id = str(entry.get("district_id", "coastal_test"))
			session.time_of_day = str(entry.get("time_of_day", settings.time_of_day))
			session.weather = str(entry.get("weather", settings.weather))
			session.uses_comfort_meter = bool(entry.get("uses_comfort_meter", false))
			session.comfort_score = 100.0
			session_changed.emit()
			environment_changed.emit()
			return


func select_map(map_id: String) -> void:
	var entry: Dictionary = get_map_by_id(map_id)
	if entry.is_empty() or not bool(entry.get("unlocked", false)) or not is_map_bundle_available(map_id):
		return

	session.map_id = map_id
	var current_outing: Dictionary = get_outing_by_id(session.outing_id)
	if str(current_outing.get("district_id", "")) != map_id:
		for o in outings:
			if str(o.get("district_id", "")) == map_id:
				session.outing_id = str(o.get("id", ""))
				session.outing_title = str(o.get("title", "Free-Roam Cruise"))
				session.uses_comfort_meter = bool(o.get("uses_comfort_meter", false))
				session.comfort_score = 100.0
				break

	session_changed.emit()


func get_outing_by_id(outing_id: String) -> Dictionary:
	for entry in outings:
		if str(entry.get("id", "")) == outing_id:
			return entry
	return {}


func get_map_by_id(map_id: String) -> Dictionary:
	for entry in maps:
		if str(entry.get("id", "")) == map_id:
			return entry
	return {}


func start_drive(outing_id: String = "") -> void:
	get_tree().paused = false
	if outing_id != "":
		select_outing(outing_id)
	if not is_map_bundle_available(session.map_id):
		session.map_id = "pacific_bay"
	var map_entry: Dictionary = get_map_by_id(session.map_id)
	var scene_path: String = str(map_entry.get("scene_path", "res://scenes/main/test_drive.tscn"))
	get_tree().change_scene_to_file(scene_path)


func return_to_main_menu() -> void:
	get_tree().paused = false
	get_tree().change_scene_to_file("res://scenes/main/main_menu.tscn")


func get_atmosphere_profile() -> Dictionary:
	return AtmospherePresets.get_combined_profile(session.time_of_day, session.weather)
