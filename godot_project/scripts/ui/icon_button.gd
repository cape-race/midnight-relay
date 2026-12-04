class_name HudIconButton
extends Button

## Crisp 2D vector icon button with small corner hotkey badge and frosted active glow.

@export var icon_kind: String = "cruise"
@export var hotkey_badge: String = "T"

var is_active: bool = false
var _accent: Color = Color(0.28, 0.90, 1.0)
var _sb_normal: StyleBoxFlat
var _sb_active: StyleBoxFlat


func _ready() -> void:
	focus_mode = Control.FOCUS_NONE
	custom_minimum_size = Vector2(44.0, 44.0)
	text = ""
	flat = false
	match icon_kind:
		"cruise":
			_accent = Color(1.0, 0.68, 0.22)
		"paddle_down", "paddle_up", "missions":
			_accent = Color(0.98, 0.80, 0.28)
		"lights":
			_accent = Color(1.0, 0.88, 0.44)
		"door":
			_accent = Color(0.45, 0.94, 0.65)
		_:
			_accent = Color(0.28, 0.90, 1.0)
	_setup_styles()
	_apply_style()


func configure(kind: String, key_badge: String, tooltip: String, accent_col: Color = Color(0.28, 0.90, 1.0)) -> void:
	icon_kind = kind
	hotkey_badge = key_badge
	tooltip_text = tooltip
	_accent = accent_col
	_setup_styles()
	_apply_style()
	queue_redraw()


func set_active_state(active: bool, tip: String = "") -> void:
	if tip != "":
		tooltip_text = tip
	if is_active != active:
		is_active = active
		_apply_style()
		queue_redraw()


func _setup_styles() -> void:
	_sb_normal = StyleBoxFlat.new()
	_sb_normal.bg_color = Color(0.08, 0.11, 0.15, 0.78)
	_sb_normal.border_color = Color(0.55, 0.64, 0.74, 0.38)
	_sb_normal.set_border_width_all(1)
	_sb_normal.set_corner_radius_all(10)

	_sb_active = StyleBoxFlat.new()
	_sb_active.bg_color = Color(_accent.r * 0.25, _accent.g * 0.25, _accent.b * 0.25, 0.92)
	_sb_active.border_color = _accent
	_sb_active.set_border_width_all(2)
	_sb_active.set_corner_radius_all(10)


func _apply_style() -> void:
	if _sb_normal == null:
		_setup_styles()
	var sb: StyleBoxFlat = _sb_active if is_active else _sb_normal
	add_theme_stylebox_override("normal", sb)
	add_theme_stylebox_override("hover", _sb_active if is_active else _sb_normal)
	add_theme_stylebox_override("pressed", _sb_active)
	add_theme_stylebox_override("focus", sb)


func _draw() -> void:
	var c := size * 0.5 + Vector2(0.0, -2.0)
	var col := Color(0.98, 0.99, 1.0) if is_active else Color(0.80, 0.86, 0.92)
	var lw := 2.0

	match icon_kind:
		"paddle_down":
			draw_line(c + Vector2(4, -7), c + Vector2(-4, 0), col, lw, true)
			draw_line(c + Vector2(-4, 0), c + Vector2(4, 7), col, lw, true)
			draw_line(c + Vector2(-7, 0), c + Vector2(-7, 0), col, lw)
		"paddle_up":
			draw_line(c + Vector2(-4, -7), c + Vector2(4, 0), col, lw, true)
			draw_line(c + Vector2(4, 0), c + Vector2(-4, 7), col, lw, true)
		"cruise":
			draw_arc(c + Vector2(0, 2), 9.0, deg_to_rad(150), deg_to_rad(390), 16, col, lw, true)
			draw_line(c + Vector2(0, 2), c + Vector2(5, -4), _accent if is_active else col, lw, true)
			draw_circle(c + Vector2(0, 2), 2.0, col)
		"selfdrive":
			draw_arc(c, 9.0, 0.0, TAU, 20, col, lw, true)
			draw_line(c + Vector2(-8, 0), c + Vector2(8, 0), col, lw, true)
			draw_line(c, c + Vector2(0, 8), col, lw, true)
			draw_circle(c, 2.3, _accent if is_active else col)
		"handling":
			draw_line(c + Vector2(-8, -5), c + Vector2(8, -5), col, 1.6, true)
			draw_line(c + Vector2(-8, 0), c + Vector2(8, 0), col, 1.6, true)
			draw_line(c + Vector2(-8, 5), c + Vector2(8, 5), col, 1.6, true)
			draw_circle(c + Vector2(4 if is_active else -4, -5), 2.5, _accent if is_active else col)
			draw_circle(c + Vector2(-2 if is_active else 3, 5), 2.5, _accent if is_active else col)
		"gps":
			draw_arc(c + Vector2(0, -3), 5.5, 0.0, TAU, 16, col, lw, true)
			draw_line(c + Vector2(-4.5, 0), c + Vector2(0, 9), col, lw, true)
			draw_line(c + Vector2(4.5, 0), c + Vector2(0, 9), col, lw, true)
			draw_circle(c + Vector2(0, -3), 2.0, _accent if is_active else col)
		"radio":
			draw_circle(c + Vector2(-4, 5), 3.0, col)
			draw_circle(c + Vector2(5, 3), 3.0, col)
			draw_line(c + Vector2(-1, 5), c + Vector2(-1, -7), col, lw, true)
			draw_line(c + Vector2(8, 3), c + Vector2(8, -9), col, lw, true)
			draw_line(c + Vector2(-1, -7), c + Vector2(8, -9), col, lw, true)
		"missions":
			draw_line(c + Vector2(-6, -8), c + Vector2(-6, 9), col, lw, true)
			var pts := PackedVector2Array([c + Vector2(-6, -8), c + Vector2(8, -4), c + Vector2(-6, 1)])
			draw_colored_polygon(pts, _accent if is_active else col)
		"telemetry":
			draw_rect(Rect2(c + Vector2(-8, 0), Vector2(3.5, 8)), col)
			draw_rect(Rect2(c + Vector2(-2, -6), Vector2(3.5, 14)), _accent if is_active else col)
			draw_rect(Rect2(c + Vector2(4, -3), Vector2(3.5, 11)), col)
		"door":
			draw_line(c + Vector2(-6, -8), c + Vector2(5, -8), col, 1.8, true)
			draw_line(c + Vector2(-6, -8), c + Vector2(-6, 8), col, 1.8, true)
			draw_line(c + Vector2(-6, 8), c + Vector2(5, 8), col, 1.8, true)
			draw_line(c + Vector2(5, -8), c + Vector2(8 if is_active else 5, 0), col, 1.8, true)
			draw_line(c + Vector2(8 if is_active else 5, 0), c + Vector2(5, 8), col, 1.8, true)
		"camera":
			draw_rect(Rect2(c + Vector2(-9, -5), Vector2(18, 12)), col, false, 1.8)
			draw_circle(c + Vector2(0, 1), 3.4, _accent if is_active else col)
			draw_rect(Rect2(c + Vector2(-4, -8), Vector2(8, 3)), col)
		"lights":
			draw_arc(c + Vector2(-2, 0), 6.0, deg_to_rad(90), deg_to_rad(270), 12, col, lw, true)
			draw_line(c + Vector2(-2, -6), c + Vector2(-2, 6), col, lw, true)
			for dy in [-4.0, 0.0, 4.0]:
				draw_line(c + Vector2(2, dy), c + Vector2(9, dy + 1.0), Color(1.0, 0.88, 0.42) if is_active else col, 1.6, true)

	if hotkey_badge != "":
		var fnt := ThemeDB.fallback_font
		draw_string(fnt, Vector2(size.x - 13.0, size.y - 4.0), hotkey_badge, HORIZONTAL_ALIGNMENT_RIGHT, 11.0, 9, Color(0.76, 0.82, 0.90, 0.88))
