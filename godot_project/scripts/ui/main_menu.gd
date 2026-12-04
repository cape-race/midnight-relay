extends Control

const AtmospherePresets = preload("res://scripts/models/atmosphere_presets.gd")

@onready var GameState: Variant = get_node_or_null("/root/GameState")
@onready var district_opt: OptionButton = $Margin/RootVBox/Columns/DrivePanel/Margin/VBox/DistrictRow/DistrictOption
@onready var district_sub: Label = $Margin/RootVBox/Columns/DrivePanel/Margin/VBox/DistrictSub
@onready var outing_list: ItemList = $Margin/RootVBox/Columns/DrivePanel/Margin/VBox/OutingList
@onready var outing_desc: Label = $Margin/RootVBox/Columns/DrivePanel/Margin/VBox/OutingDesc
@onready var time_opt: OptionButton = $Margin/RootVBox/Columns/DrivePanel/Margin/VBox/AtmoRow/TimeOption
@onready var weather_opt: OptionButton = $Margin/RootVBox/Columns/DrivePanel/Margin/VBox/AtmoRow/WeatherOption
@onready var start_btn: Button = $Margin/RootVBox/Columns/DrivePanel/Margin/VBox/StartBtn

@onready var subtitle_lbl: Label = $Margin/RootVBox/Header/Subtitle
@onready var controls_tip: Label = $Margin/RootVBox/Columns/ActionPanel/Margin/VBox/ControlsTip
@onready var handling_summary: Label = $Margin/RootVBox/Columns/ActionPanel/Margin/VBox/CurrentHandlingLabel
@onready var settings_btn: Button = $Margin/RootVBox/Columns/ActionPanel/Margin/VBox/SettingsBtn
@onready var scrapbook_btn: Button = $Margin/RootVBox/Columns/ActionPanel/Margin/VBox/ScrapbookBtn
@onready var quit_btn: Button = $Margin/RootVBox/Columns/ActionPanel/Margin/VBox/QuitBtn

@onready var settings_overlay: Control = $SettingsOverlay
@onready var scrapbook_overlay: Control = $ScrapbookOverlay
@onready var scrapbook_items_box: VBoxContainer = $ScrapbookOverlay/Center/Card/Margin/VBox/Scroll/ScrapbookItems
@onready var close_scrapbook_btn: Button = $ScrapbookOverlay/Center/Card/Margin/VBox/Header/CloseScrapbookBtn

var _privacy_btn: Button = null
var _privacy_overlay: Control = null
var _syncing: bool = false


func _ready() -> void:
	settings_overlay.visible = false
	scrapbook_overlay.visible = false
	_build_compliance_ui()
	if OS.has_feature("web") and quit_btn != null:
		quit_btn.visible = false

	_populate_districts()
	_populate_outings()
	_populate_atmosphere_options()
	_connect_signals()
	_refresh_summary()


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_GO_BACK_REQUEST:
		if settings_overlay.visible:
			_close_settings()
		elif scrapbook_overlay.visible:
			scrapbook_overlay.visible = false
		elif _privacy_overlay != null and _privacy_overlay.visible:
			_privacy_overlay.visible = false
		elif not OS.has_feature("web"):
			get_tree().quit()


func _build_compliance_ui() -> void:
	var action_vbox := get_node_or_null("Margin/RootVBox/Columns/ActionPanel/Margin/VBox") as VBoxContainer
	if action_vbox != null and _privacy_btn == null:
		_privacy_btn = Button.new()
		_privacy_btn.text = "Privacy & Tester Feedback"
		_privacy_btn.custom_minimum_size = Vector2(0.0, 38.0)
		_privacy_btn.pressed.connect(func():
			if _privacy_overlay != null:
				_privacy_overlay.visible = true
		)
		action_vbox.add_child(_privacy_btn)
		if quit_btn != null:
			action_vbox.move_child(_privacy_btn, maxi(0, quit_btn.get_index()))

	_privacy_overlay = Control.new()
	_privacy_overlay.name = "PrivacyOverlay"
	_privacy_overlay.visible = false
	_privacy_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(_privacy_overlay)

	var dim := ColorRect.new()
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	dim.color = Color(0.03, 0.05, 0.09, 0.84)
	_privacy_overlay.add_child(dim)

	var cc := CenterContainer.new()
	cc.set_anchors_preset(Control.PRESET_FULL_RECT)
	_privacy_overlay.add_child(cc)

	var card := PanelContainer.new()
	card.custom_minimum_size = Vector2(560.0, 360.0)
	cc.add_child(card)

	var m := MarginContainer.new()
	m.add_theme_constant_override("margin_left", 22)
	m.add_theme_constant_override("margin_right", 22)
	m.add_theme_constant_override("margin_top", 20)
	m.add_theme_constant_override("margin_bottom", 20)
	card.add_child(m)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 12)
	m.add_child(vb)

	var ttl := Label.new()
	ttl.text = "PRIVACY & TESTER BETA INFO"
	ttl.add_theme_font_size_override("font_size", 20)
	vb.add_child(ttl)

	var body := Label.new()
	var ver: String = str(GameState.get("APP_VERSION")) if GameState != null else "v1.0.0-beta.1"
	var tier: String = GameState.call("get_build_tier_label") if GameState != null and GameState.has_method("get_build_tier_label") else "Compact Mobile/Web Base"
	body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	body.text = (
		"Build: Midnight Relay %s (%s)\n\n"
		+ "Privacy Policy: Midnight Relay runs offline with zero analytics, zero ads, zero login tracking, "
		+ "and zero personal data collection. Settings and cached community packs stay locally on your device.\n\n"
		+ "Closed Testers: Try Touch Mode in Pacific Bay, hold Drift at 24+ km/h, and step out below 14 km/h "
		+ "to walk into Sunset Strip Neon Diner (Hub -> Drive-In Diner Pack)."
	) % [ver, tier]
	vb.add_child(body)

	var btn_row := HBoxContainer.new()
	btn_row.add_theme_constant_override("separation", 10)
	vb.add_child(btn_row)

	var fb_btn := Button.new()
	fb_btn.text = "Send Tester Feedback"
	fb_btn.custom_minimum_size = Vector2(200.0, 38.0)
	fb_btn.pressed.connect(func():
		var fb_url: String = str(GameState.get("FEEDBACK_URL")) if GameState != null else "https://github.com/cape-race/midnight-relay/issues/new"
		OS.shell_open(fb_url)
	)
	btn_row.add_child(fb_btn)

	var sp := Control.new()
	sp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	btn_row.add_child(sp)

	var cls := Button.new()
	cls.text = "Close"
	cls.custom_minimum_size = Vector2(110.0, 38.0)
	cls.pressed.connect(func(): _privacy_overlay.visible = false)
	btn_row.add_child(cls)


func _populate_districts() -> void:
	district_opt.clear()
	for i in range(GameState.maps.size()):
		var entry: Dictionary = GameState.maps[i]
		var map_id: String = str(entry.get("id", ""))
		var unlocked: bool = bool(entry.get("unlocked", false))
		var bundled: bool = GameState.is_map_bundle_available(map_id) if GameState.has_method("is_map_bundle_available") else true
		var title: String = str(entry.get("name", "District"))
		if not unlocked:
			title += " [Planned]"
		elif not bundled:
			title += " [CDN Pack]"
		district_opt.add_item(title, i)
		district_opt.set_item_disabled(i, not (unlocked and bundled))
		if map_id == GameState.session.map_id:
			district_opt.select(i)

	var map_entry: Dictionary = GameState.get_map_by_id(GameState.session.map_id)
	district_sub.text = str(map_entry.get("subtitle", ""))


func _populate_outings() -> void:
	outing_list.clear()
	var selected_idx: int = 0
	for i in range(GameState.outings.size()):
		var entry: Dictionary = GameState.outings[i]
		var dur: int = int(entry.get("duration_minutes", 0))
		var suffix: String = "Open-Ended" if dur <= 0 else "%d min" % dur
		outing_list.add_item("%s  (%s)" % [str(entry.get("title", "Outing")), suffix])
		if str(entry.get("id", "")) == GameState.session.outing_id:
			selected_idx = i
	if outing_list.item_count > 0:
		outing_list.select(selected_idx)
		_update_outing_details(selected_idx)


func _populate_atmosphere_options() -> void:
	time_opt.clear()
	for i in range(AtmospherePresets.TIME_ORDER.size()):
		time_opt.add_item(AtmospherePresets.get_time_label(AtmospherePresets.TIME_ORDER[i]), i)

	weather_opt.clear()
	for i in range(AtmospherePresets.WEATHER_ORDER.size()):
		weather_opt.add_item(AtmospherePresets.get_weather_label(AtmospherePresets.WEATHER_ORDER[i]), i)


func _connect_signals() -> void:
	district_opt.item_selected.connect(_on_district_selected)
	outing_list.item_selected.connect(_on_outing_selected)
	time_opt.item_selected.connect(_on_atmosphere_changed)
	weather_opt.item_selected.connect(_on_atmosphere_changed)
	start_btn.pressed.connect(func(): GameState.start_drive())

	settings_btn.pressed.connect(_open_settings)
	settings_overlay.closed.connect(_close_settings)
	scrapbook_btn.pressed.connect(_open_scrapbook)
	close_scrapbook_btn.pressed.connect(func(): scrapbook_overlay.visible = false)
	quit_btn.pressed.connect(func():
		if not OS.has_feature("web"):
			get_tree().quit()
	)

	GameState.settings_changed.connect(_refresh_summary)
	GameState.environment_changed.connect(_refresh_summary)
	GameState.session_changed.connect(_refresh_summary)


func _on_district_selected(idx: int) -> void:
	if _syncing or idx < 0 or idx >= GameState.maps.size():
		return
	var entry: Dictionary = GameState.maps[idx]
	GameState.select_map(str(entry.get("id", "coastal_test")))


func _on_outing_selected(idx: int) -> void:
	if _syncing or idx < 0 or idx >= GameState.outings.size():
		return
	var entry: Dictionary = GameState.outings[idx]
	GameState.select_outing(str(entry.get("id", "free_roam")))
	_update_outing_details(idx)


func _update_outing_details(idx: int) -> void:
	if idx < 0 or idx >= GameState.outings.size():
		return
	var entry: Dictionary = GameState.outings[idx]
	var desc: String = str(entry.get("description", ""))
	if bool(entry.get("uses_comfort_meter", false)):
		desc += " (Comfort Meter active)"
	outing_desc.text = desc


func _on_atmosphere_changed(_idx: int) -> void:
	if _syncing:
		return
	var tid: String = AtmospherePresets.TIME_ORDER[clampi(time_opt.selected, 0, AtmospherePresets.TIME_ORDER.size() - 1)]
	var wid: String = AtmospherePresets.WEATHER_ORDER[clampi(weather_opt.selected, 0, AtmospherePresets.WEATHER_ORDER.size() - 1)]
	GameState.set_environment(tid, wid)


func _refresh_summary() -> void:
	_syncing = true

	var map_entry: Dictionary = GameState.get_map_by_id(GameState.session.map_id)
	var map_idx: int = -1
	for i in range(GameState.maps.size()):
		if str(GameState.maps[i].get("id", "")) == GameState.session.map_id:
			map_idx = i
			break
	if map_idx >= 0:
		district_opt.select(map_idx)
	district_sub.text = str(map_entry.get("subtitle", ""))

	var outing_idx: int = -1
	for i in range(GameState.outings.size()):
		if str(GameState.outings[i].get("id", "")) == GameState.session.outing_id:
			outing_idx = i
			break
	if outing_idx >= 0:
		outing_list.select(outing_idx)
		_update_outing_details(outing_idx)

	var t_idx: int = AtmospherePresets.TIME_ORDER.find(GameState.session.time_of_day)
	time_opt.select(maxi(t_idx, 0))
	var w_idx: int = AtmospherePresets.WEATHER_ORDER.find(GameState.session.weather)
	weather_opt.select(maxi(w_idx, 0))
	_syncing = false

	var district_name: String = str(map_entry.get("name", "Coastal Strip"))
	var handling_name: String = "Classic Arcade" if GameState.settings.handling_preset == "classic_arcade" else "Smooth Cruise"
	var auto_gas_text: String = "ON" if GameState.settings.default_auto_gas else "OFF"
	var aux_text: String = "Spotify AUX" if GameState.settings.spotify_aux_mode else "Built-In Radio"
	handling_summary.text = "• District: %s\n• Handling: %s (%.2fx sens)\n• Auto-Gas: %s  |  Audio: %s" % [
		district_name,
		handling_name,
		GameState.settings.steering_sensitivity,
		auto_gas_text,
		aux_text,
	]
	if subtitle_lbl != null:
		var ver: String = str(GameState.get("APP_VERSION")) if GameState != null else "v1.0.0-beta.1"
		var tier: String = GameState.call("get_build_tier_label") if GameState != null and GameState.has_method("get_build_tier_label") else "Mobile Base"
		subtitle_lbl.text = "Coastal Driving Sanctuary · %s · %s" % [ver, tier]
	if controls_tip != null:
		if GameState.settings.is_mobile_hud_active():
			controls_tip.text = "Touch Controls:\nSteer Left/Right · Gas & Brake Pedals\nDrift Orb (24+ km/h) · Exit/Enter Orb\nOn Foot: Virtual Stick · Jump · Sprint\nBack Button — Pause / Close Drawer"
		else:
			controls_tip.text = "Controls:\nWASD / Arrows — Steer & Gas\nSpace — Handbrake   R — Reset\nH — Handling Preset   T — Auto-Gas\nZ — Self-Driving   C — Camera   L — Lights\nE — Step Out on Foot   Esc — Pause"


func _open_settings() -> void:
	settings_overlay.refresh_from_state()
	settings_overlay.visible = true


func _close_settings() -> void:
	settings_overlay.visible = false
	_refresh_summary()


func _open_scrapbook() -> void:
	for child in scrapbook_items_box.get_children():
		child.queue_free()

	for entry in GameState.scrapbook:
		var unlocked: bool = bool(entry.get("unlocked", false))
		var badge: String = "[UNLOCKED]" if unlocked else "[LOCKED]"
		var lbl := Label.new()
		lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		lbl.text = "%s %s — %s\n%s" % [
			badge,
			str(entry.get("kind", "Item")),
			str(entry.get("title", "")),
			str(entry.get("location_note", "")),
		]
		scrapbook_items_box.add_child(lbl)

	scrapbook_overlay.visible = true
