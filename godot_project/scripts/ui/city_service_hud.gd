class_name CityServiceHUD
extends Control

## Interactive Drive-In Service HUD for Pacific Bay modern city hubs:
##  - Pacific Coast Gas Station (refuel & express wash)
##  - Pacific Bites Drive-Thru (order intercom -> pickup window flow)
##  - Apex Auto Service & Tuning Bay (full service, paint respray, exhaust pop tuning, handling)
##  - Skyline Rooftop Overlook prompt card

var _open: bool = false
var _mobile_layout: bool = false
var _car: Node = null
var _audio: Node = null
var _inst_hud: Node = null
var _active_zone: Dictionary = {}

var pending_order_name: String = ""
var completed_orders: int = 0
var service_visits: int = 0

var _prompt_panel: PanelContainer
var _prompt_btn: Button
var _card: PanelContainer
var _title_lbl: Label
var _sub_lbl: Label
var _body_vbox: VBoxContainer

const MENU_ITEMS := [
	{"name": "Coastal Classic Burger", "price": "$9"},
	{"name": "Truffle Parmesan Fries", "price": "$6"},
	{"name": "Midnight Berry Shake", "price": "$6"},
	{"name": "Pacific Iced Latte", "price": "$5"},
	{"name": "Baja Street Tacos", "price": "$10"},
]

const PAINT_SWATCHES := [
	{"name": "Midnight Navy", "col": Color(0.11, 0.22, 0.48)},
	{"name": "Rosso GT Red", "col": Color(0.78, 0.13, 0.15)},
	{"name": "Pearl White", "col": Color(0.92, 0.93, 0.94)},
	{"name": "Pacific Teal", "col": Color(0.12, 0.58, 0.62)},
	{"name": "Solar Gold", "col": Color(0.92, 0.68, 0.16)},
	{"name": "Stealth Charcoal", "col": Color(0.16, 0.18, 0.22)},
]


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_preset(Control.PRESET_FULL_RECT)
	_build_ui()


func _build_ui() -> void:
	_prompt_panel = PanelContainer.new()
	_prompt_panel.name = "CityPromptPill"
	_prompt_panel.visible = false
	_prompt_panel.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	_prompt_panel.offset_left = -215.0
	_prompt_panel.offset_top = -126.0
	_prompt_panel.offset_right = 215.0
	_prompt_panel.offset_bottom = -82.0

	var psb := StyleBoxFlat.new()
	psb.bg_color = Color(0.05, 0.10, 0.16, 0.92)
	psb.border_color = Color(0.28, 0.92, 1.0, 0.88)
	psb.set_border_width_all(2)
	psb.set_corner_radius_all(12)
	psb.content_margin_left = 12
	psb.content_margin_right = 12
	psb.content_margin_top = 6
	psb.content_margin_bottom = 6
	_prompt_panel.add_theme_stylebox_override("panel", psb)

	_prompt_btn = Button.new()
	_prompt_btn.focus_mode = Control.FOCUS_NONE
	_prompt_btn.flat = true
	_prompt_btn.add_theme_font_size_override("font_size", 13)
	_prompt_btn.add_theme_color_override("font_color", Color(0.94, 0.98, 1.0))
	_prompt_btn.pressed.connect(func():
		if not _active_zone.is_empty():
			open_for_zone(_active_zone, _car, _audio, _inst_hud)
	)
	_prompt_panel.add_child(_prompt_btn)
	add_child(_prompt_panel)

	_card = PanelContainer.new()
	_card.name = "CityServiceCard"
	_card.visible = false
	_card.set_anchors_preset(Control.PRESET_CENTER)
	_card.offset_left = -245.0
	_card.offset_top = -205.0
	_card.offset_right = 245.0
	_card.offset_bottom = 205.0

	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.06, 0.09, 0.14, 0.95)
	sb.border_color = Color(0.28, 0.88, 1.0, 0.86)
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(14)
	sb.content_margin_left = 16
	sb.content_margin_right = 16
	sb.content_margin_top = 14
	sb.content_margin_bottom = 14
	_card.add_theme_stylebox_override("panel", sb)

	var root_vb := VBoxContainer.new()
	root_vb.add_theme_constant_override("separation", 8)
	_card.add_child(root_vb)

	var hdr := HBoxContainer.new()
	root_vb.add_child(hdr)
	_title_lbl = Label.new()
	_title_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_title_lbl.add_theme_font_size_override("font_size", 16)
	_title_lbl.add_theme_color_override("font_color", Color(0.32, 0.94, 1.0))
	hdr.add_child(_title_lbl)

	var close_btn := Button.new()
	close_btn.text = "Close"
	close_btn.focus_mode = Control.FOCUS_NONE
	close_btn.pressed.connect(close_drawer)
	hdr.add_child(close_btn)

	_sub_lbl = Label.new()
	_sub_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD
	_sub_lbl.add_theme_font_size_override("font_size", 12)
	_sub_lbl.add_theme_color_override("font_color", Color(0.84, 0.90, 0.96))
	root_vb.add_child(_sub_lbl)

	root_vb.add_child(HSeparator.new())

	_body_vbox = VBoxContainer.new()
	_body_vbox.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_body_vbox.add_theme_constant_override("separation", 8)
	root_vb.add_child(_body_vbox)

	add_child(_card)


func set_mobile_layout(enabled: bool) -> void:
	_mobile_layout = enabled
	_refresh_prompt_text()


func set_prompt(zone: Dictionary, car_node: Node, audio_node: Node, hud_node: Node) -> void:
	_active_zone = zone
	_car = car_node
	_audio = audio_node
	_inst_hud = hud_node
	if zone.is_empty() or _open:
		_prompt_panel.visible = false
		return
	_prompt_panel.visible = true
	_refresh_prompt_text()


func _refresh_prompt_text() -> void:
	if _prompt_btn == null or _active_zone.is_empty():
		return
	var title := str(_active_zone.get("title", "City Hub")).to_upper()
	var short_lbl := str(_active_zone.get("short_label", "INTERACT")).to_upper()
	var action := str(_active_zone.get("action", ""))
	if action == "pickup" and pending_order_name != "":
		short_lbl = "PICK UP %s" % pending_order_name.to_upper()
	_prompt_btn.text = ("%s — Tap %s" % [title, short_lbl]) if _mobile_layout else ("%s — Press [E] to %s" % [title, short_lbl])


func close_drawer() -> void:
	_open = false
	if _card != null:
		_card.visible = false


func open_for_zone(zone: Dictionary, car_node: Node, audio_node: Node, hud_node: Node) -> bool:
	if zone.is_empty():
		return false
	_active_zone = zone
	_car = car_node
	_audio = audio_node
	_inst_hud = hud_node
	var action := str(zone.get("action", ""))

	# Pickup window completes pending drive-thru order immediately with celebration chime
	if action == "pickup":
		if pending_order_name != "":
			var item := pending_order_name
			pending_order_name = ""
			completed_orders += 1
			if _audio != null and _audio.has_method("play_chime"):
				_audio.call("play_chime")
			_announce("PICKED UP: %s — ENJOY THE CRUISE!" % item.to_upper())
			_refresh_prompt_text()
			return true
		else:
			_announce("ORDER AT THE INTERCOM FIRST!")
			return false

	_open = true
	_prompt_panel.visible = false
	_card.visible = true
	_rebuild_card_contents(action)
	return true


func _announce(msg: String) -> void:
	if _inst_hud != null and _inst_hud.has_method("announce_street"):
		_inst_hud.call("announce_street", msg)


func _rebuild_card_contents(action: String) -> void:
	for ch in _body_vbox.get_children():
		ch.queue_free()

	match action:
		"refuel":
			_title_lbl.text = "PACIFIC COAST GAS STATION"
			var fuel_val := float(_car.get("fuel_pct")) if _car != null else 100.0
			_sub_lbl.text = "Current Fuel: %d%% · Pull up to fill tank or run Express Wash." % int(round(fuel_val))
			var fill_btn := Button.new()
			fill_btn.text = "Fill Tank (100% Premium)"
			fill_btn.focus_mode = Control.FOCUS_NONE
			fill_btn.pressed.connect(func():
				if _car != null and _car.has_method("refuel_tank"):
					_car.call("refuel_tank", 100.0)
				if _audio != null and _audio.has_method("play_chime"):
					_audio.call("play_chime")
				service_visits += 1
				_announce("TANK FILLED 100% — READY TO CRUISE")
				close_drawer()
			)
			_body_vbox.add_child(fill_btn)
			var wash_btn := Button.new()
			wash_btn.text = "Express Gloss Wash"
			wash_btn.focus_mode = Control.FOCUS_NONE
			wash_btn.pressed.connect(func():
				if _car != null and _car.has_method("apply_service_wash"):
					_car.call("apply_service_wash")
				service_visits += 1
				_announce("EXPRESS CAR WASH COMPLETE!")
				close_drawer()
			)
			_body_vbox.add_child(wash_btn)

		"order":
			_title_lbl.text = "PACIFIC BITES DRIVE-THRU"
			_sub_lbl.text = "Tap an item to place your order, then pull forward to the Pickup Window:"
			for item in MENU_ITEMS:
				var btn := Button.new()
				var item_name := str(item["name"])
				btn.text = "%s  (%s)" % [item_name, str(item["price"])]
				btn.alignment = HORIZONTAL_ALIGNMENT_LEFT
				btn.focus_mode = Control.FOCUS_NONE
				btn.pressed.connect(func():
					pending_order_name = item_name
					if _audio != null and _audio.has_method("play_chime"):
						_audio.call("play_chime")
					_announce("ORDERED %s — PULL TO PICKUP WINDOW" % item_name.to_upper())
					close_drawer()
				)
				_body_vbox.add_child(btn)

		"service":
			_title_lbl.text = "APEX AUTO SERVICE & TUNING BAY"
			_sub_lbl.text = "Full service bay: chassis wash, live paint respray, exhaust pop tune & handling."
			var srv_btn := Button.new()
			srv_btn.text = "Full Chassis Service, Wash & 100% Fuel"
			srv_btn.focus_mode = Control.FOCUS_NONE
			srv_btn.pressed.connect(func():
				if _car != null and _car.has_method("apply_service_wash"):
					_car.call("apply_service_wash")
				if _car != null and _car.has_method("refuel_tank"):
					_car.call("refuel_tank", 100.0)
				service_visits += 1
				_announce("APEX FULL SERVICE COMPLETE!")
				_rebuild_card_contents("service")
			)
			_body_vbox.add_child(srv_btn)

			var ex_hdr := Label.new()
			ex_hdr.text = "Exhaust Sound & Overrun Tuning:"
			ex_hdr.add_theme_font_size_override("font_size", 12)
			_body_vbox.add_child(ex_hdr)

			var ex_row := HBoxContainer.new()
			ex_row.add_theme_constant_override("separation", 6)
			var cur_mode := str(_audio.call("get_exhaust_pop_mode")) if (_audio != null and _audio.has_method("get_exhaust_pop_mode")) else "sport"
			for pair in [["Stock (No Pops)", "stock"], ["Sport Crackles", "sport"], ["Stage 2 Bangs", "race"]]:
				var mb := Button.new()
				var m_id := str(pair[1])
				mb.text = ("> " + str(pair[0])) if cur_mode == m_id else str(pair[0])
				mb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				mb.focus_mode = Control.FOCUS_NONE
				mb.pressed.connect(func():
					if _audio != null and _audio.has_method("set_exhaust_pop_mode"):
						_audio.call("set_exhaust_pop_mode", m_id)
					if _audio != null and _audio.has_method("play_chime"):
						_audio.call("play_chime")
					_announce("EXHAUST TUNE: %s" % m_id.to_upper())
					_rebuild_card_contents("service")
				)
				ex_row.add_child(mb)
			_body_vbox.add_child(ex_row)

			var p_hdr := Label.new()
			p_hdr.text = "Body Paint Respray:"
			p_hdr.add_theme_font_size_override("font_size", 12)
			_body_vbox.add_child(p_hdr)

			var grid := GridContainer.new()
			grid.columns = 3
			grid.add_theme_constant_override("h_separation", 6)
			grid.add_theme_constant_override("v_separation", 6)
			for sw in PAINT_SWATCHES:
				var sb_btn := Button.new()
				var sw_name := str(sw["name"])
				var sw_col: Color = sw["col"]
				sb_btn.text = sw_name
				sb_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				sb_btn.focus_mode = Control.FOCUS_NONE
				sb_btn.modulate = Color(sw_col.r * 0.45 + 0.60, sw_col.g * 0.45 + 0.60, sw_col.b * 0.45 + 0.60)
				sb_btn.pressed.connect(func():
					if _car != null and _car.has_method("set_body_paint_color"):
						_car.call("set_body_paint_color", sw_col)
					if _audio != null and _audio.has_method("play_chime"):
						_audio.call("play_chime")
					service_visits += 1
					_announce("RESPRAY: %s" % sw_name.to_upper())
				)
				grid.add_child(sb_btn)
			_body_vbox.add_child(grid)

		"parking":
			_title_lbl.text = "SKYLINE ROOFTOP OVERLOOK"
			_sub_lbl.text = "Panoramic Pacific Bay rooftop deck! Catch your breath, snap photos, or top up fuel."
			var p_btn := Button.new()
			p_btn.text = "Quick Overlook Check & Top Fuel"
			p_btn.focus_mode = Control.FOCUS_NONE
			p_btn.pressed.connect(func():
				if _car != null and _car.has_method("refuel_tank"):
					_car.call("refuel_tank", 100.0)
				if _audio != null and _audio.has_method("play_chime"):
					_audio.call("play_chime")
				_announce("ROOFTOP PIT CHECK COMPLETE!")
				close_drawer()
			)
			_body_vbox.add_child(p_btn)
			var walk_btn := Button.new()
			walk_btn.text = "Step Out on Rooftop Deck"
			walk_btn.focus_mode = Control.FOCUS_NONE
			walk_btn.pressed.connect(func():
				close_drawer()
				if _car != null and _car.has_method("exit_car"):
					_car.call("exit_car")
			)
			_body_vbox.add_child(walk_btn)
