class_name PacificCityHubs
extends Node3D

## Modern Interactive City Hubs placed on verified zero-overlap plots along Ocean Boulevard:
##  1. Skyline Spiral Parking Tower    (400, 7.75, 178) — 3-level helical drivable ramp to Rooftop
##  2. Pacific Coast Gas Station       ( 66, 7.32, 184) — drive-under fuel islands & pump trigger
##  3. Pacific Bites Drive-Thru        (333, 7.65, 183) — order intercom + pickup window lane
##  4. Apex Auto Service & Tuning Bay  (602, 7.06, 178) — drive-in 2-bay garage (wash/paint/exhaust)

const PARKING_ORIGIN := Vector3(400.0, 7.746, 178.0)
const GAS_ORIGIN := Vector3(66.0, 7.319, 184.0)
const DRIVETHRU_ORIGIN := Vector3(333.0, 7.652, 183.0)
const SERVICE_ORIGIN := Vector3(602.0, 7.059, 178.0)

const PARKING_INNER_R := 9.8
const PARKING_OUTER_R := 21.2
const PARKING_MID_R := 15.5
const PARKING_TRACK_W := 11.4
const PARKING_TURN_H := 4.6
const PARKING_TURNS := 3.0

var _drive_zones: Array[Dictionary] = []
var _beacons: Array[MeshInstance3D] = []
var _mats: Dictionary = {}
var _pulse_t: float = 0.0


func _ready() -> void:
	_init_materials()
	_build_gas_station()
	_build_drivethru()
	_build_parking_tower()
	_build_auto_service()


func _process(delta: float) -> void:
	if _beacons.is_empty():
		return
	_pulse_t += delta * 2.8
	var s := 1.0 + 0.09 * sin(_pulse_t)
	for b in _beacons:
		if b != null and is_instance_valid(b):
			b.scale = Vector3(s, 1.0, s)


func get_hub_count() -> int:
	return 4


func get_parking_rooftop_pos() -> Vector3:
	return PARKING_ORIGIN + Vector3(-14.5, PARKING_TURN_H * PARKING_TURNS + 0.35, -4.0)


func get_nearby_drive_zone(car_pos: Vector3) -> Dictionary:
	var best: Dictionary = {}
	var best_d := 1e9
	for z in _drive_zones:
		var p: Vector3 = z["pos"]
		var r: float = float(z["radius"])
		var d_xz := Vector2(car_pos.x - p.x, car_pos.z - p.z).length()
		if d_xz <= r and absf(car_pos.y - p.y) <= 4.5 and d_xz < best_d:
			best_d = d_xz
			best = z
	return best


func _init_materials() -> void:
	_mats["asphalt"] = _make_mat(Color(0.16, 0.17, 0.19), 0.90, 0.04)
	_mats["concrete"] = _make_mat(Color(0.74, 0.75, 0.77), 0.84, 0.05)
	_mats["concrete_dark"] = _make_mat(Color(0.42, 0.44, 0.48), 0.86, 0.08)
	_mats["steel"] = _make_mat(Color(0.20, 0.24, 0.30), 0.42, 0.65)
	_mats["glass"] = _make_mat(Color(0.22, 0.68, 0.84), 0.14, 0.35, Color(0.18, 0.64, 0.82), 0.55)
	_mats["white"] = _make_mat(Color(0.93, 0.94, 0.95), 0.72, 0.05)
	_mats["red_trim"] = _make_mat(Color(0.86, 0.18, 0.18), 0.45, 0.25)
	_mats["yellow_line"] = _make_mat(Color(0.96, 0.78, 0.20), 0.65, 0.05)
	_mats["neon_cyan"] = _make_mat(Color(0.22, 0.92, 1.0), 0.20, 0.0, Color(0.22, 0.92, 1.0), 2.2)
	_mats["neon_amber"] = _make_mat(Color(1.0, 0.68, 0.18), 0.20, 0.0, Color(1.0, 0.68, 0.18), 2.1)
	_mats["neon_coral"] = _make_mat(Color(1.0, 0.32, 0.46), 0.20, 0.0, Color(1.0, 0.32, 0.46), 2.3)
	_mats["neon_green"] = _make_mat(Color(0.26, 0.96, 0.64), 0.20, 0.0, Color(0.26, 0.96, 0.64), 2.0)


func _make_mat(col: Color, rough: float = 0.7, metal: float = 0.05, emit: Color = Color.BLACK, emit_e: float = 0.0, alpha: float = 1.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(col.r, col.g, col.b, alpha)
	m.roughness = rough
	m.metallic = metal
	if alpha < 0.99:
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	if emit_e > 0.01:
		m.emission_enabled = true
		m.emission = emit
		m.emission_energy_multiplier = emit_e
	return m


func _add_box(parent: Node3D, pos: Vector3, sz: Vector3, mat: Material, with_col: bool = true, basis_override: Basis = Basis.IDENTITY) -> MeshInstance3D:
	var xf := Transform3D(basis_override, pos)
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = sz
	mi.mesh = bm
	mi.transform = xf
	mi.set_surface_override_material(0, mat)
	parent.add_child(mi)
	if with_col:
		var sb := StaticBody3D.new()
		sb.transform = xf
		var cs := CollisionShape3D.new()
		var bs := BoxShape3D.new()
		bs.size = sz
		cs.shape = bs
		sb.add_child(cs)
		parent.add_child(sb)
	return mi


func _add_cyl(parent: Node3D, pos: Vector3, rad: float, h: float, mat: Material, with_col: bool = true, segs: int = 24) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = rad
	cm.bottom_radius = rad
	cm.height = h
	cm.radial_segments = segs
	mi.mesh = cm
	mi.position = pos
	mi.set_surface_override_material(0, mat)
	parent.add_child(mi)
	if with_col:
		var sb := StaticBody3D.new()
		sb.position = pos
		var cs := CollisionShape3D.new()
		var sh := CylinderShape3D.new()
		sh.radius = rad
		sh.height = h
		cs.shape = sh
		sb.add_child(cs)
		parent.add_child(sb)
	return mi


func _add_sign(parent: Node3D, pos: Vector3, text_str: String, col: Color, outline: Color, px_size: int = 58, rot_y: float = 0.0) -> void:
	var lbl := Label3D.new()
	lbl.text = text_str
	lbl.font_size = px_size
	lbl.modulate = col
	lbl.outline_modulate = outline
	lbl.outline_size = 8
	lbl.position = pos
	lbl.rotation.y = rot_y
	lbl.double_sided = true
	parent.add_child(lbl)


func _register_zone(zone_id: String, action: String, short_lbl: String, title: String, world_pos: Vector3, radius: float, ring_col: Color) -> void:
	_drive_zones.append({
		"id": zone_id,
		"action": action,
		"short_label": short_lbl,
		"title": title,
		"pos": world_pos,
		"radius": radius,
	})
	var ring := MeshInstance3D.new()
	var torus := TorusMesh.new()
	torus.inner_radius = minf(radius * 0.42, 3.2)
	torus.outer_radius = minf(radius * 0.48, 3.6)
	torus.rings = 24
	torus.ring_segments = 8
	ring.mesh = torus
	ring.position = world_pos + Vector3(0.0, 0.05, 0.0)
	ring.set_surface_override_material(0, _make_mat(ring_col, 0.25, 0.0, ring_col, 1.9, 0.88))
	add_child(ring)
	_beacons.append(ring)


# ==============================================================================
# 1. PACIFIC COAST GAS STATION (66, 7.32, 184)
# ==============================================================================
func _build_gas_station() -> void:
	var root := Node3D.new()
	root.name = "PacificCoastGasStation"
	root.position = GAS_ORIGIN
	add_child(root)

	# Paved apron flush with Ocean Blvd north edge (z_local +19.8 -> world 203.8)
	_add_box(root, Vector3(0.0, -0.25, 2.4), Vector3(31.0, 0.50, 35.0), _mats["asphalt"])

	# Canopy roof & neon teal/amber trim over drive-through fuel lanes
	_add_box(root, Vector3(0.0, 5.25, 1.0), Vector3(22.0, 0.55, 12.6), _mats["white"], false)
	_add_box(root, Vector3(0.0, 5.25, 7.34), Vector3(22.1, 0.22, 0.14), _mats["neon_cyan"], false)
	_add_box(root, Vector3(0.0, 4.98, 7.34), Vector3(22.1, 0.14, 0.14), _mats["neon_amber"], false)
	for lx in [-5.5, 0.0, 5.5]:
		_add_box(root, Vector3(lx, 4.94, 1.0), Vector3(2.8, 0.08, 8.6), _mats["neon_cyan"], false)

	# Four corner canopy columns outside driving aisles (clear lanes between x = -4.2 and +4.2)
	for sx in [-9.6, 9.6]:
		for sz in [-4.4, 6.4]:
			_add_box(root, Vector3(sx, 2.6, sz), Vector3(0.55, 5.2, 0.55), _mats["steel"])

	# Twin central fuel pump islands along N-S creating 3 wide drive-through pump bays
	for px in [-5.2, 5.2]:
		_add_box(root, Vector3(px, 0.12, 1.0), Vector3(1.2, 0.24, 7.8), _mats["concrete"])
		for pz in [-1.2, 3.2]:
			_add_box(root, Vector3(px, 1.15, pz), Vector3(0.75, 1.85, 0.65), _mats["white"])
			_add_box(root, Vector3(px, 1.55, pz), Vector3(0.80, 0.42, 0.38), _mats["neon_cyan"], false)
			_add_box(root, Vector3(px, 0.35, pz), Vector3(0.82, 0.35, 0.72), _mats["red_trim"], false)

	# Roadside neon fuel price totem & rear convenience market
	_add_box(root, Vector3(-13.2, 3.0, 14.0), Vector3(1.8, 6.0, 0.7), _mats["steel"])
	_add_sign(root, Vector3(-13.2, 4.6, 14.42), "PACIFIC FUEL\nPREM  2.09\nE85   1.59", Color(0.28, 0.96, 0.90), Color(0.04, 0.10, 0.16), 34)
	_add_box(root, Vector3(0.0, 2.3, -10.8), Vector3(18.5, 4.6, 7.4), _mats["concrete_dark"])
	_add_box(root, Vector3(0.0, 1.8, -7.05), Vector3(13.0, 2.4, 0.14), _mats["glass"], false)
	_add_sign(root, Vector3(0.0, 5.65, 7.55), "PACIFIC COAST FUEL · 24H", Color(1.0, 0.82, 0.30), Color(0.10, 0.08, 0.04), 62)

	_register_zone("gas_station", "refuel", "REFUEL", "Pacific Coast Gas Station", GAS_ORIGIN + Vector3(0.0, 0.0, 1.0), 10.5, Color(0.26, 0.94, 0.72))


# ==============================================================================
# 2. PACIFIC BITES DRIVE-THRU (333, 7.65, 183)
# ==============================================================================
func _build_drivethru() -> void:
	var root := Node3D.new()
	root.name = "PacificBitesDriveThru"
	root.position = DRIVETHRU_ORIGIN
	add_child(root)

	# Paved drive-thru pad seamlessly bridging Ocean Blvd at z_local +20.8 (world 203.8)
	_add_box(root, Vector3(0.0, -0.25, 0.4), Vector3(36.0, 0.50, 41.0), _mats["asphalt"])

	# Diner building positioned East of center so West drive-thru lane flows straight North -> loop East -> exit South
	_add_box(root, Vector3(5.6, 2.1, -1.8), Vector3(11.4, 4.2, 13.6), _mats["white"])
	_add_box(root, Vector3(5.6, 4.35, -1.8), Vector3(12.6, 0.45, 14.8), _mats["steel"], false)
	_add_box(root, Vector3(5.6, 4.30, 5.65), Vector3(12.7, 0.16, 0.14), _mats["neon_coral"], false)
	_add_box(root, Vector3(5.6, 4.10, 5.65), Vector3(12.7, 0.12, 0.14), _mats["neon_cyan"], false)

	# Drive-thru side (West wall at x_local = -0.1): overhanging pickup awning + glowing window
	_add_box(root, Vector3(-1.8, 3.45, -5.0), Vector3(3.4, 0.24, 5.2), _mats["red_trim"], false)
	_add_box(root, Vector3(-0.15, 1.9, -5.0), Vector3(0.18, 1.5, 2.8), _mats["glass"], false)
	_add_sign(root, Vector3(-0.35, 2.95, -5.0), "PICKUP WINDOW", Color(0.28, 0.96, 1.0), Color(0.08, 0.10, 0.14), 38, -PI * 0.5)

	# Illuminated Order Menu & Intercom kiosk beside West entry lane (x_local = -3.8, z_local = +5.2)
	_add_box(root, Vector3(-2.6, 1.65, 5.2), Vector3(0.65, 3.1, 2.4), _mats["steel"])
	_add_box(root, Vector3(-2.96, 1.85, 5.2), Vector3(0.10, 1.75, 2.1), _mats["neon_amber"], false)
	_add_sign(root, Vector3(-3.08, 2.3, 5.2), "PACIFIC BITES\nORDER HERE", Color(1.0, 0.96, 0.85), Color(0.12, 0.08, 0.04), 30, -PI * 0.5)

	# Painted yellow drive-thru lane dashes along West intake lane (x_local = -9.6) & North exit turn (z = -12.5)
	for dz in [-10.0, -4.0, 2.0, 8.0, 14.0]:
		_add_box(root, Vector3(-9.6, 0.02, dz), Vector3(0.22, 0.04, 2.4), _mats["yellow_line"], false)
	_add_sign(root, Vector3(5.6, 5.4, 5.8), "PACIFIC BITES DRIVE-THRU", Color(1.0, 0.42, 0.56), Color(0.12, 0.04, 0.08), 58)

	_register_zone("drivethru_order", "order", "ORDER", "Pacific Bites Drive-Thru", DRIVETHRU_ORIGIN + Vector3(-8.2, 0.0, 5.2), 6.8, Color(1.0, 0.68, 0.18))
	_register_zone("drivethru_pickup", "pickup", "PICKUP", "Pacific Bites Pickup Window", DRIVETHRU_ORIGIN + Vector3(-8.2, 0.0, -5.0), 6.8, Color(0.22, 0.94, 1.0))


# ==============================================================================
# 3. SKYLINE SPIRAL PARKING TOWER (400, 7.75, 178)
# ==============================================================================
func _build_parking_tower() -> void:
	var root := Node3D.new()
	root.name = "SkylineSpiralParkingTower"
	root.position = PARKING_ORIGIN
	add_child(root)

	# Ground-floor apron seamlessly bridging Ocean Blvd (world z=203.8 -> local z=+25.8)
	_add_box(root, Vector3(0.0, -0.30, 1.8), Vector3(47.0, 0.60, 48.0), _mats["asphalt"])

	# Central structural cylindrical core tower (r = 9.7m)
	var total_h := PARKING_TURN_H * PARKING_TURNS
	_add_cyl(root, Vector3(0.0, total_h * 0.5, 0.0), PARKING_INNER_R - 0.15, total_h, _mats["concrete_dark"], true, 32)
	_add_box(root, Vector3(0.0, total_h * 0.5, PARKING_INNER_R - 0.05), Vector3(3.4, total_h - 0.8, 0.35), _mats["glass"], false)

	# Entry Portal at South-East Intake Lane (x_local = +15.5, z_local = +19.5) leading directly into theta = 0 ramp start
	_add_box(root, Vector3(PARKING_MID_R - 5.1, 2.4, 19.5), Vector3(0.65, 4.8, 0.85), _mats["steel"])
	_add_box(root, Vector3(PARKING_MID_R + 5.1, 2.4, 19.5), Vector3(0.65, 4.8, 0.85), _mats["steel"])
	_add_box(root, Vector3(PARKING_MID_R, 4.95, 19.5), Vector3(11.0, 0.55, 0.95), _mats["steel"])
	_add_box(root, Vector3(PARKING_MID_R, 4.72, 20.02), Vector3(10.8, 0.18, 0.14), _mats["neon_cyan"], false)
	_add_sign(root, Vector3(PARKING_MID_R, 5.8, 19.8), "SKYLINE SPIRAL PARKING", Color(0.28, 0.96, 1.0), Color(0.04, 0.10, 0.16), 58)

	# Paint entry arrow stripes guiding right into the +X ramp lane
	for az in [4.0, 9.5, 15.0]:
		_add_box(root, Vector3(PARKING_MID_R, 0.02, az), Vector3(0.24, 0.04, 2.6), _mats["neon_cyan"], false)

	# Build 3 continuous circular turns (40 segments per turn = 120 overlapping smooth helical concrete slabs)
	const SEGS_PER_TURN := 40
	var total_segs := int(round(SEGS_PER_TURN * PARKING_TURNS))
	var d_theta := TAU / float(SEGS_PER_TURN)
	var slab_t := 0.58

	for i in range(total_segs):
		var frac0 := float(i) / float(total_segs)
		var frac1 := float(i + 1) / float(total_segs)
		var y0 := _helix_height(frac0, total_h)
		var y1 := _helix_height(frac1, total_h)
		var ang0 := -float(i) * d_theta
		var ang1 := -float(i + 1) * d_theta
		var p0 := Vector3(PARKING_MID_R * cos(ang0), y0, PARKING_MID_R * sin(ang0))
		var p1 := Vector3(PARKING_MID_R * cos(ang1), y1, PARKING_MID_R * sin(ang1))

		var seg_mid := (p0 + p1) * 0.5
		var ang_mid := (ang0 + ang1) * 0.5
		var tangent := (p1 - p0).normalized()
		var out_xz := Vector3(cos(ang_mid), 0.0, sin(ang_mid)).normalized()
		var up_vec := out_xz.cross(tangent).normalized()
		var ramp_basis := Basis(out_xz, up_vec, -tangent).orthonormalized()
		var seg_len := p0.distance_to(p1) + 0.85

		# Skip ground level outer/entry slab collision redundancy at very start seam; keep full overlapping top surface
		var slab_center := seg_mid - up_vec * (slab_t * 0.5)
		_add_box(root, slab_center, Vector3(PARKING_TRACK_W, slab_t, seg_len), _mats["concrete"], true, ramp_basis)

		# Solid outer safety parapet & luminous level guide strip
		var rail_pos := seg_mid + out_xz * (PARKING_TRACK_W * 0.5 - 0.25) + up_vec * 0.58
		_add_box(root, rail_pos, Vector3(0.46, 1.18, seg_len), _mats["concrete_dark"], true, ramp_basis)
		if i % 2 == 0:
			var glow_pos := seg_mid + out_xz * (PARKING_TRACK_W * 0.5 - 0.50) + up_vec * 0.82
			_add_box(root, glow_pos, Vector3(0.08, 0.14, seg_len * 0.65), _mats["neon_amber"], false, ramp_basis)

		# Exterior perimeter structural columns every 5 segments (skip SE ground-entry corridor!)
		if i < SEGS_PER_TURN and i % 5 == 0 and i != 0:
			if not (out_xz.x > 0.35 and out_xz.z > 0.20):
				var col_xz := out_xz * (PARKING_OUTER_R + 0.25)
				_add_box(root, Vector3(col_xz.x, total_h * 0.5, col_xz.z), Vector3(0.65, total_h, 0.65), _mats["steel"], true)

	# Rooftop Overlook Deck at y_local = total_h:
	# 1) Central circular disc covering core (r = PARKING_INNER_R + 0.35m)
	_add_cyl(root, Vector3(0.0, total_h - slab_t * 0.5, 0.0), PARKING_INNER_R + 0.45, slab_t, _mats["asphalt"], true, 32)
	# 2) Outer ring sectors from 0 counterclockwise around 305 deg (leaving a wide 55-deg throat in SE quadrant for Turn 3 emergence!)
	const ROOF_SECTORS := 34
	var roof_span := TAU - 0.96
	var r_step := roof_span / float(ROOF_SECTORS)
	for j in range(ROOF_SECTORS):
		var a0 := -float(j) * r_step
		var a1 := -float(j + 1) * r_step
		var am := (a0 + a1) * 0.5
		var rad_dir := Vector3(cos(am), 0.0, sin(am)).normalized()
		var tan_dir := Vector3(sin(am), 0.0, -cos(am)).normalized()
		var rf_basis := Basis(rad_dir, Vector3.UP, -tan_dir).orthonormalized()
		var sec_len := PARKING_MID_R * absf(r_step) + 0.95
		var sec_pos := rad_dir * PARKING_MID_R + Vector3(0.0, -slab_t * 0.5 + total_h, 0.0)
		_add_box(root, sec_pos, Vector3(PARKING_TRACK_W, slab_t, sec_len), _mats["asphalt"], true, rf_basis)

		# Rooftop outer parapet wall
		var p_pos := rad_dir * (PARKING_OUTER_R - 0.25) + Vector3(0.0, total_h + 0.60, 0.0)
		_add_box(root, p_pos, Vector3(0.48, 1.22, sec_len), _mats["concrete"], true, rf_basis)

		# Painted yellow rooftop parking bays along North & West overlook perimeter
		if j >= 6 and j <= 28 and j % 2 == 0:
			var stripe_pos := rad_dir * (PARKING_OUTER_R - 2.6) + Vector3(0.0, total_h + 0.03, 0.0)
			_add_box(root, stripe_pos, Vector3(3.6, 0.05, 0.16), _mats["yellow_line"], false, rf_basis)

	# Safety curb bordering ONLY the SE ramp throat cutout so the rooftop plaza remains wide open
	var throat_edge := 0.96
	var te_dir := Vector3(cos(throat_edge), 0.0, sin(throat_edge)).normalized()
	var te_tan := Vector3(-sin(throat_edge), 0.0, cos(throat_edge)).normalized()
	var te_basis := Basis(te_dir, Vector3.UP, te_tan).orthonormalized()
	_add_box(root, te_dir * PARKING_MID_R + Vector3(0.0, total_h + 0.45, 0.0), Vector3(PARKING_TRACK_W - 0.4, 0.90, 0.45), _mats["neon_cyan"], true, te_basis)
	for tk in range(5):
		var tka := throat_edge * (float(tk) + 0.5) / 5.0
		var k_dir := Vector3(cos(tka), 0.0, sin(tka)).normalized()
		var k_tan := Vector3(sin(tka), 0.0, -cos(tka)).normalized()
		var k_basis := Basis(k_dir, Vector3.UP, -k_tan).orthonormalized()
		_add_box(root, k_dir * PARKING_INNER_R + Vector3(0.0, total_h + 0.45, 0.0), Vector3(0.35, 0.90, 2.2), _mats["neon_cyan"], true, k_basis)

	_add_sign(root, Vector3(0.0, total_h + 3.2, -16.5), "SKYLINE ROOFTOP OVERLOOK", Color(0.28, 0.96, 1.0), Color(0.04, 0.10, 0.16), 54)
	_register_zone("parking_rooftop", "parking", "PARK", "Skyline Rooftop Overlook", get_parking_rooftop_pos(), 7.5, Color(0.28, 0.90, 1.0))


func _helix_height(frac: float, total_h: float) -> float:
	# Smooth ease-in/ease-out slope at bottom (0..0.04) and top (0.96..1.0) so wheel transitions never bump
	var f := clampf(frac, 0.0, 1.0)
	var edge := 0.035
	if f < edge:
		var u := f / edge
		return total_h * (edge * 0.5 * u * u)
	elif f > 1.0 - edge:
		var u := (1.0 - f) / edge
		return total_h * (1.0 - edge * 0.5 * u * u)
	return total_h * f


# ==============================================================================
# 4. APEX AUTO SERVICE & TUNING BAY (602, 7.06, 178)
# ==============================================================================
func _build_auto_service() -> void:
	var root := Node3D.new()
	root.name = "ApexAutoServiceBay"
	root.position = SERVICE_ORIGIN
	add_child(root)

	# Forecourt & interior concrete floor flush with Ocean Blvd edge (world z = 203.8 -> local z = +25.8)
	_add_box(root, Vector3(0.0, -0.25, 2.8), Vector3(31.0, 0.50, 41.0), _mats["concrete_dark"])

	# Drive-in garage shell (24m wide x 16m deep centered around z_local = -3.0, twin wide open 7.4m south doors!)
	_add_box(root, Vector3(-11.7, 2.6, -3.0), Vector3(0.6, 5.2, 16.0), _mats["concrete"])
	_add_box(root, Vector3(11.7, 2.6, -3.0), Vector3(0.6, 5.2, 16.0), _mats["concrete"])
	_add_box(root, Vector3(0.0, 2.6, -10.7), Vector3(24.0, 5.2, 0.6), _mats["concrete"])
	_add_box(root, Vector3(0.0, 5.35, -3.0), Vector3(24.8, 0.45, 16.8), _mats["steel"])

	# Front facade piers leaving two 7.4m wide x 4.4m tall open bays at x = -6.0 & x = +6.0
	_add_box(root, Vector3(-10.8, 2.4, 4.9), Vector3(1.8, 4.8, 0.6), _mats["steel"])
	_add_box(root, Vector3(0.0, 2.4, 4.9), Vector3(2.2, 4.8, 0.6), _mats["steel"])
	_add_box(root, Vector3(10.8, 2.4, 4.9), Vector3(1.8, 4.8, 0.6), _mats["steel"])
	_add_box(root, Vector3(0.0, 4.85, 4.9), Vector3(24.0, 0.9, 0.7), _mats["steel"])
	_add_box(root, Vector3(0.0, 4.42, 5.28), Vector3(24.1, 0.16, 0.14), _mats["neon_coral"], false)
	_add_box(root, Vector3(0.0, 5.28, 5.28), Vector3(24.1, 0.12, 0.14), _mats["neon_cyan"], false)

	# Interior LED bay strips + hydraulic lift posts & red tool chests along side piers (clear drive-in centers!)
	for bx in [-6.0, 6.0]:
		_add_box(root, Vector3(bx, 5.05, -2.5), Vector3(1.8, 0.08, 10.5), _mats["neon_cyan"], false)
		_add_box(root, Vector3(bx, 0.02, 4.0), Vector3(0.24, 0.04, 13.0), _mats["yellow_line"], false)
	for px in [-9.6, -1.6, 1.6, 9.6]:
		_add_box(root, Vector3(px, 1.6, -2.8), Vector3(0.45, 3.2, 0.45), _mats["red_trim"])
	_add_box(root, Vector3(-9.8, 0.65, -8.5), Vector3(2.4, 1.3, 0.9), _mats["red_trim"])
	_add_box(root, Vector3(9.8, 0.65, -8.5), Vector3(2.4, 1.3, 0.9), _mats["red_trim"])

	_add_sign(root, Vector3(0.0, 6.1, 5.4), "APEX AUTO SERVICE · WASH · PAINT · TUNE", Color(0.28, 0.96, 1.0), Color(0.10, 0.04, 0.08), 52)
	_register_zone("auto_service", "service", "SERVICE", "Apex Auto Service & Tuning Bay", SERVICE_ORIGIN + Vector3(0.0, 0.0, -1.5), 10.5, Color(1.0, 0.36, 0.48))
