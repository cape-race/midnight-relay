class_name MinimapHUD
extends Control

## GTA-style circular rotating minimap + Navigation / Landmark GPS Picker [M].
## Draws cleanly using native Godot Control._draw() inside a circular clip mask
## so frame cost stays negligible on low-power integrated and mobile GPUs.

signal landmark_selected(landmark_id: String, auto_drive: bool)
signal route_cleared

const RADIUS := 104.0
const RADIUS_MOBILE := 72.0
const WORLD_VIEW_RANGE := 290.0  # meters from car to edge of radar circle

const BG_OCEAN := Color(0.06, 0.14, 0.22, 0.92)
const LAND_FILL := Color(0.14, 0.20, 0.24, 0.96)
const BLDG_FILL := Color(0.22, 0.28, 0.33, 0.92)
const ROAD_MINOR := Color(0.42, 0.46, 0.50, 0.95)
const ROAD_MAJOR := Color(0.90, 0.87, 0.78, 0.98)
const BRIDGE_COLOR := Color(0.92, 0.44, 0.32, 0.98)
const ROUTE_CASING := Color(0.05, 0.10, 0.14, 0.92)
const ROUTE_FILL := Color(0.28, 0.90, 1.0, 0.98)
const PLAYER_ARROW := Color(0.96, 0.96, 0.42, 1.0)
const TRAFFIC_DOT := Color(0.95, 0.54, 0.32, 0.88)

var road_network: RoadNetwork = null
var car: Node3D = null
var traffic_manager: TrafficManager = null
var active_route_pts: PackedVector3Array = PackedVector3Array()
var active_landmark_id: String = ""
var mission_target_pos: Vector3 = Vector3.ZERO
var mission_target_active: bool = false

var _circle_panel: Panel
var _circle_sb: StyleBoxFlat
var _radar_canvas: RadarCanvas
var _radar_radius: float = RADIUS
var _mobile_layout: bool = false
var _picker_panel: PanelContainer
var _picker_title: Label
var _landmark_list: VBoxContainer
var _route_status_lbl: Label


class RadarCanvas extends Control:
	var owner_hud: MinimapHUD
	func _draw() -> void:
		if owner_hud != null:
			owner_hud._draw_radar(self)


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_build_radar_ui()
	_build_picker_ui()


func _build_radar_ui() -> void:
	_circle_panel = Panel.new()
	_circle_panel.name = "RadarCircle"
	_circle_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_circle_panel.clip_children = CanvasItem.CLIP_CHILDREN_AND_DRAW
	_circle_panel.set_anchors_preset(Control.PRESET_BOTTOM_RIGHT)
	_circle_panel.offset_left = -RADIUS * 2.0 - 20.0
	_circle_panel.offset_top = -RADIUS * 2.0 - 20.0
	_circle_panel.offset_right = -20.0
	_circle_panel.offset_bottom = -20.0

	_circle_sb = StyleBoxFlat.new()
	_circle_sb.bg_color = BG_OCEAN
	_circle_sb.set_corner_radius_all(int(RADIUS))
	_circle_sb.set_border_width_all(3)
	_circle_sb.border_color = Color(0.76, 0.82, 0.88, 0.92)
	_circle_panel.add_theme_stylebox_override("panel", _circle_sb)
	add_child(_circle_panel)

	_radar_canvas = RadarCanvas.new()
	_radar_canvas.owner_hud = self
	_radar_canvas.set_anchors_preset(Control.PRESET_FULL_RECT)
	_radar_canvas.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_circle_panel.add_child(_radar_canvas)


func _build_picker_ui() -> void:
	_picker_panel = PanelContainer.new()
	_picker_panel.name = "DestinationPicker"
	_picker_panel.visible = false
	_picker_panel.set_anchors_preset(Control.PRESET_CENTER)
	_picker_panel.offset_left = -220.0
	_picker_panel.offset_top = -180.0
	_picker_panel.offset_right = 220.0
	_picker_panel.offset_bottom = 180.0

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 8)
	_picker_panel.add_child(vb)

	var hdr := HBoxContainer.new()
	vb.add_child(hdr)
	_picker_title = Label.new()
	_picker_title.text = "GPS DESTINATIONS & OVERLOOKS [M]"
	_picker_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_picker_title.add_theme_font_size_override("font_size", 16)
	hdr.add_child(_picker_title)
	var close_b := Button.new()
	close_b.text = "Close"
	close_b.focus_mode = Control.FOCUS_NONE
	close_b.pressed.connect(toggle_picker)
	hdr.add_child(close_b)

	_route_status_lbl = Label.new()
	_route_status_lbl.text = "Pick a scenic viewpoint or downtown spot for GPS or Self-Driving:"
	_route_status_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD
	vb.add_child(_route_status_lbl)

	_landmark_list = VBoxContainer.new()
	_landmark_list.add_theme_constant_override("separation", 6)
	vb.add_child(_landmark_list)

	var clr_btn := Button.new()
	clr_btn.text = "Clear Active GPS Route"
	clr_btn.focus_mode = Control.FOCUS_NONE
	clr_btn.pressed.connect(func():
		active_route_pts = PackedVector3Array()
		active_landmark_id = ""
		route_cleared.emit()
		_picker_panel.visible = false
	)
	vb.add_child(clr_btn)
	add_child(_picker_panel)


func setup_world(network: RoadNetwork, target_car: Node3D, t_mgr: TrafficManager) -> void:
	road_network = network
	car = target_car
	traffic_manager = t_mgr
	visible = (road_network != null and not road_network.segments.is_empty())
	_populate_picker()


func _populate_picker() -> void:
	for ch in _landmark_list.get_children():
		ch.queue_free()
	if road_network == null:
		return
	for lm in road_network.landmarks:
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 6)
		var lbl := Label.new()
		lbl.text = str(lm.get("name", "Spot"))
		lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		row.add_child(lbl)

		var lm_id := str(lm.get("id", ""))
		var b_gps := Button.new()
		b_gps.text = "GPS"
		b_gps.focus_mode = Control.FOCUS_NONE
		b_gps.pressed.connect(func():
			_picker_panel.visible = false
			landmark_selected.emit(lm_id, false)
		)
		row.add_child(b_gps)

		var b_sd := Button.new()
		b_sd.text = "Self-Drive"
		b_sd.focus_mode = Control.FOCUS_NONE
		b_sd.pressed.connect(func():
			_picker_panel.visible = false
			landmark_selected.emit(lm_id, true)
		)
		row.add_child(b_sd)
		_landmark_list.add_child(row)


func toggle_picker() -> void:
	if not visible:
		return
	_picker_panel.visible = not _picker_panel.visible


func is_picker_open() -> bool:
	return _picker_panel != null and _picker_panel.visible


func set_route(route_pts: PackedVector3Array, lm_id: String) -> void:
	active_route_pts = route_pts
	active_landmark_id = lm_id


func set_mobile_layout(enabled: bool) -> void:
	_mobile_layout = enabled
	_radar_radius = RADIUS_MOBILE if enabled else RADIUS
	if _picker_title != null:
		_picker_title.text = "GPS DESTINATIONS & OVERLOOKS" if enabled else "GPS DESTINATIONS & OVERLOOKS [M]"
	if _circle_panel == null:
		return
	var gs: Variant = get_node_or_null("/root/GameState")
	var insets: Dictionary = gs.call("get_safe_insets", get_viewport_rect().size) if gs != null and gs.has_method("get_safe_insets") else {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}
	var ir: float = float(insets.get("right", 0.0))
	var it: float = float(insets.get("top", 0.0))
	var ib: float = float(insets.get("bottom", 0.0))
	if enabled:
		_circle_panel.set_anchors_preset(Control.PRESET_TOP_RIGHT)
		_circle_panel.offset_left = -_radar_radius * 2.0 - 18.0 - ir
		_circle_panel.offset_top = 76.0 + it
		_circle_panel.offset_right = -18.0 - ir
		_circle_panel.offset_bottom = 76.0 + it + _radar_radius * 2.0
	else:
		_circle_panel.set_anchors_preset(Control.PRESET_BOTTOM_RIGHT)
		_circle_panel.offset_left = -_radar_radius * 2.0 - 20.0 - ir
		_circle_panel.offset_top = -_radar_radius * 2.0 - 20.0 - ib
		_circle_panel.offset_right = -20.0 - ir
		_circle_panel.offset_bottom = -20.0 - ib
	if _circle_sb != null:
		_circle_sb.set_corner_radius_all(int(_radar_radius))
	if _radar_canvas != null:
		_radar_canvas.queue_redraw()


func set_mission_target(pos: Vector3, active: bool) -> void:
	mission_target_pos = pos
	mission_target_active = active


func _process(_delta: float) -> void:
	if visible and _radar_canvas != null:
		_radar_canvas.queue_redraw()


func _draw_radar(canvas: Control) -> void:
	if road_network == null or car == null:
		return
	var p := car.global_position
	var fwd := Vector3(car.global_transform.basis.z.x, 0.0, car.global_transform.basis.z.z)
	if fwd.length_squared() < 1e-6:
		fwd = Vector3.FORWARD
	else:
		fwd = fwd.normalized()
	# Right unit vector in XZ: fwd x UP = (-fwd.z, fwd.x)
	var right_x := -fwd.z
	var right_z := fwd.x
	var sc := _radar_radius / WORLD_VIEW_RANGE
	var center := Vector2(_radar_radius, _radar_radius)

	var xform := func(wx: float, wz: float) -> Vector2:
		var dx := wx - p.x
		var dz := wz - p.z
		var sx := dx * right_x + dz * right_z
		var sy := -(dx * fwd.x + dz * fwd.z)
		return Vector2(center.x + sx * sc, center.y + sy * sc)

	# 1. Coastline landmass polygon
	var coast_polys: Array = road_network.minimap_meta.get("coast_polys", [])
	for poly_arr in coast_polys:
		var pts := PackedVector2Array()
		for pt in poly_arr:
			pts.append(xform.call(float(pt[0]), float(pt[1])))
		if pts.size() >= 3:
			canvas.draw_colored_polygon(pts, LAND_FILL)

	# 2. Building boxes within view range
	var b_boxes: Array = road_network.minimap_meta.get("building_boxes", [])
	for bb in b_boxes:
		var bx := float(bb[0])
		var bz := float(bb[1])
		if absf(bx - p.x) > WORLD_VIEW_RANGE * 1.3 or absf(bz - p.z) > WORLD_VIEW_RANGE * 1.3:
			continue
		var rx := float(bb[2])
		var rz := float(bb[3])
		var quad := PackedVector2Array([
			xform.call(bx - rx, bz - rz),
			xform.call(bx + rx, bz - rz),
			xform.call(bx + rx, bz + rz),
			xform.call(bx - rx, bz + rz),
		])
		canvas.draw_colored_polygon(quad, BLDG_FILL)

	# 3. Streets & Bay Bridge
	for seg_val in road_network.segments.values():
		var seg := seg_val as RoadNetwork.RoadSegment
		var pts2d := PackedVector2Array()
		for v in seg.points:
			pts2d.append(xform.call(v.x, v.z))
		if pts2d.size() >= 2:
			var col := BRIDGE_COLOR if seg.is_bridge else (ROAD_MAJOR if seg.lanes >= 4 else ROAD_MINOR)
			var w := maxf(2.0, seg.width * sc * 0.85)
			canvas.draw_polyline(pts2d, col, w, true)

	# 4. Active GPS Route polyline
	if active_route_pts.size() >= 2:
		var rpts := PackedVector2Array()
		for rv in active_route_pts:
			rpts.append(xform.call(rv.x, rv.z))
		canvas.draw_polyline(rpts, ROUTE_CASING, 6.0, true)
		canvas.draw_polyline(rpts, ROUTE_FILL, 3.2, true)

	# 5. Moving AI Traffic Dots
	if traffic_manager != null:
		for t in traffic_manager.get_traffic_snapshots():
			var tp: Vector3 = t["pos"]
			var pt2: Vector2 = xform.call(tp.x, tp.z)
			if pt2.distance_to(center) < _radar_radius - 4.0:
				canvas.draw_circle(pt2, 2.6, TRAFFIC_DOT)

	# 6. Landmark Scenic / Lighthouse / Parking Pins (clamped smoothly to rim edge if offscreen!)
	for lm in road_network.landmarks:
		var lpos: Array = lm.get("park_pos", [0, 0, 0])
		var p_lm: Vector2 = xform.call(float(lpos[0]), float(lpos[2]))
		var delta_v := p_lm - center
		var dist_px := delta_v.length()
		if dist_px > _radar_radius - 8.0:
			p_lm = center + delta_v.normalized() * (_radar_radius - 8.0)
		var is_lh := str(lm.get("category", "")) == "lighthouse"
		var is_active := str(lm.get("id", "")) == active_landmark_id
		var pin_col := Color(1.0, 0.84, 0.22) if is_lh else (Color(0.32, 0.94, 1.0) if is_active else Color(0.95, 0.56, 0.82))
		canvas.draw_circle(p_lm, 5.2 if is_active else 4.2, Color(0.05, 0.08, 0.12, 0.95))
		canvas.draw_circle(p_lm, 3.4 if is_active else 2.8, pin_col)

	# 6b. Active Mission Gold Waypoint Diamond
	if mission_target_active:
		var pm: Vector2 = xform.call(mission_target_pos.x, mission_target_pos.z)
		var dv: Vector2 = pm - center
		if dv.length() > _radar_radius - 9.0:
			pm = center + dv.normalized() * (_radar_radius - 9.0)
		var diam := PackedVector2Array([
			pm + Vector2(0.0, -7.0), pm + Vector2(6.5, 0.0),
			pm + Vector2(0.0, 7.0), pm + Vector2(-6.5, 0.0),
		])
		canvas.draw_colored_polygon(diam, Color(1.0, 0.84, 0.24, 0.96))
		canvas.draw_circle(pm, 2.5, Color(0.06, 0.08, 0.12, 0.95))

	# 7. North compass marker along rim edge (-Z direction)
	var n_sx := 0.0 * right_x + (-1.0) * right_z
	var n_sy := -(0.0 * fwd.x + (-1.0) * fwd.z)
	var n_pos := center + Vector2(n_sx, n_sy).normalized() * (_radar_radius - 9.0)
	canvas.draw_circle(n_pos, 6.5, Color(0.86, 0.22, 0.20, 0.95))

	# 8. Player Car Triangle Chevron dead center pointing straight UP!
	var chevron := PackedVector2Array([
		center + Vector2(0.0, -8.5),
		center + Vector2(6.0, 6.5),
		center + Vector2(0.0, 3.5),
		center + Vector2(-6.0, 6.5),
	])
	canvas.draw_colored_polygon(chevron, PLAYER_ARROW)
