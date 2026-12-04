class_name MobileTouchHUD
extends Control

## Flagship Android/Mobile Multi-Touch Game HUD + Responsive On-Foot & Driving Controls:
##  - Ergonomic motorsport Floor Pedals (Gas & Brake with brushed grip slats, vector chevrons & LED glow)
##  - Floating Dark-Glass Circular Action Orbs (Drift `(P)`, Enter/Exit Car Door, Jump, Sprint)
##  - Sculpted Left-Thumb Steer Squircle Pads / Knurled Wheel Slider / Balance Bar + Analog Thumbstick
##  - Minimalist top bar with Collapsible Tools Drawer to hide desktop keyboard hotkey clutter on touchscreens

signal exit_enter_pressed
signal pause_pressed
signal cruise_step_pressed(delta_kmh: float)
signal touch_mode_toggled
signal tools_drawer_toggled(opened: bool)

var controls_active: bool = false
var on_foot_mode: bool = false
var can_enter_car: bool = false
var steering_method: String = "buttons_and_slider"  # "buttons_and_slider", "drag_slider", "tilt"
var cruise_active: bool = false
var tools_open: bool = false
var interact_label: String = ""
var driver_char: Node = null
var car_ref: Node = null

# Outputs polled every physics tick by ArcadeCar / DriverCharacter
var steer_output: float = 0.0        # +1 left, -1 right (matching key_steer_input)
var throttle_output: float = 0.0     # +1 gas, -1 brake
var drift_held: bool = false
var walk_move: Vector2 = Vector2.ZERO
var walk_sprint: bool = false

var _modal_blocker_nodes: Array[Node] = []

var _top_bar: HBoxContainer
var _pause_btn: Button
var _touch_toggle_btn: Button
var _tools_btn: Button
var _action_pill_btn: Button
var _cruise_row: HBoxContainer
var _recenter_tilt_btn: Button

# Virtual touch rectangles (computed from current viewport size in _layout_rects)
var _rect_left_pad: Rect2
var _rect_right_pad: Rect2
var _rect_slider: Rect2
var _rect_joy: Rect2
var _rect_gas: Rect2
var _rect_brake: Rect2
var _rect_drift: Rect2
var _rect_jump: Rect2
var _rect_sprint: Rect2
var _rect_car_door: Rect2
var _rect_look_zone: Rect2

# Active pointer state maps: ptr_id (int, -1 for mouse Preview) -> zone tag (String)
var _ptr_zone: Dictionary = {}
var _slider_raw: float = 0.0          # -1 right .. +1 left
var _joy_vec: Vector2 = Vector2.ZERO  # x right+, y forward+
var _tilt_zero_x: float = 0.0
var _jump_latch_timer: float = 0.0
var _door_flash_timer: float = 0.0
var _pulse_t: float = 0.0


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_preset(Control.PRESET_FULL_RECT)
	_build_top_bar_and_buttons()
	_layout_rects()
	get_viewport().size_changed.connect(_layout_rects)
	call_deferred("_layout_rects")


func set_modal_blockers(nodes: Array) -> void:
	_modal_blocker_nodes.clear()
	for n in nodes:
		if n is Node:
			_modal_blocker_nodes.append(n)


func _build_top_bar_and_buttons() -> void:
	_top_bar = HBoxContainer.new()
	_top_bar.name = "MobileTopBar"
	_top_bar.set_anchors_preset(Control.PRESET_TOP_LEFT)
	_top_bar.offset_left = 16.0
	_top_bar.offset_top = 48.0
	_top_bar.offset_right = 340.0
	_top_bar.offset_bottom = 84.0
	_top_bar.add_theme_constant_override("separation", 8)
	add_child(_top_bar)

	_pause_btn = _make_pill_btn("||", Color(0.78, 0.86, 0.96), Vector2(38.0, 34.0), 18)
	_pause_btn.pressed.connect(func(): pause_pressed.emit())
	_top_bar.add_child(_pause_btn)

	_touch_toggle_btn = _make_pill_btn("Touch", Color(0.24, 0.88, 1.0), Vector2(78.0, 34.0), 17)
	_touch_toggle_btn.pressed.connect(func(): touch_mode_toggled.emit())
	_top_bar.add_child(_touch_toggle_btn)

	_tools_btn = _make_pill_btn("Tools", Color(0.66, 0.78, 0.96), Vector2(68.0, 34.0), 17)
	_tools_btn.visible = false
	_tools_btn.pressed.connect(func():
		tools_open = not tools_open
		_refresh_top_buttons()
		tools_drawer_toggled.emit(tools_open)
	)
	_top_bar.add_child(_tools_btn)

	# Desktop-only inline car enter/exit pill (Touch Mode uses sculpted bottom-right Car Door Orb)
	_action_pill_btn = _make_pill_btn("Exit Car [E]", Color(0.32, 0.94, 0.72), Vector2(106.0, 34.0), 17)
	_action_pill_btn.pressed.connect(func(): exit_enter_pressed.emit())
	_top_bar.add_child(_action_pill_btn)

	# Sleek floating ACC -/+ cruise adjuster pill (driving mode + cruise ON only)
	_cruise_row = HBoxContainer.new()
	_cruise_row.visible = false
	_cruise_row.set_anchors_preset(Control.PRESET_BOTTOM_RIGHT)
	_cruise_row.offset_left = -224.0
	_cruise_row.offset_top = -318.0
	_cruise_row.offset_right = -24.0
	_cruise_row.offset_bottom = -282.0
	_cruise_row.add_theme_constant_override("separation", 8)
	add_child(_cruise_row)

	var cm_btn := _make_pill_btn("-10", Color(1.0, 0.72, 0.24), Vector2(58.0, 32.0), 16)
	cm_btn.pressed.connect(func(): cruise_step_pressed.emit(-10.0))
	_cruise_row.add_child(cm_btn)

	var cp_btn := _make_pill_btn("+10", Color(1.0, 0.72, 0.24), Vector2(58.0, 32.0), 16)
	cp_btn.pressed.connect(func(): cruise_step_pressed.emit(10.0))
	_cruise_row.add_child(cp_btn)

	# Recenter Tilt button for gyro mode
	_recenter_tilt_btn = _make_pill_btn("Calibrate", Color(0.24, 0.88, 1.0), Vector2(88.0, 34.0), 17)
	_recenter_tilt_btn.visible = false
	_recenter_tilt_btn.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_recenter_tilt_btn.offset_left = 20.0
	_recenter_tilt_btn.offset_top = -146.0
	_recenter_tilt_btn.offset_right = 108.0
	_recenter_tilt_btn.offset_bottom = -112.0
	_recenter_tilt_btn.pressed.connect(func():
		var g := Input.get_gravity()
		if g.length_squared() < 0.1:
			g = Input.get_accelerometer()
		_tilt_zero_x = g.x
	)
	add_child(_recenter_tilt_btn)


func _make_pill_btn(lbl: String, accent: Color, min_sz: Vector2, corner_r: int = 16) -> Button:
	var b := Button.new()
	b.text = lbl
	b.focus_mode = Control.FOCUS_NONE
	b.custom_minimum_size = min_sz
	b.add_theme_font_size_override("font_size", 11)
	b.add_theme_color_override("font_color", Color(0.92, 0.96, 1.0))
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.05, 0.08, 0.14, 0.84)
	sb.border_color = Color(accent.r, accent.g, accent.b, 0.72)
	sb.set_border_width_all(1)
	sb.set_corner_radius_all(corner_r)
	sb.shadow_color = Color(0.0, 0.0, 0.0, 0.35)
	sb.shadow_size = 4
	sb.shadow_offset = Vector2(0.0, 2.0)
	var sb_h := sb.duplicate() as StyleBoxFlat
	sb_h.bg_color = Color(accent.r * 0.22, accent.g * 0.26, accent.b * 0.34, 0.90)
	sb_h.border_color = accent
	b.add_theme_stylebox_override("normal", sb)
	b.add_theme_stylebox_override("hover", sb_h)
	b.add_theme_stylebox_override("pressed", sb_h)
	return b


func set_mobile_state(p_active: bool, p_on_foot: bool, p_can_enter: bool, p_method: String, p_cruise: bool) -> void:
	var changed: bool = (
		controls_active != p_active
		or on_foot_mode != p_on_foot
		or can_enter_car != p_can_enter
		or steering_method != p_method
		or cruise_active != p_cruise
	)
	var was_active := controls_active
	controls_active = p_active
	on_foot_mode = p_on_foot
	can_enter_car = p_can_enter
	steering_method = p_method
	cruise_active = p_cruise

	if was_active and not controls_active:
		tools_open = false
		_clear_touches()
	elif changed:
		queue_redraw()
	_refresh_top_buttons()


func set_interact_prompt(lbl: String) -> void:
	if interact_label == lbl:
		return
	interact_label = lbl
	if controls_active:
		queue_redraw()


func _get_safe_insets() -> Dictionary:
	var gs: Variant = get_node_or_null("/root/GameState")
	if gs != null and gs.has_method("get_safe_insets"):
		return gs.call("get_safe_insets", get_viewport_rect().size)
	return {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}


func _refresh_top_buttons() -> void:
	if _touch_toggle_btn != null:
		_touch_toggle_btn.text = "Touch ON" if controls_active else "Touch"
		var sb := _touch_toggle_btn.get_theme_stylebox("normal") as StyleBoxFlat
		if sb != null:
			sb.bg_color = Color(0.08, 0.26, 0.36, 0.92) if controls_active else Color(0.05, 0.08, 0.14, 0.84)
			sb.border_color = Color(0.32, 0.94, 1.0, 0.95) if controls_active else Color(0.24, 0.88, 1.0, 0.65)
	if _tools_btn != null:
		_tools_btn.visible = controls_active
		_tools_btn.text = "Tools ON" if tools_open else "Tools"
	if _action_pill_btn != null:
		_action_pill_btn.visible = not controls_active
		if on_foot_mode:
			_action_pill_btn.text = "ENTER CAR [E]" if can_enter_car else "Walk to Car"
			_action_pill_btn.modulate = Color(0.55, 1.0, 0.78) if can_enter_car else Color(0.75, 0.78, 0.85, 0.75)
		else:
			_action_pill_btn.text = "Exit Car [E]"
			_action_pill_btn.modulate = Color.WHITE
	if _cruise_row != null:
		_cruise_row.visible = controls_active and not on_foot_mode and cruise_active
	if _recenter_tilt_btn != null:
		_recenter_tilt_btn.visible = controls_active and not on_foot_mode and steering_method == "tilt"


func _clear_touches() -> void:
	_ptr_zone.clear()
	_slider_raw = 0.0
	_joy_vec = Vector2.ZERO
	steer_output = 0.0
	throttle_output = 0.0
	drift_held = false
	walk_move = Vector2.ZERO
	queue_redraw()


func _layout_rects() -> void:
	var vs := get_viewport_rect().size
	var w := vs.x
	var h := vs.y
	var insets := _get_safe_insets()
	var il: float = float(insets.get("left", 0.0))
	var it: float = float(insets.get("top", 0.0))
	var ir: float = float(insets.get("right", 0.0))
	var ib: float = float(insets.get("bottom", 0.0))
	if _top_bar != null:
		_top_bar.offset_left = 16.0 + il
		_top_bar.offset_top = 48.0 + it
		_top_bar.offset_right = 340.0 + il
		_top_bar.offset_bottom = 84.0 + it
	if _cruise_row != null:
		_cruise_row.offset_left = -224.0 - ir
		_cruise_row.offset_right = -24.0 - ir
		_cruise_row.offset_top = -318.0 - ib
		_cruise_row.offset_bottom = -282.0 - ib
	if _recenter_tilt_btn != null:
		_recenter_tilt_btn.offset_left = 20.0 + il
		_recenter_tilt_btn.offset_right = 108.0 + il
		_recenter_tilt_btn.offset_top = -146.0 - ib
		_recenter_tilt_btn.offset_bottom = -112.0 - ib
	# Left thumb steering squircles / slider / analog stick (safe-area padded)
	_rect_left_pad = Rect2(20.0 + il, h - 114.0 - ib, 96.0, 94.0)
	_rect_right_pad = Rect2(126.0 + il, h - 114.0 - ib, 96.0, 94.0)
	_rect_slider = Rect2(20.0 + il, h - 108.0 - ib, 232.0, 74.0)
	_rect_joy = Rect2(22.0 + il, h - 160.0 - ib, 138.0, 138.0)
	# Right thumb sports pedals + circular action orb arc (safe-area padded)
	_rect_gas = Rect2(w - 108.0 - ir, h - 168.0 - ib, 86.0, 144.0)
	_rect_brake = Rect2(w - 214.0 - ir, h - 118.0 - ib, 92.0, 94.0)
	_rect_drift = Rect2(w - 204.0 - ir, h - 204.0 - ib, 72.0, 72.0)
	_rect_car_door = Rect2(w - 99.0 - ir, h - 252.0 - ib, 66.0, 66.0)
	# On-foot action orbs
	_rect_jump = Rect2(w - 116.0 - ir, h - 130.0 - ib, 92.0, 92.0)
	_rect_sprint = Rect2(w - 202.0 - ir, h - 104.0 - ib, 68.0, 68.0)
	_rect_look_zone = Rect2(w * 0.42, 86.0 + it, w * 0.58 - ir, h - 260.0 - it - ib)


func _any_modal_open() -> bool:
	if get_tree().paused:
		return true
	for n in _modal_blocker_nodes:
		if n == null or not is_instance_valid(n):
			continue
		if n.has_method("is_picker_open") and n.call("is_picker_open") == true:
			return true
		if n.get("_open") == true or n.get("_drawer_open") == true or n.get("telemetry_open") == true:
			return true
	return false


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		_clear_touches()


func _input(event: InputEvent) -> void:
	if not controls_active or _any_modal_open():
		return

	if event is InputEventScreenTouch:
		var st := event as InputEventScreenTouch
		if st.pressed:
			_handle_pointer_down(st.index, st.position)
		else:
			_handle_pointer_up(st.index)
	elif event is InputEventScreenDrag:
		var sd := event as InputEventScreenDrag
		_handle_pointer_move(sd.index, sd.position, sd.relative)
	elif event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.device != InputEvent.DEVICE_ID_EMULATION and mb.button_index == MOUSE_BUTTON_LEFT:
			if mb.pressed:
				_handle_pointer_down(-1, mb.position)
			else:
				_handle_pointer_up(-1)
	elif event is InputEventMouseMotion:
		var mm := event as InputEventMouseMotion
		if mm.device != InputEvent.DEVICE_ID_EMULATION and _ptr_zone.has(-1):
			_handle_pointer_move(-1, mm.position, mm.relative)


func _handle_pointer_down(pid: int, pos: Vector2) -> void:
	var vs := get_viewport_rect().size
	var insets := _get_safe_insets()
	var il: float = float(insets.get("left", 0.0))
	var it: float = float(insets.get("top", 0.0))
	var ir: float = float(insets.get("right", 0.0))
	var ib: float = float(insets.get("bottom", 0.0))
	if pos.y < 88.0 + it and pos.x < 350.0 + il:
		return
	if pos.y < 84.0 + it and pos.x > vs.x - 360.0 - ir:
		return
	if cruise_active and not on_foot_mode and Rect2(vs.x - 230.0 - ir, vs.y - 322.0 - ib, 210.0, 44.0).has_point(pos):
		return

	var zone := _pick_zone(pos)
	if zone != "":
		_ptr_zone[pid] = zone
		_apply_zone_drag(zone, pos)
		if zone == "jump" and on_foot_mode and driver_char != null:
			driver_char.set("touch_jump_queued", true)
			_jump_latch_timer = 0.22
		elif zone == "sprint" and on_foot_mode:
			walk_sprint = not walk_sprint
		elif zone == "car_door":
			_door_flash_timer = 0.22
			exit_enter_pressed.emit()
		_recompute_outputs()


func _handle_pointer_move(pid: int, pos: Vector2, rel: Vector2) -> void:
	if not _ptr_zone.has(pid):
		return
	var zone := str(_ptr_zone[pid])
	if zone == "look":
		if on_foot_mode and driver_char != null and driver_char.has_method("add_camera_look"):
			driver_char.call("add_camera_look", rel.x * 1.45, rel.y * 1.35)
		elif not on_foot_mode and car_ref != null and car_ref.has_method("add_car_camera_look"):
			car_ref.call("add_car_camera_look", rel.x * 1.35, rel.y * 1.15)
		return
	if (zone == "left" or zone == "right") and steering_method == "buttons_and_slider":
		var nzone := _pick_zone(pos)
		if nzone == "left" or nzone == "right":
			zone = nzone
			_ptr_zone[pid] = zone
	_apply_zone_drag(zone, pos)
	_recompute_outputs()


func _handle_pointer_up(pid: int) -> void:
	if not _ptr_zone.has(pid):
		return
	var zone := str(_ptr_zone[pid])
	_ptr_zone.erase(pid)
	if zone == "slider":
		_slider_raw = 0.0
	elif zone == "joy":
		_joy_vec = Vector2.ZERO
	_recompute_outputs()


func _hit_circle(pos: Vector2, r: Rect2, pad: float = 6.0) -> bool:
	var c := r.position + r.size * 0.5
	var rad := minf(r.size.x, r.size.y) * 0.5 + pad
	return pos.distance_to(c) <= rad


func _pick_zone(pos: Vector2) -> String:
	if _hit_circle(pos, _rect_car_door, 6.0):
		return "car_door"

	if on_foot_mode:
		if _hit_circle(pos, _rect_joy, 12.0):
			return "joy"
		if _hit_circle(pos, _rect_jump, 8.0):
			return "jump"
		if _hit_circle(pos, _rect_sprint, 8.0):
			return "sprint"
		return "look"

	if steering_method == "buttons_and_slider":
		if _rect_left_pad.grow(8.0).has_point(pos):
			return "left"
		if _rect_right_pad.grow(8.0).has_point(pos):
			return "right"
	elif steering_method == "drag_slider":
		if _rect_slider.grow(12.0).has_point(pos):
			return "slider"

	if _rect_gas.grow(8.0).has_point(pos):
		return "gas"
	if _rect_brake.grow(8.0).has_point(pos):
		return "brake"
	if _hit_circle(pos, _rect_drift, 8.0):
		return "drift"
	if pos.y > 88.0 and pos.y < get_viewport_rect().size.y - 180.0:
		return "look"
	return ""


func _apply_zone_drag(zone: String, pos: Vector2) -> void:
	if zone == "slider":
		var cx := _rect_slider.position.x + _rect_slider.size.x * 0.5
		var half_w := maxf(1.0, _rect_slider.size.x * 0.42)
		_slider_raw = clampf(-(pos.x - cx) / half_w, -1.0, 1.0)
	elif zone == "joy":
		var c := _rect_joy.position + _rect_joy.size * 0.5
		var rad := _rect_joy.size.x * 0.42
		var dv := (pos - c) / maxf(1.0, rad)
		if dv.length() > 1.0:
			dv = dv.normalized()
		_joy_vec = Vector2(dv.x, -dv.y)


func _recompute_outputs() -> void:
	var has_left := false
	var has_right := false
	var has_slider := false
	var has_gas := false
	var has_brake := false
	var has_drift := false
	var has_joy := false
	for z in _ptr_zone.values():
		match str(z):
			"left": has_left = true
			"right": has_right = true
			"slider": has_slider = true
			"gas": has_gas = true
			"brake": has_brake = true
			"drift": has_drift = true
			"joy": has_joy = true

	if has_slider:
		steer_output = _slider_raw
	else:
		steer_output = (1.0 if has_left else 0.0) - (1.0 if has_right else 0.0)

	throttle_output = (1.0 if has_gas else 0.0) - (1.0 if has_brake else 0.0)
	drift_held = has_drift
	walk_move = _joy_vec if has_joy else Vector2.ZERO
	queue_redraw()


func _process(delta: float) -> void:
	_pulse_t += delta
	var need_redraw := false
	if _jump_latch_timer > 0.0:
		_jump_latch_timer = maxf(0.0, _jump_latch_timer - delta)
		need_redraw = true
	if _door_flash_timer > 0.0:
		_door_flash_timer = maxf(0.0, _door_flash_timer - delta)
		need_redraw = true

	if controls_active and not on_foot_mode and steering_method == "tilt":
		var g := Input.get_gravity()
		if g.length_squared() < 0.1:
			g = Input.get_accelerometer()
		var gx := g.x - _tilt_zero_x
		steer_output = clampf(-gx / 4.2, -1.0, 1.0)
		if absf(steer_output) < 0.06:
			steer_output = 0.0
		need_redraw = true

	if on_foot_mode and driver_char != null:
		driver_char.set("hud_move", walk_move)
		driver_char.set("hud_sprint", walk_sprint)

	if need_redraw and controls_active:
		queue_redraw()


func _build_squircle_pts(r: Rect2, rad: float, segs: int = 5) -> PackedVector2Array:
	var pts := PackedVector2Array()
	if r.size.x <= 2.0 or r.size.y <= 2.0:
		return pts
	var cr := maxf(1.0, minf(rad, minf(r.size.x, r.size.y) * 0.45))
	var corners := [
		Vector2(r.position.x + r.size.x - cr, r.position.y + cr),
		Vector2(r.position.x + r.size.x - cr, r.position.y + r.size.y - cr),
		Vector2(r.position.x + cr, r.position.y + r.size.y - cr),
		Vector2(r.position.x + cr, r.position.y + cr),
	]
	var a0 := [-PI * 0.5, 0.0, PI * 0.5, PI]
	for ci in range(4):
		var center: Vector2 = corners[ci]
		var start_a: float = a0[ci]
		for s in range(segs + 1):
			var th := start_a + (PI * 0.5) * float(s) / float(segs)
			var pt := center + Vector2(cos(th), sin(th)) * cr
			if pts.is_empty() or pts[pts.size() - 1].distance_squared_to(pt) > 0.04:
				pts.append(pt)
	if pts.size() >= 2 and pts[0].distance_squared_to(pts[pts.size() - 1]) <= 0.04:
		pts.remove_at(pts.size() - 1)
	return pts


func _draw_squircle_btn(r: Rect2, accent: Color, active: bool, rad: float = 20.0) -> void:
	if r.size.x <= 4.0 or r.size.y <= 4.0:
		return
	var pr := r
	if active:
		pr = Rect2(r.position + Vector2(0.0, 2.0), r.size)
	# Drop shadow
	var sh_pts := _build_squircle_pts(Rect2(pr.position + Vector2(0.0, 4.0), pr.size), rad)
	if sh_pts.size() >= 3:
		draw_colored_polygon(sh_pts, Color(0.0, 0.0, 0.0, 0.42))
	# Outer glow halo on active touch
	if active:
		var glow_pts := _build_squircle_pts(pr.grow(3.0), rad + 3.0)
		if glow_pts.size() >= 3:
			draw_colored_polygon(glow_pts, Color(accent.r, accent.g, accent.b, 0.24))
	# Dark smoked glass core
	var body_pts := _build_squircle_pts(pr, rad)
	if body_pts.size() < 3:
		return
	var bg := Color(accent.r * 0.22 + 0.04, accent.g * 0.26 + 0.05, accent.b * 0.30 + 0.06, 0.90) if active else Color(0.05, 0.08, 0.14, 0.80)
	draw_colored_polygon(body_pts, bg)
	# Subtle upper edge highlight strip
	draw_line(
		Vector2(pr.position.x + rad * 0.7, pr.position.y + 3.0),
		Vector2(pr.position.x + pr.size.x - rad * 0.7, pr.position.y + 3.0),
		Color(1.0, 1.0, 1.0, 0.20 if active else 0.10), 1.5, true
	)
	# Perimeter ring
	var loop_pts := body_pts.duplicate()
	loop_pts.append(body_pts[0])
	draw_polyline(loop_pts, accent if active else Color(accent.r, accent.g, accent.b, 0.55), 2.8 if active else 1.8, true)


func _draw_steer_chevrons(r: Rect2, dir: float, accent: Color, active: bool) -> void:
	# dir = -1.0 points LEFT (<<), dir = +1.0 points RIGHT (>>)
	var c := r.position + r.size * 0.5 + Vector2(0.0, 2.0 if active else 0.0)
	var primary_c := Color(0.98, 0.99, 1.0) if active else Color(0.84, 0.92, 0.98, 0.90)
	var secondary_c := Color(accent.r, accent.g, accent.b, 0.95 if active else 0.48)
	# Two bold stacked vector chevrons pointing in dir + outer LED bar
	for idx in range(2):
		var ox: float = dir * (6.0 if idx == 0 else -10.0)
		var col := primary_c if idx == 0 else secondary_c
		var tip := c + Vector2(ox + dir * 13.0, 0.0)
		var top_p := c + Vector2(ox - dir * 7.0, -16.0)
		var bot_p := c + Vector2(ox - dir * 7.0, 16.0)
		var pts := PackedVector2Array([top_p, tip, bot_p])
		draw_polyline(pts, col, 4.2 if idx == 0 else 3.0, true)
	# Outer LED strip along steer direction side
	var led_x: float = (r.position.x + 8.0) if dir < 0.0 else (r.position.x + r.size.x - 8.0)
	draw_line(Vector2(led_x, r.position.y + 22.0), Vector2(led_x, r.position.y + r.size.y - 22.0), accent if active else Color(accent.r, accent.g, accent.b, 0.45), 3.2, true)


func _draw_sports_pedal(r: Rect2, accent: Color, active: bool, is_gas: bool) -> void:
	var press_y: float = 3.0 if active else 0.0
	var pr := Rect2(r.position + Vector2(0.0, press_y), r.size)
	_draw_squircle_pts_and_pedal_shell(pr, accent, active, is_gas)


func _draw_squircle_pts_and_pedal_shell(pr: Rect2, accent: Color, active: bool, is_gas: bool) -> void:
	if pr.size.x <= 24.0 or pr.size.y <= 32.0:
		return
	var rad := 16.0
	# Drop shadow
	var sh := _build_squircle_pts(Rect2(pr.position + Vector2(0.0, 4.0), pr.size), rad)
	if sh.size() >= 3:
		draw_colored_polygon(sh, Color(0.0, 0.0, 0.0, 0.46))
	if active:
		var halo := _build_squircle_pts(pr.grow(4.0), rad + 4.0)
		if halo.size() >= 3:
			draw_colored_polygon(halo, Color(accent.r, accent.g, accent.b, 0.24))
	# Carbon metallic backing
	var pts := _build_squircle_pts(pr, rad)
	if pts.size() < 3:
		return
	var core := Color(accent.r * 0.24 + 0.05, accent.g * 0.24 + 0.05, accent.b * 0.24 + 0.05, 0.92) if active else Color(0.06, 0.08, 0.12, 0.84)
	draw_colored_polygon(pts, core)

	# Upper metallic bevel plate inside pedal
	var plate := Rect2(pr.position + Vector2(8.0, 8.0), pr.size - Vector2(16.0, 22.0))
	var plate_pts := _build_squircle_pts(plate, 9.0, 4)
	if plate_pts.size() >= 3:
		draw_colored_polygon(plate_pts, Color(0.14, 0.17, 0.22, 0.72) if not active else Color(accent.r * 0.35 + 0.10, accent.g * 0.35 + 0.10, accent.b * 0.35 + 0.10, 0.82))

	# Horizontal brushed-aluminum / rubber traction slats
	var slat_count := 6 if is_gas else 4
	var slat_top := plate.position.y + (36.0 if is_gas else 28.0)
	var slat_step := (plate.size.y - (44.0 if is_gas else 36.0)) / float(maxi(1, slat_count - 1))
	for si in range(slat_count):
		var sy := slat_top + float(si) * slat_step
		var x0 := plate.position.x + 8.0
		var x1 := plate.position.x + plate.size.x - 8.0
		draw_line(Vector2(x0, sy), Vector2(x1, sy), Color(0.03, 0.04, 0.06, 0.85), 3.6, true)
		draw_line(Vector2(x0, sy - 1.5), Vector2(x1, sy - 1.5), Color(0.86, 0.92, 0.98, 0.36 if active else 0.18), 1.2, true)

	# Vector Icon in top pedal crown (speed chevrons on Gas, twin caliper pads on Brake)
	var cx := pr.position.x + pr.size.x * 0.5
	var top_y := plate.position.y + 18.0
	var icon_col := Color(0.96, 1.0, 0.98) if active else Color(0.86, 0.92, 0.98, 0.86)
	if is_gas:
		for k in range(2):
			var oy := float(k) * 8.0
			draw_polyline(PackedVector2Array([Vector2(cx - 12.0, top_y + 6.0 + oy), Vector2(cx, top_y - 4.0 + oy), Vector2(cx + 12.0, top_y + 6.0 + oy)]), icon_col, 2.8, true)
	else:
		# Dual caliper rotor / stop bars
		draw_line(Vector2(cx - 13.0, top_y - 2.0), Vector2(cx + 13.0, top_y - 2.0), icon_col, 3.2, true)
		draw_line(Vector2(cx - 10.0, top_y + 5.0), Vector2(cx + 10.0, top_y + 5.0), Color(accent.r, accent.g, accent.b, 0.90), 2.4, true)

	# Bottom glowing LED strip inside pedal base
	var led_y := pr.position.y + pr.size.y - 8.5
	draw_line(Vector2(pr.position.x + 18.0, led_y), Vector2(pr.position.x + pr.size.x - 18.0, led_y), accent if active else Color(accent.r, accent.g, accent.b, 0.72), 3.5, true)

	var loop_pts := pts.duplicate()
	loop_pts.append(pts[0])
	draw_polyline(loop_pts, accent if active else Color(accent.r, accent.g, accent.b, 0.62), 2.8 if active else 1.7, true)


func _draw_action_orb(r: Rect2, kind: String, accent: Color, active: bool, caption: String = "") -> void:
	var c := r.position + r.size * 0.5 + Vector2(0.0, 2.0 if active else 0.0)
	var rad := minf(r.size.x, r.size.y) * 0.48
	# Drop shadow
	draw_circle(c + Vector2(0.0, 4.0), rad, Color(0.0, 0.0, 0.0, 0.46))
	if active:
		draw_circle(c, rad + 5.0, Color(accent.r, accent.g, accent.b, 0.24))
	# Smoked circular glass
	var bg := Color(accent.r * 0.24 + 0.05, accent.g * 0.28 + 0.05, accent.b * 0.32 + 0.06, 0.92) if active else Color(0.05, 0.08, 0.14, 0.84)
	draw_circle(c, rad, bg)
	# Subtle upper gloss arc
	draw_arc(c, rad - 4.0, -PI * 0.82, -PI * 0.18, 18, Color(1.0, 1.0, 1.0, 0.22), 1.6, true)
	# Double rim
	draw_arc(c, rad, 0.0, TAU, 36, accent if active else Color(accent.r, accent.g, accent.b, 0.68), 2.8 if active else 2.0, true)

	var ic := Color(0.98, 0.99, 1.0) if active else Color(0.90, 0.95, 1.0, 0.92)
	if kind == "drift":
		# Brake rotor + glowing handbrake caliper arcs + curved tire drift swoop
		draw_arc(c, rad * 0.44, PI * 0.72, PI * 1.28, 12, accent, 3.0, true)
		draw_arc(c, rad * 0.44, -PI * 0.28, PI * 0.28, 12, accent, 3.0, true)
		draw_arc(c, rad * 0.24, 0.0, TAU, 18, ic, 2.2, true)
	elif kind == "car_door":
		# Crisp stylized sports coupe side silhouette + step arrow
		var roof := PackedVector2Array([
			c + Vector2(-14.0, 3.0), c + Vector2(-8.0, -7.0),
			c + Vector2(6.0, -7.0), c + Vector2(13.0, 1.0),
			c + Vector2(16.0, 3.0), c + Vector2(16.0, 8.0),
			c + Vector2(-16.0, 8.0), c + Vector2(-16.0, 3.0)
		])
		draw_colored_polygon(roof, Color(ic.r, ic.g, ic.b, 0.90))
		draw_circle(c + Vector2(-9.5, 9.0), 3.6, Color(0.05, 0.08, 0.12))
		draw_circle(c + Vector2(9.5, 9.0), 3.6, Color(0.05, 0.08, 0.12))
	elif kind == "jump":
		# Upward dual vault chevron + base line
		draw_polyline(PackedVector2Array([c + Vector2(-13.0, 4.0), c + Vector2(0.0, -10.0), c + Vector2(13.0, 4.0)]), ic, 3.6, true)
		draw_polyline(PackedVector2Array([c + Vector2(-8.0, 11.0), c + Vector2(0.0, 3.0), c + Vector2(8.0, 11.0)]), Color(accent.r, accent.g, accent.b, 0.95), 2.6, true)
	elif kind == "sprint":
		# Forward double speed chevron >>
		draw_polyline(PackedVector2Array([c + Vector2(-10.0, -9.0), c + Vector2(-1.0, 0.0), c + Vector2(-10.0, 9.0)]), ic, 3.0, true)
		draw_polyline(PackedVector2Array([c + Vector2(2.0, -9.0), c + Vector2(11.0, 0.0), c + Vector2(2.0, 9.0)]), accent, 3.0, true)

	if caption != "":
		var fnt := ThemeDB.fallback_font
		draw_string(fnt, Vector2(r.position.x - 8.0, c.y + rad + 13.0), caption, HORIZONTAL_ALIGNMENT_CENTER, r.size.x + 16.0, 10, Color(0.84, 0.92, 0.98, 0.85))


func _draw() -> void:
	if not controls_active or _any_modal_open():
		return
	if _rect_gas.size.x <= 4.0:
		_layout_rects()

	var zones_held := _ptr_zone.values()
	var fnt := ThemeDB.fallback_font

	# Shared floating Car Door / Interior Interact Orb in upper right-thumb arc
	var use_interact: bool = (interact_label != "") and ((not on_foot_mode) or (not can_enter_car))
	var door_active: bool = zones_held.has("car_door") or _door_flash_timer > 0.0 or (on_foot_mode and can_enter_car) or use_interact
	var door_col: Color = Color(1.0, 0.72, 0.24) if use_interact else (Color(0.28, 0.96, 0.72) if (not on_foot_mode or can_enter_car) else Color(0.55, 0.65, 0.78))
	var door_cap := interact_label if use_interact else (("ENTER" if can_enter_car else "CAR") if on_foot_mode else "EXIT")
	_draw_action_orb(_rect_car_door, "jump" if use_interact else "car_door", door_col, door_active, door_cap)

	if on_foot_mode:
		# Dual-Ring Textured Analog Joystick (Left Thumb)
		var jc := _rect_joy.position + _rect_joy.size * 0.5
		var jrad := _rect_joy.size.x * 0.45
		var joy_on := zones_held.has("joy")
		draw_circle(jc + Vector2(0.0, 4.0), jrad, Color(0.0, 0.0, 0.0, 0.42))
		draw_circle(jc, jrad, Color(0.05, 0.08, 0.14, 0.78))
		draw_arc(jc, jrad * 0.62, 0.0, TAU, 28, Color(0.32, 0.94, 0.78, 0.22), 1.4, true)
		draw_arc(jc, jrad, 0.0, TAU, 40, Color(0.32, 0.94, 0.78, 0.88 if joy_on else 0.52), 2.4, true)
		# Cardinal directional tick notches
		for ang in [0.0, PI * 0.5, PI, PI * 1.5]:
			var dir_v := Vector2(cos(ang), sin(ang))
			draw_line(jc + dir_v * (jrad - 9.0), jc + dir_v * (jrad - 3.0), Color(0.75, 0.92, 0.98, 0.35), 2.0, true)
		# Layered analog thumbstick cap
		var knob := jc + Vector2(_joy_vec.x, -_joy_vec.y) * (jrad * 0.60)
		draw_circle(knob + Vector2(0.0, 3.0), 25.0, Color(0.0, 0.0, 0.0, 0.45))
		draw_circle(knob, 25.0, Color(0.10, 0.18, 0.24, 0.94))
		draw_arc(knob, 24.0, 0.0, TAU, 28, Color(0.32, 0.96, 0.78, 0.96 if joy_on else 0.75), 2.6, true)
		draw_circle(knob, 9.0, Color(0.32, 0.96, 0.78, 0.95 if joy_on else 0.70))

		# Floating Jump & Sprint Orbs (Right Thumb)
		var jump_on := zones_held.has("jump") or _jump_latch_timer > 0.0
		_draw_action_orb(_rect_jump, "jump", Color(0.24, 0.88, 1.0), jump_on, "JUMP")
		_draw_action_orb(_rect_sprint, "sprint", Color(0.32, 0.96, 0.76), walk_sprint, "RUN" if walk_sprint else "SPRINT")
		return

	# Driving mode: Left steering controls
	if steering_method == "buttons_and_slider":
		var st_col := Color(0.26, 0.90, 1.0)
		var l_on := zones_held.has("left")
		var r_on := zones_held.has("right")
		_draw_squircle_btn(_rect_left_pad, st_col, l_on, 22.0)
		_draw_steer_chevrons(_rect_left_pad, -1.0, st_col, l_on)
		_draw_squircle_btn(_rect_right_pad, st_col, r_on, 22.0)
		_draw_steer_chevrons(_rect_right_pad, 1.0, st_col, r_on)
	elif steering_method == "drag_slider":
		var sl_on := zones_held.has("slider")
		var sl_col := Color(0.26, 0.90, 1.0)
		_draw_squircle_btn(_rect_slider, sl_col, sl_on, 36.0)
		var track_y := _rect_slider.position.y + _rect_slider.size.y * 0.5
		var track_l := _rect_slider.position.x + 28.0
		var track_r := _rect_slider.position.x + _rect_slider.size.x - 28.0
		var track_c := (track_l + track_r) * 0.5
		draw_line(Vector2(track_l, track_y), Vector2(track_r, track_y), Color(0.25, 0.35, 0.45, 0.55), 5.0, true)
		var knob_x := track_c - _slider_raw * ((track_r - track_l) * 0.45)
		draw_line(Vector2(track_c, track_y), Vector2(knob_x, track_y), sl_col, 5.5, true)
		# Textured 3-spoke steering puck
		var kc := Vector2(knob_x, track_y)
		draw_circle(kc, 25.0, Color(0.08, 0.14, 0.22, 0.96))
		draw_arc(kc, 23.0, 0.0, TAU, 28, sl_col, 3.0, true)
		draw_circle(kc, 5.5, sl_col)
		draw_line(kc + Vector2(-17.0, 0.0), kc + Vector2(17.0, 0.0), Color(0.86, 0.94, 1.0, 0.75), 2.5, true)
		draw_line(kc, kc + Vector2(0.0, 17.0), Color(0.86, 0.94, 1.0, 0.75), 2.5, true)
	else:
		# Sleek Tilt horizon indicator bar
		var t_r := Rect2(20.0, _rect_slider.position.y + 18.0, 196.0, 36.0)
		_draw_squircle_btn(t_r, Color(0.26, 0.90, 1.0), absf(steer_output) > 0.1, 18.0)
		var dot_x := t_r.position.x + t_r.size.x * 0.5 - steer_output * (t_r.size.x * 0.38)
		draw_circle(Vector2(dot_x, t_r.position.y + 18.0), 10.0, Color(0.26, 0.90, 1.0))

	# Right thumb Motorsport Pedals + Drift `(P)` Orb
	_draw_sports_pedal(_rect_gas, Color(0.24, 0.94, 0.58), zones_held.has("gas"), true)
	_draw_sports_pedal(_rect_brake, Color(1.0, 0.30, 0.28), zones_held.has("brake"), false)
	_draw_action_orb(_rect_drift, "drift", Color(1.0, 0.72, 0.20), zones_held.has("drift"), "DRIFT")
