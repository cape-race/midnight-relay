class_name WorldAddonSpawner
extends Node3D

## Runtime CDN & Modular 3D World Pack Spawner + Walkable Interiors:
##  - Listens to AddonManager.world_content_changed and instantiates placed 3D kits,
##    downloaded .pck PackedScenes, and walkable interior rooms into Pacific Bay.
##  - Exposes proximity interaction detection & seamless doorway teleport transitions
##    for DriverCharacter on foot (triggerable with [E] or the Mobile Touch action orb).

var addon_manager: Node = null

var _pack_roots: Dictionary = {}  # pack_id -> Node3D
var _active_interiors: Array[Dictionary] = []
var current_interior_id: String = ""
var _saved_exterior_pos: Vector3 = Vector3.ZERO
var _pulse_t: float = 0.0
var _beacons: Array[MeshInstance3D] = []


func initialize(a_mgr: Node) -> void:
	addon_manager = a_mgr
	if addon_manager != null and addon_manager.has_signal("world_content_changed"):
		if not addon_manager.is_connected("world_content_changed", sync_from_addons):
			addon_manager.connect("world_content_changed", sync_from_addons)
	sync_from_addons()


func _process(delta: float) -> void:
	if _beacons.is_empty():
		return
	_pulse_t += delta * 2.6
	var s := 1.0 + 0.08 * sin(_pulse_t)
	for b in _beacons:
		if b != null and is_instance_valid(b):
			b.scale = Vector3(s, 1.0, s)


func sync_from_addons() -> void:
	if addon_manager == null or not addon_manager.has_method("get_world_placements"):
		return
	var placements: Dictionary = addon_manager.call("get_world_placements")

	for pid_val in _pack_roots.keys():
		var pid := str(pid_val)
		if not placements.has(pid):
			var old_root := _pack_roots[pid] as Node3D
			if old_root != null and is_instance_valid(old_root):
				old_root.queue_free()
			_pack_roots.erase(pid)
			if current_interior_id != "":
				current_interior_id = ""

	_active_interiors.clear()
	_beacons.clear()

	for pid_val in placements.keys():
		var pid := str(pid_val)
		var spec: Dictionary = placements[pid]
		if not _pack_roots.has(pid):
			var p_root := Node3D.new()
			p_root.name = "AddonPack_" + pid
			add_child(p_root)
			_pack_roots[pid] = p_root
			_populate_pack_root(p_root, pid, spec)
		else:
			_collect_interiors_and_beacons(pid, spec, _pack_roots[pid] as Node3D)


func get_spawned_pack_count() -> int:
	return _pack_roots.size()


func get_spawned_interior_count() -> int:
	return _active_interiors.size()


func get_nearby_interaction(player_pos: Vector3) -> Dictionary:
	if current_interior_id != "":
		for entry in _active_interiors:
			if str(entry.get("id", "")) == current_interior_id:
				var exit_p: Vector3 = entry.get("exit_door_pos", Vector3.ZERO)
				if player_pos.distance_to(exit_p) <= 3.0:
					return {
						"id": current_interior_id,
						"action": "exit",
						"label": "EXIT",
						"title": str(entry.get("title", "Interior")),
						"entry": entry,
					}
		return {}

	for entry in _active_interiors:
		var door_p: Vector3 = entry.get("door_pos", Vector3.ZERO)
		var rad: float = float(entry.get("door_radius", 3.8))
		if Vector2(player_pos.x - door_p.x, player_pos.z - door_p.z).length() <= rad and absf(player_pos.y - door_p.y) <= 4.0:
			return {
				"id": str(entry.get("id", "")),
				"action": "enter",
				"label": str(entry.get("short_label", "ENTER")),
				"title": str(entry.get("title", "Interior")),
				"entry": entry,
			}
	return {}


func activate_interaction(info: Dictionary, driver_char: CharacterBody3D, car_audio: Node = null, instrument_hud: Node = null) -> bool:
	if info.is_empty() or driver_char == null or not is_instance_valid(driver_char):
		return false
	var action := str(info.get("action", ""))
	var entry: Dictionary = info.get("entry", {})
	if entry.is_empty():
		return false

	if car_audio != null and car_audio.has_method("play_door_sfx"):
		car_audio.call("play_door_sfx")

	if action == "enter":
		_saved_exterior_pos = driver_char.global_position
		current_interior_id = str(info.get("id", ""))
		driver_char.set_meta("in_interior", true)
		var in_pos: Vector3 = entry.get("spawn_inside_pos", Vector3.ZERO)
		driver_char.global_position = in_pos
		driver_char.rotation.y = PI
		driver_char.set("_cam_yaw", PI)
		driver_char.set("_cam_pitch", -0.18)
		driver_char.velocity = Vector3.ZERO
		if instrument_hud != null and instrument_hud.has_method("announce_street"):
			instrument_hud.call("announce_street", "ENTERED: " + str(info.get("title", "Interior")))
		return true
	elif action == "exit":
		current_interior_id = ""
		driver_char.set_meta("in_interior", false)
		var out_pos: Vector3 = entry.get("return_pos", _saved_exterior_pos)
		driver_char.global_position = out_pos
		driver_char.velocity = Vector3.ZERO
		if instrument_hud != null and instrument_hud.has_method("announce_street"):
			instrument_hud.call("announce_street", "EXITED: " + str(info.get("title", "Interior")))
		return true
	return false


func force_exit_to_exterior(driver_char: CharacterBody3D) -> void:
	if current_interior_id == "" or driver_char == null:
		return
	for entry in _active_interiors:
		if str(entry.get("id", "")) == current_interior_id:
			driver_char.global_position = entry.get("return_pos", _saved_exterior_pos)
			driver_char.velocity = Vector3.ZERO
			break
	driver_char.set_meta("in_interior", false)
	current_interior_id = ""


func _collect_interiors_and_beacons(pid: String, spec: Dictionary, p_root: Node3D) -> void:
	var ints: Variant = spec.get("interiors", [])
	if ints is Array:
		for item in ints:
			if item is Dictionary:
				_active_interiors.append(_normalize_interior(pid, item as Dictionary))
	if p_root != null:
		for b in p_root.find_children("DoorBeacon_*", "MeshInstance3D", true, false):
			_beacons.append(b as MeshInstance3D)


func _populate_pack_root(root: Node3D, pid: String, spec: Dictionary) -> void:
	var objs: Variant = spec.get("world_objects", [])
	if objs is Array:
		for i in range((objs as Array).size()):
			var obj_v: Variant = objs[i]
			if not (obj_v is Dictionary):
				continue
			var d := obj_v as Dictionary
			var node := _spawn_world_object(d, "Obj_%d" % i)
			if node != null:
				root.add_child(node)

	var ints: Variant = spec.get("interiors", [])
	if ints is Array:
		for i in range((ints as Array).size()):
			var int_v: Variant = ints[i]
			if not (int_v is Dictionary):
				continue
			var entry := _normalize_interior(pid, int_v as Dictionary)
			_active_interiors.append(entry)
			_build_interior_beacon(root, entry)
			_build_walkable_interior_room(root, entry)


func _normalize_interior(pid: String, d: Dictionary) -> Dictionary:
	return {
		"pack_id": pid,
		"id": str(d.get("id", pid + "_interior")),
		"title": str(d.get("title", "Pacific Bay Interior")),
		"short_label": str(d.get("short_label", "ENTER")),
		"door_pos": _arr_to_vec3(d.get("door_pos", [196.0, 6.95, 240.5])),
		"door_radius": float(d.get("door_radius", 3.8)),
		"interior_pos": _arr_to_vec3(d.get("interior_pos", [196.0, -48.0, 246.0])),
		"spawn_inside_pos": _arr_to_vec3(d.get("spawn_inside_pos", [196.0, -47.8, 250.0])),
		"exit_door_pos": _arr_to_vec3(d.get("exit_door_pos", [196.0, -47.8, 251.3])),
		"return_pos": _arr_to_vec3(d.get("return_pos", [196.0, 7.1, 238.5])),
	}


func _arr_to_vec3(v: Variant) -> Vector3:
	if v is Array and (v as Array).size() >= 3:
		var a := v as Array
		return Vector3(float(a[0]), float(a[1]), float(a[2]))
	return Vector3.ZERO


func _spawn_world_object(d: Dictionary, node_name: String) -> Node3D:
	var pos := _arr_to_vec3(d.get("pos", [0.0, 0.0, 0.0]))
	var rot := _arr_to_vec3(d.get("rot_deg", [0.0, 0.0, 0.0]))
	var scl_v: Variant = d.get("scale", [1.0, 1.0, 1.0])
	var scl := _arr_to_vec3(scl_v) if scl_v is Array else Vector3.ONE

	var model_path := str(d.get("model_path", ""))
	if model_path != "" and ResourceLoader.exists(model_path):
		var ps := load(model_path) as PackedScene
		if ps != null:
			var inst := ps.instantiate() as Node3D
			if inst != null:
				inst.name = node_name
				inst.position = pos
				inst.rotation_degrees = rot
				inst.scale = scl
				return inst

	var kit := str(d.get("kit", "neon_diner"))
	var holder := Node3D.new()
	holder.name = node_name
	holder.position = pos
	holder.rotation_degrees = rot
	holder.scale = scl
	if kit == "neon_diner":
		_build_neon_diner_exterior(holder, str(d.get("sign_text", "SUNSET STRIP DINER")))
	else:
		_add_box(holder, Vector3(0.0, 1.5, 0.0), Vector3(4.0, 3.0, 4.0), Color(0.22, 0.65, 0.72), true)
	return holder


func _make_mat(col: Color, rough: float = 0.65, metal: float = 0.08, emit_col: Color = Color.BLACK, emit_energy: float = 0.0, alpha: float = 1.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(col.r, col.g, col.b, alpha)
	m.roughness = rough
	m.metallic = metal
	if alpha < 0.99:
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	if emit_energy > 0.01:
		m.emission_enabled = true
		m.emission = emit_col
		m.emission_energy_multiplier = emit_energy
	return m


func _add_box(parent: Node3D, pos: Vector3, sz: Vector3, col: Color, with_collision: bool = false, mat_override: StandardMaterial3D = null) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = sz
	mi.mesh = bm
	mi.position = pos
	mi.set_surface_override_material(0, mat_override if mat_override != null else _make_mat(col))
	parent.add_child(mi)
	if with_collision:
		var sb := StaticBody3D.new()
		sb.position = pos
		var cs := CollisionShape3D.new()
		var bs := BoxShape3D.new()
		bs.size = sz
		cs.shape = bs
		sb.add_child(cs)
		parent.add_child(sb)
	return mi


func _build_neon_diner_exterior(root: Node3D, sign_text: String) -> void:
	var wall_mat := _make_mat(Color(0.88, 0.85, 0.78), 0.75, 0.05)
	var roof_mat := _make_mat(Color(0.16, 0.22, 0.30), 0.45, 0.35)
	var glass_mat := _make_mat(Color(0.24, 0.82, 0.92), 0.12, 0.25, Color(0.28, 0.88, 1.0), 1.35)
	var neon_coral := _make_mat(Color(1.0, 0.34, 0.48), 0.2, 0.0, Color(1.0, 0.32, 0.48), 2.4)
	var neon_teal := _make_mat(Color(0.18, 0.96, 0.84), 0.2, 0.0, Color(0.18, 0.96, 0.84), 2.2)

	# Concrete patio base & main retro diner pavilion (front doorway faces +Z in local space when rot_deg=180 -> toward Ocean Blvd)
	_add_box(root, Vector3(0.0, 0.12, 0.0), Vector3(15.0, 0.24, 11.2), Color(0.42, 0.44, 0.48), true)
	_add_box(root, Vector3(0.0, 2.05, -0.4), Vector3(13.2, 3.8, 8.2), Color(0.88, 0.85, 0.78), true, wall_mat)
	# Chrome-trimmed cantilevered flat roof + illuminated fascia strips
	_add_box(root, Vector3(0.0, 4.10, 0.2), Vector3(14.4, 0.36, 9.6), Color(0.16, 0.22, 0.30), false, roof_mat)
	_add_box(root, Vector3(0.0, 4.02, 5.02), Vector3(14.5, 0.14, 0.12), Color(1.0, 0.34, 0.48), false, neon_coral)
	_add_box(root, Vector3(0.0, 3.84, 5.02), Vector3(14.5, 0.10, 0.10), Color(0.18, 0.96, 0.84), false, neon_teal)
	# Front panoramic diner windows + recessed neon doorway frame
	_add_box(root, Vector3(-4.0, 2.0, 3.74), Vector3(4.2, 2.0, 0.12), Color(0.24, 0.82, 0.92), false, glass_mat)
	_add_box(root, Vector3(4.0, 2.0, 3.74), Vector3(4.2, 2.0, 0.12), Color(0.24, 0.82, 0.92), false, glass_mat)
	_add_box(root, Vector3(0.0, 1.55, 3.76), Vector3(2.1, 2.8, 0.16), Color(0.08, 0.14, 0.22), false)
	_add_box(root, Vector3(-1.12, 1.55, 3.84), Vector3(0.14, 2.9, 0.14), Color(0.18, 0.96, 0.84), false, neon_teal)
	_add_box(root, Vector3(1.12, 1.55, 3.84), Vector3(0.14, 2.9, 0.14), Color(0.18, 0.96, 0.84), false, neon_teal)
	_add_box(root, Vector3(0.0, 2.96, 3.84), Vector3(2.38, 0.14, 0.14), Color(1.0, 0.34, 0.48), false, neon_coral)

	# Outdoor patio tables
	for sx in [-3.6, 3.6]:
		_add_box(root, Vector3(sx, 0.78, 4.75), Vector3(1.4, 0.10, 0.95), Color(0.92, 0.90, 0.84), true)
		_add_box(root, Vector3(sx, 0.42, 4.75), Vector3(0.18, 0.65, 0.18), Color(0.58, 0.62, 0.68), false)

	# Rooftop backlit 3D Diner Sign
	_add_box(root, Vector3(0.0, 5.05, 4.4), Vector3(7.6, 1.25, 0.26), Color(0.08, 0.10, 0.16), false)
	var lbl := Label3D.new()
	lbl.text = sign_text.to_upper()
	lbl.font_size = 64
	lbl.modulate = Color(0.24, 0.96, 0.88)
	lbl.outline_modulate = Color(1.0, 0.32, 0.48)
	lbl.outline_size = 8
	lbl.position = Vector3(0.0, 5.05, 4.56)
	root.add_child(lbl)


func _build_interior_beacon(root: Node3D, entry: Dictionary) -> void:
	var door_p: Vector3 = entry.get("door_pos", Vector3.ZERO)
	var mi := MeshInstance3D.new()
	mi.name = "DoorBeacon_" + str(entry.get("id", "door"))
	var ring := CylinderMesh.new()
	ring.top_radius = 1.45
	ring.bottom_radius = 1.65
	ring.height = 0.08
	ring.radial_segments = 24
	mi.mesh = ring
	mi.position = door_p + Vector3(0.0, 0.06, 0.0)
	mi.set_surface_override_material(0, _make_mat(Color(0.22, 0.96, 0.84), 0.25, 0.0, Color(0.22, 0.96, 0.84), 1.9, 0.72))
	root.add_child(mi)
	_beacons.append(mi)


func _build_walkable_interior_room(root: Node3D, entry: Dictionary) -> void:
	var base: Vector3 = entry.get("interior_pos", Vector3(196.0, -48.0, 246.0))
	var room := Node3D.new()
	room.name = "Interior_" + str(entry.get("id", "room"))
	room.position = base
	root.add_child(room)

	# Spacious 19x5.6x19 retro diner room so chase camera always frames comfortably inside!
	var floor_mat := _make_mat(Color(0.24, 0.28, 0.36), 0.35, 0.12)
	_add_box(room, Vector3(0.0, -0.15, 0.0), Vector3(19.0, 0.30, 19.0), Color(0.24, 0.28, 0.36), true, floor_mat)
	for gx in range(-8, 9):
		for gz in range(-8, 9):
			if (gx + gz) % 2 == 0:
				_add_box(room, Vector3(float(gx), 0.005, float(gz)), Vector3(0.96, 0.01, 0.96), Color(0.88, 0.85, 0.78), false)

	var wall_col := Color(0.24, 0.31, 0.42)
	var wall_mat := _make_mat(wall_col, 0.72, 0.04)
	_add_box(room, Vector3(0.0, 2.7, -9.1), Vector3(19.0, 5.6, 0.45), wall_col, true, wall_mat)
	_add_box(room, Vector3(0.0, 2.7, 9.1), Vector3(19.0, 5.6, 0.45), wall_col, true, wall_mat)
	_add_box(room, Vector3(-9.1, 2.7, 0.0), Vector3(0.45, 5.6, 19.0), wall_col, true, wall_mat)
	_add_box(room, Vector3(9.1, 2.7, 0.0), Vector3(0.45, 5.6, 19.0), wall_col, true, wall_mat)
	_add_box(room, Vector3(0.0, 5.55, 0.0), Vector3(19.0, 0.30, 19.0), Color(0.14, 0.18, 0.26), false)

	# Neon perimeter crown trim + glowing rear menu board
	var neon_pink := _make_mat(Color(1.0, 0.36, 0.56), 0.2, 0.0, Color(1.0, 0.36, 0.56), 2.4)
	var neon_cyan := _make_mat(Color(0.24, 0.98, 0.92), 0.2, 0.0, Color(0.24, 0.98, 0.92), 2.3)
	_add_box(room, Vector3(0.0, 4.6, -8.82), Vector3(17.4, 0.14, 0.10), Color(1.0, 0.36, 0.56), false, neon_pink)
	_add_box(room, Vector3(-8.82, 4.6, 0.0), Vector3(0.10, 0.14, 17.4), Color(0.24, 0.98, 0.92), false, neon_cyan)
	_add_box(room, Vector3(8.82, 4.6, 0.0), Vector3(0.10, 0.14, 17.4), Color(0.24, 0.98, 0.92), false, neon_cyan)

	var menu_sign := Label3D.new()
	menu_sign.text = "SUNSET DINER · BURGERS · SHAKES · ESPRESSO"
	menu_sign.font_size = 52
	menu_sign.modulate = Color(1.0, 0.88, 0.52)
	menu_sign.outline_modulate = Color(1.0, 0.32, 0.52)
	menu_sign.outline_size = 6
	menu_sign.position = Vector3(-1.4, 3.3, -8.78)
	room.add_child(menu_sign)

	# Chrome-trimmed Diner Bar Counter + Vinyl Stools along rear wall (-Z)
	_add_box(room, Vector3(-1.6, 0.54, -4.6), Vector3(8.6, 1.08, 1.1), Color(0.86, 0.24, 0.32), true)
	_add_box(room, Vector3(-1.6, 1.12, -4.6), Vector3(8.8, 0.12, 1.28), Color(0.92, 0.92, 0.90), false)
	for sx in [-4.8, -3.2, -1.6, 0.0, 1.6]:
		_add_box(room, Vector3(sx, 0.32, -3.3), Vector3(0.18, 0.62, 0.18), Color(0.76, 0.80, 0.86), false)
		_add_box(room, Vector3(sx, 0.66, -3.3), Vector3(0.52, 0.14, 0.52), Color(0.18, 0.78, 0.76), true)

	# Vinyl Corner Booths (+X side)
	for bz in [-2.6, 1.2]:
		_add_box(room, Vector3(5.6, 0.48, bz - 0.85), Vector3(2.2, 0.90, 0.55), Color(0.18, 0.72, 0.74), true)
		_add_box(room, Vector3(5.6, 0.48, bz + 0.85), Vector3(2.2, 0.90, 0.55), Color(0.18, 0.72, 0.74), true)
		_add_box(room, Vector3(5.6, 0.78, bz), Vector3(2.0, 0.08, 0.90), Color(0.94, 0.90, 0.84), true)

	# Glowing Jukebox + Menu Sign
	_add_box(room, Vector3(5.6, 1.0, -7.2), Vector3(1.2, 2.0, 0.90), Color(0.24, 0.14, 0.34), true)
	_add_box(room, Vector3(5.6, 1.42, -6.70), Vector3(0.90, 0.96, 0.08), Color(1.0, 0.74, 0.28), false, _make_mat(Color(1.0, 0.74, 0.28), 0.2, 0.0, Color(1.0, 0.68, 0.22), 2.4))

	# Glowing Exit Portal at local exit_door_pos
	var exit_local: Vector3 = (entry.get("exit_door_pos", base + Vector3(0.0, 0.2, 7.6)) as Vector3) - base
	_add_box(room, Vector3(exit_local.x, 1.5, exit_local.z + 1.1), Vector3(2.2, 2.9, 0.16), Color(0.10, 0.18, 0.24), false)
	_add_box(room, Vector3(exit_local.x, 0.03, exit_local.z), Vector3(2.0, 0.04, 1.6), Color(0.22, 0.96, 0.84), false, neon_cyan)
	var exit_lbl := Label3D.new()
	exit_lbl.text = "EXIT TO PACIFIC BAY"
	exit_lbl.font_size = 40
	exit_lbl.modulate = Color(0.24, 0.98, 0.86)
	exit_lbl.position = Vector3(exit_local.x, 3.1, exit_local.z + 0.95)
	exit_lbl.rotation_degrees.y = 180.0
	room.add_child(exit_lbl)

	# Warm generous diner lighting across entire interior
	for lx in [-4.5, 4.5]:
		for lz in [-4.0, 3.5]:
			var light := OmniLight3D.new()
			light.position = Vector3(lx, 4.4, lz)
			light.light_color = Color(1.0, 0.90, 0.74)
			light.light_energy = 2.8
			light.omni_range = 20.0
			light.shadow_enabled = false
			room.add_child(light)
