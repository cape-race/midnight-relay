class_name MissionHUD
extends Control

## Compact top-right Active Objective Pill + Toggleable Coastal Tasks Drawer [J].
## Keeps endless free-roam intact while letting players run optional drives.

signal addons_requested

var mission_manager: MissionManager = null

var _drawer_open: bool = false
var _mobile_layout: bool = false
var _pill_panel: PanelContainer
var _pill_title: Label
var _pill_sub: Label
var _open_btn: Button
var _hub_btn: Button
var _drawer_panel: PanelContainer
var _drawer_title: Label
var _addons_btn: Button
var _tasks_vbox: VBoxContainer
var _toast_lbl: Label
var _toast_timer: float = 0.0


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_build_pill()
	_build_drawer()
	_build_toast()


func _build_pill() -> void:
	_pill_panel = PanelContainer.new()
	_pill_panel.name = "ObjectivePill"
	_pill_panel.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	_pill_panel.offset_left = -374.0
	_pill_panel.offset_top = 14.0
	_pill_panel.offset_right = -18.0
	_pill_panel.offset_bottom = 68.0

	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.06, 0.09, 0.13, 0.84)
	sb.border_color = Color(0.95, 0.78, 0.28, 0.75)
	sb.set_border_width_all(1)
	sb.set_corner_radius_all(10)
	sb.content_margin_left = 10
	sb.content_margin_right = 10
	sb.content_margin_top = 6
	sb.content_margin_bottom = 6
	_pill_panel.add_theme_stylebox_override("panel", sb)

	var hb := HBoxContainer.new()
	hb.add_theme_constant_override("separation", 8)
	_pill_panel.add_child(hb)

	var txt_vb := VBoxContainer.new()
	txt_vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	txt_vb.add_theme_constant_override("separation", 1)
	hb.add_child(txt_vb)

	_pill_title = Label.new()
	_pill_title.text = "Endless Free-Roam  (0/6)"
	_pill_title.add_theme_font_size_override("font_size", 12)
	_pill_title.add_theme_color_override("font_color", Color(0.98, 0.86, 0.42))
	txt_vb.add_child(_pill_title)

	_pill_sub = Label.new()
	_pill_sub.text = "Pick a Coastal Task or Sightsee"
	_pill_sub.add_theme_font_size_override("font_size", 11)
	_pill_sub.add_theme_color_override("font_color", Color(0.84, 0.88, 0.94))
	txt_vb.add_child(_pill_sub)

	_open_btn = Button.new()
	_open_btn.text = "Tasks [J]"
	_open_btn.focus_mode = Control.FOCUS_NONE
	_open_btn.pressed.connect(toggle_drawer)
	hb.add_child(_open_btn)

	_hub_btn = Button.new()
	_hub_btn.text = "Hub [K]"
	_hub_btn.focus_mode = Control.FOCUS_NONE
	_hub_btn.pressed.connect(func():
		_drawer_open = false
		_drawer_panel.visible = false
		addons_requested.emit()
	)
	hb.add_child(_hub_btn)

	add_child(_pill_panel)


func _build_drawer() -> void:
	_drawer_panel = PanelContainer.new()
	_drawer_panel.name = "MissionsDrawer"
	_drawer_panel.visible = false
	_drawer_panel.set_anchors_preset(Control.PRESET_CENTER)
	_drawer_panel.offset_left = -245.0
	_drawer_panel.offset_top = -195.0
	_drawer_panel.offset_right = 245.0
	_drawer_panel.offset_bottom = 195.0

	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.06, 0.09, 0.13, 0.94)
	sb.border_color = Color(0.95, 0.78, 0.28, 0.85)
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(12)
	sb.content_margin_left = 14
	sb.content_margin_right = 14
	sb.content_margin_top = 12
	sb.content_margin_bottom = 12
	_drawer_panel.add_theme_stylebox_override("panel", sb)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 8)
	_drawer_panel.add_child(vb)

	var hdr := HBoxContainer.new()
	vb.add_child(hdr)
	_drawer_title = Label.new()
	_drawer_title.text = "PACIFIC BAY COASTAL TASKS [J]"
	_drawer_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_drawer_title.add_theme_font_size_override("font_size", 15)
	_drawer_title.add_theme_color_override("font_color", Color(0.98, 0.86, 0.42))
	hdr.add_child(_drawer_title)

	_addons_btn = Button.new()
	_addons_btn.text = "Add-Ons [K]"
	_addons_btn.focus_mode = Control.FOCUS_NONE
	_addons_btn.pressed.connect(func():
		_drawer_open = false
		_drawer_panel.visible = false
		addons_requested.emit()
	)
	hdr.add_child(_addons_btn)

	var free_btn := Button.new()
	free_btn.text = "Endless Free-Roam"
	free_btn.focus_mode = Control.FOCUS_NONE
	free_btn.pressed.connect(func():
		if mission_manager != null:
			mission_manager.cancel_mission()
		_drawer_open = false
		_drawer_panel.visible = false
	)
	hdr.add_child(free_btn)

	var close_b := Button.new()
	close_b.text = "Close"
	close_b.focus_mode = Control.FOCUS_NONE
	close_b.pressed.connect(toggle_drawer)
	hdr.add_child(close_b)

	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0.0, 290.0)
	vb.add_child(scroll)
	_tasks_vbox = VBoxContainer.new()
	_tasks_vbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_tasks_vbox.add_theme_constant_override("separation", 8)
	scroll.add_child(_tasks_vbox)

	add_child(_drawer_panel)


func _build_toast() -> void:
	_toast_lbl = Label.new()
	_toast_lbl.set_anchors_preset(Control.PRESET_TOP_WIDE)
	_toast_lbl.offset_top = 132.0
	_toast_lbl.offset_bottom = 166.0
	_toast_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_toast_lbl.add_theme_font_size_override("font_size", 20)
	_toast_lbl.add_theme_color_override("font_color", Color(0.98, 0.88, 0.36))
	_toast_lbl.add_theme_color_override("font_outline_color", Color(0.05, 0.08, 0.12))
	_toast_lbl.add_theme_constant_override("outline_size", 5)
	_toast_lbl.visible = false
	add_child(_toast_lbl)


func setup_missions(mgr: MissionManager) -> void:
	mission_manager = mgr
	if mission_manager != null:
		if not mission_manager.mission_updated.is_connected(_on_mission_updated):
			mission_manager.mission_updated.connect(_on_mission_updated)
		if not mission_manager.mission_completed.is_connected(_on_mission_completed):
			mission_manager.mission_completed.connect(_on_mission_completed)
	_refresh_drawer()
	_refresh_pill()


func toggle_drawer() -> void:
	_drawer_open = not _drawer_open
	if _drawer_panel != null:
		_drawer_panel.visible = _drawer_open
	if _drawer_open:
		_refresh_drawer()


func _refresh_drawer() -> void:
	if mission_manager == null or _tasks_vbox == null:
		return
	for ch in _tasks_vbox.get_children():
		ch.queue_free()

	for m in mission_manager.get_missions():
		var card := PanelContainer.new()
		var csb := StyleBoxFlat.new()
		csb.bg_color = Color(0.11, 0.15, 0.21, 0.88) if not bool(m["active"]) else Color(0.16, 0.22, 0.14, 0.92)
		csb.border_color = Color(0.95, 0.78, 0.28, 0.80) if bool(m["active"]) else Color(0.42, 0.50, 0.60, 0.40)
		csb.set_border_width_all(1)
		csb.set_corner_radius_all(8)
		csb.content_margin_left = 10
		csb.content_margin_right = 10
		csb.content_margin_top = 8
		csb.content_margin_bottom = 8
		card.add_theme_stylebox_override("panel", csb)

		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 10)
		card.add_child(row)

		var info := VBoxContainer.new()
		info.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		row.add_child(info)

		var tag := " [DONE]" if bool(m["completed"]) else (" [ACTIVE]" if bool(m["active"]) else "")
		var t_lbl := Label.new()
		t_lbl.text = str(m["title"]) + tag
		t_lbl.add_theme_font_size_override("font_size", 13)
		t_lbl.add_theme_color_override("font_color", Color(0.45, 0.95, 0.62) if bool(m["completed"]) else Color(0.96, 0.97, 0.99))
		info.add_child(t_lbl)

		var s_lbl := Label.new()
		s_lbl.text = str(m["subtitle"])
		s_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD
		s_lbl.add_theme_font_size_override("font_size", 11)
		s_lbl.add_theme_color_override("font_color", Color(0.74, 0.80, 0.88))
		info.add_child(s_lbl)

		var go_btn := Button.new()
		go_btn.text = "Restart" if bool(m["active"]) else "Start"
		go_btn.focus_mode = Control.FOCUS_NONE
		var mid: String = str(m["id"])
		go_btn.pressed.connect(func():
			if mission_manager != null:
				mission_manager.start_mission(mid)
			_drawer_open = false
			_drawer_panel.visible = false
		)
		row.add_child(go_btn)
		_tasks_vbox.add_child(card)


func _on_mission_updated(_status: Dictionary) -> void:
	_refresh_pill()
	if _drawer_open:
		_refresh_drawer()


func _on_mission_completed(title: String, done_cnt: int, total_cnt: int) -> void:
	if _toast_lbl != null:
		_toast_lbl.text = "TASK COMPLETE: %s (%d/%d)" % [title.to_upper(), done_cnt, total_cnt]
		_toast_lbl.visible = true
		_toast_timer = 4.2
	_refresh_pill()


func set_mobile_layout(enabled: bool) -> void:
	_mobile_layout = enabled
	var gs: Variant = get_node_or_null("/root/GameState")
	var insets: Dictionary = gs.call("get_safe_insets", get_viewport_rect().size) if gs != null and gs.has_method("get_safe_insets") else {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}
	var ir: float = float(insets.get("right", 0.0))
	var it: float = float(insets.get("top", 0.0))
	if _pill_panel != null:
		_pill_panel.offset_left = (-330.0 if enabled else -374.0) - ir
		_pill_panel.offset_right = -18.0 - ir
		_pill_panel.offset_top = 14.0 + it
		_pill_panel.offset_bottom = 68.0 + it
	if _open_btn != null:
		_open_btn.text = "Tasks" if enabled else "Tasks [J]"
	if _hub_btn != null:
		_hub_btn.text = "Hub" if enabled else "Hub [K]"
	if _drawer_title != null:
		_drawer_title.text = "PACIFIC BAY COASTAL TASKS" if enabled else "PACIFIC BAY COASTAL TASKS [J]"
	if _addons_btn != null:
		_addons_btn.text = "Add-Ons" if enabled else "Add-Ons [K]"
	_refresh_pill()


func _refresh_pill() -> void:
	if mission_manager == null or _pill_title == null:
		return
	var st := mission_manager.get_active_status()
	if bool(st["active"]):
		_pill_title.text = "%s (%d/%d)" % [str(st["title"]), int(st["step_idx"]) + 1, int(st["step_count"])]
		_pill_sub.text = "%s · %d m" % [str(st["step_label"]), int(round(float(st["dist_m"])))]
	else:
		_pill_title.text = "Endless Free-Roam (%d/%d)" % [int(st["completed_count"]), int(st["total_count"])]
		_pill_sub.text = "Cruising Pacific Bay · Tap Tasks" if _mobile_layout else "Cruising Pacific Bay · Press [J]"


func _process(delta: float) -> void:
	if mission_manager != null:
		var st := mission_manager.get_active_status()
		if bool(st["active"]) and _pill_sub != null:
			_pill_sub.text = "%s · %d m" % [str(st["step_label"]), int(round(float(st["dist_m"])))]

	if _toast_timer > 0.0:
		_toast_timer -= delta
		if _toast_timer <= 0.0 and _toast_lbl != null:
			_toast_lbl.visible = false
