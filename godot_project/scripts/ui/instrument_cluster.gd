class_name InstrumentClusterHUD
extends Control

## Automotive HMI Cluster:
##  - Bottom-left analog RPM dial + digital speed + interactive Paddle Shifter / Gear card
##  - Top-center street banner + Tesla-style two-stage ADAS warning card
##  - Collapsible top-right Live Powertrain / ACC / Self-Driving Telemetry drawer [I]

signal paddle_down_clicked
signal paddle_up_clicked
signal neutral_toggled
signal transmission_toggled
signal adas_ack_clicked
signal adas_test_clicked

const DIAL_RADIUS := 72.0
const START_ANGLE := deg_to_rad(135.0)
const SWEEP_ANGLE := deg_to_rad(270.0)

var telemetry: VehicleTelemetryData = VehicleTelemetryData.new()
var speed_kmh: float = 0.0
var rpm_norm: float = 0.18
var gear_num: int = 1
var gear_label: String = "D1"
var manual_mode: bool = false
var shift_hint: String = ""
var self_driving_on: bool = false
var cruise_on: bool = false
var cruise_kmh: float = 60.0
var radio_label: String = "Midnight Synth FM 98.5"
var telemetry_open: bool = false

var _dial_ctrl: DialCanvas
var _street_banner: Label
var _status_lbl: Label
var _paddle_panel: PanelContainer
var _gear_big_lbl: Label
var _shift_cue_lbl: Label
var _shift_bar: ShiftLightBar
var _shift_prompt_lbl: Label
var _shift_feedback_panel: PanelContainer
var _shift_feedback_lbl: Label
var _drift_panel: PanelContainer
var _drift_lbl: Label
var _mode_btn: Button
var _dn_btn: Button
var _neutral_btn: Button
var _up_btn: Button
var _mobile_layout: bool = false
var _on_foot_mode: bool = false
var _adas_panel: PanelContainer
var _adas_wheel_ctrl: AdasWheelIcon
var _adas_title_lbl: Label
var _adas_reason_lbl: Label
var _adas_ack_btn: Button
var _adas_sb: StyleBoxFlat
var _telem_panel: PanelContainer
var _telem_title_lbl: Label
var _telem_text_lbl: Label
var _adas_test_btn: Button

var _banner_alpha: float = 0.0
var _banner_hold: float = 0.0
var _pulse_phase: float = 0.0


class DialCanvas extends Control:
	var owner_hud: InstrumentClusterHUD
	func _draw() -> void:
		if owner_hud != null:
			owner_hud._draw_dial(self)


class AdasWheelIcon extends Control:
	var alert_level: int = 0
	var pulse_val: float = 0.0
	func _draw() -> void:
		var c := size * 0.5
		var col := Color(0.28, 0.72, 1.0) if alert_level == 1 else Color(1.0, 0.28, 0.24)
		col.a = 0.55 + 0.45 * pulse_val
		draw_arc(c, 15.0, 0.0, TAU, 28, col, 3.0, true)
		draw_line(c + Vector2(-13.5, 0.0), c + Vector2(13.5, 0.0), col, 2.6, true)
		draw_line(c, c + Vector2(0.0, 14.0), col, 2.6, true)
		draw_circle(c, 3.8, col)


class ShiftLightBar extends Control:
	var fill_norm: float = 0.0
	var pulse_val: float = 0.0
	var is_redline: bool = false
	func _draw() -> void:
		const N_LEDS := 10
		var gap := 2.0
		var led_w := (size.x - gap * float(N_LEDS - 1)) / float(N_LEDS)
		var lit_cnt := int(round(clampf(fill_norm, 0.0, 1.0) * float(N_LEDS)))
		for i in range(N_LEDS):
			var r := Rect2(float(i) * (led_w + gap), 1.0, led_w, size.y - 2.0)
			var base_col := Color(0.20, 0.88, 0.42)
			if i >= 9:
				base_col = Color(1.0, 0.24, 0.20)
			elif i >= 7:
				base_col = Color(0.22, 0.92, 1.0)
			elif i >= 4:
				base_col = Color(1.0, 0.72, 0.20)
			var on := i < lit_cnt
			if is_redline and i >= 7:
				on = pulse_val > 0.45
			var draw_col := base_col if on else Color(base_col.r * 0.25, base_col.g * 0.25, base_col.b * 0.25, 0.45)
			draw_rect(r, draw_col)


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_build_dial_and_paddles()
	_build_banners_and_adas()
	_build_telemetry_drawer()


func _build_dial_and_paddles() -> void:
	_dial_ctrl = DialCanvas.new()
	_dial_ctrl.owner_hud = self
	_dial_ctrl.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_dial_ctrl.offset_left = 18.0
	_dial_ctrl.offset_top = -DIAL_RADIUS * 2.0 - 26.0
	_dial_ctrl.offset_right = 18.0 + DIAL_RADIUS * 2.0
	_dial_ctrl.offset_bottom = -26.0
	_dial_ctrl.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_dial_ctrl)

	# Gear & Paddle Shifter card + 10-LED Shift-Light Bar right of dial (x=170..298)
	_paddle_panel = PanelContainer.new()
	_paddle_panel.name = "PaddleCluster"
	_paddle_panel.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_paddle_panel.offset_left = 170.0
	_paddle_panel.offset_top = -182.0
	_paddle_panel.offset_right = 298.0
	_paddle_panel.offset_bottom = -28.0

	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.06, 0.09, 0.13, 0.86)
	sb.border_color = Color(0.55, 0.65, 0.76, 0.52)
	sb.set_border_width_all(1)
	sb.set_corner_radius_all(10)
	sb.content_margin_left = 7
	sb.content_margin_right = 7
	sb.content_margin_top = 6
	sb.content_margin_bottom = 5
	_paddle_panel.add_theme_stylebox_override("panel", sb)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 3)
	vb.alignment = BoxContainer.ALIGNMENT_CENTER
	_paddle_panel.add_child(vb)

	_shift_bar = ShiftLightBar.new()
	_shift_bar.custom_minimum_size = Vector2(92.0, 10.0)
	vb.add_child(_shift_bar)

	var gear_row := HBoxContainer.new()
	gear_row.alignment = BoxContainer.ALIGNMENT_CENTER
	gear_row.add_theme_constant_override("separation", 4)
	vb.add_child(gear_row)

	_gear_big_lbl = Label.new()
	_gear_big_lbl.text = "D1"
	_gear_big_lbl.add_theme_font_size_override("font_size", 19)
	_gear_big_lbl.add_theme_color_override("font_color", Color(0.95, 0.97, 1.0))
	gear_row.add_child(_gear_big_lbl)

	_shift_cue_lbl = Label.new()
	_shift_cue_lbl.text = ""
	_shift_cue_lbl.add_theme_font_size_override("font_size", 14)
	_shift_cue_lbl.add_theme_color_override("font_color", Color(1.0, 0.62, 0.18))
	gear_row.add_child(_shift_cue_lbl)

	_shift_prompt_lbl = Label.new()
	_shift_prompt_lbl.text = "0-52 km/h"
	_shift_prompt_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_shift_prompt_lbl.add_theme_font_size_override("font_size", 10)
	_shift_prompt_lbl.add_theme_color_override("font_color", Color(0.74, 0.84, 0.94))
	vb.add_child(_shift_prompt_lbl)

	var pad_row := HBoxContainer.new()
	pad_row.alignment = BoxContainer.ALIGNMENT_CENTER
	pad_row.add_theme_constant_override("separation", 4)
	vb.add_child(pad_row)

	_dn_btn = Button.new()
	_dn_btn.text = "- Q"
	_dn_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_dn_btn.focus_mode = Control.FOCUS_NONE
	_dn_btn.add_theme_font_size_override("font_size", 11)
	_dn_btn.pressed.connect(func(): paddle_down_clicked.emit())
	pad_row.add_child(_dn_btn)

	_neutral_btn = Button.new()
	_neutral_btn.text = "N [V]"
	_neutral_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_neutral_btn.focus_mode = Control.FOCUS_NONE
	_neutral_btn.add_theme_font_size_override("font_size", 11)
	_neutral_btn.pressed.connect(func(): neutral_toggled.emit())
	pad_row.add_child(_neutral_btn)

	_up_btn = Button.new()
	_up_btn.text = "+ F"
	_up_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_up_btn.focus_mode = Control.FOCUS_NONE
	_up_btn.add_theme_font_size_override("font_size", 11)
	_up_btn.pressed.connect(func(): paddle_up_clicked.emit())
	pad_row.add_child(_up_btn)

	_mode_btn = Button.new()
	_mode_btn.text = "AUTO [G]"
	_mode_btn.focus_mode = Control.FOCUS_NONE
	_mode_btn.add_theme_font_size_override("font_size", 10)
	_mode_btn.pressed.connect(func(): transmission_toggled.emit())
	vb.add_child(_mode_btn)

	add_child(_paddle_panel)

	# Timed Shift Grade Feedback Pill above the Gear card
	_shift_feedback_panel = PanelContainer.new()
	_shift_feedback_panel.name = "ShiftFeedbackChip"
	_shift_feedback_panel.visible = false
	_shift_feedback_panel.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_shift_feedback_panel.offset_left = 170.0
	_shift_feedback_panel.offset_top = -212.0
	_shift_feedback_panel.offset_right = 310.0
	_shift_feedback_panel.offset_bottom = -186.0
	var fsb := StyleBoxFlat.new()
	fsb.bg_color = Color(0.06, 0.12, 0.16, 0.90)
	fsb.border_color = Color(0.28, 0.92, 0.72, 0.85)
	fsb.set_border_width_all(1)
	fsb.set_corner_radius_all(8)
	fsb.content_margin_left = 8
	fsb.content_margin_right = 8
	fsb.content_margin_top = 3
	fsb.content_margin_bottom = 3
	_shift_feedback_panel.add_theme_stylebox_override("panel", fsb)
	_shift_feedback_lbl = Label.new()
	_shift_feedback_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_shift_feedback_lbl.add_theme_font_size_override("font_size", 10)
	_shift_feedback_lbl.add_theme_color_override("font_color", Color(0.45, 0.96, 0.78))
	_shift_feedback_panel.add_child(_shift_feedback_lbl)
	add_child(_shift_feedback_panel)

	_status_lbl = Label.new()
	_status_lbl.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_status_lbl.offset_left = 18.0
	_status_lbl.offset_top = -23.0
	_status_lbl.offset_right = 310.0
	_status_lbl.offset_bottom = -3.0
	_status_lbl.add_theme_font_size_override("font_size", 11)
	_status_lbl.add_theme_color_override("font_color", Color(0.78, 0.86, 0.94))
	add_child(_status_lbl)

	# Glowing Drift Angle & Points Pill above the Speedometer
	_drift_panel = PanelContainer.new()
	_drift_panel.name = "DriftBadge"
	_drift_panel.visible = false
	_drift_panel.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_drift_panel.offset_left = 18.0
	_drift_panel.offset_top = -208.0
	_drift_panel.offset_right = 166.0
	_drift_panel.offset_bottom = -180.0
	var dsb := StyleBoxFlat.new()
	dsb.bg_color = Color(0.22, 0.10, 0.04, 0.92)
	dsb.border_color = Color(1.0, 0.68, 0.20, 0.95)
	dsb.set_border_width_all(1)
	dsb.set_corner_radius_all(8)
	dsb.content_margin_left = 8
	dsb.content_margin_right = 8
	dsb.content_margin_top = 3
	dsb.content_margin_bottom = 3
	_drift_panel.add_theme_stylebox_override("panel", dsb)
	_drift_lbl = Label.new()
	_drift_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_drift_lbl.add_theme_font_size_override("font_size", 11)
	_drift_lbl.add_theme_color_override("font_color", Color(1.0, 0.82, 0.34))
	_drift_panel.add_child(_drift_lbl)
	add_child(_drift_panel)


func set_mobile_layout(enabled: bool) -> void:
	_mobile_layout = enabled
	var gs: Variant = get_node_or_null("/root/GameState")
	var insets: Dictionary = gs.call("get_safe_insets", get_viewport_rect().size) if gs != null and gs.has_method("get_safe_insets") else {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}
	var il: float = float(insets.get("left", 0.0))
	var ib: float = float(insets.get("bottom", 0.0))
	var y_lift := (-128.0 - ib) if enabled else 0.0
	if _dial_ctrl != null:
		_dial_ctrl.offset_left = 18.0 + il
		_dial_ctrl.offset_right = 18.0 + il + DIAL_RADIUS * 2.0
		_dial_ctrl.offset_top = -DIAL_RADIUS * 2.0 - 26.0 + y_lift
		_dial_ctrl.offset_bottom = -26.0 + y_lift
	if _paddle_panel != null:
		_paddle_panel.offset_left = 170.0 + il
		_paddle_panel.offset_right = 302.0 + il
		_paddle_panel.offset_top = -182.0 + y_lift
		_paddle_panel.offset_bottom = -28.0 + y_lift
	if _shift_feedback_panel != null:
		_shift_feedback_panel.offset_left = 170.0 + il
		_shift_feedback_panel.offset_right = 310.0 + il
		_shift_feedback_panel.offset_top = -212.0 + y_lift
		_shift_feedback_panel.offset_bottom = -186.0 + y_lift
	if _drift_panel != null:
		_drift_panel.offset_left = 18.0 + il
		_drift_panel.offset_right = 166.0 + il
		_drift_panel.offset_top = -208.0 + y_lift
		_drift_panel.offset_bottom = -180.0 + y_lift
	if _status_lbl != null:
		_status_lbl.offset_left = 18.0 + il
		_status_lbl.offset_right = 310.0 + il
		_status_lbl.offset_top = -23.0 + y_lift
		_status_lbl.offset_bottom = -3.0 + y_lift
	if _dn_btn != null:
		_dn_btn.text = "-" if enabled else "- Q"
	if _neutral_btn != null:
		_neutral_btn.text = "N" if enabled else "N [V]"
	if _up_btn != null:
		_up_btn.text = "+" if enabled else "+ F"
	if _telem_title_lbl != null:
		_telem_title_lbl.text = "LIVE POWERTRAIN & ADAS FEED" if enabled else "LIVE POWERTRAIN & ADAS FEED [I]"
	if _adas_test_btn != null:
		_adas_test_btn.text = "Test ADAS Alert" if enabled else "Test ADAS Alert [U]"
	if _mode_btn != null:
		_mode_btn.text = ("6-MAN" if manual_mode else "6-AUTO") if enabled else ("6-MAN [G]" if manual_mode else "6-AUTO [G]")


func set_on_foot_mode(on_foot: bool) -> void:
	_on_foot_mode = on_foot
	if _dial_ctrl != null:
		_dial_ctrl.visible = not on_foot
	if _paddle_panel != null:
		_paddle_panel.visible = not on_foot
	if _status_lbl != null:
		_status_lbl.visible = not on_foot
	if on_foot:
		if _shift_feedback_panel != null:
			_shift_feedback_panel.visible = false
		if _drift_panel != null:
			_drift_panel.visible = false
		if _adas_panel != null:
			_adas_panel.visible = false


func _build_banners_and_adas() -> void:
	_street_banner = Label.new()
	_street_banner.set_anchors_preset(Control.PRESET_TOP_WIDE)
	_street_banner.offset_top = 86.0
	_street_banner.offset_bottom = 122.0
	_street_banner.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_street_banner.add_theme_font_size_override("font_size", 21)
	_street_banner.add_theme_color_override("font_color", Color(0.98, 0.94, 0.80))
	_street_banner.add_theme_color_override("font_outline_color", Color(0.06, 0.08, 0.12))
	_street_banner.add_theme_constant_override("outline_size", 5)
	_street_banner.modulate.a = 0.0
	add_child(_street_banner)

	# Tesla-style ADAS Top-Center Warning Card
	_adas_panel = PanelContainer.new()
	_adas_panel.name = "AdasWarningCard"
	_adas_panel.visible = false
	_adas_panel.set_anchors_preset(Control.PRESET_CENTER_TOP)
	_adas_panel.offset_left = -228.0
	_adas_panel.offset_top = 54.0
	_adas_panel.offset_right = 228.0
	_adas_panel.offset_bottom = 114.0

	_adas_sb = StyleBoxFlat.new()
	_adas_sb.bg_color = Color(0.08, 0.16, 0.28, 0.94)
	_adas_sb.border_color = Color(0.28, 0.72, 1.0, 0.95)
	_adas_sb.set_border_width_all(2)
	_adas_sb.set_corner_radius_all(12)
	_adas_sb.content_margin_left = 12
	_adas_sb.content_margin_right = 12
	_adas_sb.content_margin_top = 8
	_adas_sb.content_margin_bottom = 8
	_adas_panel.add_theme_stylebox_override("panel", _adas_sb)

	var hb := HBoxContainer.new()
	hb.add_theme_constant_override("separation", 10)
	_adas_panel.add_child(hb)

	_adas_wheel_ctrl = AdasWheelIcon.new()
	_adas_wheel_ctrl.custom_minimum_size = Vector2(36.0, 36.0)
	hb.add_child(_adas_wheel_ctrl)

	var tvb := VBoxContainer.new()
	tvb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	tvb.add_theme_constant_override("separation", 2)
	hb.add_child(tvb)

	_adas_title_lbl = Label.new()
	_adas_title_lbl.text = "APPLY SLIGHT STEERING FORCE"
	_adas_title_lbl.add_theme_font_size_override("font_size", 13)
	_adas_title_lbl.add_theme_color_override("font_color", Color(0.98, 0.99, 1.0))
	tvb.add_child(_adas_title_lbl)

	_adas_reason_lbl = Label.new()
	_adas_reason_lbl.text = "Driver monitoring active"
	_adas_reason_lbl.add_theme_font_size_override("font_size", 11)
	_adas_reason_lbl.add_theme_color_override("font_color", Color(0.84, 0.90, 0.98))
	tvb.add_child(_adas_reason_lbl)

	_adas_ack_btn = Button.new()
	_adas_ack_btn.text = "Confirm [X]"
	_adas_ack_btn.focus_mode = Control.FOCUS_NONE
	_adas_ack_btn.pressed.connect(func(): adas_ack_clicked.emit())
	hb.add_child(_adas_ack_btn)

	add_child(_adas_panel)


func _build_telemetry_drawer() -> void:
	_telem_panel = PanelContainer.new()
	_telem_panel.name = "AdasTelemetryCard"
	_telem_panel.visible = false
	_telem_panel.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	_telem_panel.offset_left = -302.0
	_telem_panel.offset_top = 74.0
	_telem_panel.offset_right = -18.0
	_telem_panel.offset_bottom = 374.0

	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.05, 0.08, 0.12, 0.91)
	sb.border_color = Color(0.28, 0.88, 1.0, 0.72)
	sb.set_border_width_all(1)
	sb.set_corner_radius_all(10)
	sb.content_margin_left = 12
	sb.content_margin_right = 12
	sb.content_margin_top = 10
	sb.content_margin_bottom = 10
	_telem_panel.add_theme_stylebox_override("panel", sb)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 6)
	_telem_panel.add_child(vb)

	var hdr := HBoxContainer.new()
	vb.add_child(hdr)
	_telem_title_lbl = Label.new()
	_telem_title_lbl.text = "LIVE POWERTRAIN & ADAS FEED [I]"
	_telem_title_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_telem_title_lbl.add_theme_font_size_override("font_size", 12)
	_telem_title_lbl.add_theme_color_override("font_color", Color(0.28, 0.90, 1.0))
	hdr.add_child(_telem_title_lbl)

	var close_b := Button.new()
	close_b.text = "X"
	close_b.focus_mode = Control.FOCUS_NONE
	close_b.pressed.connect(toggle_telemetry_drawer)
	hdr.add_child(close_b)

	_telem_text_lbl = Label.new()
	_telem_text_lbl.add_theme_font_size_override("font_size", 11)
	_telem_text_lbl.add_theme_color_override("font_color", Color(0.88, 0.93, 0.98))
	_telem_text_lbl.size_flags_vertical = Control.SIZE_EXPAND_FILL
	vb.add_child(_telem_text_lbl)

	_adas_test_btn = Button.new()
	_adas_test_btn.text = "Test ADAS Alert [U]"
	_adas_test_btn.focus_mode = Control.FOCUS_NONE
	_adas_test_btn.pressed.connect(func(): adas_test_clicked.emit())
	vb.add_child(_adas_test_btn)

	add_child(_telem_panel)


func toggle_telemetry_drawer() -> void:
	telemetry_open = not telemetry_open
	if _telem_panel != null:
		_telem_panel.visible = telemetry_open


func announce_street(street_name: String) -> void:
	if _street_banner == null or street_name == "":
		return
	_street_banner.text = street_name.to_upper()
	_banner_alpha = 1.0
	_banner_hold = 2.6


func update_full_telemetry(p_telem: VehicleTelemetryData, p_radio: String, delta: float) -> void:
	if p_telem != null:
		telemetry = p_telem
	speed_kmh = telemetry.speed_kmh
	rpm_norm = clampf(telemetry.rpm_norm, 0.0, 1.0)
	gear_num = telemetry.gear
	gear_label = telemetry.gear_label
	manual_mode = telemetry.transmission_manual
	shift_hint = telemetry.shift_hint
	self_driving_on = telemetry.sd_active
	cruise_on = telemetry.cruise_active
	cruise_kmh = telemetry.cruise_set_kmh
	radio_label = p_radio
	_refresh_visuals(delta)


func update_telemetry(p_speed: float, p_rpm: float, p_gear: int, p_sd: bool, p_cc: bool, p_cc_kmh: float, p_radio: String, delta: float) -> void:
	speed_kmh = p_speed
	rpm_norm = clampf(p_rpm, 0.0, 1.0)
	gear_num = p_gear
	gear_label = "R" if p_gear < 0 else ("D%d" % clampi(p_gear, 1, 6))
	self_driving_on = p_sd
	cruise_on = p_cc
	cruise_kmh = p_cc_kmh
	radio_label = p_radio
	_refresh_visuals(delta)


func _refresh_visuals(delta: float) -> void:
	_pulse_phase += delta * 7.5

	if _shift_bar != null:
		_shift_bar.fill_norm = telemetry.shift_window_norm if telemetry != null else rpm_norm
		_shift_bar.is_redline = (telemetry != null and telemetry.shift_timing_state == "REDLINE")
		_shift_bar.pulse_val = 0.5 + 0.5 * sin(_pulse_phase * 2.2)
		_shift_bar.queue_redraw()

	if _gear_big_lbl != null:
		_gear_big_lbl.text = gear_label
		var g_col := Color(0.94, 0.97, 1.0)
		if telemetry != null and (telemetry.rev_limiter_hit or telemetry.shift_timing_state == "REDLINE"):
			g_col = Color(1.0, 0.30, 0.25)
		elif telemetry != null and telemetry.gear == 0:
			g_col = Color(0.32, 0.95, 1.0)
		elif telemetry != null and telemetry.shift_timing_state == "OPTIMAL":
			g_col = Color(0.28, 0.94, 1.0)
		elif manual_mode:
			g_col = Color(0.98, 0.72, 0.24)
		_gear_big_lbl.add_theme_color_override("font_color", g_col)

	if _shift_cue_lbl != null:
		_shift_cue_lbl.text = "^" if shift_hint == "UP" else ("v" if shift_hint == "DOWN" else "")

	if _shift_prompt_lbl != null and telemetry != null:
		if telemetry.gear == 0:
			_shift_prompt_lbl.text = "REDLINE!" if telemetry.rev_limiter_hit else "FREE REV"
			_shift_prompt_lbl.add_theme_color_override("font_color", Color(1.0, 0.34, 0.28) if telemetry.rev_limiter_hit else Color(0.32, 0.95, 1.0))
		elif telemetry.gear < 0:
			_shift_prompt_lbl.text = "REVERSE"
			_shift_prompt_lbl.add_theme_color_override("font_color", Color(0.95, 0.72, 0.30))
		elif telemetry.shift_timing_state == "REDLINE" and telemetry.gear < 6:
			_shift_prompt_lbl.text = "SHIFT UP!" if _mobile_layout else "SHIFT UP [F]!"
			_shift_prompt_lbl.add_theme_color_override("font_color", Color(1.0, 0.34, 0.28))
		elif telemetry.shift_timing_state == "OPTIMAL" and telemetry.gear < 6:
			_shift_prompt_lbl.text = "SHIFT NOW" if _mobile_layout else "SHIFT NOW [F]"
			_shift_prompt_lbl.add_theme_color_override("font_color", Color(0.28, 0.94, 1.0))
		elif shift_hint == "DOWN":
			_shift_prompt_lbl.text = "DOWNSHIFT" if _mobile_layout else "DOWNSHIFT [Q]"
			_shift_prompt_lbl.add_theme_color_override("font_color", Color(1.0, 0.74, 0.26))
		else:
			_shift_prompt_lbl.text = "%d-%d km/h" % [int(round(telemetry.gear_speed_lo_kmh)), int(round(telemetry.gear_speed_hi_kmh))]
			_shift_prompt_lbl.add_theme_color_override("font_color", Color(0.74, 0.84, 0.94))

	if _neutral_btn != null and telemetry != null:
		_neutral_btn.modulate = Color(0.45, 0.95, 1.0) if telemetry.gear == 0 else Color.WHITE

	if _shift_feedback_panel != null and telemetry != null:
		_shift_feedback_panel.visible = (telemetry.last_shift_timer > 0.0 and telemetry.last_shift_feedback != "")
		if _shift_feedback_panel.visible and _shift_feedback_lbl != null:
			_shift_feedback_lbl.text = "%s · %dms" % [telemetry.last_shift_feedback, telemetry.last_shift_ms]
			var fb_col := Color(0.32, 0.96, 0.72) if telemetry.last_shift_feedback == "PERFECT SHIFT" else (Color(0.98, 0.82, 0.32) if telemetry.last_shift_feedback == "REV MATCH!" else Color(1.0, 0.54, 0.42))
			_shift_feedback_lbl.add_theme_color_override("font_color", fb_col)

	if _drift_panel != null and telemetry != null:
		_drift_panel.visible = telemetry.is_drifting
		if _drift_panel.visible and _drift_lbl != null:
			_drift_lbl.text = "DRIFT %d deg · +%d" % [int(round(telemetry.drift_angle_deg)), int(round(telemetry.drift_score))]

	if _mode_btn != null:
		_mode_btn.text = ("6-MAN" if manual_mode else "6-AUTO") if _mobile_layout else ("6-MAN [G]" if manual_mode else "6-AUTO [G]")

	if _status_lbl != null:
		var tags: Array[String] = []
		if self_driving_on:
			tags.append("SD ON")
		elif cruise_on:
			tags.append("ACC %d" % int(round(telemetry.acc_target_kmh)))
		tags.append(radio_label)
		_status_lbl.text = "  |  ".join(tags)

	# Hide street banner automatically if an ADAS warning needs top-center priority
	if _street_banner != null:
		if _banner_hold > 0.0:
			_banner_hold -= delta
		elif _banner_alpha > 0.0:
			_banner_alpha = maxf(0.0, _banner_alpha - 1.2 * delta)
		_street_banner.modulate.a = 0.0 if telemetry.adas_alert_level > 0 else _banner_alpha

	if _adas_panel != null:
		var lvl := telemetry.adas_alert_level
		_adas_panel.visible = (lvl > 0)
		if lvl > 0:
			var pv := 0.5 + 0.5 * sin(_pulse_phase * (1.7 if lvl == 2 else 0.8))
			_adas_wheel_ctrl.alert_level = lvl
			_adas_wheel_ctrl.pulse_val = pv
			_adas_wheel_ctrl.queue_redraw()
			if lvl == 2:
				_adas_sb.bg_color = Color(0.28 + 0.14 * pv, 0.05, 0.06, 0.95)
				_adas_sb.border_color = Color(1.0, 0.22, 0.20, 0.85 + 0.15 * pv)
				_adas_title_lbl.text = "TAKE OVER IMMEDIATELY — I NEED ASSISTANCE"
				_adas_reason_lbl.text = telemetry.adas_alert_reason
				_adas_ack_btn.text = "Resume" if _mobile_layout else "Resume [X]"
			else:
				_adas_sb.bg_color = Color(0.07, 0.14, 0.25, 0.94)
				_adas_sb.border_color = Color(0.28, 0.72, 1.0, 0.75 + 0.25 * pv)
				_adas_title_lbl.text = "APPLY SLIGHT TURNING FORCE TO WHEEL"
				_adas_reason_lbl.text = telemetry.adas_alert_reason
				_adas_ack_btn.text = "Confirm" if _mobile_layout else "Confirm [X]"

	if _telem_panel != null and telemetry_open and _telem_text_lbl != null:
		var lead_str := ("%.1f m (%.0f km/h · %.1fs)" % [telemetry.acc_lead_dist_m, telemetry.acc_lead_speed_kmh, telemetry.acc_headway_sec]) if telemetry.acc_lead_dist_m > 0.0 else "CLEAR"
		var acc_state := ("ON · Set %d -> Target %d" % [int(round(telemetry.cruise_set_kmh)), int(round(telemetry.acc_target_kmh))]) if telemetry.cruise_active else "STANDBY"
		var sd_state := "ACTIVE" if telemetry.sd_active else "STANDBY"
		var adas_str := "TAKEOVER" if telemetry.adas_alert_level == 2 else ("ATTENTION" if telemetry.adas_alert_level == 1 else "NOMINAL")
		var sh_info := telemetry.last_shift_feedback if telemetry.last_shift_feedback != "" else "--"
		_telem_text_lbl.text = (
			"POWERTRAIN (%s)\n"
			+ "  Speed: %.1f km/h  |  Accel: %+.1f m/s2\n"
			+ "  Gear: %s (x%.2f)  |  RPM: %d  |  Tq: %.0f Nm\n"
			+ "  Shift: %s (Last: %s)\n\n"
			+ "ADAPTIVE CRUISE CONTROL\n"
			+ "  State: %s\n"
			+ "  Lead Gap: %s\n\n"
			+ "SELF-DRIVING & ADAS [%s]\n"
			+ "  State: %s  |  Signal: %s\n"
			+ "  Lane Err: %.2f m  |  Hdg Err: %+.1f deg\n"
			+ "  Confidence: %.0f%%  |  Hands-Off: %.1fs"
		) % [
			"MANUAL" if telemetry.transmission_manual else "AUTO",
			telemetry.speed_kmh, telemetry.longitudinal_accel_mps2,
			telemetry.gear_label, telemetry.gear_ratio, int(round(telemetry.rpm)), telemetry.torque_nm,
			telemetry.shift_timing_state, sh_info,
			acc_state, lead_str, adas_str,
			sd_state, telemetry.signal_state,
			telemetry.lane_offset_m, telemetry.heading_error_deg,
			telemetry.sd_confidence_pct, telemetry.hands_off_sec,
		]

	if _dial_ctrl != null:
		_dial_ctrl.queue_redraw()


func _draw_dial(canvas: Control) -> void:
	var c := Vector2(DIAL_RADIUS, DIAL_RADIUS)
	canvas.draw_circle(c, DIAL_RADIUS, Color(0.05, 0.07, 0.10, 0.84))
	canvas.draw_arc(c, DIAL_RADIUS - 2.0, 0.0, TAU, 48, Color(0.76, 0.82, 0.88, 0.85), 2.5, true)

	for i in range(9):
		var frac := float(i) / 8.0
		var ang := START_ANGLE + frac * SWEEP_ANGLE
		var dir := Vector2(cos(ang), sin(ang))
		var col := Color(0.95, 0.25, 0.20, 0.95) if i >= 7 else Color(0.86, 0.88, 0.86, 0.90)
		canvas.draw_line(c + dir * (DIAL_RADIUS - 14.0), c + dir * (DIAL_RADIUS - 5.0), col, 2.5 if i % 2 == 0 else 1.5, true)

	var prog_col := Color(1.0, 0.28, 0.24) if telemetry.adas_alert_level == 2 else (Color(0.28, 0.90, 1.0) if self_driving_on else (Color(1.0, 0.68, 0.22) if cruise_on else (Color(0.98, 0.72, 0.28) if manual_mode else Color(0.94, 0.86, 0.42))))
	canvas.draw_arc(c, DIAL_RADIUS - 19.0, START_ANGLE, START_ANGLE + rpm_norm * SWEEP_ANGLE, 32, prog_col, 4.0, true)

	var n_ang := START_ANGLE + rpm_norm * SWEEP_ANGLE
	var n_dir := Vector2(cos(n_ang), sin(n_ang))
	canvas.draw_line(c - n_dir * 10.0, c + n_dir * (DIAL_RADIUS - 16.0), Color(1.0, 0.34, 0.26), 3.0, true)
	canvas.draw_circle(c, 8.0, Color(0.16, 0.20, 0.24))

	var fnt := ThemeDB.fallback_font
	var spd_txt := "%d" % int(round(speed_kmh))
	canvas.draw_string(fnt, c + Vector2(-22.0, 36.0), spd_txt, HORIZONTAL_ALIGNMENT_CENTER, 44.0, 22, Color(0.96, 0.97, 0.98))
	canvas.draw_string(fnt, c + Vector2(-18.0, 50.0), "KM/H", HORIZONTAL_ALIGNMENT_CENTER, 36.0, 10, Color(0.70, 0.76, 0.82))
	canvas.draw_string(fnt, c + Vector2(-16.0, -18.0), gear_label, HORIZONTAL_ALIGNMENT_CENTER, 32.0, 13, prog_col)
