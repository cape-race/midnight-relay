class_name RadioHUD
extends Control

## Toggleable In-Car Radio & Media Tuner Drawer [N]:
## - Select built-in synthwave / lo-fi / ambient stations or turn Radio OFF
## - Add custom local tracks (.wav / .ogg / .mp3) straight into CustomRadio
## - Switch to External App AUX (Spotify / Apple Music) with play/pause/next/prev

var car_audio: CarAudioSystem = null

var _open: bool = false
var _panel: PanelContainer
var _title_lbl: Label
var _stations_vbox: VBoxContainer
var _now_playing_lbl: Label
var _music_toggle_btn: Button
var _aux_btn: Button
var _aux_status_lbl: Label
var _vol_slider: HSlider
var _file_dialog: FileDialog


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_build_ui()


func _build_ui() -> void:
	_panel = PanelContainer.new()
	_panel.name = "RadioDrawer"
	_panel.visible = false
	_panel.set_anchors_preset(Control.PRESET_CENTER)
	_panel.offset_left = -220.0
	_panel.offset_top = -195.0
	_panel.offset_right = 220.0
	_panel.offset_bottom = 195.0

	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.06, 0.09, 0.13, 0.93)
	sb.border_color = Color(0.32, 0.82, 0.98, 0.82)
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
	_title_lbl.text = "IN-CAR RADIO & MEDIA [N]"
	_title_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_title_lbl.add_theme_font_size_override("font_size", 15)
	_title_lbl.add_theme_color_override("font_color", Color(0.95, 0.97, 1.0))
	hdr.add_child(_title_lbl)


	var close_b := Button.new()
	close_b.text = "Close"
	close_b.focus_mode = Control.FOCUS_NONE
	close_b.pressed.connect(toggle_drawer)
	hdr.add_child(close_b)

	_now_playing_lbl = Label.new()
	_now_playing_lbl.text = "Now Playing: Radio OFF"
	_now_playing_lbl.add_theme_font_size_override("font_size", 12)
	_now_playing_lbl.add_theme_color_override("font_color", Color(0.32, 0.90, 1.0))
	vb.add_child(_now_playing_lbl)

	_music_toggle_btn = Button.new()
	_music_toggle_btn.text = "BG Music: OFF  (Turn On)"
	_music_toggle_btn.focus_mode = Control.FOCUS_NONE
	_music_toggle_btn.pressed.connect(_toggle_bg_music)
	vb.add_child(_music_toggle_btn)

	var vol_row := HBoxContainer.new()
	vol_row.add_theme_constant_override("separation", 8)
	vb.add_child(vol_row)
	var v_lbl := Label.new()
	v_lbl.text = "Volume"
	v_lbl.add_theme_font_size_override("font_size", 12)
	vol_row.add_child(v_lbl)
	_vol_slider = HSlider.new()
	_vol_slider.min_value = 0.0
	_vol_slider.max_value = 1.0
	_vol_slider.step = 0.02
	_vol_slider.value = 0.70
	_vol_slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_vol_slider.focus_mode = Control.FOCUS_NONE
	_vol_slider.value_changed.connect(_on_vol_changed)
	vol_row.add_child(_vol_slider)

	var sep1 := HSeparator.new()
	vb.add_child(sep1)

	var st_hdr := Label.new()
	st_hdr.text = "FM Stations & Saved Tapes"
	st_hdr.add_theme_font_size_override("font_size", 12)
	st_hdr.add_theme_color_override("font_color", Color(0.76, 0.82, 0.90))
	vb.add_child(st_hdr)

	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0.0, 128.0)
	vb.add_child(scroll)
	_stations_vbox = VBoxContainer.new()
	_stations_vbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_stations_vbox.add_theme_constant_override("separation", 4)
	scroll.add_child(_stations_vbox)

	var add_btn := Button.new()
	add_btn.text = "+ Add Audio File (.mp3 / .ogg / .wav)"
	add_btn.focus_mode = Control.FOCUS_NONE
	add_btn.pressed.connect(_open_file_picker)
	vb.add_child(add_btn)

	var sep2 := HSeparator.new()
	vb.add_child(sep2)

	var aux_row := HBoxContainer.new()
	aux_row.add_theme_constant_override("separation", 8)
	vb.add_child(aux_row)
	_aux_btn = Button.new()
	_aux_btn.text = "External AUX (Spotify / Music): OFF"
	_aux_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_aux_btn.focus_mode = Control.FOCUS_NONE
	_aux_btn.pressed.connect(_toggle_external_aux)
	aux_row.add_child(_aux_btn)

	var open_sp := Button.new()
	open_sp.text = "Open App"
	open_sp.focus_mode = Control.FOCUS_NONE
	open_sp.pressed.connect(func(): _send_media_cmd("open_spotify"))
	aux_row.add_child(open_sp)

	var media_bar := HBoxContainer.new()
	media_bar.add_theme_constant_override("separation", 8)
	media_bar.alignment = BoxContainer.ALIGNMENT_CENTER
	vb.add_child(media_bar)

	for pair in [["|< Prev", "previous"], ["Play / Pause", "playpause"], ["Next >|", "next"]]:
		var mb := Button.new()
		mb.text = str(pair[0])
		mb.focus_mode = Control.FOCUS_NONE
		var cmd: String = str(pair[1])
		mb.pressed.connect(func(): _send_media_cmd(cmd))
		media_bar.add_child(mb)

	_aux_status_lbl = Label.new()
	_aux_status_lbl.text = "AUX mutes built-in radio so Spotify/Apple Music plays cleanly."
	_aux_status_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD
	_aux_status_lbl.add_theme_font_size_override("font_size", 11)
	_aux_status_lbl.add_theme_color_override("font_color", Color(0.68, 0.74, 0.82))
	vb.add_child(_aux_status_lbl)

	add_child(_panel)

	_file_dialog = FileDialog.new()
	_file_dialog.file_mode = FileDialog.FILE_MODE_OPEN_FILE
	_file_dialog.access = FileDialog.ACCESS_FILESYSTEM
	_file_dialog.title = "Select Music Track for Radio"
	_file_dialog.filters = PackedStringArray(["*.wav,*.ogg,*.mp3 ; Audio Files"])
	_file_dialog.file_selected.connect(_on_track_file_selected)
	add_child(_file_dialog)


func setup_audio(audio_sys: Node) -> void:
	car_audio = audio_sys as CarAudioSystem
	refresh_ui()


func set_mobile_layout(enabled: bool) -> void:
	if _title_lbl != null:
		_title_lbl.text = "IN-CAR RADIO & MEDIA" if enabled else "IN-CAR RADIO & MEDIA [N]"


func toggle_drawer() -> void:
	_open = not _open
	if _panel != null:
		_panel.visible = _open
	if _open:
		refresh_ui()


func refresh_ui() -> void:
	if car_audio == null:
		return
	var gs: Variant = get_node_or_null("/root/GameState")
	if gs != null and _vol_slider != null:
		_vol_slider.set_value_no_signal(float(gs.settings.radio_volume))

	var aux_on := car_audio.is_external_aux()
	var music_on := car_audio.is_bg_music_enabled()
	if _music_toggle_btn != null:
		_music_toggle_btn.text = "BG Music: ON  (Turn Off)" if music_on else "BG Music: OFF  (Turn On)"
	if _aux_btn != null:
		_aux_btn.text = "External AUX (Spotify / Music): %s" % ("ON" if aux_on else "OFF")
	if _now_playing_lbl != null:
		_now_playing_lbl.text = "Now Playing: %s" % car_audio.get_station_name()

	if _stations_vbox == null:
		return
	for ch in _stations_vbox.get_children():
		ch.queue_free()

	var stations: Array[Dictionary] = car_audio.get_stations()
	var active_i: int = car_audio.get_station_index()
	for i in range(stations.size()):
		var entry: Dictionary = stations[i]
		var st_name: String = str(entry.get("name", "Station"))
		var st_path: String = str(entry.get("path", ""))
		var is_cur := (not aux_on) and ((not music_on and st_path == "") or (music_on and i == active_i))
		var b := Button.new()
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.focus_mode = Control.FOCUS_NONE
		b.text = ("> " + st_name + "  [ACTIVE]") if is_cur else ("   " + st_name)
		var idx := i
		b.pressed.connect(func():
			if car_audio != null:
				car_audio.select_station(idx)
				refresh_ui()
		)
		_stations_vbox.add_child(b)


func _toggle_bg_music() -> void:
	if car_audio == null:
		return
	car_audio.set_bg_music_enabled(not car_audio.is_bg_music_enabled())
	refresh_ui()


func _on_vol_changed(val: float) -> void:
	if car_audio != null:
		car_audio.set_radio_volume(val)


func _toggle_external_aux() -> void:
	if car_audio == null:
		return
	car_audio.set_external_aux(not car_audio.is_external_aux())
	refresh_ui()


func _send_media_cmd(cmd: String) -> void:
	if car_audio == null:
		return
	var msg: String = car_audio.external_media_command(cmd)
	if _aux_status_lbl != null and msg != "":
		_aux_status_lbl.text = msg
	refresh_ui()


func _open_file_picker() -> void:
	if _file_dialog != null:
		_file_dialog.popup_centered_ratio(0.55)


func _on_track_file_selected(path: String) -> void:
	if car_audio == null:
		return
	var added_name := car_audio.add_custom_track(path)
	if _aux_status_lbl != null and added_name != "":
		_aux_status_lbl.text = "Loaded: " + added_name
	refresh_ui()
