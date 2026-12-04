extends Control

signal closed

const AtmospherePresets = preload("res://scripts/models/atmosphere_presets.gd")

const HANDLING_IDS := ["smooth_cruise", "classic_arcade"]
const METHOD_IDS := ["buttons_and_slider", "drag_slider", "tilt"]
const MOBILE_HUD_IDS := ["auto", "on", "off"]
const EXHAUST_MODE_IDS := ["stock", "sport", "race"]

@onready var tabs: TabContainer = $Center/Card/Margin/VBox/Tabs
@onready var close_btn: Button = $Center/Card/Margin/VBox/Header/CloseBtn

@onready var handling_opt: OptionButton = $Center/Card/Margin/VBox/Tabs/Controls/HandlingRow/HandlingOption
@onready var method_opt: OptionButton = $Center/Card/Margin/VBox/Tabs/Controls/MethodRow/MethodOption
@onready var sens_slider: HSlider = $Center/Card/Margin/VBox/Tabs/Controls/SensRow/SensSlider
@onready var sens_value: Label = $Center/Card/Margin/VBox/Tabs/Controls/SensRow/SensValue
@onready var cam_opt: OptionButton = $Center/Card/Margin/VBox/Tabs/Controls/CamRow/CamOption
@onready var autogas_check: CheckButton = $Center/Card/Margin/VBox/Tabs/Controls/AutoGasCheck
@onready var slider_check: CheckButton = $Center/Card/Margin/VBox/Tabs/Controls/ShowSliderCheck
@onready var mobile_hud_opt: OptionButton = get_node_or_null("Center/Card/Margin/VBox/Tabs/Controls/MobileHudRow/MobileHudOption")

@onready var time_opt: OptionButton = $Center/Card/Margin/VBox/Tabs/Atmosphere/TimeRow/TimeOption
@onready var weather_opt: OptionButton = $Center/Card/Margin/VBox/Tabs/Atmosphere/WeatherRow/WeatherOption
@onready var fog_check: CheckButton = $Center/Card/Margin/VBox/Tabs/Atmosphere/FogCheck

@onready var master_slider: HSlider = $Center/Card/Margin/VBox/Tabs/Audio/MasterRow/MasterSlider
@onready var master_value: Label = $Center/Card/Margin/VBox/Tabs/Audio/MasterRow/MasterValue
@onready var ambient_slider: HSlider = $Center/Card/Margin/VBox/Tabs/Audio/AmbientRow/AmbientSlider
@onready var ambient_value: Label = $Center/Card/Margin/VBox/Tabs/Audio/AmbientRow/AmbientValue
@onready var bg_music_check: CheckButton = get_node_or_null("Center/Card/Margin/VBox/Tabs/Audio/BgMusicCheck")
@onready var radio_slider: HSlider = $Center/Card/Margin/VBox/Tabs/Audio/RadioRow/RadioSlider
@onready var radio_value: Label = $Center/Card/Margin/VBox/Tabs/Audio/RadioRow/RadioValue
@onready var spotify_check: CheckButton = $Center/Card/Margin/VBox/Tabs/Audio/SpotifyCheck
@onready var exhaust_opt: OptionButton = get_node_or_null("Center/Card/Margin/VBox/Tabs/Audio/ExhaustRow/ExhaustOption")
@onready var atc_check: CheckButton = $Center/Card/Margin/VBox/Tabs/Audio/AtcCheck

var _syncing: bool = false


func _ready() -> void:
	tabs.set_tab_title(0, "Controls")
	tabs.set_tab_title(1, "Map & Atmosphere")
	tabs.set_tab_title(2, "Audio & Radio")

	_populate_options()
	_connect_signals()
	refresh_from_state()


func _populate_options() -> void:
	handling_opt.clear()
	handling_opt.add_item("Smooth Cruise (Default)", 0)
	handling_opt.add_item("Classic Arcade", 1)

	method_opt.clear()
	method_opt.add_item("Buttons + Drag Slider", 0)
	method_opt.add_item("Drag Slider Only (Mobile)", 1)
	method_opt.add_item("Tilt / Gyro (Mobile)", 2)

	if mobile_hud_opt != null:
		mobile_hud_opt.clear()
		mobile_hud_opt.add_item("Auto (Phone / Tablet)", 0)
		mobile_hud_opt.add_item("Always On (Touch Preview)", 1)
		mobile_hud_opt.add_item("Off (Keyboard / Gamepad)", 2)

	cam_opt.clear()
	cam_opt.add_item("Classic Chase", 0)
	cam_opt.add_item("Wide Scenic", 1)
	cam_opt.add_item("Hood View", 2)
	cam_opt.add_item("Cockpit View", 3)

	time_opt.clear()
	for i in range(AtmospherePresets.TIME_ORDER.size()):
		var tid: String = AtmospherePresets.TIME_ORDER[i]
		time_opt.add_item(AtmospherePresets.get_time_label(tid), i)

	weather_opt.clear()
	for i in range(AtmospherePresets.WEATHER_ORDER.size()):
		var wid: String = AtmospherePresets.WEATHER_ORDER[i]
		weather_opt.add_item(AtmospherePresets.get_weather_label(wid), i)

	if exhaust_opt != null:
		exhaust_opt.clear()
		exhaust_opt.add_item("Stock Clean (No Pops)", 0)
		exhaust_opt.add_item("Sport Crackles", 1)
		exhaust_opt.add_item("Stage 2 Pops & Bangs", 2)


func _connect_signals() -> void:
	close_btn.pressed.connect(func(): closed.emit())
	handling_opt.item_selected.connect(_on_handling_selected)
	method_opt.item_selected.connect(_on_method_selected)
	sens_slider.value_changed.connect(_on_sens_changed)
	cam_opt.item_selected.connect(_on_cam_selected)
	autogas_check.toggled.connect(_on_autogas_toggled)
	slider_check.toggled.connect(_on_show_slider_toggled)
	if mobile_hud_opt != null:
		mobile_hud_opt.item_selected.connect(_on_mobile_hud_selected)

	time_opt.item_selected.connect(_on_atmosphere_selected)
	weather_opt.item_selected.connect(_on_atmosphere_selected)
	fog_check.toggled.connect(_on_fog_toggled)

	master_slider.value_changed.connect(_on_master_changed)
	ambient_slider.value_changed.connect(_on_ambient_changed)
	if bg_music_check != null:
		bg_music_check.toggled.connect(_on_bg_music_toggled)
	radio_slider.value_changed.connect(_on_radio_changed)
	spotify_check.toggled.connect(_on_spotify_toggled)
	if exhaust_opt != null:
		exhaust_opt.item_selected.connect(_on_exhaust_selected)
	atc_check.toggled.connect(_on_atc_toggled)

	GameState.settings_changed.connect(refresh_from_state)
	GameState.environment_changed.connect(refresh_from_state)


func refresh_from_state() -> void:
	_syncing = true
	var s = GameState.settings

	var h_idx: int = HANDLING_IDS.find(s.handling_preset)
	handling_opt.select(maxi(h_idx, 0))

	var m_idx: int = METHOD_IDS.find(s.steering_method)
	method_opt.select(maxi(m_idx, 0))

	sens_slider.set_value_no_signal(s.steering_sensitivity)
	sens_value.text = "%.2fx" % s.steering_sensitivity
	cam_opt.select(clampi(s.camera_mode, 0, 3))
	autogas_check.set_pressed_no_signal(s.default_auto_gas)
	slider_check.set_pressed_no_signal(s.show_touch_slider)
	if mobile_hud_opt != null:
		var mh_idx: int = MOBILE_HUD_IDS.find(s.mobile_controls_mode)
		mobile_hud_opt.select(maxi(mh_idx, 0))

	var t_idx: int = AtmospherePresets.TIME_ORDER.find(GameState.session.time_of_day)
	time_opt.select(maxi(t_idx, 0))
	var w_idx: int = AtmospherePresets.WEATHER_ORDER.find(GameState.session.weather)
	weather_opt.select(maxi(w_idx, 0))
	fog_check.set_pressed_no_signal(s.fog_enabled)

	master_slider.set_value_no_signal(s.master_volume)
	master_value.text = "%d%%" % int(round(s.master_volume * 100.0))
	ambient_slider.set_value_no_signal(s.ambient_volume)
	ambient_value.text = "%d%%" % int(round(s.ambient_volume * 100.0))
	if bg_music_check != null:
		bg_music_check.set_pressed_no_signal(s.bg_music_enabled)
	radio_slider.set_value_no_signal(s.radio_volume)
	radio_value.text = "%d%%" % int(round(s.radio_volume * 100.0))
	spotify_check.set_pressed_no_signal(s.spotify_aux_mode)
	if exhaust_opt != null:
		var ex_idx: int = EXHAUST_MODE_IDS.find(s.exhaust_pop_mode)
		exhaust_opt.select(maxi(ex_idx, 1))
	atc_check.set_pressed_no_signal(s.hidden_atc_enabled)
	_syncing = false


func _on_handling_selected(idx: int) -> void:
	if _syncing:
		return
	GameState.set_handling_preset(HANDLING_IDS[clampi(idx, 0, HANDLING_IDS.size() - 1)])


func _on_method_selected(idx: int) -> void:
	if _syncing:
		return
	GameState.settings.steering_method = METHOD_IDS[clampi(idx, 0, METHOD_IDS.size() - 1)]
	GameState.apply_and_save_settings()


func _on_sens_changed(val: float) -> void:
	sens_value.text = "%.2fx" % val
	if _syncing:
		return
	GameState.settings.steering_sensitivity = val
	GameState.apply_and_save_settings()


func _on_cam_selected(idx: int) -> void:
	if _syncing:
		return
	GameState.settings.camera_mode = clampi(idx, 0, 3)
	GameState.apply_and_save_settings()


func _on_autogas_toggled(pressed: bool) -> void:
	if _syncing:
		return
	GameState.settings.default_auto_gas = pressed
	GameState.apply_and_save_settings()


func _on_show_slider_toggled(pressed: bool) -> void:
	if _syncing:
		return
	GameState.settings.show_touch_slider = pressed
	GameState.apply_and_save_settings()


func _on_mobile_hud_selected(idx: int) -> void:
	if _syncing:
		return
	GameState.settings.mobile_controls_mode = MOBILE_HUD_IDS[clampi(idx, 0, MOBILE_HUD_IDS.size() - 1)]
	GameState.apply_and_save_settings()


func _on_atmosphere_selected(_idx: int) -> void:
	if _syncing:
		return
	var time_id: String = AtmospherePresets.TIME_ORDER[clampi(time_opt.selected, 0, AtmospherePresets.TIME_ORDER.size() - 1)]
	var weather_id: String = AtmospherePresets.WEATHER_ORDER[clampi(weather_opt.selected, 0, AtmospherePresets.WEATHER_ORDER.size() - 1)]
	GameState.set_environment(time_id, weather_id)


func _on_fog_toggled(pressed: bool) -> void:
	if _syncing:
		return
	GameState.settings.fog_enabled = pressed
	GameState.apply_and_save_settings()


func _on_master_changed(val: float) -> void:
	master_value.text = "%d%%" % int(round(val * 100.0))
	if _syncing:
		return
	GameState.settings.master_volume = val
	GameState.apply_and_save_settings()


func _on_ambient_changed(val: float) -> void:
	ambient_value.text = "%d%%" % int(round(val * 100.0))
	if _syncing:
		return
	GameState.settings.ambient_volume = val
	GameState.apply_and_save_settings()


func _on_bg_music_toggled(pressed: bool) -> void:
	if _syncing:
		return
	GameState.settings.bg_music_enabled = pressed
	if pressed:
		GameState.settings.spotify_aux_mode = false
	GameState.apply_and_save_settings()


func _on_radio_changed(val: float) -> void:
	radio_value.text = "%d%%" % int(round(val * 100.0))
	if _syncing:
		return
	GameState.settings.radio_volume = val
	GameState.apply_and_save_settings()


func _on_spotify_toggled(pressed: bool) -> void:
	if _syncing:
		return
	GameState.settings.spotify_aux_mode = pressed
	GameState.apply_and_save_settings()


func _on_exhaust_selected(idx: int) -> void:
	if _syncing:
		return
	GameState.settings.exhaust_pop_mode = EXHAUST_MODE_IDS[clampi(idx, 0, EXHAUST_MODE_IDS.size() - 1)]
	GameState.apply_and_save_settings()


func _on_atc_toggled(pressed: bool) -> void:
	if _syncing:
		return
	GameState.settings.hidden_atc_enabled = pressed
	GameState.apply_and_save_settings()
