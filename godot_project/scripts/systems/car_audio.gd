class_name CarAudioSystem
extends Node

## Multi-layer original vehicle audio + in-car FM radio & CustomRadio support.
## Explicitly avoids the Godot 4 AudioStreamWAV runtime loop bug by computing
## exact frame counts for loop_end rather than -1.

const ENGINE_IDLE_PATH := "res://assets/audio/engine_idle.ogg"
const ENGINE_LOW_PATH := "res://assets/audio/engine_low.ogg"
const ENGINE_MID_PATH := "res://assets/audio/engine_mid.ogg"
const ENGINE_HIGH_PATH := "res://assets/audio/engine_high.ogg"
const ENGINE_LIMITER_PATH := "res://assets/audio/engine_limiter.ogg"
const ROAD_PATH := "res://assets/audio/tire_road_loop.wav"
const AMBIENT_PATH := "res://assets/audio/ocean_wind_loop.wav"
const SCREECH_PATH := "res://assets/audio/tire_screech_loop.wav"
const DOOR_SFX_PATH := "res://assets/audio/sfx_door_thud.wav"
const CHIME_SFX_PATH := "res://assets/audio/sfx_chime.wav"
const PADDLE_SFX_PATH := "res://assets/audio/sfx_paddle_shift.wav"
const ADAS_NUDGE_SFX_PATH := "res://assets/audio/sfx_adas_nudge.wav"
const ADAS_TAKEOVER_SFX_PATH := "res://assets/audio/sfx_adas_takeover.wav"
const FOOTSTEP_SFX_PATH := "res://assets/audio/sfx_footstep.wav"
const EXHAUST_POP_PATHS := [
	"res://assets/audio/sfx_exhaust_pop_1.wav",
	"res://assets/audio/sfx_exhaust_pop_2.wav",
	"res://assets/audio/sfx_exhaust_pop_3.wav",
	"res://assets/audio/sfx_exhaust_pop_4.wav",
]

const STATIONS := [
	{"name": "Midnight Synth FM 98.5", "path": "res://assets/audio/radio_midnight_synth.wav"},
	{"name": "Pacific Lo-Fi 102.1", "path": "res://assets/audio/radio_pacific_lofi.wav"},
	{"name": "Sunset Ambient 88.9", "path": "res://assets/audio/radio_sunset_ambient.wav"},
]

@onready var GameState: Variant = get_node_or_null("/root/GameState")

var engine_idle_player: AudioStreamPlayer
var engine_player: AudioStreamPlayer
var engine_mid_player: AudioStreamPlayer
var engine_high_player: AudioStreamPlayer
var engine_limiter_player: AudioStreamPlayer
var road_player: AudioStreamPlayer
var ambient_player: AudioStreamPlayer
var screech_player: AudioStreamPlayer
var radio_player: AudioStreamPlayer
var sfx_player: AudioStreamPlayer
var alert_player: AudioStreamPlayer
var _pop_players: Array[AudioStreamPlayer] = []
var _pop_idx: int = 0

var _door_stream: AudioStream
var _chime_stream: AudioStream
var _paddle_stream: AudioStream
var _adas_nudge_stream: AudioStream
var _adas_takeover_stream: AudioStream
var _footstep_stream: AudioStream
var _exhaust_pop_streams: Array[AudioStream] = []
var _stations: Array[Dictionary] = []
var _station_idx: int = 0  # Last entry = Radio OFF
var _active_station_path: String = ""

var current_gear: int = 1
var current_rpm_norm: float = 0.22
var pop_trigger_count: int = 0
var _limiter_phase: float = 0.0
var _lim_blend: float = 0.0
var _last_total_engine_gain: float = 0.0001
var _pop_cd: float = 0.0
var _overrun_pops_left: int = 0
var _overrun_cd: float = 0.0
var _prev_throttle: float = 0.0
var _high_rpm_armed: bool = false
var external_now_playing: String = ""
var external_last_status: String = ""
var _ext_poll_accum: float = 0.0
var _ext_busy: bool = false
var _ext_task_id: int = -1
var _cmd_task_id: int = -1
var _exiting: bool = false
var _muted: bool = false


func _exit_tree() -> void:
	_exiting = true
	if _ext_task_id >= 0:
		WorkerThreadPool.wait_for_task_completion(_ext_task_id)
		_ext_task_id = -1
	if _cmd_task_id >= 0:
		WorkerThreadPool.wait_for_task_completion(_cmd_task_id)
		_cmd_task_id = -1


func _ready() -> void:
	_build_station_catalog()

	engine_idle_player = _make_loop_player("EngineIdlePlayer", ENGINE_IDLE_PATH, -14.0)
	engine_player = _make_loop_player("EnginePlayer", ENGINE_LOW_PATH, -60.0)
	engine_mid_player = _make_loop_player("EngineMidPlayer", ENGINE_MID_PATH, -60.0)
	engine_high_player = _make_loop_player("EngineHighPlayer", ENGINE_HIGH_PATH, -60.0)
	engine_limiter_player = _make_loop_player("EngineLimiterPlayer", ENGINE_LIMITER_PATH, -60.0)
	road_player = _make_loop_player("RoadPlayer", ROAD_PATH, -60.0)
	ambient_player = _make_loop_player("AmbientPlayer", AMBIENT_PATH, -22.0)
	screech_player = _make_loop_player("ScreechPlayer", SCREECH_PATH, -60.0)

	radio_player = AudioStreamPlayer.new()
	radio_player.name = "RadioPlayer"
	radio_player.bus = &"Master"
	radio_player.process_mode = Node.PROCESS_MODE_INHERIT
	add_child(radio_player)

	sfx_player = AudioStreamPlayer.new()
	sfx_player.name = "SfxPlayer"
	sfx_player.bus = &"Master"
	sfx_player.process_mode = Node.PROCESS_MODE_INHERIT
	add_child(sfx_player)

	alert_player = AudioStreamPlayer.new()
	alert_player.name = "AlertPlayer"
	alert_player.bus = &"Master"
	alert_player.process_mode = Node.PROCESS_MODE_INHERIT
	add_child(alert_player)

	_pop_players.clear()
	for i in range(3):
		var pp := AudioStreamPlayer.new()
		pp.name = "ExhaustPopPlayer%d" % i
		pp.bus = &"Master"
		pp.process_mode = Node.PROCESS_MODE_PAUSABLE
		add_child(pp)
		_pop_players.append(pp)

	_door_stream = _load_one_shot(DOOR_SFX_PATH)
	_chime_stream = _load_one_shot(CHIME_SFX_PATH)
	_paddle_stream = _load_one_shot(PADDLE_SFX_PATH)
	_adas_nudge_stream = _load_one_shot(ADAS_NUDGE_SFX_PATH)
	_adas_takeover_stream = _load_one_shot(ADAS_TAKEOVER_SFX_PATH)
	_footstep_stream = _load_one_shot(FOOTSTEP_SFX_PATH)
	_exhaust_pop_streams.clear()
	for pop_path in EXHAUST_POP_PATHS:
		var ps := _load_one_shot(pop_path)
		if ps != null:
			_exhaust_pop_streams.append(ps)

	if GameState != null:
		var max_music_idx := maxi(0, _stations.size() - 2)
		_station_idx = clampi(int(GameState.settings.radio_station_idx), 0, max_music_idx)
		if GameState.has_signal("settings_changed") and not GameState.is_connected("settings_changed", _on_settings_changed):
			GameState.connect("settings_changed", _on_settings_changed)

	_apply_station()


func _load_one_shot(path: String) -> AudioStream:
	if not ResourceLoader.exists(path):
		return null
	var st := load(path) as AudioStream
	if st is AudioStreamWAV:
		(st as AudioStreamWAV).loop_mode = AudioStreamWAV.LOOP_DISABLED
	return st


func _build_station_catalog() -> void:
	_stations.clear()
	for s in STATIONS:
		_stations.append(s)

	# Scan optional user://CustomRadio/ and local CustomRadio/ folders for custom .wav/.ogg/.mp3
	for custom_dir in ["user://CustomRadio", ProjectSettings.globalize_path("res://CustomRadio")]:
		if DirAccess.dir_exists_absolute(custom_dir):
			var da := DirAccess.open(custom_dir)
			if da != null:
				da.list_dir_begin()
				var fname := da.get_next()
				while fname != "":
					if not da.current_is_dir():
						var low := fname.to_lower()
						if low.ends_with(".wav") or low.ends_with(".ogg") or low.ends_with(".mp3"):
							_stations.append({
								"name": "Tape: " + fname.get_basename(),
								"path": custom_dir.path_join(fname),
							})
					fname = da.get_next()
				da.list_dir_end()

	_stations.append({"name": "Radio OFF", "path": ""})


func _make_loop_player(node_name: String, path: String, init_db: float) -> AudioStreamPlayer:
	var p := AudioStreamPlayer.new()
	p.name = node_name
	p.bus = &"Master"
	p.volume_db = init_db
	p.process_mode = Node.PROCESS_MODE_PAUSABLE
	if ResourceLoader.exists(path):
		var st := load(path) as AudioStream
		_configure_wav_loop(st)
		p.stream = st
	add_child(p)
	return p


## Fix runtime AudioStreamWAV loop bounds safely (loop_end must equal frame count, never -1!).
static func _configure_wav_loop(stream: AudioStream) -> void:
	if stream is AudioStreamWAV:
		var wav := stream as AudioStreamWAV
		var channels := 2 if wav.stereo else 1
		var sample_bytes := 2 if wav.format == AudioStreamWAV.FORMAT_16_BITS else 1
		var bytes_per_frame := maxi(1, channels * sample_bytes)
		var total_frames := int(wav.data.size() / bytes_per_frame)
		wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
		wav.loop_begin = 0
		wav.loop_end = maxi(1, total_frames)
	elif stream is AudioStreamOggVorbis:
		(stream as AudioStreamOggVorbis).loop = true


func _load_audio_stream(path: String) -> AudioStream:
	if path == "":
		return null
	if path.begins_with("res://") and ResourceLoader.exists(path):
		var st := load(path) as AudioStream
		_configure_wav_loop(st)
		return st
	if FileAccess.file_exists(path):
		if path.to_lower().ends_with(".mp3"):
			var mp3 := AudioStreamMP3.load_from_file(path)
			if mp3 != null:
				mp3.loop = true
			return mp3
		if path.to_lower().ends_with(".ogg"):
			var ogg := AudioStreamOggVorbis.load_from_file(path)
			if ogg != null:
				ogg.loop = true
			return ogg
		var bytes := FileAccess.get_file_as_bytes(path)
		if bytes.size() > 44:
			var wav := AudioStreamWAV.load_from_buffer(bytes)
			_configure_wav_loop(wav)
			return wav
	return null


func is_bg_music_enabled() -> bool:
	return GameState != null and bool(GameState.settings.bg_music_enabled)


func set_bg_music_enabled(enabled: bool) -> void:
	if GameState != null:
		GameState.settings.bg_music_enabled = enabled
		if enabled:
			GameState.settings.spotify_aux_mode = false
		GameState.apply_and_save_settings()
	_apply_station()


func _on_settings_changed() -> void:
	if not _exiting:
		_apply_station()


func _apply_station() -> void:
	if radio_player == null or _stations.is_empty():
		return
	if not is_bg_music_enabled() or is_external_aux():
		_active_station_path = ""
		if radio_player.playing:
			radio_player.stop()
		radio_player.stream = null
		return
	var entry := _stations[_station_idx % _stations.size()]
	var st_path: String = str(entry.get("path", ""))
	if st_path == "":
		_active_station_path = ""
		if radio_player.playing:
			radio_player.stop()
		radio_player.stream = null
		return
	if st_path == _active_station_path and radio_player.stream != null:
		if not _muted and not radio_player.playing:
			radio_player.play()
		return
	var stream := _load_audio_stream(st_path)
	if stream != null:
		_active_station_path = st_path
		radio_player.stream = stream
		if not _muted:
			radio_player.play()


func cycle_radio() -> String:
	if _stations.is_empty():
		return "Radio OFF"
	if not is_bg_music_enabled():
		_station_idx = 0
		return select_station(0)
	return select_station((_station_idx + 1) % _stations.size())


func get_stations() -> Array[Dictionary]:
	return _stations.duplicate(true)


func get_station_index() -> int:
	return _station_idx


func select_station(idx: int) -> String:
	if _stations.is_empty():
		return "Radio OFF"
	_station_idx = clampi(idx, 0, _stations.size() - 1)
	var st_path: String = str(_stations[_station_idx].get("path", ""))
	if GameState != null:
		if st_path == "":
			GameState.settings.bg_music_enabled = false
		else:
			GameState.settings.bg_music_enabled = true
			GameState.settings.radio_station_idx = _station_idx
			GameState.settings.spotify_aux_mode = false
		GameState.apply_and_save_settings()
	_apply_station()
	play_chime()
	return get_station_name()


func add_custom_track(abs_path: String) -> String:
	if abs_path == "" or not FileAccess.file_exists(abs_path):
		return ""
	var low := abs_path.to_lower()
	if not (low.ends_with(".wav") or low.ends_with(".ogg") or low.ends_with(".mp3")):
		return ""
	var user_dir := "user://CustomRadio"
	DirAccess.make_dir_recursive_absolute(user_dir)
	var fname := abs_path.get_file()
	var dest_path := user_dir.path_join(fname)
	var bytes := FileAccess.get_file_as_bytes(abs_path)
	if bytes.size() > 64:
		var f := FileAccess.open(dest_path, FileAccess.WRITE)
		if f != null:
			f.store_buffer(bytes)
			f.close()
	var use_path := dest_path if FileAccess.file_exists(dest_path) else abs_path
	var entry := {"name": "Tape: " + fname.get_basename(), "path": use_path}
	var off_entry: Dictionary = {}
	if not _stations.is_empty() and str(_stations[_stations.size() - 1].get("path", "")) == "":
		off_entry = _stations.pop_back()
	var existing_i := -1
	for i in range(_stations.size()):
		if str(_stations[i].get("path", "")) == use_path:
			existing_i = i
			break
	if existing_i >= 0:
		_station_idx = existing_i
	else:
		_stations.append(entry)
		_station_idx = _stations.size() - 1
	if not off_entry.is_empty():
		_stations.append(off_entry)
	return select_station(_station_idx)


func is_external_aux() -> bool:
	return GameState != null and bool(GameState.settings.spotify_aux_mode)


func set_external_aux(enabled: bool) -> void:
	if GameState != null:
		GameState.settings.spotify_aux_mode = enabled
		GameState.apply_and_save_settings()
	if enabled:
		if radio_player != null and radio_player.playing:
			radio_player.stop()
		poll_external_now_playing()
	else:
		_apply_station()


func set_radio_volume(val: float) -> void:
	if GameState != null:
		GameState.settings.radio_volume = clampf(val, 0.0, 1.0)
		GameState.apply_and_save_settings()


func external_media_command(cmd: String) -> String:
	var os_name := OS.get_name()
	if os_name == "macOS":
		var script := ""
		match cmd:
			"playpause":
				script = "if application \"Spotify\" is running then\ntell application \"Spotify\" to playpause\nelse if application \"Music\" is running then\ntell application \"Music\" to playpause\nend if"
			"next":
				script = "if application \"Spotify\" is running then\ntell application \"Spotify\" to next track\nelse if application \"Music\" is running then\ntell application \"Music\" to next track\nend if"
			"previous":
				script = "if application \"Spotify\" is running then\ntell application \"Spotify\" to previous track\nelse if application \"Music\" is running then\ntell application \"Music\" to previous track\nend if"
			"open_spotify":
				OS.shell_open("spotify:")
				external_last_status = "Opened Spotify"
				return external_last_status
		if script != "" and DisplayServer.get_name() != "headless":
			if _cmd_task_id >= 0:
				WorkerThreadPool.wait_for_task_completion(_cmd_task_id)
			_cmd_task_id = WorkerThreadPool.add_task(func() -> void:
				var out: Array = []
				OS.execute("/usr/bin/osascript", ["-e", script], out, true)
			)
			external_last_status = "Sent %s" % cmd
			call_deferred("poll_external_now_playing")
			return external_last_status
	elif os_name == "Android":
		if Engine.has_singleton("MidnightMediaBridge"):
			var bridge: Object = Engine.get_singleton("MidnightMediaBridge")
			if bridge != null and bridge.has_method("dispatch_media_command"):
				bridge.call("dispatch_media_command", cmd)
				external_last_status = "Dispatched %s" % cmd
				return external_last_status
		if cmd == "open_spotify":
			OS.shell_open("spotify:")
			external_last_status = "Opened Spotify"
			return external_last_status
		external_last_status = "Control via lockscreen/Android MediaSession"
		return external_last_status
	else:
		if cmd == "open_spotify":
			OS.shell_open("spotify:")
			external_last_status = "Opened Spotify"
			return external_last_status
		external_last_status = "External playback active"
	return external_last_status


func poll_external_now_playing() -> void:
	if _exiting or _ext_busy or OS.get_name() != "macOS" or DisplayServer.get_name() == "headless":
		return
	if _ext_task_id >= 0:
		if not WorkerThreadPool.is_task_completed(_ext_task_id):
			return
		WorkerThreadPool.wait_for_task_completion(_ext_task_id)
		_ext_task_id = -1
	_ext_busy = true
	_ext_task_id = WorkerThreadPool.add_task(func() -> void:
		var script := "if application \"Spotify\" is running then\ntell application \"Spotify\" to return (name of current track & \" — \" & artist of current track)\nelse if application \"Music\" is running then\ntell application \"Music\" to return (name of current track & \" — \" & artist of current track)\nelse\nreturn \"\"\nend if"
		var out: Array = []
		var err: int = OS.execute("/usr/bin/osascript", ["-e", script], out, true)
		var track := ""
		if err == 0 and not out.is_empty():
			track = str(out[0]).strip_edges()
		if not _exiting:
			call_deferred("_on_external_track_polled", track)
	)


func _on_external_track_polled(track_str: String) -> void:
	_ext_busy = false
	if track_str != "" and not track_str.contains("execution error"):
		external_now_playing = track_str
	else:
		external_now_playing = ""


func get_station_name() -> String:
	if _stations.is_empty():
		return "Radio OFF"
	if GameState != null and GameState.settings.spotify_aux_mode:
		return ("AUX: " + external_now_playing) if external_now_playing != "" else "External AUX (Spotify/App)"
	if not is_bg_music_enabled():
		return "Radio OFF"
	return str(_stations[_station_idx % _stations.size()].get("name", "Radio OFF"))


func play_door_sfx() -> void:
	if sfx_player != null and _door_stream != null and not _muted:
		sfx_player.stream = _door_stream
		sfx_player.pitch_scale = 1.0
		sfx_player.volume_db = _master_linear_to_db(0.75)
		sfx_player.play()


func play_chime() -> void:
	if sfx_player != null and _chime_stream != null and not _muted:
		sfx_player.stream = _chime_stream
		sfx_player.pitch_scale = 1.0
		sfx_player.volume_db = _master_linear_to_db(0.55)
		sfx_player.play()


func play_paddle_shift(upshift: bool) -> void:
	if sfx_player != null and _paddle_stream != null and not _muted:
		sfx_player.stream = _paddle_stream
		sfx_player.pitch_scale = 1.08 if upshift else 0.90
		sfx_player.volume_db = _master_linear_to_db(0.68)
		sfx_player.play()


func play_adas_nudge() -> void:
	if alert_player != null and _adas_nudge_stream != null and not _muted:
		alert_player.stream = _adas_nudge_stream
		alert_player.volume_db = _master_linear_to_db(0.76)
		alert_player.play()


func play_adas_takeover() -> void:
	if alert_player != null and _adas_takeover_stream != null and not _muted:
		alert_player.stream = _adas_takeover_stream
		alert_player.volume_db = _master_linear_to_db(0.92)
		alert_player.play()


func play_mission_complete() -> void:
	if alert_player != null and _adas_nudge_stream != null and not _muted:
		alert_player.stream = _adas_nudge_stream
		alert_player.volume_db = _master_linear_to_db(0.80)
		alert_player.play()


func play_footstep(sprinting: bool = false) -> void:
	if sfx_player != null and _footstep_stream != null and not _muted:
		sfx_player.stream = _footstep_stream
		sfx_player.pitch_scale = randf_range(1.02, 1.18) if sprinting else randf_range(0.88, 1.02)
		sfx_player.volume_db = _master_linear_to_db(0.42 if sprinting else 0.30)
		sfx_player.play()


func get_exhaust_pop_mode() -> String:
	if GameState != null:
		var m := str(GameState.settings.exhaust_pop_mode)
		if m in ["stock", "sport", "race"]:
			return m
	return "sport"


func set_exhaust_pop_mode(mode: String) -> void:
	var m := mode if mode in ["stock", "sport", "race"] else "sport"
	if GameState != null:
		GameState.settings.exhaust_pop_mode = m
		GameState.apply_and_save_settings()
	_overrun_pops_left = 0


func play_exhaust_pop(intensity: float = 1.0) -> void:
	var pop_mode := get_exhaust_pop_mode()
	if pop_mode == "stock":
		return
	if _exhaust_pop_streams.is_empty() or _pop_players.is_empty() or _muted:
		return
	var amb_vol: float = float(GameState.settings.ambient_volume) if GameState != null else 0.80
	var mode_scale := 1.12 if pop_mode == "race" else 0.94
	var pp: AudioStreamPlayer = _pop_players[_pop_idx % _pop_players.size()]
	_pop_idx += 1
	var stream := _exhaust_pop_streams[randi() % _exhaust_pop_streams.size()]
	pp.stream = stream
	pp.pitch_scale = randf_range(0.92, 1.14)
	pp.volume_db = _master_linear_to_db(clampf(0.76 * amb_vol * intensity * mode_scale, 0.15, 1.0))
	pp.play()
	pop_trigger_count += 1


func get_total_engine_db() -> float:
	return linear_to_db(maxf(_last_total_engine_gain, 0.0001))


static func _band_weight(x: float, in_a: float, in_b: float, out_a: float, out_b: float) -> float:
	return smoothstep(in_a, in_b, x) * (1.0 - smoothstep(out_a, out_b, x))


static func _drive_engine_band(p: AudioStreamPlayer, pitch: float, gain: float) -> float:
	if p == null or p.stream == null:
		return 0.0
	if not p.playing:
		p.play()
	p.pitch_scale = pitch
	p.volume_db = linear_to_db(maxf(gain, 0.0001))
	return gain


func update_car_state(speed_kmh: float, throttle: float, grounded: bool, door_open: bool, is_cockpit: bool, delta: float, p_gear: int = -99, p_rpm_norm: float = -1.0, drift_intensity: float = 0.0, rev_limiter: bool = false, _in_neutral: bool = false) -> void:
	# Use real drivetrain telemetry when supplied; otherwise compute 5-speed auto RPM curve
	if p_gear != -99 and p_rpm_norm >= 0.0:
		current_gear = p_gear
		current_rpm_norm = clampf(p_rpm_norm, 0.10, 1.0)
	else:
		var bands := [0.0, 26.0, 48.0, 74.0, 100.0, 130.0]
		var gear := 1
		while gear < 5 and speed_kmh > bands[gear]:
			gear += 1
		current_gear = gear
		var lo: float = bands[gear - 1]
		var hi: float = bands[gear]
		var ratio: float = clampf((speed_kmh - lo) / maxf(hi - lo, 8.0), 0.12, 1.0)
		var target_rpm: float = clampf(0.18 + ratio * 0.72 + absf(throttle) * 0.12, 0.16, 0.98)
		current_rpm_norm = lerpf(current_rpm_norm, target_rpm, clampf(8.5 * delta, 0.0, 1.0))

	if is_external_aux():
		_ext_poll_accum += delta
		if _ext_poll_accum >= 3.5:
			_ext_poll_accum = 0.0
			poll_external_now_playing()

	if _muted:
		return

	var master: float = float(GameState.settings.master_volume) if GameState != null else 0.85
	var amb_vol: float = float(GameState.settings.ambient_volume) if GameState != null else 0.80
	var rad_vol: float = float(GameState.settings.radio_volume) if GameState != null else 0.70
	var spotify_aux: bool = bool(GameState.settings.spotify_aux_mode) if GameState != null else false
	var bg_music_on: bool = is_bg_music_enabled()

	var th_load := clampf(absf(throttle), 0.0, 1.0)
	var r := clampf((current_rpm_norm - 0.10) / 0.90, 0.0, 1.0)
	var redline_boost := clampf((current_rpm_norm - 0.72) / 0.28, 0.0, 1.0)
	var lim_active := (rev_limiter or current_rpm_norm >= 0.96) and th_load > 0.20
	_lim_blend = move_toward(_lim_blend, 1.0 if lim_active else 0.0, (24.0 if lim_active else 12.0) * delta)

	var cabin_scale := 1.08 if door_open else (0.86 if is_cockpit else 1.0)
	var base_env := master * amb_vol * cabin_scale
	var load_presence := lerpf(0.66, 1.06, th_load)
	var rpm_presence := lerpf(0.30, 0.94, pow(r, 0.72)) + redline_boost * 0.18

	var w_idle := 1.0 - smoothstep(0.05, 0.34, r)
	var w_low := _band_weight(r, 0.02, 0.18, 0.34, 0.56)
	var w_mid := _band_weight(r, 0.24, 0.44, 0.64, 0.86)
	var w_high := smoothstep(0.54, 0.78, r) * lerpf(1.0, 0.42, _lim_blend)
	var w_lim := _lim_blend

	var g_idle := _drive_engine_band(engine_idle_player, lerpf(0.92, 1.38, clampf(r / 0.34, 0.0, 1.0)), base_env * w_idle * 0.36 * lerpf(0.95, 1.15, th_load))
	var g_low := _drive_engine_band(engine_player, lerpf(0.68, 1.34, clampf((r - 0.02) / 0.54, 0.0, 1.0)), base_env * w_low * rpm_presence * 0.74 * load_presence)
	var g_mid := _drive_engine_band(engine_mid_player, lerpf(0.70, 1.34, clampf((r - 0.24) / 0.62, 0.0, 1.0)), base_env * w_mid * rpm_presence * 0.84 * load_presence)
	var g_high := _drive_engine_band(engine_high_player, lerpf(0.72, 1.18, clampf((r - 0.54) / 0.46, 0.0, 1.0)), base_env * w_high * rpm_presence * 0.96 * load_presence)
	var g_lim := _drive_engine_band(engine_limiter_player, 1.0, base_env * w_lim * 1.02)
	_last_total_engine_gain = sqrt(g_idle * g_idle + g_low * g_low + g_mid * g_mid + g_high * g_high + g_lim * g_lim)

	# Exhaust pops: Stock (silent clean exhaust) / Sport / Stage 2 Race crackles & limiter bangs
	_pop_cd = maxf(0.0, _pop_cd - delta)
	_overrun_cd = maxf(0.0, _overrun_cd - delta)
	var pop_mode := get_exhaust_pop_mode()
	if pop_mode == "stock":
		_overrun_pops_left = 0
		_high_rpm_armed = false
	else:
		var is_race := (pop_mode == "race")
		var lim_rpm := 0.90 if is_race else 0.94
		var arm_rpm := 0.62 if is_race else 0.74
		if (rev_limiter or current_rpm_norm >= lim_rpm) and th_load > 0.25 and _pop_cd <= 0.0:
			play_exhaust_pop(randf_range(0.95, 1.18))
			_pop_cd = randf_range(0.07, 0.14) if is_race else randf_range(0.11, 0.22)
		if current_rpm_norm >= arm_rpm and th_load > 0.28:
			_high_rpm_armed = true
		if _high_rpm_armed and _prev_throttle > 0.24 and th_load < 0.12:
			_high_rpm_armed = false
			_overrun_pops_left = randi_range(3, 4) if is_race else randi_range(2, 3)
			_overrun_cd = 0.04
		if _overrun_pops_left > 0 and _overrun_cd <= 0.0:
			play_exhaust_pop(randf_range(0.72, 1.04) if is_race else randf_range(0.62, 0.90))
			_overrun_pops_left -= 1
			_overrun_cd = randf_range(0.07, 0.13) if is_race else randf_range(0.09, 0.17)
	_prev_throttle = th_load

	# Road tire roll layer
	if road_player != null and road_player.stream != null:
		if not road_player.playing:
			road_player.play()
		var roll_gain := (master * amb_vol * clampf((speed_kmh - 8.0) / 85.0, 0.0, 1.0) * 0.42) if grounded else 0.0
		road_player.pitch_scale = lerpf(0.85, 1.28, clampf(speed_kmh / 110.0, 0.0, 1.0))
		road_player.volume_db = linear_to_db(maxf(roll_gain, 0.0001))

	# GT Drift tire scrub/slip layer (organic filtered tarmac rub, smooth curve)
	if screech_player != null and screech_player.stream != null:
		if not screech_player.playing:
			screech_player.play()
		var d_eff := clampf(drift_intensity, 0.0, 1.0) if grounded else 0.0
		var d_curve := pow(d_eff, 1.35)
		var screech_gain := master * amb_vol * d_curve * 0.22
		screech_player.pitch_scale = lerpf(0.84, 1.05, d_eff)
		screech_player.volume_db = linear_to_db(maxf(screech_gain, 0.0001))

	# Coastal wind + waves ambiance (louder outside or with door open!)
	if ambient_player != null and ambient_player.stream != null:
		if not ambient_player.playing:
			ambient_player.play()
		var cabin_factor := 1.0 if door_open else (0.45 if is_cockpit else 0.72)
		var speed_breeze := 1.0 + clampf(speed_kmh / 100.0, 0.0, 0.8)
		var amb_gain := master * amb_vol * 0.22 * cabin_factor * speed_breeze
		ambient_player.volume_db = linear_to_db(maxf(amb_gain, 0.0001))

	# Radio layer (strictly opt-in: stops cleanly when BG Music OFF, AUX ON, or volume 0)
	if radio_player != null:
		if spotify_aux or not bg_music_on or rad_vol <= 0.001 or radio_player.stream == null:
			if radio_player.playing:
				radio_player.stop()
		else:
			if not radio_player.playing:
				radio_player.play()
			var r_gain := master * rad_vol * (0.46 if is_cockpit and not door_open else 0.36)
			radio_player.volume_db = linear_to_db(maxf(r_gain, 0.0001))


func _master_linear_to_db(gain: float) -> float:
	var master: float = float(GameState.settings.master_volume) if GameState != null else 0.85
	return linear_to_db(maxf(gain * master, 0.0001))
