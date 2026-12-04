extends VehicleBody3D

enum HandlingPreset { SMOOTH_CRUISE, CLASSIC_ARCADE }

const AtmospherePresets = preload("res://scripts/models/atmosphere_presets.gd")
const RoadNetworkScript = preload("res://scripts/world/road_network.gd")
const TelemetryScript = preload("res://scripts/models/vehicle_telemetry_data.gd")
const DriverCharacterScript = preload("res://scripts/player/driver_character.gd")
const MobileTouchHUDScript = preload("res://scripts/ui/mobile_touch_hud.gd")

const GEAR_RATIOS := [3.60, 2.52, 1.84, 1.38, 1.06, 0.84]
const GEAR_MAX_KMH := [52.0, 88.0, 126.0, 162.0, 194.0, 224.0]
const GEAR_LO_KMH := [0.0, 40.0, 74.0, 108.0, 140.0, 170.0]

const HANDLING_CONFIGS := {
	HandlingPreset.SMOOTH_CRUISE: {
		"id": "smooth_cruise",
		"name": "Smooth Cruise",
		"low_speed_max_steer": 0.46,
		"high_speed_max_steer": 0.13,
		"steer_turn_in_speed": 1.65,
		"steer_return_speed": 4.8,
		"steer_counter_boost": 2.4,
		"steer_curve_exponent": 1.75,
		"yaw_damping_strength": 420.0,
		"slip_assist_strength": 0.35,
	},
	HandlingPreset.CLASSIC_ARCADE: {
		"id": "classic_arcade",
		"name": "Classic Arcade",
		"low_speed_max_steer": 0.48,
		"high_speed_max_steer": 0.22,
		"steer_turn_in_speed": 3.4,
		"steer_return_speed": 5.5,
		"steer_counter_boost": 1.8,
		"steer_curve_exponent": 1.15,
		"yaw_damping_strength": 120.0,
		"slip_assist_strength": 0.08,
	},
}

@export var max_engine_force: float = 4200.0
@export var max_brake_force: float = 44.0
@export var max_speed_kmh: float = 215.0
@export var cruise_target_kmh: float = 60.0
@export var handling_preset: HandlingPreset = HandlingPreset.SMOOTH_CRUISE

@onready var chase_cam: Camera3D = get_node_or_null("../ChaseCamera")
@onready var GameState: Variant = get_node_or_null("/root/GameState")
@onready var world_streamer: Node = get_node_or_null("../WorldStreamer")
@onready var pacific_world: Node = get_node_or_null("../PacificBayWorld")
@onready var headlights: Node3D = get_node_or_null("Headlights")
@onready var coupe_model: Node3D = get_node_or_null("CoupeModel")
@onready var car_audio: Node = get_node_or_null("CarAudio")

@onready var hud_label: Label = get_node_or_null("../HUD/StatusLabel")
@onready var minimap_hud: Node = get_node_or_null("../HUD/MinimapHUD")
@onready var instrument_hud: Node = get_node_or_null("../HUD/InstrumentCluster")
@onready var radio_hud: Node = get_node_or_null("../HUD/RadioHUD")
@onready var mission_hud: Node = get_node_or_null("../HUD/MissionHUD")
@onready var community_hud: Node = get_node_or_null("../HUD/CommunityHubHUD")
@onready var city_service_hud: Node = get_node_or_null("../HUD/CityServiceHUD")
@onready var pause_menu: Node = get_node_or_null("../PauseMenu")
@onready var steer_hint: Label = get_node_or_null("../HUD/SteerPanel/VBox/Hint")
@onready var steer_slider: HSlider = get_node_or_null("../HUD/SteerPanel/VBox/SteerSlider")
@onready var handling_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/HandlingBtn")
@onready var cruise_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/AutoGasBtn")
@onready var selfdrive_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/ZenBtn")
@onready var door_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/DoorBtn")
@onready var map_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/MapBtn")
@onready var radio_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/RadioBtn")
@onready var paddle_down_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/PaddleDownBtn")
@onready var paddle_up_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/PaddleUpBtn")
@onready var missions_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/MissionsBtn")
@onready var telemetry_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/TelemetryBtn")
@onready var cam_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/CamBtn")
@onready var lights_btn: Button = get_node_or_null("../HUD/SteerPanel/VBox/ModeBar/LightsBtn")

# Core driving mode state (with legacy aliases so existing headless tests remain 100% compatible)
var self_driving: bool = false
var cruise_control: bool = false
var zen_cruise: bool = false:
	set(v):
		zen_cruise = v
		self_driving = v
		if not v:
			_clear_adas_state()
	get:
		return self_driving
var chill_auto_gas: bool = false:
	set(v):
		chill_auto_gas = v
		cruise_control = v
	get:
		return cruise_control

# Transmission & Paddle Shifter state
var transmission_manual: bool = false
var neutral_gear: bool = false
var current_gear: int = 1  # -1 = R, 0 = N, 1..6
var _rpm_blip: float = 0.0
var _neutral_rpm_norm: float = 0.14
var _neutral_limiter_phase: float = 0.0
var _shift_cut_timer: float = 0.0
var _optimal_zone_sec: float = 0.0
var _prev_forward_mps: float = 0.0

var telemetry: VehicleTelemetryData = TelemetryScript.new()

var headlights_on: bool = true
var door_open: bool = false
var camera_mode: int = 0
var _car_cam_dragging: bool = false
var _car_cam_orbit_yaw: float = 0.0
var _car_cam_orbit_pitch: float = 0.0
var _car_cam_idle_t: float = 0.0
var _car_cam_zoom: float = 0.0
var steer_sensitivity: float = 1.0
var spawn_transform: Transform3D
var external_test_override: bool = false

var wheels: Array[VehicleWheel3D] = []
var wheel_fl: VehicleWheel3D
var wheel_fr: VehicleWheel3D
var wheel_rl: VehicleWheel3D
var wheel_rr: VehicleWheel3D
var _drift_smoke_l: CPUParticles3D
var _drift_smoke_r: CPUParticles3D

var is_drifting: bool = false
var drift_score: float = 0.0
var _drift_intensity: float = 0.0
var _reverse_hold_timer: float = 0.0

var driver_in_car: bool = true
var driver_char: CharacterBody3D = null
var _door_auto_close_timer: float = 0.0
var _was_near_car_prompt: bool = false
var mobile_hud: Control = null

var steer_virtual: float = 0.0
var slider_dragging: bool = false
var slider_target_steer: float = 0.0

var door_hinge_l: Node3D
var steering_wheel: Node3D
var steer_wheel_base_basis: Basis = Basis.IDENTITY
var driver_avatar: Node3D
var cam_interior: Node3D

# RoadNetwork & Self-Driving GPS state
var road_network: RoadNetwork = null
var _traffic_mgr: TrafficManager = null
var _mission_mgr: MissionManager = null
var _addon_mgr: Node = null
var _world_spawner: Node = null
var _city_hubs: Node = null
var _active_drive_zone: Dictionary = {}
var fuel_pct: float = 100.0
var _last_interact_prompt: String = ""
var _sd_seg: RoadNetwork.RoadSegment = null
var _sd_fwd: bool = true
var _sd_rng := RandomNumberGenerator.new()
var _sd_next_edge: Dictionary = {}
var _sd_lane_blend: float = 0.0
var _sd_turn_arc: PackedVector3Array = PackedVector3Array()
var _sd_turn_arc_idx: int = 0
var _sd_in_turn: bool = false
var _sd_pending_out_lane: int = 0
var _street_tracker := RoadNetworkScript.StreetNameTracker.new()

var nav_route_points: PackedVector3Array = PackedVector3Array()
var nav_route_idx: int = 0
var nav_landmark_id: String = ""
var nav_landmark_name: String = ""
var nav_target_pos: Vector3 = Vector3.ZERO

# ADAS monitoring & Tesla-style takeover state
var _hands_off_sec: float = 0.0
var _low_conf_sec: float = 0.0
var _stage1_elapsed: float = 0.0
var _alert_sound_cd: float = 0.0
var _prev_alert_level: int = 0
var _adas_grace_timer: float = 0.0
var _manual_alert_forced: bool = false
var _manual_alert_reason: String = ""

const CAM_OFFSETS := [
	Vector3(0.0, 2.25, -5.8),   # Classic GTA Chase
	Vector3(0.0, 3.6, -8.8),    # Wide Scenic
	Vector3(0.0, 1.28, 0.55),   # Hood View
	Vector3(0.36, 1.03, -0.08), # Cockpit
]
const CAM_NAMES := ["Chase", "Scenic", "Hood", "Cockpit"]


func _ready() -> void:
	spawn_transform = global_transform
	_sd_rng.seed = 9852026

	wheels.clear()
	wheel_fl = get_node_or_null("WheelFL") as VehicleWheel3D
	wheel_fr = get_node_or_null("WheelFR") as VehicleWheel3D
	wheel_rl = get_node_or_null("WheelRL") as VehicleWheel3D
	wheel_rr = get_node_or_null("WheelRR") as VehicleWheel3D
	for wheel_node in [wheel_fl, wheel_fr, wheel_rl, wheel_rr]:
		if wheel_node != null:
			wheels.append(wheel_node)

	_setup_drift_smoke()
	_setup_mobile_hud()
	_bind_coupe_rig()

	if GameState != null:
		GameState.settings_changed.connect(_sync_from_game_state)
		GameState.environment_changed.connect(_sync_environment_from_game_state)
		GameState.session_changed.connect(_sync_from_game_state)

	for hud_ctrl in [
		steer_slider, handling_btn, cruise_btn, selfdrive_btn, door_btn,
		map_btn, radio_btn, paddle_down_btn, paddle_up_btn,
		missions_btn, telemetry_btn, cam_btn, lights_btn
	]:
		if hud_ctrl is Control:
			(hud_ctrl as Control).focus_mode = Control.FOCUS_NONE

	if steer_slider:
		steer_slider.value_changed.connect(_on_slider_value_changed)
		steer_slider.drag_started.connect(_on_slider_drag_started)
		steer_slider.drag_ended.connect(_on_slider_drag_ended)
	if handling_btn:
		handling_btn.pressed.connect(_toggle_handling_preset)
	if cruise_btn:
		cruise_btn.pressed.connect(_toggle_cruise_control)
	if selfdrive_btn:
		selfdrive_btn.pressed.connect(_toggle_self_driving)
	if door_btn:
		door_btn.pressed.connect(toggle_exit_enter_car)
	if map_btn:
		map_btn.pressed.connect(_toggle_map_picker)
	if radio_btn:
		radio_btn.pressed.connect(_toggle_radio_drawer)
	if paddle_down_btn:
		paddle_down_btn.pressed.connect(paddle_shift_down)
	if paddle_up_btn:
		paddle_up_btn.pressed.connect(paddle_shift_up)
	if missions_btn:
		missions_btn.pressed.connect(_toggle_missions_drawer)
	if telemetry_btn:
		telemetry_btn.pressed.connect(_toggle_telemetry_drawer)
	if cam_btn:
		cam_btn.pressed.connect(_cycle_camera)
	if lights_btn:
		lights_btn.pressed.connect(_toggle_headlights)

	_sync_from_game_state()
	_sync_environment_from_game_state()
	call_deferred("_bind_world_systems")


func _bind_world_systems() -> void:
	var wc := _active_world_node()
	if wc != null:
		if wc.has_method("get_road_network"):
			road_network = wc.call("get_road_network") as RoadNetwork
		if wc.has_method("get_traffic_manager"):
			_traffic_mgr = wc.call("get_traffic_manager") as TrafficManager
		if wc.has_method("get_mission_manager"):
			_mission_mgr = wc.call("get_mission_manager") as MissionManager
		if wc.has_method("get_addon_manager"):
			_addon_mgr = wc.call("get_addon_manager") as Node
		if wc.has_method("get_world_spawner"):
			_world_spawner = wc.call("get_world_spawner") as Node
		if wc.has_method("get_city_hubs"):
			_city_hubs = wc.call("get_city_hubs") as Node

	if minimap_hud != null:
		if minimap_hud.has_method("setup_world"):
			minimap_hud.call("setup_world", road_network, self, _traffic_mgr)
		if minimap_hud.has_signal("landmark_selected") and not minimap_hud.is_connected("landmark_selected", _on_landmark_selected):
			minimap_hud.connect("landmark_selected", _on_landmark_selected)
		if minimap_hud.has_signal("route_cleared") and not minimap_hud.is_connected("route_cleared", _on_route_cleared):
			minimap_hud.connect("route_cleared", _on_route_cleared)

	if radio_hud != null and radio_hud.has_method("setup_audio"):
		radio_hud.call("setup_audio", car_audio)

	if mission_hud != null and _mission_mgr != null and mission_hud.has_method("setup_missions"):
		mission_hud.call("setup_missions", _mission_mgr)
		if mission_hud.has_signal("addons_requested") and not mission_hud.is_connected("addons_requested", _toggle_community_hub):
			mission_hud.connect("addons_requested", _toggle_community_hub)
		if _mission_mgr.has_signal("mission_updated") and not _mission_mgr.is_connected("mission_updated", _on_mission_updated):
			_mission_mgr.connect("mission_updated", _on_mission_updated)

	if community_hud != null and _addon_mgr != null and community_hud.has_method("setup_hub"):
		community_hud.call("setup_hub", _addon_mgr, _mission_mgr, self)

	if instrument_hud != null:
		if instrument_hud.has_signal("paddle_down_clicked") and not instrument_hud.is_connected("paddle_down_clicked", paddle_shift_down):
			instrument_hud.connect("paddle_down_clicked", paddle_shift_down)
		if instrument_hud.has_signal("paddle_up_clicked") and not instrument_hud.is_connected("paddle_up_clicked", paddle_shift_up):
			instrument_hud.connect("paddle_up_clicked", paddle_shift_up)
		if instrument_hud.has_signal("neutral_toggled") and not instrument_hud.is_connected("neutral_toggled", toggle_neutral):
			instrument_hud.connect("neutral_toggled", toggle_neutral)
		if instrument_hud.has_signal("transmission_toggled") and not instrument_hud.is_connected("transmission_toggled", toggle_transmission_mode):
			instrument_hud.connect("transmission_toggled", toggle_transmission_mode)
		if instrument_hud.has_signal("adas_ack_clicked") and not instrument_hud.is_connected("adas_ack_clicked", acknowledge_adas_hands):
			instrument_hud.connect("adas_ack_clicked", acknowledge_adas_hands)
		if instrument_hud.has_signal("adas_test_clicked") and not instrument_hud.is_connected("adas_test_clicked", _on_adas_test_clicked):
			instrument_hud.connect("adas_test_clicked", _on_adas_test_clicked)


func _on_mission_updated(status: Dictionary) -> void:
	if minimap_hud != null and minimap_hud.has_method("set_mission_target"):
		var tpos: Vector3 = status.get("target_pos", Vector3.ZERO)
		minimap_hud.call("set_mission_target", tpos, bool(status.get("active", false)))


func _active_world_node() -> Node:
	if pacific_world != null:
		return pacific_world
	if world_streamer != null:
		return world_streamer
	return null


func _setup_drift_smoke() -> void:
	var smoke_tex := _build_smoke_puff_texture()
	_drift_smoke_l = _make_smoke_emitter("DriftSmokeRL", wheel_rl, smoke_tex)
	_drift_smoke_r = _make_smoke_emitter("DriftSmokeRR", wheel_rr, smoke_tex)


func _build_smoke_puff_texture() -> ImageTexture:
	var sz := 32
	var img := Image.create(sz, sz, false, Image.FORMAT_RGBA8)
	var half := (sz - 1) * 0.5
	for y in range(sz):
		for x in range(sz):
			var dx := (x - half) / half
			var dy := (y - half) / half
			var r := sqrt(dx * dx + dy * dy)
			var a := clampf(1.0 - r, 0.0, 1.0)
			a = a * a * 0.82
			img.set_pixel(x, y, Color(0.95, 0.96, 0.98, a))
	return ImageTexture.create_from_image(img)


func _make_smoke_emitter(node_name: String, wheel_node: VehicleWheel3D, smoke_tex: Texture2D) -> CPUParticles3D:
	var p := CPUParticles3D.new()
	p.name = node_name
	p.layers = 2
	p.emitting = false
	p.amount = 24
	p.lifetime = 0.72
	p.local_coords = false
	p.direction = Vector3(0.0, 0.35, -1.0)
	p.spread = 24.0
	p.initial_velocity_min = 0.6
	p.initial_velocity_max = 1.8
	p.gravity = Vector3(0.0, 1.0, 0.0)
	p.scale_amount_min = 0.85
	p.scale_amount_max = 1.90
	var grad := Gradient.new()
	grad.set_color(0, Color(0.90, 0.92, 0.95, 0.42))
	grad.set_color(1, Color(0.84, 0.87, 0.91, 0.0))
	p.color_ramp = grad
	var mesh := QuadMesh.new()
	mesh.size = Vector2(0.56, 0.56)
	var smat := StandardMaterial3D.new()
	smat.albedo_color = Color(1.0, 1.0, 1.0, 1.0)
	smat.albedo_texture = smoke_tex
	smat.vertex_color_use_as_albedo = true
	smat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	smat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	smat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	smat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	mesh.material = smat
	p.mesh = mesh
	if wheel_node != null:
		p.position = wheel_node.position + Vector3(0.0, -0.22, -0.10)
	else:
		p.position = Vector3(0.0, 0.25, -1.30)
	add_child(p)
	return p


func _setup_mobile_hud() -> void:
	var hud_layer := get_node_or_null("../HUD")
	if hud_layer == null:
		return
	mobile_hud = MobileTouchHUDScript.new() as Control
	mobile_hud.name = "MobileTouchHUD"
	hud_layer.add_child(mobile_hud)
	mobile_hud.set("car_ref", self)
	mobile_hud.call("set_modal_blockers", [radio_hud, mission_hud, community_hud, city_service_hud, instrument_hud, minimap_hud])
	if radio_hud == null and mobile_hud.get_node_or_null("MobileTopBar") != null:
		var tb := mobile_hud.get_node("MobileTopBar") as Control
		tb.offset_top = 102.0
		tb.offset_bottom = 136.0
	mobile_hud.connect("exit_enter_pressed", toggle_exit_enter_car)
	mobile_hud.connect("pause_pressed", _on_touch_pause)
	mobile_hud.connect("cruise_step_pressed", _on_touch_cruise_step)
	mobile_hud.connect("touch_mode_toggled", _on_touch_toggled)
	mobile_hud.connect("tools_drawer_toggled", _on_touch_tools_toggled)
	_refresh_mobile_hud()


func _on_touch_tools_toggled(_opened: bool) -> void:
	_update_steer_panel_layout()


func _on_touch_pause() -> void:
	if pause_menu != null and pause_menu.has_method("_set_paused"):
		pause_menu.call("_set_paused", not get_tree().paused)


func _on_touch_cruise_step(delta_kmh: float) -> void:
	cruise_target_kmh = clampf(cruise_target_kmh + delta_kmh, 30.0, 210.0)
	if not cruise_control and not self_driving:
		cruise_control = true
	_sync_mode_buttons()
	_refresh_mobile_hud()


func _on_touch_toggled() -> void:
	if GameState == null:
		return
	var cur_active: bool = GameState.settings.is_mobile_hud_active()
	GameState.settings.mobile_controls_mode = "off" if cur_active else "on"
	GameState.apply_and_save_settings()


func _refresh_mobile_hud() -> void:
	var m_active: bool = GameState.settings.is_mobile_hud_active() if GameState != null else false
	var m_method: String = str(GameState.settings.steering_method) if GameState != null else "buttons_and_slider"
	if mobile_hud != null:
		mobile_hud.call("set_mobile_state", m_active, not driver_in_car, _can_enter_car_now(), m_method, cruise_control)


func _bind_coupe_rig() -> void:
	if coupe_model == null:
		return

	for w_name in ["WheelFL", "WheelFR", "WheelRL", "WheelRR"]:
		var wheel_node: Node3D = get_node_or_null(w_name)
		var wheel_mesh: Node3D = coupe_model.find_child(w_name, true, false)
		if wheel_node and wheel_mesh:
			wheel_mesh.reparent(wheel_node, false)
			wheel_mesh.position = Vector3.ZERO
			wheel_mesh.rotation = Vector3.ZERO
			_set_visual_layers_recursive(wheel_mesh, 2)

	_set_visual_layers_recursive(coupe_model, 2)

	if headlights:
		for child in headlights.get_children():
			if child is Light3D:
				child.light_cull_mask = 1

	door_hinge_l = coupe_model.find_child("DoorHinge_L", true, false) as Node3D
	steering_wheel = coupe_model.find_child("SteeringWheel", true, false) as Node3D
	if steering_wheel:
		steer_wheel_base_basis = steering_wheel.basis
	driver_avatar = coupe_model.find_child("DriverAvatar", true, false) as Node3D
	cam_interior = coupe_model.find_child("Cam_Interior", true, false) as Node3D


func _set_visual_layers_recursive(node: Node, layer_mask: int) -> void:
	if node is VisualInstance3D:
		node.layers = layer_mask
	for child in node.get_children():
		_set_visual_layers_recursive(child, layer_mask)


func _sync_from_game_state() -> void:
	if GameState == null:
		return
	var preset_id: String = GameState.settings.handling_preset
	if preset_id == "classic_arcade":
		handling_preset = HandlingPreset.CLASSIC_ARCADE
	else:
		handling_preset = HandlingPreset.SMOOTH_CRUISE

	if not self_driving:
		cruise_control = GameState.settings.default_auto_gas
	camera_mode = clampi(GameState.settings.camera_mode, 0, CAM_OFFSETS.size() - 1)
	steer_sensitivity = clamp(GameState.settings.steering_sensitivity, 0.5, 1.5)

	if driver_avatar:
		driver_avatar.visible = (camera_mode != 3)

	var m_active: bool = GameState.settings.is_mobile_hud_active()
	if minimap_hud != null and minimap_hud.has_method("set_mobile_layout"):
		minimap_hud.call("set_mobile_layout", m_active)
	if instrument_hud != null and instrument_hud.has_method("set_mobile_layout"):
		instrument_hud.call("set_mobile_layout", m_active)
	if mission_hud != null and mission_hud.has_method("set_mobile_layout"):
		mission_hud.call("set_mobile_layout", m_active)
	if radio_hud != null and radio_hud.has_method("set_mobile_layout"):
		radio_hud.call("set_mobile_layout", m_active)
	if community_hud != null and community_hud.has_method("set_mobile_layout"):
		community_hud.call("set_mobile_layout", m_active)
	if city_service_hud != null and city_service_hud.has_method("set_mobile_layout"):
		city_service_hud.call("set_mobile_layout", m_active)

	_update_steer_panel_layout()
	_refresh_mobile_hud()
	_sync_mode_buttons()


func _update_steer_panel_layout() -> void:
	var m_active: bool = GameState.settings.is_mobile_hud_active() if GameState != null else false
	var show_slider: bool = (not m_active) and (GameState != null and GameState.settings.show_touch_slider)
	if steer_slider:
		steer_slider.visible = show_slider
	if steer_hint:
		steer_hint.visible = show_slider

	var steer_panel := get_node_or_null("../HUD/SteerPanel") as Control
	if steer_panel == null:
		return
	if not steer_panel.has_meta("desk_bottom"):
		steer_panel.set_meta("desk_bottom", steer_panel.offset_bottom)
	var desk_bot: float = float(steer_panel.get_meta("desk_bottom"))
	var tools_opened: bool = (mobile_hud != null and mobile_hud.get("tools_open") == true)
	steer_panel.visible = (not m_active) or tools_opened
	if m_active:
		steer_panel.offset_top = -178.0
		steer_panel.offset_bottom = -130.0
	else:
		steer_panel.offset_bottom = desk_bot
		if radio_hud != null:
			steer_panel.offset_top = -114.0 if show_slider else -66.0


func _sync_environment_from_game_state() -> void:
	if GameState == null:
		return
	var profile: Dictionary = GameState.get_atmosphere_profile()
	headlights_on = bool(profile.get("auto_headlights", true))
	if headlights:
		headlights.visible = headlights_on
	_sync_mode_buttons()


func _toggle_handling_preset() -> void:
	var next_id: String = "classic_arcade" if handling_preset == HandlingPreset.SMOOTH_CRUISE else "smooth_cruise"
	if GameState != null:
		GameState.set_handling_preset(next_id)
	if handling_btn:
		handling_btn.release_focus()


func _toggle_headlights() -> void:
	headlights_on = not headlights_on
	if headlights:
		headlights.visible = headlights_on
	_sync_mode_buttons()
	if lights_btn:
		lights_btn.release_focus()


func is_ui_modal_open() -> bool:
	if get_tree() != null and get_tree().paused:
		return true
	if minimap_hud != null and minimap_hud.has_method("is_picker_open") and minimap_hud.call("is_picker_open") == true:
		return true
	if radio_hud != null and radio_hud.get("_open") == true:
		return true
	if mission_hud != null and (mission_hud.get("_drawer_open") == true or mission_hud.get("_open") == true):
		return true
	if community_hud != null and community_hud.get("_open") == true:
		return true
	if city_service_hud != null and (city_service_hud.get("_open") == true or city_service_hud.get("_drawer_open") == true):
		return true
	if instrument_hud != null and instrument_hud.get("telemetry_open") == true:
		return true
	return false


func is_mobile_hud_active() -> bool:
	return mobile_hud != null and mobile_hud.get("controls_active") == true


func add_car_camera_look(dx: float, dy: float) -> void:
	_car_cam_orbit_yaw = wrapf(_car_cam_orbit_yaw - dx * 0.0065, -PI, PI)
	_car_cam_orbit_pitch = clampf(_car_cam_orbit_pitch - dy * 0.0050, -0.35, 0.55)
	_car_cam_idle_t = 0.0


func reset_car_camera_orbit() -> void:
	_car_cam_orbit_yaw = 0.0
	_car_cam_orbit_pitch = 0.0
	_car_cam_zoom = 0.0
	_car_cam_idle_t = 0.0
	_car_cam_dragging = false


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		_car_cam_dragging = false


func _input(event: InputEvent) -> void:
	if not driver_in_car:
		_car_cam_dragging = false
		return
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if not mb.pressed and (mb.button_index == MOUSE_BUTTON_LEFT or mb.button_index == MOUSE_BUTTON_RIGHT or mb.button_index == MOUSE_BUTTON_MIDDLE):
			_car_cam_dragging = false


func _cycle_camera() -> void:
	if not driver_in_car:
		if driver_char != null and driver_char.has_method("recenter_camera"):
			driver_char.call("recenter_camera")
		if cam_btn:
			cam_btn.release_focus()
		return
	camera_mode = (camera_mode + 1) % CAM_OFFSETS.size()
	reset_car_camera_orbit()
	if driver_avatar:
		driver_avatar.visible = (camera_mode != 3)
	if GameState != null:
		GameState.settings.camera_mode = camera_mode
		GameState.apply_and_save_settings()
	_sync_mode_buttons()
	if cam_btn:
		cam_btn.release_focus()


func _toggle_cruise_control() -> void:
	cruise_control = not cruise_control
	if cruise_control:
		neutral_gear = false
		self_driving = false
		_clear_adas_state()
		var cur_kmh: float = linear_velocity.length() * 3.6
		if cur_kmh >= 32.0:
			cruise_target_kmh = clampf(round(cur_kmh / 5.0) * 5.0, 40.0, 210.0)
	if car_audio != null and car_audio.has_method("play_chime"):
		car_audio.call("play_chime")
	_sync_mode_buttons()
	if cruise_btn:
		cruise_btn.release_focus()


func _reset_sd_path_state() -> void:
	_sd_seg = null
	_sd_next_edge = {}
	_sd_lane_blend = 0.0
	_sd_turn_arc = PackedVector3Array()
	_sd_turn_arc_idx = 0
	_sd_in_turn = false
	_sd_pending_out_lane = 0


func _toggle_self_driving() -> void:
	self_driving = not self_driving
	if self_driving:
		neutral_gear = false
		cruise_control = false
		_reset_sd_path_state()
		_hands_off_sec = 0.0
		_low_conf_sec = 0.0
		_stage1_elapsed = 0.0
		_manual_alert_forced = false
	else:
		_clear_adas_state()
	if car_audio != null and car_audio.has_method("play_chime"):
		car_audio.call("play_chime")
	_sync_mode_buttons()
	if selfdrive_btn:
		selfdrive_btn.release_focus()


func _toggle_door() -> void:
	toggle_exit_enter_car()


func refuel_tank(target_pct: float = 100.0) -> void:
	fuel_pct = clampf(target_pct, 5.0, 100.0)
	telemetry.fuel_pct = fuel_pct


func apply_service_wash() -> void:
	refuel_tank(100.0)
	if coupe_model != null:
		_apply_paint_recursive(coupe_model, Color(-1.0, -1.0, -1.0), true)
	if car_audio != null and car_audio.has_method("play_chime"):
		car_audio.call("play_chime")


func set_body_paint_color(col: Color) -> void:
	if coupe_model != null:
		_apply_paint_recursive(coupe_model, col, true)


func _apply_paint_recursive(node: Node, col: Color, polish: bool) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_surface_override_material(s)
				if mat == null:
					mat = mi.mesh.surface_get_material(s)
				if mat is StandardMaterial3D:
					var sm := mat as StandardMaterial3D
					if sm.resource_name.contains("CarPaint") or sm.has_meta("is_car_paint"):
						var dup := sm if sm.has_meta("is_car_paint") else (sm.duplicate() as StandardMaterial3D)
						dup.set_meta("is_car_paint", true)
						if col.r >= 0.0:
							dup.albedo_color = col
						if polish:
							dup.roughness = 0.16
							dup.metallic = 0.28
						mi.set_surface_override_material(s, dup)
	for ch in node.get_children():
		_apply_paint_recursive(ch, col, polish)


func toggle_exit_enter_car() -> bool:
	if driver_in_car:
		if not _active_drive_zone.is_empty() and linear_velocity.length() * 3.6 < 18.0 and city_service_hud != null and city_service_hud.has_method("open_for_zone"):
			return bool(city_service_hud.call("open_for_zone", _active_drive_zone, self, car_audio, instrument_hud))
		return exit_car()
	if not _can_enter_car_now() and _world_spawner != null and driver_char != null and _world_spawner.has_method("get_nearby_interaction"):
		var info: Dictionary = _world_spawner.call("get_nearby_interaction", driver_char.global_position)
		if not info.is_empty() and _world_spawner.has_method("activate_interaction"):
			var ok: bool = _world_spawner.call("activate_interaction", info, driver_char, car_audio, instrument_hud) == true
			_refresh_mobile_hud()
			return ok
	return enter_car(false)


func exit_car() -> bool:
	if not driver_in_car:
		return true
	var spd_kmh := linear_velocity.length() * 3.6
	if spd_kmh > 14.0:
		if instrument_hud != null and instrument_hud.has_method("announce_street"):
			instrument_hud.call("announce_street", "Slow below 14 km/h to exit car")
		return false

	_active_drive_zone = {}
	if city_service_hud != null:
		if city_service_hud.has_method("set_prompt"):
			city_service_hud.call("set_prompt", {}, self, car_audio, instrument_hud)
		if city_service_hud.has_method("close_drawer"):
			city_service_hud.call("close_drawer")
	neutral_gear = false
	cruise_control = false
	self_driving = false
	_clear_adas_state()
	engine_force = 0.0
	brake = max_brake_force
	is_drifting = false
	_drift_intensity = 0.0
	_reverse_hold_timer = 0.0
	if _drift_smoke_l != null:
		_drift_smoke_l.emitting = false
	if _drift_smoke_r != null:
		_drift_smoke_r.emitting = false

	door_open = true
	_door_auto_close_timer = 0.85
	if car_audio != null and car_audio.has_method("play_door_sfx"):
		car_audio.call("play_door_sfx")
	if driver_avatar != null:
		driver_avatar.visible = false

	var exit_pos := _compute_safe_exit_pos()
	if driver_char == null:
		driver_char = DriverCharacterScript.new() as CharacterBody3D
		driver_char.name = "DriverCharacter"
		var par := get_parent()
		if par != null:
			par.add_child(driver_char)
		else:
			add_child(driver_char)
	var car_yaw := atan2(global_transform.basis.z.x, global_transform.basis.z.z)
	var init_cam_yaw := car_yaw + _car_cam_orbit_yaw
	driver_char.call("configure", self, car_audio, init_cam_yaw)
	reset_car_camera_orbit()
	driver_char.global_position = exit_pos
	driver_char.rotation.y = car_yaw
	driver_char.velocity = Vector3.ZERO
	driver_char.visible = true
	driver_char.process_mode = Node.PROCESS_MODE_INHERIT
	if mobile_hud != null:
		mobile_hud.set("driver_char", driver_char)
	if minimap_hud != null:
		minimap_hud.set("car", driver_char)

	driver_in_car = false
	_was_near_car_prompt = true
	if instrument_hud != null and instrument_hud.has_method("set_on_foot_mode"):
		instrument_hud.call("set_on_foot_mode", true)
	_sync_mode_buttons()
	_refresh_mobile_hud()
	if door_btn:
		door_btn.release_focus()
	if instrument_hud != null and instrument_hud.has_method("announce_street"):
		var mob_on: bool = GameState != null and GameState.settings.is_mobile_hud_active()
		instrument_hud.call("announce_street", "ON FOOT · DRAG TO LOOK · TAP ENTER" if mob_on else "ON FOOT · DRAG TO LOOK · [E] ENTER CAR")
	return true


func enter_car(force: bool = false) -> bool:
	if driver_in_car:
		return true
	if not force and not _can_enter_car_now():
		if instrument_hud != null and instrument_hud.has_method("announce_street"):
			var mob_on: bool = GameState != null and GameState.settings.is_mobile_hud_active()
			instrument_hud.call("announce_street", "Walk closer to the coupe to enter" if mob_on else "Walk closer to the coupe to enter [E]")
		return false

	if _world_spawner != null and driver_char != null and _world_spawner.has_method("force_exit_to_exterior"):
		_world_spawner.call("force_exit_to_exterior", driver_char)
	if mobile_hud != null and mobile_hud.has_method("set_interact_prompt"):
		mobile_hud.call("set_interact_prompt", "")

	door_open = true
	_door_auto_close_timer = 0.70
	if car_audio != null and car_audio.has_method("play_door_sfx"):
		car_audio.call("play_door_sfx")
	if driver_char != null:
		driver_char.visible = false
		driver_char.process_mode = Node.PROCESS_MODE_DISABLED
		driver_char.set("touch_move", Vector2.ZERO)
		driver_char.set("hud_move", Vector2.ZERO)
		driver_char.set("_cam_dragging", false)
	reset_car_camera_orbit()
	if driver_avatar != null:
		driver_avatar.visible = (camera_mode != 3)
	if minimap_hud != null:
		minimap_hud.set("car", self)

	driver_in_car = true
	_was_near_car_prompt = false
	if instrument_hud != null and instrument_hud.has_method("set_on_foot_mode"):
		instrument_hud.call("set_on_foot_mode", false)
	_sync_mode_buttons()
	_refresh_mobile_hud()
	if door_btn:
		door_btn.release_focus()
	return true


func _can_enter_car_now() -> bool:
	if driver_in_car or driver_char == null:
		return false
	if driver_char.get_meta("in_interior", false) == true or absf(driver_char.global_position.y - global_position.y) > 4.0:
		return false
	var dp := Vector2(driver_char.global_position.x - global_position.x, driver_char.global_position.z - global_position.z).length()
	return dp <= 4.8


func get_active_actor_position() -> Vector3:
	if not driver_in_car and driver_char != null and is_instance_valid(driver_char):
		return driver_char.global_position
	return global_position


func is_on_foot() -> bool:
	return not driver_in_car


func _compute_safe_exit_pos() -> Vector3:
	var candidates := [
		global_transform * Vector3(1.75, 0.35, 0.15),
		global_transform * Vector3(-1.75, 0.35, 0.15),
		global_transform * Vector3(0.0, 0.35, -3.20),
	]
	var space := get_world_3d().direct_space_state if get_world_3d() != null else null
	var origin_center := global_position + Vector3(0.0, 0.7, 0.0)
	for cand in candidates:
		var blocked := false
		if space != null:
			var q_wall := PhysicsRayQueryParameters3D.create(origin_center, cand + Vector3(0.0, 0.4, 0.0))
			q_wall.exclude = [get_rid()]
			if not space.intersect_ray(q_wall).is_empty():
				blocked = true
		if not blocked:
			return _snap_to_ground(cand, space)
	return _snap_to_ground(candidates[0], space)


func _snap_to_ground(pos: Vector3, space: PhysicsDirectSpaceState3D) -> Vector3:
	if space == null:
		return pos
	var q_dn := PhysicsRayQueryParameters3D.create(pos + Vector3(0.0, 1.4, 0.0), pos + Vector3(0.0, -4.0, 0.0))
	q_dn.exclude = [get_rid()]
	var hit := space.intersect_ray(q_dn)
	if not hit.is_empty():
		var hp: Vector3 = hit["position"]
		return Vector3(pos.x, hp.y + 0.08, pos.z)
	return pos


func _toggle_map_picker() -> void:
	if minimap_hud != null and minimap_hud.has_method("toggle_picker"):
		minimap_hud.call("toggle_picker")
	_sync_mode_buttons()
	if map_btn:
		map_btn.release_focus()


func _toggle_radio_drawer() -> void:
	if radio_hud != null and radio_hud.has_method("toggle_drawer"):
		radio_hud.call("toggle_drawer")
	else:
		_cycle_radio()
	_sync_mode_buttons()
	if radio_btn:
		radio_btn.release_focus()


func _toggle_missions_drawer() -> void:
	if mission_hud != null and mission_hud.has_method("toggle_drawer"):
		mission_hud.call("toggle_drawer")
	_sync_mode_buttons()
	if missions_btn:
		missions_btn.release_focus()


func _toggle_telemetry_drawer() -> void:
	if instrument_hud != null and instrument_hud.has_method("toggle_telemetry_drawer"):
		instrument_hud.call("toggle_telemetry_drawer")
	_sync_mode_buttons()
	if telemetry_btn:
		telemetry_btn.release_focus()


func _toggle_community_hub() -> void:
	if community_hud != null and community_hud.has_method("toggle_hub"):
		community_hud.call("toggle_hub")
	_sync_mode_buttons()


func _cycle_radio() -> void:
	if car_audio != null and car_audio.has_method("cycle_radio"):
		var station: String = str(car_audio.call("cycle_radio"))
		if instrument_hud != null and instrument_hud.has_method("announce_street"):
			instrument_hud.call("announce_street", station)
	if radio_btn:
		radio_btn.release_focus()


func toggle_neutral() -> bool:
	set_neutral(not neutral_gear)
	return neutral_gear


func set_neutral(enabled: bool) -> void:
	if enabled:
		cruise_control = false
		self_driving = false
		_clear_adas_state()
		neutral_gear = true
		engine_force = 0.0
		_neutral_rpm_norm = clampf(telemetry.rpm_norm, 0.14, 0.95)
		_neutral_limiter_phase = 0.0
		if car_audio != null and car_audio.has_method("play_paddle_shift"):
			car_audio.call("play_paddle_shift", false)
		if instrument_hud != null and instrument_hud.has_method("announce_street"):
			var mob_on: bool = GameState != null and GameState.settings.is_mobile_hud_active()
			instrument_hud.call("announce_street", "NEUTRAL — FREE REV" if mob_on else "NEUTRAL [V] — FREE REV")
	else:
		neutral_gear = false
		current_gear = maxi(current_gear, 1)
		if car_audio != null and car_audio.has_method("play_paddle_shift"):
			car_audio.call("play_paddle_shift", true)
		if instrument_hud != null and instrument_hud.has_method("announce_street"):
			instrument_hud.call("announce_street", ("MANUAL M%d" % current_gear) if transmission_manual else "DRIVE ENGAGED")
	_sync_mode_buttons()


func paddle_shift_up() -> bool:
	if self_driving:
		return false
	if neutral_gear:
		neutral_gear = false
		transmission_manual = true
		current_gear = 1
		if car_audio != null and car_audio.has_method("play_paddle_shift"):
			car_audio.call("play_paddle_shift", true)
		_sync_mode_buttons()
		if paddle_up_btn:
			paddle_up_btn.release_focus()
		return true
	transmission_manual = true
	if current_gear < 1:
		current_gear = 1
	elif current_gear < 6:
		var win := telemetry.shift_window_norm
		if win >= 0.78 and win <= 0.95:
			telemetry.last_shift_feedback = "PERFECT SHIFT"
			telemetry.last_shift_ms = clampi(int(round(_optimal_zone_sec * 1000.0)), 42, 950)
			if car_audio != null and car_audio.has_method("play_chime"):
				car_audio.call("play_chime")
		elif win > 0.95:
			telemetry.last_shift_feedback = "LATE / REDLINE"
			telemetry.last_shift_ms = clampi(int(round(_optimal_zone_sec * 1000.0)), 180, 999)
		else:
			telemetry.last_shift_feedback = "EARLY SHIFT"
			telemetry.last_shift_ms = clampi(int(round((0.78 - win) * 1000.0)), 50, 780)
		if telemetry.rpm_norm > 0.65 and car_audio != null and car_audio.has_method("play_exhaust_pop"):
			car_audio.call("play_exhaust_pop", 0.75)
		telemetry.last_shift_timer = 2.1
		current_gear += 1
		_shift_cut_timer = 0.06
		_rpm_blip = 0.0
		_optimal_zone_sec = 0.0
	else:
		_sync_mode_buttons()
		return false
	if car_audio != null and car_audio.has_method("play_paddle_shift"):
		car_audio.call("play_paddle_shift", true)
	_sync_mode_buttons()
	if paddle_up_btn:
		paddle_up_btn.release_focus()
	return true


func paddle_shift_down() -> bool:
	if self_driving:
		return false
	if neutral_gear:
		neutral_gear = false
		transmission_manual = true
		current_gear = 1
		if car_audio != null and car_audio.has_method("play_paddle_shift"):
			car_audio.call("play_paddle_shift", false)
		_sync_mode_buttons()
		if paddle_down_btn:
			paddle_down_btn.release_focus()
		return true
	transmission_manual = true
	if current_gear <= 1:
		current_gear = 1
		_sync_mode_buttons()
		return false
	var target_g: int = current_gear - 1
	var cur_kmh: float = linear_velocity.length() * 3.6
	if cur_kmh > GEAR_MAX_KMH[target_g - 1] + 18.0:
		if instrument_hud != null and instrument_hud.has_method("announce_street"):
			instrument_hud.call("announce_street", "DOWNSHIFT BLOCKED — REV LIMIT")
		if car_audio != null and car_audio.has_method("play_adas_nudge"):
			car_audio.call("play_adas_nudge")
		_sync_mode_buttons()
		return false
	current_gear = target_g
	_rpm_blip = 0.24
	_optimal_zone_sec = 0.0
	telemetry.last_shift_feedback = "REV MATCH!"
	telemetry.last_shift_ms = 60
	telemetry.last_shift_timer = 1.6
	if telemetry.rpm_norm > 0.65 and car_audio != null and car_audio.has_method("play_exhaust_pop"):
		car_audio.call("play_exhaust_pop", 0.75)
	if car_audio != null and car_audio.has_method("play_paddle_shift"):
		car_audio.call("play_paddle_shift", false)
	_sync_mode_buttons()
	if paddle_down_btn:
		paddle_down_btn.release_focus()
	return true


func toggle_transmission_mode() -> void:
	neutral_gear = false
	transmission_manual = not transmission_manual
	if current_gear < 1:
		current_gear = 1
	if car_audio != null and car_audio.has_method("play_paddle_shift"):
		car_audio.call("play_paddle_shift", not transmission_manual)
	if instrument_hud != null and instrument_hud.has_method("announce_street"):
		var mob_on: bool = GameState != null and GameState.settings.is_mobile_hud_active()
		var man_lbl := "MANUAL PADDLES" if mob_on else "MANUAL PADDLES [Q / F]"
		var auto_lbl := "AUTO TRANSMISSION" if mob_on else "AUTO TRANSMISSION [D]"
		instrument_hud.call("announce_street", man_lbl if transmission_manual else auto_lbl)
	_sync_mode_buttons()


func acknowledge_adas_hands() -> void:
	_hands_off_sec = 0.0
	_low_conf_sec = 0.0
	_stage1_elapsed = 0.0
	_adas_grace_timer = 3.0
	_manual_alert_forced = false
	_manual_alert_reason = ""
	telemetry.hands_off_sec = 0.0
	telemetry.sd_confidence_pct = maxf(telemetry.sd_confidence_pct, 82.0)
	telemetry.adas_alert_level = 0
	telemetry.adas_alert_reason = ""
	telemetry.adas_min_risk_braking = false
	_prev_alert_level = 0
	if car_audio != null and car_audio.has_method("play_chime"):
		car_audio.call("play_chime")


func trigger_adas_assistance_alert(reason: String = "ASSISTANCE NEEDED — TAKE OVER") -> void:
	if not self_driving:
		self_driving = true
		cruise_control = false
		_sd_seg = null
	_manual_alert_forced = true
	_manual_alert_reason = reason
	telemetry.adas_alert_level = 2
	telemetry.adas_alert_reason = reason
	telemetry.adas_min_risk_braking = true
	_prev_alert_level = 2
	_alert_sound_cd = 1.35
	if car_audio != null and car_audio.has_method("play_adas_takeover"):
		car_audio.call("play_adas_takeover")
	_sync_mode_buttons()


func _on_adas_test_clicked() -> void:
	trigger_adas_assistance_alert("MANUAL CHECK — I NEED ASSISTANCE")


func _clear_adas_state() -> void:
	_hands_off_sec = 0.0
	_low_conf_sec = 0.0
	_stage1_elapsed = 0.0
	_alert_sound_cd = 0.0
	_prev_alert_level = 0
	_manual_alert_forced = false
	_manual_alert_reason = ""
	telemetry.hands_off_sec = 0.0
	telemetry.adas_alert_level = 0
	telemetry.adas_alert_reason = ""
	telemetry.adas_min_risk_braking = false


func set_gps_destination(landmark_id: String, auto_drive: bool = false) -> bool:
	if road_network == null:
		return false
	for lm in road_network.landmarks:
		if str(lm.get("id", "")) == landmark_id:
			var tgt_node := int(lm.get("node_id", -1))
			var pp: Array = lm.get("park_pos", [0, 0, 0])
			var park_v := Vector3(float(pp[0]), float(pp[1]), float(pp[2]))
			var route := road_network.find_route_to_node(global_position, global_transform.basis.z, tgt_node, park_v)
			if route.is_empty():
				return false
			nav_route_points = route.get("points", PackedVector3Array())
			nav_route_idx = 0
			nav_landmark_id = landmark_id
			nav_landmark_name = str(lm.get("name", "Destination"))
			nav_target_pos = park_v
			if minimap_hud != null and minimap_hud.has_method("set_route"):
				minimap_hud.call("set_route", nav_route_points, landmark_id)
			if instrument_hud != null and instrument_hud.has_method("announce_street"):
				instrument_hud.call("announce_street", "GPS -> " + nav_landmark_name)
			if auto_drive:
				self_driving = true
				cruise_control = false
				_reset_sd_path_state()
			_sync_mode_buttons()
			return true
	return false


func _on_landmark_selected(landmark_id: String, auto_drive: bool) -> void:
	set_gps_destination(landmark_id, auto_drive)


func _on_route_cleared() -> void:
	nav_route_points = PackedVector3Array()
	nav_route_idx = 0
	nav_landmark_id = ""
	nav_landmark_name = ""


func _sync_mode_buttons() -> void:
	var cfg: Dictionary = HANDLING_CONFIGS[handling_preset]
	if handling_btn:
		if handling_btn.has_method("set_active_state"):
			handling_btn.call("set_active_state", handling_preset == HandlingPreset.CLASSIC_ARCADE, "Handling: %s [H]" % cfg["name"])
		else:
			handling_btn.text = "Handling: %s [H]" % cfg["name"]
	if cruise_btn:
		var c_lbl: String = ("Cruise: %d km/h [T]" % int(round(cruise_target_kmh))) if cruise_control else "Cruise Control [T]"
		if cruise_btn.has_method("set_active_state"):
			cruise_btn.call("set_active_state", cruise_control, c_lbl)
		else:
			cruise_btn.text = ("Cruise Control: %d [T]" % int(round(cruise_target_kmh))) if cruise_control else "Cruise Control: OFF [T]"
	if selfdrive_btn:
		if selfdrive_btn.has_method("set_active_state"):
			selfdrive_btn.call("set_active_state", self_driving, "Self-Driving [Z]")
		else:
			selfdrive_btn.text = "Self-Driving: %s [Z]" % ("ON" if self_driving else "OFF")
	if door_btn:
		var d_lbl := "Enter Car [E]" if not driver_in_car else "Exit / Door [E]"
		if door_btn.has_method("set_active_state"):
			door_btn.call("set_active_state", door_open or not driver_in_car, d_lbl)
		else:
			door_btn.text = "On Foot: Enter [E]" if not driver_in_car else ("Door: %s [E]" % ("OPEN" if door_open else "CLOSED"))
	if paddle_down_btn and paddle_down_btn.has_method("set_active_state"):
		paddle_down_btn.call("set_active_state", transmission_manual, "Shift Down [Q]")
	if paddle_up_btn and paddle_up_btn.has_method("set_active_state"):
		paddle_up_btn.call("set_active_state", transmission_manual, "Shift Up [F]")
	if lights_btn and lights_btn.has_method("set_active_state"):
		lights_btn.call("set_active_state", headlights_on, "Headlights [L]")
	if cam_btn and cam_btn.has_method("set_active_state"):
		cam_btn.call("set_active_state", camera_mode == 3, "Camera: %s [C]" % CAM_NAMES[camera_mode])
	if telemetry_btn and telemetry_btn.has_method("set_active_state"):
		var t_open := instrument_hud != null and bool(instrument_hud.get("telemetry_open"))
		telemetry_btn.call("set_active_state", t_open, "ADAS Telemetry [I]")
	if radio_btn and radio_btn.has_method("set_active_state"):
		var r_open := radio_hud != null and bool(radio_hud.get("_open"))
		radio_btn.call("set_active_state", r_open, "Radio & Media [N]")
	if missions_btn and missions_btn.has_method("set_active_state"):
		var m_open := mission_hud != null and bool(mission_hud.get("_drawer_open"))
		missions_btn.call("set_active_state", m_open, "Coastal Tasks [J]")
	if map_btn and map_btn.has_method("set_active_state"):
		map_btn.call("set_active_state", nav_landmark_id != "", "GPS Map [M]")


func _on_slider_drag_started() -> void:
	slider_dragging = true


func _on_slider_drag_ended(_value_changed: bool) -> void:
	slider_dragging = false
	slider_target_steer = 0.0
	if steer_slider:
		steer_slider.set_value_no_signal(0.0)
		steer_slider.release_focus()


func _on_slider_value_changed(val: float) -> void:
	if slider_dragging:
		slider_target_steer = clamp(-val * steer_sensitivity, -1.0, 1.0)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("headlights_toggle"):
		_toggle_headlights()
	elif event.is_action_pressed("handling_toggle"):
		_toggle_handling_preset()
	elif event.is_action_pressed("autopilot_toggle"):
		_toggle_self_driving()
	elif event.is_action_pressed("chill_gas_toggle"):
		_toggle_cruise_control()
	elif event.is_action_pressed("door_toggle"):
		_toggle_door()
	elif event.is_action_pressed("camera_cycle"):
		_cycle_camera()
	elif event.is_action_pressed("map_toggle"):
		_toggle_map_picker()
	elif event.is_action_pressed("radio_cycle"):
		_toggle_radio_drawer()
	elif event.is_action_pressed("missions_toggle"):
		_toggle_missions_drawer()
	elif event.is_action_pressed("telemetry_toggle"):
		_toggle_telemetry_drawer()
	elif event.is_action_pressed("shift_down"):
		if driver_in_car:
			paddle_shift_down()
	elif event.is_action_pressed("shift_up"):
		if driver_in_car:
			paddle_shift_up()
	elif event.is_action_pressed("transmission_toggle"):
		toggle_transmission_mode()
	elif event.is_action_pressed("neutral_toggle"):
		toggle_neutral()
	elif event.is_action_pressed("adas_acknowledge"):
		acknowledge_adas_hands()
	elif event.is_action_pressed("adas_test_alert"):
		_on_adas_test_clicked()
	elif event.is_action_pressed("community_hub_toggle"):
		_toggle_community_hub()
	elif event.is_action_pressed("cruise_speed_up"):
		cruise_target_kmh = clampf(cruise_target_kmh + 10.0, 30.0, 210.0)
		if not cruise_control and not self_driving:
			cruise_control = true
		_sync_mode_buttons()
	elif event.is_action_pressed("cruise_speed_down"):
		cruise_target_kmh = clampf(cruise_target_kmh - 10.0, 30.0, 210.0)
		if not cruise_control and not self_driving:
			cruise_control = true
		_sync_mode_buttons()
	elif event.is_action_pressed("reset_car"):
		_reset_to_start()
	elif driver_in_car and (camera_mode == 0 or camera_mode == 1) and not is_ui_modal_open():
		if event is InputEventMouseButton:
			var mb := event as InputEventMouseButton
			if mb.button_index == MOUSE_BUTTON_WHEEL_UP:
				if mb.pressed:
					_car_cam_zoom = clampf(_car_cam_zoom - 0.4, -1.6, 2.8)
			elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN:
				if mb.pressed:
					_car_cam_zoom = clampf(_car_cam_zoom + 0.4, -1.6, 2.8)
			elif mb.button_index == MOUSE_BUTTON_RIGHT or mb.button_index == MOUSE_BUTTON_MIDDLE:
				_car_cam_dragging = mb.pressed
			elif mb.button_index == MOUSE_BUTTON_LEFT:
				if mb.device != InputEvent.DEVICE_ID_EMULATION and not is_mobile_hud_active():
					_car_cam_dragging = mb.pressed
		elif event is InputEventMouseMotion and _car_cam_dragging:
			var mm := event as InputEventMouseMotion
			if mm.device != InputEvent.DEVICE_ID_EMULATION:
				add_car_camera_look(mm.relative.x, mm.relative.y)
		elif event is InputEventPanGesture:
			var pg := event as InputEventPanGesture
			add_car_camera_look(pg.delta.x * 16.0, pg.delta.y * 12.0)


func _reset_to_start() -> void:
	if not driver_in_car:
		enter_car(true)
	global_transform = spawn_transform
	linear_velocity = Vector3.ZERO
	angular_velocity = Vector3.ZERO
	steering = 0.0
	steer_virtual = 0.0
	engine_force = 0.0
	brake = 0.0
	neutral_gear = false
	current_gear = 1
	_neutral_rpm_norm = 0.14
	_neutral_limiter_phase = 0.0
	is_drifting = false
	_drift_intensity = 0.0
	_reverse_hold_timer = 0.0
	_reset_sd_path_state()
	telemetry.is_drifting = false
	telemetry.drift_angle_deg = 0.0
	if _drift_smoke_l != null:
		_drift_smoke_l.emitting = false
	if _drift_smoke_r != null:
		_drift_smoke_r.emitting = false
	if wheel_fl:
		wheel_fl.wheel_friction_slip = 1.9
	if wheel_fr:
		wheel_fr.wheel_friction_slip = 1.9
	if wheel_rl:
		wheel_rl.wheel_friction_slip = 2.1
	if wheel_rr:
		wheel_rr.wheel_friction_slip = 2.1
	_rpm_blip = 0.0
	_shift_cut_timer = 0.0
	_sd_seg = null
	_clear_adas_state()
	_street_tracker.reset()


func _physics_process(delta: float) -> void:
	var speed_kmh: float = linear_velocity.length() * 3.6
	var forward_dot: float = linear_velocity.dot(global_transform.basis.z)
	var throttle_for_audio: float = 0.0

	_rpm_blip = maxf(0.0, _rpm_blip - 1.4 * delta)
	_shift_cut_timer = maxf(0.0, _shift_cut_timer - delta)
	var accel_mps2: float = (forward_dot - _prev_forward_mps) / maxf(delta, 0.001)
	_prev_forward_mps = forward_dot
	telemetry.longitudinal_accel_mps2 = lerpf(telemetry.longitudinal_accel_mps2, accel_mps2, clampf(8.0 * delta, 0.0, 1.0))

	if _door_auto_close_timer > 0.0:
		_door_auto_close_timer -= delta
		if _door_auto_close_timer <= 0.0:
			door_open = false
			_sync_mode_buttons()

	if global_position.y < -3.0:
		_reset_to_start()
		return

	if not driver_in_car:
		engine_force = 0.0
		brake = max_brake_force
		steering = move_toward(steering, 0.0, 4.0 * delta)
		is_drifting = false
		_drift_intensity = 0.0
		telemetry.is_drifting = false
		telemetry.drift_angle_deg = 0.0
		if _drift_smoke_l != null:
			_drift_smoke_l.emitting = false
		if _drift_smoke_r != null:
			_drift_smoke_r.emitting = false
		_apply_stability_assists()
		_animate_rig(delta)
		if driver_char != null and is_instance_valid(driver_char):
			if driver_char.has_method("update_camera"):
				driver_char.call("update_camera", chase_cam, delta)
			var mob_on: bool = GameState != null and GameState.settings.is_mobile_hud_active()
			var can_ent := _can_enter_car_now()
			var interact_lbl := ""
			if not can_ent and _world_spawner != null and _world_spawner.has_method("get_nearby_interaction"):
				var info: Dictionary = _world_spawner.call("get_nearby_interaction", driver_char.global_position)
				if not info.is_empty():
					interact_lbl = str(info.get("label", "ENTER"))
					var key_hint := "Tap " + interact_lbl if mob_on else "[E] " + str(info.get("action", "enter")).to_upper() + " " + str(info.get("title", ""))
					if _last_interact_prompt != interact_lbl and instrument_hud != null and instrument_hud.has_method("announce_street"):
						instrument_hud.call("announce_street", key_hint)
			_last_interact_prompt = interact_lbl
			if mobile_hud != null and mobile_hud.has_method("set_interact_prompt"):
				mobile_hud.call("set_interact_prompt", interact_lbl)
			if can_ent and not _was_near_car_prompt and instrument_hud != null and instrument_hud.has_method("announce_street"):
				instrument_hud.call("announce_street", "Tap ENTER to get in" if mob_on else "Press [E] or Tap Enter Car")
			_was_near_car_prompt = can_ent
		_update_powertrain_telemetry(speed_kmh, 0.0, 100.0, false, delta)
		_update_hud_and_audio(0.0, 0.0, delta)
		_refresh_mobile_hud()
		return

	if _city_hubs != null and _city_hubs.has_method("get_nearby_drive_zone"):
		var dz: Dictionary = _city_hubs.call("get_nearby_drive_zone", global_position)
		if not dz.is_empty() and speed_kmh < 18.0:
			_active_drive_zone = dz
			if city_service_hud != null and city_service_hud.has_method("set_prompt"):
				city_service_hud.call("set_prompt", dz, self, car_audio, instrument_hud)
			if mobile_hud != null and mobile_hud.has_method("set_interact_prompt"):
				mobile_hud.call("set_interact_prompt", str(dz.get("short_label", "OPEN")))
		else:
			_active_drive_zone = {}
			if city_service_hud != null and city_service_hud.has_method("set_prompt"):
				city_service_hud.call("set_prompt", {}, self, car_audio, instrument_hud)
			if mobile_hud != null and mobile_hud.has_method("set_interact_prompt"):
				mobile_hud.call("set_interact_prompt", "")

	if external_test_override:
		_apply_stability_assists()
		_animate_rig(delta)
		_update_chase_camera(delta, speed_kmh)
		_update_powertrain_telemetry(speed_kmh, 0.25, 0.0, false, delta)
		_update_hud_and_audio(speed_kmh, 0.25, delta)
		return

	var cfg: Dictionary = HANDLING_CONFIGS[handling_preset]
	var touch_on: bool = mobile_hud != null and mobile_hud.get("controls_active") == true
	var touch_th: float = float(mobile_hud.get("throttle_output")) if touch_on else 0.0
	var touch_st: float = float(mobile_hud.get("steer_output")) if touch_on else 0.0
	var touch_dr: bool = (mobile_hud.get("drift_held") == true) if touch_on else false
	var throttle_input: float = clampf(Input.get_axis("brake", "accelerate") + touch_th, -1.0, 1.0)
	var key_steer_input: float = clampf(Input.get_axis("steer_right", "steer_left") + touch_st, -1.0, 1.0)
	var handbraking: bool = Input.is_action_pressed("handbrake") or touch_dr

	var speed_ratio: float = clamp(speed_kmh / 165.0, 0.0, 1.0)
	var base_hi_steer: float = float(cfg["high_speed_max_steer"])
	var effective_hi_steer: float = lerpf(base_hi_steer, base_hi_steer * 0.56, clampf((speed_kmh - 105.0) / 85.0, 0.0, 1.0))
	var current_max_steer: float = lerp(
		float(cfg["low_speed_max_steer"]),
		effective_hi_steer,
		pow(speed_ratio, 0.85)
	)

	var braking_pct: float = 0.0
	var reversing_now: bool = false

	# Query forward radar / lead vehicle telemetry continuously so Cruise / ADAS have live feed
	var fwd_flat := Vector3(global_transform.basis.z.x, 0.0, global_transform.basis.z.z).normalized()
	_sample_acc_lead_telemetry(fwd_flat, forward_dot)

	if self_driving:
		if abs(key_steer_input) >= 0.42 or slider_dragging or throttle_input < -0.15 or handbraking:
			self_driving = false
			_clear_adas_state()
			_sync_mode_buttons()
		else:
			if telemetry.adas_alert_level > 0 and abs(key_steer_input) > 0.08:
				acknowledge_adas_hands()
			is_drifting = false
			_drift_intensity = 0.0
			telemetry.is_drifting = false
			telemetry.drift_angle_deg = 0.0
			if _drift_smoke_l != null:
				_drift_smoke_l.emitting = false
			if _drift_smoke_r != null:
				_drift_smoke_r.emitting = false
			throttle_for_audio = _step_self_driving(delta, speed_kmh, forward_dot, current_max_steer)
			braking_pct = clampf(brake / maxf(max_brake_force, 1.0) * 100.0, 0.0, 100.0)

	if not self_driving:
		telemetry.sd_active = false
		if slider_dragging:
			steer_virtual = move_toward(steer_virtual, slider_target_steer, 7.5 * steer_sensitivity * delta)
		elif abs(key_steer_input) > 0.01:
			var rate: float = float(cfg["steer_turn_in_speed"]) * steer_sensitivity
			if sign(key_steer_input) != sign(steer_virtual) and abs(steer_virtual) > 0.05:
				rate *= float(cfg["steer_counter_boost"])
			steer_virtual = move_toward(steer_virtual, key_steer_input, rate * delta)
		else:
			steer_virtual = move_toward(steer_virtual, 0.0, float(cfg["steer_return_speed"]) * delta)

		var curved_steer: float = sign(steer_virtual) * pow(abs(steer_virtual), float(cfg["steer_curve_exponent"]))
		var target_wheel_angle: float = curved_steer * current_max_steer

		var slip_deg := 0.0
		var slip_angle := 0.0
		var vel_len_xz := Vector2(linear_velocity.x, linear_velocity.z).length()
		if vel_len_xz > 1.8:
			var vel_flat: Vector3 = Vector3(linear_velocity.x, 0.0, linear_velocity.z).normalized()
			slip_angle = fwd_flat.signed_angle_to(vel_flat, Vector3.UP)
			slip_deg = rad_to_deg(slip_angle)

		var drifting_now := handbraking or is_drifting
		var eff_max_steer: float = maxf(current_max_steer, 0.29) if (drifting_now and speed_kmh >= 18.0) else current_max_steer
		var want_drift: bool = handbraking and speed_kmh >= 18.0 and forward_dot > 0.8 and (absf(steer_virtual) > 0.06 or is_drifting or absf(slip_deg) >= 6.0)
		var recovering_slide: bool = (not want_drift) and (is_drifting or (absf(slip_deg) >= 6.0 and vel_len_xz > 1.8 and forward_dot > 0.4))

		if vel_len_xz > 1.8 and forward_dot > 0.4:
			var slip_corr := float(cfg["slip_assist_strength"])
			if want_drift:
				slip_corr *= 0.14
			elif recovering_slide:
				# Counter-steer front tires toward velocity on drift exit so they roll cleanly instead of plowing
				slip_corr = maxf(slip_corr, 0.72 if absf(steer_virtual) < 0.25 else 0.42)
			target_wheel_angle = clamp(
				target_wheel_angle + slip_angle * slip_corr,
				-eff_max_steer,
				eff_max_steer
			)
		elif drifting_now and speed_kmh >= 18.0:
			target_wheel_angle = clamp(target_wheel_angle, -eff_max_steer, eff_max_steer)

		steering = target_wheel_angle

		# GT Drift & Rear Slip Governor: handbrake [Space / DRIFT] at >=18 km/h induces controlled oversteer
		var front_slip := 2.15 if want_drift else 1.92
		var rear_slip := 1.10 if want_drift else (lerpf(1.22, 2.12, clampf(1.0 - (absf(slip_deg) - 6.0) / 28.0, 0.0, 1.0)) if recovering_slide else 2.12)
		var grip_blend := clampf((8.5 if want_drift else 12.0) * delta, 0.0, 1.0)
		if wheel_fl:
			wheel_fl.wheel_friction_slip = lerpf(wheel_fl.wheel_friction_slip, front_slip, grip_blend)
		if wheel_fr:
			wheel_fr.wheel_friction_slip = lerpf(wheel_fr.wheel_friction_slip, front_slip, grip_blend)
		if wheel_rl:
			wheel_rl.wheel_friction_slip = lerpf(wheel_rl.wheel_friction_slip, rear_slip, grip_blend)
		if wheel_rr:
			wheel_rr.wheel_friction_slip = lerpf(wheel_rr.wheel_friction_slip, rear_slip, grip_blend)

		is_drifting = want_drift or (absf(slip_deg) >= 8.0 and speed_kmh >= 18.0 and forward_dot > 0.6)
		if want_drift:
			var target_slip := clampf(24.0 * clampf(absf(steer_virtual), 0.35, 1.0), 10.0, 26.0)
			# Predictive slip accounts for yaw rate so the rear breaks traction crisply without spinning past ~30 deg
			var pred_slip := absf(slip_deg - rad_to_deg(angular_velocity.y) * 0.14)
			if absf(slip_deg) < target_slip and pred_slip < target_slip * 1.12:
				var frac := clampf((target_slip - pred_slip * 0.65) / maxf(target_slip, 1.0), 0.0, 1.0)
				var init_tq := steer_virtual * 1750.0 * clampf(speed_kmh / 48.0, 0.45, 1.05) * (0.30 + 0.70 * frac)
				apply_torque(Vector3(0.0, init_tq - angular_velocity.y * 950.0, 0.0))
			else:
				var excess := maxf(absf(slip_deg), pred_slip) - target_slip
				var gov_sign := signf(slip_deg) if absf(slip_deg) > 1.5 else -signf(angular_velocity.y)
				var gov_tq := gov_sign * maxf(excess, 0.0) * 420.0 - angular_velocity.y * 2600.0
				apply_torque(Vector3(0.0, clampf(gov_tq, -12000.0, 12000.0), 0.0))
		elif recovering_slide and absf(slip_deg) >= 3.5:
			# Assertive yaw straightening when drift is released so car snaps back onto forward drive rapidly
			var exit_tq := clampf(slip_deg, -45.0, 45.0) * 185.0 - angular_velocity.y * 3400.0
			apply_torque(Vector3(0.0, clampf(exit_tq, -14000.0, 14000.0), 0.0))
		elif absf(steer_virtual) < 0.05 and speed_kmh > 10.0 and not is_drifting:
			apply_torque(Vector3(0.0, -angular_velocity.y * float(cfg["yaw_damping_strength"]), 0.0))

		telemetry.is_drifting = is_drifting
		telemetry.drift_angle_deg = absf(slip_deg) if is_drifting else 0.0
		if is_drifting:
			drift_score += absf(slip_deg) * (speed_kmh / 30.0) * delta
			_drift_intensity = clampf((absf(slip_deg) - 7.0) / 28.0, 0.0, 1.0)
			if want_drift and _drift_intensity < 0.35:
				_drift_intensity = 0.35
		else:
			_drift_intensity = move_toward(_drift_intensity, 0.0, 3.5 * delta)
		telemetry.drift_score = drift_score

		var rear_contact := (wheel_rl != null and wheel_rl.is_in_contact()) or (wheel_rr != null and wheel_rr.is_in_contact())
		var smoke_on := is_drifting and rear_contact
		if _drift_smoke_l != null:
			_drift_smoke_l.emitting = smoke_on
		if _drift_smoke_r != null:
			_drift_smoke_r.emitting = smoke_on

		if cruise_control and (throttle_input < -0.15 or (handbraking and not want_drift and throttle_input <= 0.02)):
			cruise_control = false
			_sync_mode_buttons()

		var any_wheel_grounded := rear_contact or (wheel_fl != null and wheel_fl.is_in_contact()) or (wheel_fr != null and wheel_fr.is_in_contact())
		if neutral_gear:
			_reverse_hold_timer = 0.0
			engine_force = 0.0
			is_drifting = false
			_drift_intensity = 0.0
			telemetry.is_drifting = false
			telemetry.drift_angle_deg = 0.0
			if _drift_smoke_l != null:
				_drift_smoke_l.emitting = false
			if _drift_smoke_r != null:
				_drift_smoke_r.emitting = false
			throttle_for_audio = maxf(throttle_input, 0.0)
			if handbraking:
				brake = max_brake_force * 1.15
				braking_pct = 100.0
			elif throttle_input < 0.0:
				brake = abs(throttle_input) * max_brake_force
				braking_pct = clampf(abs(throttle_input) * 100.0, 0.0, 100.0)
			elif speed_kmh < 2.5:
				brake = max_brake_force * 0.55
				braking_pct = 0.0
			else:
				brake = 0.8
				braking_pct = 0.0
		elif want_drift:
			_reverse_hold_timer = 0.0
			if throttle_input > 0.02:
				throttle_for_audio = _apply_geared_engine_force(maxf(throttle_input, 0.52), speed_kmh)
				brake = 0.0
				if any_wheel_grounded and speed_kmh < max_speed_kmh * 0.85:
					var slip_push_scale := clampf(absf(slip_deg) / 28.0, 0.0, 1.0)
					apply_central_force(fwd_flat * 3400.0 * throttle_input * slip_push_scale)
			elif throttle_input < -0.10:
				engine_force = 0.0
				brake = abs(throttle_input) * max_brake_force
				braking_pct = clampf(abs(throttle_input) * 100.0, 0.0, 100.0)
			else:
				engine_force = 0.0
				brake = max_brake_force * 0.08
				braking_pct = 8.0
		elif handbraking and throttle_input <= 0.02:
			_reverse_hold_timer = 0.0
			engine_force = 0.0
			brake = max_brake_force * 1.15
			braking_pct = 100.0
		elif throttle_input > 0.0:
			_reverse_hold_timer = 0.0
			throttle_for_audio = _apply_geared_engine_force(throttle_input, speed_kmh)
			brake = 0.0
			if (recovering_slide or absf(slip_deg) > 6.0) and vel_len_xz > 1.8:
				if forward_dot > 0.4:
					var cur_xz := Vector2(linear_velocity.x, linear_velocity.z)
					var fwd_xz := Vector2(fwd_flat.x, fwd_flat.z).normalized()
					var aligned_xz := cur_xz.normalized().lerp(fwd_xz, clampf(7.5 * delta, 0.0, 0.45)).normalized() * vel_len_xz
					linear_velocity.x = aligned_xz.x
					linear_velocity.z = aligned_xz.y
					if any_wheel_grounded and speed_kmh < max_speed_kmh * 0.85:
						apply_central_force(fwd_flat * throttle_input * clampf(absf(slip_deg) / 16.0, 0.25, 1.0) * 4400.0)
				elif forward_dot < -0.4:
					apply_central_force(fwd_flat * 6500.0 * throttle_input)
		elif throttle_input < 0.0:
			if forward_dot > 0.6 or (speed_kmh > 6.5 and _reverse_hold_timer < 0.25):
				_reverse_hold_timer = 0.0
				engine_force = 0.0
				brake = abs(throttle_input) * max_brake_force
				braking_pct = clampf(abs(throttle_input) * 100.0, 0.0, 100.0)
			elif _reverse_hold_timer < 0.25:
				_reverse_hold_timer += delta
				engine_force = 0.0
				brake = abs(throttle_input) * max_brake_force
				braking_pct = 100.0
			else:
				reversing_now = true
				current_gear = -1
				var rev_taper := clampf((34.0 - speed_kmh) / 10.0, 0.0, 1.0)
				engine_force = throttle_input * max_engine_force * 0.42 * rev_taper
				brake = 0.0
				throttle_for_audio = abs(throttle_input) * 0.55
		elif cruise_control:
			_reverse_hold_timer = 0.0
			throttle_for_audio = _step_adaptive_cruise(speed_kmh)
			braking_pct = clampf(brake / maxf(max_brake_force, 1.0) * 100.0, 0.0, 100.0)
		else:
			_reverse_hold_timer = 0.0
			engine_force = 0.0
			brake = 2.6
			braking_pct = 6.0

	fuel_pct = maxf(5.0, fuel_pct - (0.005 + clampf(throttle_for_audio, 0.0, 1.0) * 0.022) * delta)
	telemetry.fuel_pct = fuel_pct
	_update_powertrain_telemetry(speed_kmh, throttle_for_audio, braking_pct, reversing_now, delta)
	_apply_stability_assists()

	if steer_slider and not slider_dragging:
		steer_slider.set_value_no_signal(-steer_virtual)

	_animate_rig(delta)
	_update_chase_camera(delta, speed_kmh)
	_update_hud_and_audio(speed_kmh, throttle_for_audio, delta)


func _sample_acc_lead_telemetry(fwd_flat: Vector3, forward_dot: float) -> void:
	telemetry.acc_lead_dist_m = -1.0
	telemetry.acc_lead_speed_kmh = 0.0
	telemetry.acc_headway_sec = 9.9
	telemetry.cruise_active = cruise_control
	telemetry.cruise_set_kmh = cruise_target_kmh
	telemetry.cruise_error_kmh = cruise_target_kmh - linear_velocity.length() * 3.6
	telemetry.acc_target_kmh = cruise_target_kmh
	telemetry.acc_braking = false

	if _traffic_mgr != null and _traffic_mgr.has_method("get_nearest_lead_vehicle"):
		var lead: Dictionary = _traffic_mgr.call("get_nearest_lead_vehicle", global_position, fwd_flat, 46.0, forward_dot)
		if not lead.is_empty():
			var d: float = float(lead["dist"])
			var l_spd_mps: float = float(lead["speed_mps"])
			telemetry.acc_lead_dist_m = d
			telemetry.acc_lead_speed_kmh = l_spd_mps * 3.6
			telemetry.acc_headway_sec = clampf(d / maxf(absf(forward_dot), 1.5), 0.1, 9.9)


func _apply_geared_engine_force(throttle_01: float, speed_kmh: float) -> float:
	if current_gear < 1:
		current_gear = 1
	var eff_manual: bool = transmission_manual and not self_driving
	if not eff_manual:
		var up_ratio := 0.92 if (not cruise_control and not self_driving and throttle_01 > 0.88) else 0.84
		var prev_g := current_gear
		while current_gear < 6 and speed_kmh > GEAR_MAX_KMH[current_gear - 1] * up_ratio:
			current_gear += 1
		if current_gear > prev_g and throttle_01 > 0.88 and not cruise_control and not self_driving and car_audio != null and car_audio.has_method("play_exhaust_pop"):
			car_audio.call("play_exhaust_pop", 0.80)
		while current_gear > 1 and speed_kmh < GEAR_MAX_KMH[current_gear - 2] * 0.58:
			current_gear -= 1

	var g_idx: int = clampi(current_gear - 1, 0, 5)
	var g_top: float = GEAR_MAX_KMH[g_idx]
	var ratio_gain: float = clampf(GEAR_RATIOS[g_idx] / 1.95, 0.72, 1.32)
	var rpm_frac: float = clampf(speed_kmh / g_top, 0.08, 1.08)

	var lug: float = 1.0
	var rev_cut: float = 1.0
	telemetry.rev_limiter_hit = false
	telemetry.shift_hint = ""

	if eff_manual:
		if speed_kmh >= g_top - 3.0:
			rev_cut = clampf((g_top + 2.0 - speed_kmh) / 5.0, 0.0, 1.0)
			telemetry.rev_limiter_hit = (speed_kmh >= g_top - 2.0)
		if g_idx > 0 and rpm_frac < 0.28:
			lug = lerpf(0.58, 1.0, rpm_frac / 0.28)
		if current_gear < 6 and rpm_frac > 0.82:
			telemetry.shift_hint = "UP"
		elif current_gear > 1 and rpm_frac < 0.26 and throttle_01 > 0.18:
			telemetry.shift_hint = "DOWN"

	var shift_cut: float = 0.25 if _shift_cut_timer > 0.0 else 1.0
	# Smooth top-speed aero taper above 175 km/h toward max_speed_kmh (215 km/h)
	var aero_taper: float = 1.0 if speed_kmh < 175.0 else clampf((max_speed_kmh - speed_kmh) / maxf(1.0, max_speed_kmh - 175.0), 0.0, 1.0)
	if speed_kmh >= max_speed_kmh:
		engine_force = 0.0
	else:
		engine_force = clampf(throttle_01, 0.0, 1.0) * max_engine_force * ratio_gain * lug * rev_cut * shift_cut * aero_taper
	return clampf(throttle_01, 0.0, 1.0)


func _step_adaptive_cruise(speed_kmh: float) -> float:
	var eff_target: float = cruise_target_kmh
	if telemetry.acc_lead_dist_m > 0.0:
		var l_kmh: float = telemetry.acc_lead_speed_kmh
		var d: float = telemetry.acc_lead_dist_m
		if d < 12.5:
			eff_target = 0.0
		elif d < 32.0:
			eff_target = minf(eff_target, l_kmh + (d - 15.0) * 1.15)
	telemetry.acc_target_kmh = eff_target
	telemetry.cruise_error_kmh = eff_target - speed_kmh

	var speed_err: float = eff_target - speed_kmh
	if speed_err > 1.2:
		var gain: float = clampf(speed_err * 0.08 + 0.25, 0.20, 0.92)
		brake = 0.0
		return _apply_geared_engine_force(gain, speed_kmh)
	elif speed_err < -3.5:
		engine_force = 0.0
		brake = clampf((-speed_err - 3.5) * 1.5, 1.5, 20.0)
		telemetry.acc_braking = true
		return 0.0
	else:
		brake = 0.0
		return _apply_geared_engine_force(0.10, speed_kmh)


func _update_powertrain_telemetry(speed_kmh: float, throttle_val: float, braking_pct: float, reversing: bool, delta: float) -> void:
	if telemetry.last_shift_timer > 0.0:
		telemetry.last_shift_timer = maxf(0.0, telemetry.last_shift_timer - delta)

	if neutral_gear and not self_driving:
		if throttle_val > 0.04:
			_neutral_rpm_norm = minf(1.0, _neutral_rpm_norm + (2.55 * throttle_val) * delta)
		else:
			_neutral_rpm_norm = move_toward(_neutral_rpm_norm, 0.13, 1.35 * delta)
		var hit_lim := throttle_val > 0.10 and _neutral_rpm_norm >= 0.955
		var disp_norm := _neutral_rpm_norm
		if hit_lim:
			_neutral_limiter_phase += delta * 16.0
			disp_norm = 0.945 + 0.055 * absf(sin(_neutral_limiter_phase * PI))
		else:
			_neutral_limiter_phase = 0.0

		telemetry.speed_kmh = speed_kmh
		telemetry.forward_speed_mps = linear_velocity.dot(global_transform.basis.z)
		telemetry.transmission_manual = transmission_manual
		telemetry.gear = 0
		telemetry.gear_label = "N"
		telemetry.gear_ratio = 0.0
		telemetry.gear_speed_lo_kmh = 0.0
		telemetry.gear_speed_hi_kmh = 0.0
		telemetry.torque_nm = 0.0
		telemetry.rev_limiter_hit = hit_lim
		telemetry.shift_hint = ""
		telemetry.shift_window_norm = clampf((disp_norm - 0.12) / 0.88, 0.0, 1.0)
		telemetry.shift_timing_state = "REDLINE" if disp_norm >= 0.92 else "NEUTRAL"
		telemetry.rpm = lerpf(telemetry.rpm, lerpf(850.0, 7450.0, disp_norm), clampf(22.0 * delta, 0.0, 1.0))
		telemetry.rpm_norm = clampf((telemetry.rpm - 800.0) / 6600.0, 0.10, 1.0)
		telemetry.throttle_pct = clampf(throttle_val * 100.0, 0.0, 100.0)
		telemetry.brake_pct = braking_pct
		telemetry.steer_wheel_deg = steer_virtual * 145.0
		return

	var g: int = -1 if reversing else clampi(current_gear, 1, 6)
	if not reversing and not transmission_manual:
		var up_ratio := 0.92 if (not cruise_control and not self_driving and throttle_val > 0.88) else 0.84
		while current_gear < 6 and speed_kmh > GEAR_MAX_KMH[current_gear - 1] * up_ratio:
			current_gear += 1
		while current_gear > 1 and speed_kmh < GEAR_MAX_KMH[current_gear - 2] * 0.58:
			current_gear -= 1
		g = current_gear

	var g_idx: int = 0 if g < 1 else clampi(g - 1, 0, 5)
	var ratio: float = 3.20 if g < 0 else GEAR_RATIOS[g_idx]
	var g_lo: float = 0.0 if g < 0 else GEAR_LO_KMH[g_idx]
	var g_top: float = 48.0 if g < 0 else GEAR_MAX_KMH[g_idx]
	var spd_frac: float = clampf(speed_kmh / g_top, 0.0, 1.06)
	var raw_rpm_frac: float = clampf(0.10 + spd_frac * 0.80 + absf(throttle_val) * 0.14 + _rpm_blip, 0.10, 1.0)
	var target_rpm: float = lerpf(850.0, 7400.0, raw_rpm_frac)

	var win_norm: float = clampf((raw_rpm_frac - 0.14) / 0.86, 0.0, 1.0)
	var win_state: String = "BUILDING"
	if g < 0:
		win_state = "REVERSE"
	elif win_norm >= 0.95:
		win_state = "REDLINE"
		_optimal_zone_sec += delta
	elif win_norm >= 0.78:
		win_state = "OPTIMAL"
		_optimal_zone_sec += delta
	else:
		if g > 1 and win_norm < 0.24:
			win_state = "LUGGING"
		if win_norm < 0.75:
			_optimal_zone_sec = 0.0

	telemetry.rev_limiter_hit = telemetry.rev_limiter_hit or (win_norm >= 0.96 and throttle_val > 0.20)
	telemetry.speed_kmh = speed_kmh
	telemetry.forward_speed_mps = linear_velocity.dot(global_transform.basis.z)
	telemetry.transmission_manual = transmission_manual
	telemetry.gear = g
	telemetry.gear_label = "R" if g < 0 else (("M%d" % g) if transmission_manual else ("D%d" % g))
	telemetry.gear_ratio = ratio
	telemetry.gear_speed_lo_kmh = g_lo
	telemetry.gear_speed_hi_kmh = g_top
	telemetry.shift_window_norm = win_norm
	telemetry.shift_timing_state = win_state
	telemetry.rpm = lerpf(telemetry.rpm, target_rpm, clampf(12.0 * delta, 0.0, 1.0))
	telemetry.rpm_norm = clampf((telemetry.rpm - 800.0) / 6600.0, 0.10, 1.0)
	telemetry.torque_nm = clampf(absf(engine_force) * 0.115, 0.0, 480.0)
	telemetry.throttle_pct = clampf(throttle_val * 100.0, 0.0, 100.0)
	telemetry.brake_pct = braking_pct
	telemetry.steer_wheel_deg = steer_virtual * 145.0


## Road-network pure-pursuit + Stanley lane-keeping, turn-lane changes, GPS navigation & ADAS alerts.
static func _advance_route_idx(pts: PackedVector3Array, idx: int, pos: Vector3) -> int:
	var cur := idx
	while cur < pts.size() - 1:
		var wp := pts[cur]
		var nxt := pts[cur + 1]
		var seg_xz := Vector2(nxt.x - wp.x, nxt.z - wp.z)
		var flat_d := Vector2(wp.x - pos.x, wp.z - pos.z).length()
		if flat_d < 2.2:
			cur += 1
			continue
		if seg_xz.length_squared() > 0.05:
			var seg_dir := seg_xz.normalized()
			if flat_d < 5.8 and Vector2(pos.x - wp.x, pos.z - wp.z).dot(seg_dir) >= -0.8:
				cur += 1
				continue
			var passed := Vector2(pos.x - nxt.x, pos.z - nxt.z).dot(seg_dir) > 0.0
			if passed and Vector2(nxt.x - pos.x, nxt.z - pos.z).length() < 16.0:
				cur += 1
				continue
		break
	return cur


static func _sample_polyline_nearest(pts: PackedVector3Array, start_idx: int, pos: Vector3) -> Dictionary:
	if pts.size() < 2:
		return {}
	var best_d := 1e9
	var best_proj := pts[clampi(start_idx, 0, pts.size() - 1)]
	var best_dir := Vector3.FORWARD
	var lo := maxi(0, start_idx - 4)
	var hi := mini(pts.size() - 2, start_idx + 8)
	for i in range(lo, hi + 1):
		var a := pts[i]
		var b := pts[i + 1]
		var ab := Vector3(b.x - a.x, 0.0, b.z - a.z)
		var len2 := ab.length_squared()
		var u := clampf(Vector3(pos.x - a.x, 0.0, pos.z - a.z).dot(ab) / len2, 0.0, 1.0) if len2 > 1e-6 else 0.0
		var proj := a.lerp(b, u)
		var d := Vector2(pos.x - proj.x, pos.z - proj.z).length()
		if d < best_d:
			best_d = d
			best_proj = proj
			best_dir = ab.normalized() if len2 > 1e-6 else best_dir
	return {"pos": best_proj, "forward": best_dir, "dist": best_d}


static func _sample_polyline_lookahead(pts: PackedVector3Array, idx: int, pos: Vector3, lookahead_dist: float) -> Vector3:
	if pts.is_empty():
		return pos
	if pts.size() == 1 or idx >= pts.size() - 1:
		return pts[-1]
	var a0 := pts[idx]
	var b0 := pts[idx + 1]
	var ab0 := Vector3(b0.x - a0.x, 0.0, b0.z - a0.z)
	var u0 := clampf(Vector3(pos.x - a0.x, 0.0, pos.z - a0.z).dot(ab0) / maxf(ab0.length_squared(), 1e-6), 0.0, 1.0)
	var start_pt := a0.lerp(b0, u0)
	var seg_len := start_pt.distance_to(b0)
	if seg_len >= lookahead_dist:
		return start_pt.lerp(b0, lookahead_dist / maxf(seg_len, 0.01))
	var acc := seg_len
	for i in range(idx + 1, pts.size() - 1):
		var s_a := pts[i]
		var s_b := pts[i + 1]
		var s_len := s_a.distance_to(s_b)
		if acc + s_len >= lookahead_dist:
			return s_a.lerp(s_b, clampf((lookahead_dist - acc) / maxf(s_len, 0.01), 0.0, 1.0))
		acc += s_len
	return pts[-1]


static func _compute_polyline_turn_norm(pts: PackedVector3Array, idx: int, fwd: Vector3) -> float:
	if pts.size() < 3 or idx >= pts.size() - 1:
		return 0.0
	var max_ang := 0.0
	var d_sum := 0.0
	var cur := idx
	var base_dir := fwd
	if idx < pts.size() - 1:
		var v0 := Vector3(pts[idx + 1].x - pts[idx].x, 0.0, pts[idx + 1].z - pts[idx].z)
		if v0.length_squared() > 0.1:
			base_dir = v0.normalized()
	while cur < pts.size() - 1 and d_sum < 34.0:
		var a := pts[cur]
		var b := pts[cur + 1]
		var v := Vector3(b.x - a.x, 0.0, b.z - a.z)
		var sl := v.length()
		if sl > 0.1 and d_sum + sl >= 3.0:
			var ang := absf(base_dir.signed_angle_to(v.normalized(), Vector3.UP))
			var prox := 1.0 - smoothstep(10.0, 34.0, d_sum)
			max_ang = maxf(max_ang, ang * prox)
		d_sum += sl
		cur += 1
	return clampf(max_ang / (PI * 0.45), 0.0, 1.0)


func _step_self_driving(delta: float, speed_kmh: float, _forward_dot: float, current_max_steer: float) -> float:
	telemetry.sd_active = true
	if road_network == null or road_network.segments.is_empty():
		if GameState != null and GameState.session.map_id == "coastal_test":
			if global_position.z > 345.0:
				global_position.z = -15.0
			var center_error: float = clamp(-global_position.x * 0.035, -0.3, 0.3)
			var heading_error: float = clamp(-global_transform.basis.z.x * 0.55, -0.3, 0.3)
			steering = move_toward(steering, clamp(center_error + heading_error, -current_max_steer, current_max_steer), 2.0 * delta)
		else:
			steering = move_toward(steering, 0.0, 2.0 * delta)
		steer_virtual = clamp(steering / max(current_max_steer, 0.01), -1.0, 1.0)
		telemetry.lane_offset_m = absf(global_position.x)
		telemetry.sd_confidence_pct = 92.0
		return _apply_geared_engine_force(0.42 if speed_kmh < 52.0 else 0.0, speed_kmh)

	var pos := global_position
	var fwd := Vector3(global_transform.basis.z.x, 0.0, global_transform.basis.z.z).normalized()
	var speed_m_s := speed_kmh / 3.6
	var lookahead_dist := clampf(speed_m_s * 0.62, 6.2, 17.5)
	var lookahead_pt := pos + fwd * lookahead_dist
	var seg_limit_kmh := 52.0
	var approaching_arrival := false
	var future_turn_norm := 0.0

	var nearest := road_network.sample_nearest(pos, fwd)
	var active_ref := {
		"pos": Vector3(nearest.get("pos", pos)),
		"forward": Vector3(nearest.get("forward", fwd)).normalized(),
		"dist": float(nearest.get("dist", 0.0)),
	}
	if active_ref["forward"].length_squared() < 1e-4:
		active_ref["forward"] = fwd

	# Case 1: Active GPS Route
	if nav_route_points.size() >= 2:
		nav_route_idx = _advance_route_idx(nav_route_points, nav_route_idx, pos)
		future_turn_norm = _compute_polyline_turn_norm(nav_route_points, nav_route_idx, fwd)
		lookahead_dist = lerpf(clampf(speed_m_s * 0.62, 6.2, 17.5), clampf(speed_m_s * 0.42, 4.6, 8.2), future_turn_norm)
		lookahead_pt = _sample_polyline_lookahead(nav_route_points, nav_route_idx, pos, lookahead_dist)
		var poly_ref := _sample_polyline_nearest(nav_route_points, nav_route_idx, pos)
		if not poly_ref.is_empty():
			active_ref = poly_ref
		if not nearest.is_empty():
			var sg := nearest["segment"] as RoadNetwork.RoadSegment
			seg_limit_kmh = sg.speed_limit_kmh

		var dist_goal := Vector2(nav_target_pos.x - pos.x, nav_target_pos.z - pos.z).length()
		if dist_goal < 11.0:
			approaching_arrival = true
			if speed_kmh < 4.0:
				var arrived_name := nav_landmark_name
				self_driving = false
				_clear_adas_state()
				_reset_sd_path_state()
				engine_force = 0.0
				brake = max_brake_force
				_on_route_cleared()
				if minimap_hud != null and minimap_hud.has_method("set_route"):
					minimap_hud.call("set_route", PackedVector3Array(), "")
				if instrument_hud != null and instrument_hud.has_method("announce_street"):
					instrument_hud.call("announce_street", "Arrived: " + arrived_name)
				_sync_mode_buttons()
				return 0.0

	# Case 2: Continuous Autonomous Lane Following along RoadNetwork
	else:
		if _sd_seg == null and not nearest.is_empty():
			_sd_seg = nearest["segment"] as RoadNetwork.RoadSegment
			_sd_fwd = bool(nearest["forward_dir"])
			_sd_next_edge = {}
			_sd_in_turn = false
			if _sd_seg != null and _sd_seg.lanes >= 4:
				var nr_center := Vector3(nearest["center"])
				var nr_right := Vector3(nearest["right"])
				var lat_off := Vector2(pos.x - nr_center.x, pos.z - nr_center.z).dot(Vector2(nr_right.x, nr_right.z))
				var cur_ratio := lat_off / maxf(_sd_seg.width, 1.0)
				_sd_lane_blend = clampf((0.342 - cur_ratio) / 0.214, 0.0, 1.0)
			else:
				_sd_lane_blend = 0.0

		if _sd_seg != null:
			seg_limit_kmh = _sd_seg.speed_limit_kmh
			if _sd_next_edge.is_empty():
				var arrive_n := _sd_seg.start_node if _sd_fwd else _sd_seg.end_node
				_sd_next_edge = road_network.pick_next_edge(_sd_seg, _sd_fwd, _sd_rng, arrive_n)

			var nxt_seg: RoadNetwork.RoadSegment = null
			var nxt_fwd := true
			var ti := {"turn_dir": "straight", "angle_rad": 0.0, "in_lane": 0, "out_lane": 0, "trim_in": 0.0, "trim_out": 0.0}
			if not _sd_next_edge.is_empty():
				nxt_seg = road_network.segments.get(int(_sd_next_edge["seg_id"]), null) as RoadNetwork.RoadSegment
				nxt_fwd = bool(_sd_next_edge["forward"])
				if nxt_seg != null:
					ti = road_network.get_turn_info(_sd_seg, _sd_fwd, nxt_seg, nxt_fwd)

			if _sd_in_turn and _sd_turn_arc.size() >= 2 and nxt_seg != null:
				_sd_turn_arc_idx = _advance_route_idx(_sd_turn_arc, _sd_turn_arc_idx, pos)
				future_turn_norm = 0.88
				lookahead_dist = clampf(speed_m_s * 0.42, 4.6, 7.8)
				var arc_ext := PackedVector3Array()
				for p in _sd_turn_arc:
					arc_ext.append(p)
				for s_ext in [float(ti["trim_out"]) + 8.0, float(ti["trim_out"]) + 18.0]:
					var ep := road_network.sample_lane_pose_blended(nxt_seg, minf(s_ext, nxt_seg.length), nxt_fwd, float(_sd_pending_out_lane))
					if not ep.is_empty():
						arc_ext.append(ep["pos"])
				lookahead_pt = _sample_polyline_lookahead(arc_ext, _sd_turn_arc_idx, pos, lookahead_dist)
				var turn_ref := _sample_polyline_nearest(arc_ext, _sd_turn_arc_idx, pos)
				if not turn_ref.is_empty():
					active_ref = turn_ref
				if _sd_turn_arc_idx >= _sd_turn_arc.size() - 1 or Vector2(pos.x - _sd_turn_arc[-1].x, pos.z - _sd_turn_arc[-1].z).length() < 4.0:
					_sd_seg = nxt_seg
					_sd_fwd = nxt_fwd
					_sd_lane_blend = float(_sd_pending_out_lane)
					_sd_next_edge = {}
					_sd_in_turn = false
					_sd_turn_arc = PackedVector3Array()
					_sd_turn_arc_idx = 0
			else:
				var pose_cur := _project_onto_seg(_sd_seg, pos, _sd_fwd)
				var s_cur: float = float(pose_cur["s"])
				var dist_to_node := maxf(0.0, _sd_seg.length - s_cur)
				var trim_in := float(ti["trim_in"])

				var target_blend := 1.0 if (int(ti["in_lane"]) == 1 and dist_to_node < 58.0) else 0.0
				_sd_lane_blend = move_toward(_sd_lane_blend, target_blend if _sd_seg.lanes >= 4 else 0.0, 0.58 * delta)

				if str(ti["turn_dir"]) != "straight" and dist_to_node < 48.0:
					future_turn_norm = clampf(absf(float(ti["angle_rad"])) / (PI * 0.48), 0.0, 1.0) * clampf((48.0 - dist_to_node) / 26.0, 0.0, 1.0)
				lookahead_dist = lerpf(clampf(speed_m_s * 0.62, 6.2, 17.5), clampf(speed_m_s * 0.42, 4.6, 8.2), future_turn_norm)

				if nxt_seg != null and dist_to_node <= trim_in + 2.0:
					if str(ti["turn_dir"]) != "straight":
						_sd_turn_arc = road_network.build_turn_arc(_sd_seg, _sd_fwd, int(ti["in_lane"]), nxt_seg, nxt_fwd, int(ti["out_lane"]), 10)
						if _sd_turn_arc.size() >= 2:
							_sd_in_turn = true
							_sd_turn_arc_idx = 0
							_sd_pending_out_lane = int(ti["out_lane"])
							lookahead_pt = _sample_polyline_lookahead(_sd_turn_arc, 0, pos, lookahead_dist)
					else:
						_sd_seg = nxt_seg
						_sd_fwd = nxt_fwd
						_sd_lane_blend = 0.0
						_sd_next_edge = {}
						pose_cur = _project_onto_seg(_sd_seg, pos, _sd_fwd)
						s_cur = float(pose_cur["s"])
						dist_to_node = maxf(0.0, _sd_seg.length - s_cur)

				if not _sd_in_turn:
					var cur_lane_pose := road_network.sample_lane_pose_blended(_sd_seg, s_cur, _sd_fwd, _sd_lane_blend)
					if not cur_lane_pose.is_empty():
						var cp: Vector3 = cur_lane_pose["pos"]
						active_ref = {
							"pos": cp,
							"forward": Vector3(cur_lane_pose["flat_forward"]),
							"dist": Vector2(pos.x - cp.x, pos.z - cp.z).length(),
						}
					var s_ahead := s_cur + lookahead_dist
					if nxt_seg != null and str(ti["turn_dir"]) != "straight" and s_ahead > maxf(0.0, _sd_seg.length - trim_in):
						var preview_arc := road_network.build_turn_arc(_sd_seg, _sd_fwd, int(ti["in_lane"]), nxt_seg, nxt_fwd, int(ti["out_lane"]), 8)
						if preview_arc.size() >= 2:
							var rem := s_ahead - maxf(0.0, _sd_seg.length - trim_in)
							lookahead_pt = _sample_polyline_lookahead(preview_arc, 0, preview_arc[0], rem)
					else:
						var ahead_blend := lerpf(_sd_lane_blend, target_blend if _sd_seg.lanes >= 4 else 0.0, 0.55)
						var ahead_pose := road_network.sample_lane_pose_blended(_sd_seg, minf(s_ahead, _sd_seg.length), _sd_fwd, ahead_blend)
						if not ahead_pose.is_empty():
							lookahead_pt = ahead_pose["pos"]

	telemetry.lookahead_dist_m = lookahead_dist
	var ref_pos: Vector3 = active_ref["pos"]
	var ref_fwd: Vector3 = active_ref["forward"]
	telemetry.lane_offset_m = Vector2(pos.x - ref_pos.x, pos.z - ref_pos.z).length()
	var heading_err_rad := fwd.signed_angle_to(ref_fwd, Vector3.UP) if ref_fwd.length_squared() > 1e-4 else 0.0
	telemetry.heading_error_deg = rad_to_deg(heading_err_rad)

	# Pure-pursuit + Stanley cross-track lane re-centering in car local frame (+X = left, +Z = forward)
	var local_tgt := global_transform.affine_inverse() * lookahead_pt
	var alpha := atan2(local_tgt.x, maxf(local_tgt.z, 0.5))
	var ld := maxf(Vector2(local_tgt.x, local_tgt.z).length(), 2.5)
	var pp_steer := atan2(2.0 * 2.65 * sin(alpha), ld)

	var local_ref := global_transform.affine_inverse() * ref_pos
	var stanley_corr := clampf(atan2(1.10 * local_ref.x, maxf(speed_m_s, 4.0)) * 0.55 + heading_err_rad * 0.22, -0.24, 0.24)
	var desired_steer := clampf(pp_steer + stanley_corr, -current_max_steer, current_max_steer)
	steering = move_toward(steering, desired_steer, 5.2 * delta)
	steer_virtual = clampf(steering / maxf(current_max_steer, 0.01), -1.0, 1.0)

	var steer_norm := clampf(absf(desired_steer) / maxf(current_max_steer, 0.05), 0.0, 1.0)
	telemetry.path_curvature_deg_m = rad_to_deg(absf(desired_steer)) / maxf(lookahead_dist, 1.0)

	# Compute live ADAS perception confidence & signal state
	var sig_state := "CLEAR"
	var wc := _active_world_node()
	if wc != null:
		if wc.has_method("get_signal_state_at"):
			sig_state = str(wc.call("get_signal_state_at", pos, fwd))
		elif wc.has_method("is_signal_red_at") and wc.call("is_signal_red_at", pos, fwd):
			sig_state = "RED"
	telemetry.signal_state = sig_state

	var wx_penalty := 0.0
	if GameState != null:
		var wx_str := str(GameState.session.weather)
		if wx_str == "foggy_gale":
			wx_penalty = 16.0
		elif wx_str == "light_rain":
			wx_penalty = 9.0
		elif wx_str == "coastal_mist":
			wx_penalty = 4.0

	var lead_penalty := 0.0
	if telemetry.acc_lead_dist_m > 0.0 and telemetry.acc_lead_dist_m < 10.0 and speed_kmh > 20.0:
		lead_penalty = (10.0 - telemetry.acc_lead_dist_m) * 4.5

	var conf := clampf(
		100.0
		- maxf(0.0, telemetry.lane_offset_m - 0.6) * 14.0
		- maxf(0.0, absf(telemetry.heading_error_deg) - 10.0) * 0.75
		- steer_norm * 10.0
		- wx_penalty
		- lead_penalty,
		15.0,
		100.0
	)
	telemetry.sd_confidence_pct = lerpf(telemetry.sd_confidence_pct, conf, clampf(6.0 * delta, 0.0, 1.0))

	# Two-Stage Tesla-Style Driver Monitoring & Assistance Escalation
	_step_adas_alerts(delta, speed_kmh)

	# Predictive cornering speed modulation & decisive entry braking
	var curve_factor := maxf(steer_norm * 0.85, future_turn_norm)
	var tgt_kmh := lerpf(seg_limit_kmh * 0.80, 17.5, clampf(curve_factor, 0.0, 1.0))
	if approaching_arrival:
		tgt_kmh = minf(tgt_kmh, 16.0)
	if sig_state == "RED":
		tgt_kmh = 0.0
	if telemetry.acc_lead_dist_m > 0.0 and telemetry.acc_lead_dist_m < 20.0:
		if telemetry.acc_lead_dist_m < 11.5:
			tgt_kmh = 0.0
		else:
			tgt_kmh = minf(tgt_kmh, telemetry.acc_lead_speed_kmh * 0.75)

	if telemetry.adas_min_risk_braking:
		tgt_kmh = 0.0

	if tgt_kmh <= 0.5:
		engine_force = 0.0
		brake = max_brake_force * 0.90
		return 0.0
	elif speed_kmh < tgt_kmh - 1.5:
		var boost := clampf((tgt_kmh - speed_kmh) * 0.055 + 0.18, 0.16, 0.56)
		brake = 0.0
		return _apply_geared_engine_force(boost, speed_kmh)
	elif speed_kmh > tgt_kmh + 3.0:
		engine_force = 0.0
		brake = clampf((speed_kmh - tgt_kmh) * 2.4, 4.0, max_brake_force * 0.65)
		return 0.0
	else:
		brake = 0.0
		return _apply_geared_engine_force(0.14, speed_kmh)


func _step_adas_alerts(delta: float, speed_kmh: float) -> void:
	if speed_kmh >= 3.0 or telemetry.signal_state != "RED":
		_hands_off_sec += delta
	telemetry.hands_off_sec = _hands_off_sec
	_alert_sound_cd = maxf(0.0, _alert_sound_cd - delta)
	_adas_grace_timer = maxf(0.0, _adas_grace_timer - delta)

	if _adas_grace_timer > 0.0 and not _manual_alert_forced:
		_low_conf_sec = 0.0
		_stage1_elapsed = 0.0
		telemetry.adas_alert_level = 0
		telemetry.adas_alert_reason = ""
		telemetry.adas_min_risk_braking = false
		_prev_alert_level = 0
		return

	if telemetry.sd_confidence_pct < 68.0:
		_low_conf_sec += delta
	else:
		_low_conf_sec = maxf(0.0, _low_conf_sec - 1.5 * delta)

	var emergency_lead := (telemetry.acc_lead_dist_m > 0.0 and telemetry.acc_lead_dist_m < 7.5 and speed_kmh > 25.0)
	var new_level := 0
	var new_reason := ""

	if _manual_alert_forced:
		new_level = 2
		new_reason = _manual_alert_reason if _manual_alert_reason != "" else "I NEED ASSISTANCE — TAKE OVER"
	elif _stage1_elapsed >= 6.5:
		new_level = 2
		new_reason = "NO HANDS DETECTED — TAKE OVER NOW"
	elif telemetry.sd_confidence_pct < 38.0 and _low_conf_sec >= 0.45:
		new_level = 2
		new_reason = "LOW CONFIDENCE (%.0f%%) — I NEED ASSISTANCE" % telemetry.sd_confidence_pct
	elif telemetry.lane_offset_m > 3.2 and speed_kmh > 22.0:
		new_level = 2
		new_reason = "LANE DEPARTURE (%.1fm) — TAKE OVER" % telemetry.lane_offset_m
	elif emergency_lead:
		new_level = 2
		new_reason = "FORWARD PROXIMITY — BRAKE NOW"
	elif _hands_off_sec >= 18.0:
		new_level = 1
		var mob_on_a: bool = GameState != null and GameState.settings.is_mobile_hud_active()
		new_reason = "APPLY SLIGHT STEERING FORCE" if mob_on_a else "APPLY SLIGHT STEERING FORCE [X]"
	elif _low_conf_sec >= 0.9:
		new_level = 1
		var mob_on_b: bool = GameState != null and GameState.settings.is_mobile_hud_active()
		new_reason = "CONFIDENCE DROPPING — STAY READY" if mob_on_b else "CONFIDENCE DROPPING — STAY READY [X]"

	if new_level == 1:
		_stage1_elapsed += delta
	elif new_level == 0:
		_stage1_elapsed = 0.0

	telemetry.adas_alert_level = new_level
	telemetry.adas_alert_reason = new_reason
	telemetry.adas_min_risk_braking = (new_level == 2)

	if new_level > _prev_alert_level or (new_level > 0 and _alert_sound_cd <= 0.0):
		if new_level == 2:
			_alert_sound_cd = 1.35
			if car_audio != null and car_audio.has_method("play_adas_takeover"):
				car_audio.call("play_adas_takeover")
		elif new_level == 1:
			_alert_sound_cd = 3.6
			if car_audio != null and car_audio.has_method("play_adas_nudge"):
				car_audio.call("play_adas_nudge")
	_prev_alert_level = new_level


func _project_onto_seg(seg: RoadNetwork.RoadSegment, pos: Vector3, fwd_dir: bool) -> Dictionary:
	var best_d := 1e12
	var best_s := 0.0
	var pts := seg.points
	for i in range(pts.size() - 1):
		var a := pts[i]
		var b := pts[i + 1]
		var ab := b - a
		var len2 := ab.x * ab.x + ab.z * ab.z
		var u := clampf(((pos.x - a.x) * ab.x + (pos.z - a.z) * ab.z) / len2, 0.0, 1.0) if len2 > 1e-6 else 0.0
		var proj := a.lerp(b, u)
		var d := Vector2(pos.x - proj.x, pos.z - proj.z).length()
		if d < best_d:
			best_d = d
			var raw_s: float = lerpf(seg.cum_dist[i], seg.cum_dist[i + 1], u)
			best_s = raw_s if fwd_dir else (seg.length - raw_s)
	return {"s": best_s, "dist": best_d}


func _apply_stability_assists() -> void:
	var grounded_count: int = 0
	var ref_up: Vector3 = Vector3.ZERO
	for w in wheels:
		if w.is_in_contact():
			grounded_count += 1
			ref_up += w.get_contact_normal()
	if grounded_count > 0:
		ref_up = ref_up.normalized()
	else:
		ref_up = Vector3.UP

	var fwd: Vector3 = global_transform.basis.z.normalized()
	var lat: Vector3 = global_transform.basis.x.normalized()

	var roll_sin: float = clamp(lat.dot(ref_up), -1.0, 1.0)
	var roll_vel: float = angular_velocity.dot(fwd)
	apply_torque(fwd * (-roll_sin * 5200.0 - roll_vel * 1600.0))

	var pitch_sin: float = clamp(fwd.dot(ref_up), -1.0, 1.0)
	var pitch_vel: float = angular_velocity.dot(lat)
	apply_torque(lat * (pitch_sin * 3800.0 - pitch_vel * 1800.0))

	if global_transform.basis.y.dot(Vector3.UP) < 0.85:
		apply_torque(global_transform.basis.y.cross(Vector3.UP) * 9000.0)

	if grounded_count >= 2:
		apply_central_force(-global_transform.basis.y * linear_velocity.length() * 22.0)
		var spd_kmh := linear_velocity.length() * 3.6
		if spd_kmh > 110.0 and not is_drifting:
			var hi_damp := (spd_kmh - 110.0) * 6.0
			apply_torque(Vector3(0.0, -angular_velocity.y * hi_damp, 0.0))


func _animate_rig(delta: float) -> void:
	if door_hinge_l:
		var target_rot: float = deg_to_rad(-55.0) if door_open else 0.0
		door_hinge_l.rotation.y = lerp(door_hinge_l.rotation.y, target_rot, clamp(8.0 * delta, 0.0, 1.0))

	if steering_wheel:
		steering_wheel.basis = steer_wheel_base_basis * Basis(Vector3.UP, steer_virtual * 1.4)


func _update_chase_camera(delta: float, speed_kmh: float) -> void:
	if chase_cam == null:
		return
	var base_offset: Vector3 = CAM_OFFSETS[camera_mode]
	if camera_mode == 3:
		if cam_interior:
			chase_cam.global_position = cam_interior.global_position
		else:
			chase_cam.global_position = global_transform * base_offset
		chase_cam.look_at(global_transform * Vector3(0.36, 0.96, 14.0), Vector3.UP)
	elif camera_mode == 2:
		chase_cam.global_position = global_transform * base_offset
		chase_cam.look_at(global_transform * Vector3(0.0, 1.25, 18.0), Vector3.UP)
	else:
		if not _car_cam_dragging:
			_car_cam_idle_t += delta
			if _car_cam_idle_t > 1.8 and speed_kmh > 8.0:
				_car_cam_orbit_yaw = lerp_angle(_car_cam_orbit_yaw, 0.0, clampf(2.6 * delta, 0.0, 1.0))
				_car_cam_orbit_pitch = lerpf(_car_cam_orbit_pitch, 0.0, clampf(2.6 * delta, 0.0, 1.0))
		var dynamic_z: float = base_offset.z - clamp(speed_kmh * 0.015, 0.0, 1.4) - _car_cam_zoom
		if absf(_car_cam_orbit_yaw) > 0.002 or absf(_car_cam_orbit_pitch) > 0.002:
			var car_yaw := atan2(global_transform.basis.z.x, global_transform.basis.z.z)
			var pivot := global_position + Vector3(0.0, 1.25, 0.0)
			var arm := Vector3(base_offset.x, base_offset.y - 1.25, dynamic_z)
			var orbit_rot := Basis(Vector3.UP, car_yaw + _car_cam_orbit_yaw) * Basis(Vector3.RIGHT, _car_cam_orbit_pitch)
			var desired_pos := pivot + orbit_rot * arm
			desired_pos.y = maxf(desired_pos.y, global_position.y + 0.55)
			chase_cam.global_position = chase_cam.global_position.lerp(desired_pos, clampf(12.0 * delta, 0.0, 1.0))
			chase_cam.look_at(pivot, Vector3.UP)
		else:
			var desired_pos: Vector3 = global_transform * Vector3(base_offset.x, base_offset.y, dynamic_z)
			chase_cam.global_position = chase_cam.global_position.lerp(desired_pos, clamp(6.0 * delta, 0.0, 1.0))
			var look_target: Vector3 = global_position + Vector3(0.0, 1.1, 0.0) + global_transform.basis.z * 3.5
			chase_cam.look_at(look_target, Vector3.UP)


func _update_hud_and_audio(speed_kmh: float, throttle_val: float, delta: float) -> void:
	var any_grounded := false
	for w in wheels:
		if w.is_in_contact():
			any_grounded = true
			break

	var radio_name := "Radio OFF"
	if car_audio != null:
		if car_audio.has_method("update_car_state"):
			car_audio.call("update_car_state", speed_kmh, throttle_val, any_grounded, door_open, camera_mode == 3, delta, telemetry.gear, telemetry.rpm_norm, _drift_intensity, telemetry.rev_limiter_hit, neutral_gear)
		if car_audio.has_method("get_station_name"):
			radio_name = str(car_audio.call("get_station_name"))

	_refresh_mobile_hud()

	var wc := _active_world_node()
	var area_name := ""
	if wc != null and wc.has_method("get_area_name_at"):
		area_name = str(wc.call("get_area_name_at", global_position))
		var announced := _street_tracker.update(area_name, delta)
		if announced != "" and instrument_hud != null and instrument_hud.has_method("announce_street"):
			instrument_hud.call("announce_street", announced)

	if instrument_hud != null:
		if instrument_hud.has_method("update_full_telemetry"):
			instrument_hud.call("update_full_telemetry", telemetry, radio_name, delta)
		elif instrument_hud.has_method("update_telemetry"):
			instrument_hud.call("update_telemetry", speed_kmh, telemetry.rpm_norm, telemetry.gear, self_driving, cruise_control, cruise_target_kmh, radio_name, delta)

	if hud_label == null:
		return

	var time_label: String = AtmospherePresets.get_time_label(GameState.session.time_of_day) if GameState != null else "Golden Hour"
	var weather_label: String = AtmospherePresets.get_weather_label(GameState.session.weather) if GameState != null else "Clear"
	var outing_up: String = GameState.session.outing_title.to_upper() if GameState != null else "PACIFIC BAY CRUISE"
	var place: String = area_name if area_name != "" else "Pacific Bay"

	# Sleek compact single-line pill on scenes using the new Icon-First HMI; verbose fallback on legacy test scenes
	if radio_hud != null:
		hud_label.text = "%s  ·  %s · %s  ·  %s" % [place, time_label, weather_label, CAM_NAMES[camera_mode]]
		return

	var cfg: Dictionary = HANDLING_CONFIGS[handling_preset]
	var mode_text: String = "SELF-DRIVING" if self_driving else ("CRUISE %d KM/H" % int(round(cruise_target_kmh)) if cruise_control else "MANUAL")
	var lights_text: String = "ON" if headlights_on else "OFF"
	hud_label.text = "MIDNIGHT RELAY — %s (%s)\n%d km/h  |  Gear %s  |  %s · %s  |  Handling: %s  |  Mode: %s  |  Lights: %s  |  %s\nWASD  |  Q/F: Paddles  V: Neutral  G: Auto/Man  Z: Self-Drive  T: Cruise  M: GPS  N: Radio  J: Tasks  I: Telemetry  Esc: Menu" % [
		outing_up, place, int(round(speed_kmh)), telemetry.gear_label, time_label, weather_label, cfg["name"], mode_text, lights_text, radio_name,
	]
