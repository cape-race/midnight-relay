extends CanvasLayer

@onready var GameState: Variant = get_node_or_null("/root/GameState")
@onready var overlay: Control = $Overlay
@onready var menu_card: PanelContainer = $Overlay/Center/MenuCard
@onready var sub_label: Label = $Overlay/Center/MenuCard/Margin/VBox/SubLabel
@onready var resume_btn: Button = $Overlay/Center/MenuCard/Margin/VBox/ResumeBtn
@onready var settings_btn: Button = $Overlay/Center/MenuCard/Margin/VBox/SettingsBtn
@onready var restart_btn: Button = $Overlay/Center/MenuCard/Margin/VBox/RestartBtn
@onready var main_menu_btn: Button = $Overlay/Center/MenuCard/Margin/VBox/MainMenuBtn
@onready var settings_menu: Control = $Overlay/SettingsMenu


func _ready() -> void:
	overlay.visible = false
	settings_menu.visible = false

	resume_btn.pressed.connect(func(): _set_paused(false))
	settings_btn.pressed.connect(_open_settings)
	restart_btn.pressed.connect(func(): GameState.start_drive())
	main_menu_btn.pressed.connect(func(): GameState.return_to_main_menu())
	settings_menu.closed.connect(_close_settings)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("pause_menu"):
		if settings_menu.visible:
			_close_settings()
		else:
			_set_paused(not get_tree().paused)
		get_viewport().set_input_as_handled()


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_GO_BACK_REQUEST:
		_handle_back_request()


func _handle_back_request() -> void:
	if settings_menu.visible:
		_close_settings()
		return
	if get_tree().paused:
		_set_paused(false)
		return
	var hud := get_node_or_null("../HUD")
	if hud != null:
		for pair in [
			["CityServiceHUD", "_open", "close_drawer"],
			["RadioHUD", "_open", "toggle_drawer"],
			["MissionHUD", "_drawer_open", "toggle_drawer"],
			["CommunityHubHUD", "_open", "toggle_hub"],
			["InstrumentCluster", "telemetry_open", "toggle_telemetry_drawer"],
		]:
			var node := hud.get_node_or_null(str(pair[0]))
			if node != null and node.get(str(pair[1])) == true and node.has_method(str(pair[2])):
				node.call(str(pair[2]))
				return
		var mmap := hud.get_node_or_null("MinimapHUD")
		if mmap != null and mmap.has_method("is_picker_open") and mmap.call("is_picker_open") == true:
			mmap.call("toggle_picker")
			return
	_set_paused(true)


func _set_paused(paused: bool) -> void:
	get_tree().paused = paused
	overlay.visible = paused
	menu_card.visible = true
	settings_menu.visible = false
	var gs: Variant = get_node_or_null("/root/GameState")
	var mob_on: bool = gs != null and gs.settings.is_mobile_hud_active()
	if resume_btn != null:
		resume_btn.text = "Resume Drive" if mob_on else "Resume Drive [Esc]"
	if paused:
		var ver: String = str(gs.get("APP_VERSION")) if gs != null else "v1.0.0-beta.1"
		sub_label.text = "%s  ·  %s" % [GameState.session.outing_title, ver]
		settings_menu.refresh_from_state()


func _open_settings() -> void:
	settings_menu.refresh_from_state()
	menu_card.visible = false
	settings_menu.visible = true


func _close_settings() -> void:
	settings_menu.visible = false
	menu_card.visible = true
