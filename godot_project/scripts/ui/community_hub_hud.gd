class_name CommunityHubHUD
extends Control

## Toggleable Modular CDN Add-Ons & Community Missions Hub [K]:
##  - Shows live Capability Registry (what Core + mounted Add-Ons support)
##  - Browse / Install / Play / Clear Cache on modular .pck & .json packs
##  - Import local community .json missions or .pck packs
##  - Create new shareable Community Missions right from current car location

var addon_manager: AddonManager = null
var mission_manager: MissionManager = null
var player_car: Node3D = null

var _open: bool = false
var _mobile_layout: bool = false
var _panel: PanelContainer
var _title_lbl: Label
var _save_btn: Button
var _tab_packs_btn: Button
var _tab_create_btn: Button
var _packs_view: VBoxContainer
var _create_view: VBoxContainer
var _caps_lbl: Label
var _packs_vbox: VBoxContainer
var _status_lbl: Label
var _file_dialog: FileDialog

var _in_title: LineEdit
var _in_author: LineEdit
var _in_sub: LineEdit
var _lm_opt: OptionButton
var _use_car_spot_chk: CheckBox
var _custom_pos: Vector3 = Vector3(190.0, 7.5, 232.0)


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_build_ui()


func _build_ui() -> void:
	_panel = PanelContainer.new()
	_panel.name = "CommunityHubPanel"
	_panel.visible = false
	_panel.set_anchors_preset(Control.PRESET_CENTER)
	_panel.offset_left = -280.0
	_panel.offset_top = -225.0
	_panel.offset_right = 280.0
	_panel.offset_bottom = 225.0

	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.05, 0.08, 0.13, 0.95)
	sb.border_color = Color(0.32, 0.90, 0.72, 0.88)
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(12)
	sb.content_margin_left = 14
	sb.content_margin_right = 14
	sb.content_margin_top = 12
	sb.content_margin_bottom = 12
	_panel.add_theme_stylebox_override("panel", sb)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 8)
	_panel.add_child(vb)

	var hdr := HBoxContainer.new()
	vb.add_child(hdr)
	_title_lbl = Label.new()
	_title_lbl.text = "MODULAR ADD-ONS & COMMUNITY MISSIONS [K]"
	_title_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_title_lbl.add_theme_font_size_override("font_size", 14)
	_title_lbl.add_theme_color_override("font_color", Color(0.35, 0.96, 0.78))
	hdr.add_child(_title_lbl)

	var close_b := Button.new()
	close_b.text = "Close"
	close_b.focus_mode = Control.FOCUS_NONE
	close_b.pressed.connect(toggle_hub)
	hdr.add_child(close_b)

	_caps_lbl = Label.new()
	_caps_lbl.text = "Core Engine Ready"
	_caps_lbl.add_theme_font_size_override("font_size", 11)
	_caps_lbl.add_theme_color_override("font_color", Color(0.76, 0.86, 0.96))
	vb.add_child(_caps_lbl)

	var tabs := HBoxContainer.new()
	tabs.add_theme_constant_override("separation", 8)
	vb.add_child(tabs)

	_tab_packs_btn = Button.new()
	_tab_packs_btn.text = "CDN & Add-On Packs"
	_tab_packs_btn.focus_mode = Control.FOCUS_NONE
	_tab_packs_btn.pressed.connect(func(): _switch_tab(0))
	tabs.add_child(_tab_packs_btn)

	_tab_create_btn = Button.new()
	_tab_create_btn.text = "+ Create Community Mission"
	_tab_create_btn.focus_mode = Control.FOCUS_NONE
	_tab_create_btn.pressed.connect(func(): _switch_tab(1))
	tabs.add_child(_tab_create_btn)

	var imp_b := Button.new()
	imp_b.text = "Import .json / .pck"
	imp_b.focus_mode = Control.FOCUS_NONE
	imp_b.pressed.connect(func():
		if _file_dialog != null:
			_file_dialog.popup_centered_ratio(0.55)
	)
	tabs.add_child(imp_b)

	# Tab 0: CDN & Add-On Catalog
	_packs_view = VBoxContainer.new()
	_packs_view.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_packs_view.add_theme_constant_override("separation", 6)
	vb.add_child(_packs_view)

	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0.0, 250.0)
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_packs_view.add_child(scroll)

	_packs_vbox = VBoxContainer.new()
	_packs_vbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_packs_vbox.add_theme_constant_override("separation", 7)
	scroll.add_child(_packs_vbox)

	# Tab 1: Create Shareable Community Mission
	_create_view = VBoxContainer.new()
	_create_view.visible = false
	_create_view.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_create_view.add_theme_constant_override("separation", 8)
	vb.add_child(_create_view)

	_in_title = LineEdit.new()
	_in_title.placeholder_text = "Mission Title (e.g. Harbor Midnight Express)"
	_create_view.add_child(_in_title)

	_in_author = LineEdit.new()
	_in_author.placeholder_text = "Your Creator Handle (e.g. @alex_cruiser)"
	_create_view.add_child(_in_author)

	_in_sub = LineEdit.new()
	_in_sub.placeholder_text = "Short objective description..."
	_create_view.add_child(_in_sub)

	var tgt_row := HBoxContainer.new()
	tgt_row.add_theme_constant_override("separation", 8)
	_create_view.add_child(tgt_row)

	var tgt_lbl := Label.new()
	tgt_lbl.text = "Destination:"
	tgt_row.add_child(tgt_lbl)

	_lm_opt = OptionButton.new()
	_lm_opt.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for pair in [
		["Sunset Beach Turnout", "sunset_beach"],
		["Marina Boardwalk Pier", "marina_pier"],
		["Painted Ladies Hilltop Vista", "painted_ladies"],
		["Pacific Bay Bridge Span", "bay_bridge"],
		["Point Pacific Lighthouse", "lighthouse"],
		["Sunset Strip & Neon Core", "neon_downtown"],
	]:
		_lm_opt.add_item(str(pair[0]))
		_lm_opt.set_item_metadata(_lm_opt.item_count - 1, str(pair[1]))
	tgt_row.add_child(_lm_opt)

	_use_car_spot_chk = CheckBox.new()
	_use_car_spot_chk.text = "Use current car position as destination waypoint"
	_create_view.add_child(_use_car_spot_chk)

	_save_btn = Button.new()
	_save_btn.text = "Publish Local JSON Mission & Add to Tasks [J]"
	_save_btn.focus_mode = Control.FOCUS_NONE
	_save_btn.pressed.connect(_on_create_clicked)
	_create_view.add_child(_save_btn)

	_status_lbl = Label.new()
	_status_lbl.text = "Base core stays compact — stream add-ons on demand & clear cache anytime."
	_status_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD
	_status_lbl.add_theme_font_size_override("font_size", 11)
	_status_lbl.add_theme_color_override("font_color", Color(0.68, 0.78, 0.88))
	vb.add_child(_status_lbl)

	add_child(_panel)

	_file_dialog = FileDialog.new()
	_file_dialog.file_mode = FileDialog.FILE_MODE_OPEN_FILE
	_file_dialog.access = FileDialog.ACCESS_FILESYSTEM
	_file_dialog.title = "Import Community Mission (.json) or Asset Pack (.pck)"
	_file_dialog.filters = PackedStringArray(["*.json,*.pck ; Midnight Add-On Files"])
	_file_dialog.file_selected.connect(_on_file_selected)
	add_child(_file_dialog)


func setup_hub(a_mgr: Node, m_mgr: MissionManager, car_node: Node3D) -> void:
	addon_manager = a_mgr as AddonManager
	mission_manager = m_mgr
	player_car = car_node
	if addon_manager != null:
		if not addon_manager.catalog_updated.is_connected(refresh_ui):
			addon_manager.catalog_updated.connect(refresh_ui)
		if not addon_manager.pack_state_changed.is_connected(_on_pack_state):
			addon_manager.pack_state_changed.connect(_on_pack_state)
	refresh_ui()


func set_mobile_layout(enabled: bool) -> void:
	_mobile_layout = enabled
	if _title_lbl != null:
		_title_lbl.text = "MODULAR ADD-ONS & COMMUNITY MISSIONS" if enabled else "MODULAR ADD-ONS & COMMUNITY MISSIONS [K]"
	if _save_btn != null:
		_save_btn.text = "Publish Local JSON Mission & Add to Tasks" if enabled else "Publish Local JSON Mission & Add to Tasks [J]"


func toggle_hub() -> void:
	_open = not _open
	if _panel != null:
		_panel.visible = _open
	if _open:
		refresh_ui()


func _switch_tab(idx: int) -> void:
	if _packs_view != null:
		_packs_view.visible = (idx == 0)
	if _create_view != null:
		_create_view.visible = (idx == 1)


func refresh_ui() -> void:
	if addon_manager == null or _packs_vbox == null:
		return
	var caps := addon_manager.get_capabilities()
	var active_caps: Array[String] = []
	for k in ["core_driving", "pacific_bay", "mission_packs", "marine", "interiors", "characters", "vehicles"]:
		if bool(caps.get(k, false)):
			active_caps.append(k)
	if _caps_lbl != null:
		_caps_lbl.text = "Mounted Capabilities: " + ", ".join(active_caps)

	for ch in _packs_vbox.get_children():
		ch.queue_free()

	for p in addon_manager.get_catalog_packs():
		var card := PanelContainer.new()
		var csb := StyleBoxFlat.new()
		var inst := bool(p.get("installed", false))
		csb.bg_color = Color(0.10, 0.19, 0.16, 0.90) if inst else Color(0.10, 0.14, 0.20, 0.88)
		csb.border_color = Color(0.32, 0.92, 0.72, 0.75) if inst else Color(0.42, 0.52, 0.64, 0.42)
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

		var badge := "INSTALLED" if inst else ("%s · %s" % [str(p.get("size_label", "")), "LOCAL READY" if str(p.get("delivery", "")) == "local_bundle" else "CDN MODULE"])
		var tl := Label.new()
		tl.text = "%s  [%s]" % [str(p.get("title", "Pack")), badge]
		tl.add_theme_font_size_override("font_size", 12)
		tl.add_theme_color_override("font_color", Color(0.35, 0.96, 0.78) if inst else Color(0.95, 0.97, 1.0))
		info.add_child(tl)

		var dl := Label.new()
		dl.text = "by %s — %s" % [str(p.get("author", "Community")), str(p.get("description", ""))]
		dl.autowrap_mode = TextServer.AUTOWRAP_WORD
		dl.add_theme_font_size_override("font_size", 11)
		dl.add_theme_color_override("font_color", Color(0.75, 0.82, 0.90))
		info.add_child(dl)

		var pid := str(p.get("id", ""))
		var btn := Button.new()
		btn.focus_mode = Control.FOCUS_NONE
		if inst:
			btn.text = "Clear Cache"
			btn.pressed.connect(func():
				if addon_manager != null:
					addon_manager.uninstall_pack(pid)
			)
		else:
			btn.text = "Install Free"
			btn.pressed.connect(func():
				if addon_manager != null:
					addon_manager.install_pack(pid)
			)
		row.add_child(btn)
		_packs_vbox.add_child(card)


func _on_pack_state(_pack_id: String, _ok: bool, msg: String) -> void:
	if _status_lbl != null:
		_status_lbl.text = msg


func _on_file_selected(path: String) -> void:
	if addon_manager == null:
		return
	var res := addon_manager.import_external_pack(path)
	if _status_lbl != null:
		_status_lbl.text = str(res.get("message", ""))


func _on_create_clicked() -> void:
	if addon_manager == null:
		return
	var lm_id := ""
	var tgt_pos := _custom_pos
	if _use_car_spot_chk != null and _use_car_spot_chk.button_pressed and player_car != null:
		tgt_pos = player_car.global_position
		lm_id = ""
	elif _lm_opt != null:
		lm_id = str(_lm_opt.get_selected_metadata())
		if mission_manager != null:
			tgt_pos = mission_manager.get_landmark_pos(lm_id)
	var title_txt := _in_title.text if _in_title != null else ""
	var auth_txt := _in_author.text if _in_author != null else ""
	var sub_txt := _in_sub.text if _in_sub != null else ""
	var res := addon_manager.create_community_mission(title_txt, auth_txt, sub_txt, tgt_pos, lm_id)
	if _status_lbl != null:
		_status_lbl.text = str(res.get("message", ""))
	if bool(res.get("ok", false)) and _in_title != null:
		_in_title.text = ""
		_switch_tab(0)
