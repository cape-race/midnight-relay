class_name PacificBayWorld
extends Node3D

## Controller for Pacific Bay Coast (San Francisco / LA coastal hybrid):
## - Loads pacific_bay.glb + shared Nearest retro textures & custom shaders
## - Loads RoadNetwork graph, places RetroCar on Ocean Blvd, spawns live
##   stacked Red/Amber/Green traffic signals, rotates Lighthouse beam, and
##   drives 20 AI traffic cars.

const GLB_PATH := "res://assets/models/pacific_bay/pacific_bay.glb"
const GRAPH_PATH := "res://data/pacific_bay/road_graph.json"
const TEX_PB_ROOT := "res://assets/textures/pacific_bay/"
const TEX_SJ_ROOT := "res://assets/textures/st_johns/"
const SIGNAL_CYCLE_SECONDS := 24.0

const RoadNetworkScript = preload("res://scripts/world/road_network.gd")
const TrafficManagerScript = preload("res://scripts/world/traffic_manager.gd")
const MissionManagerScript = preload("res://scripts/drives/mission_manager.gd")
const AddonManagerScript = preload("res://scripts/systems/addon_manager.gd")
const WorldAddonSpawnerScript = preload("res://scripts/world/world_addon_spawner.gd")
const PacificCityHubsScript = preload("res://scripts/world/pacific_city_hubs.gd")

@onready var GameState: Variant = get_node_or_null("/root/GameState")
@onready var car: Node3D = get_node_or_null("../RetroCar")

var road_network: RoadNetwork = null
var traffic_manager: TrafficManager = null
var mission_manager: MissionManager = null
var addon_manager: AddonManager = null
var world_spawner: Node3D = null
var city_hubs: Node3D = null

var shared_mats: Dictionary = {}
var window_mats: Array[StandardMaterial3D] = []
var road_shader_mats: Array[ShaderMaterial] = []
var ocean_mat: ShaderMaterial = null

var signal_mat_slots: Dictionary = {}
var signal_lens_mesh: SphereMesh
var signal_beacons_parent: Node3D
var lighthouse_pivot: Node3D
var lighthouse_spot: SpotLight3D


func _ready() -> void:
	_build_materials()
	_load_road_network()
	_load_world_glb()
	_apply_spawn_transform()
	_build_traffic_signals()
	_build_lighthouse_beacon()
	_spawn_traffic()
	_connect_environment_signals()
	_update_environment_materials()


func _build_materials() -> void:
	shared_mats.clear()
	window_mats.clear()
	road_shader_mats.clear()

	# Terrain & Environment textured surfaces (Nearest retro crispness)
	_add_textured("Mat_PB_Sand", TEX_PB_ROOT + "tex_pb_sand.png", 0.94)
	_add_textured("Mat_PB_GrassHill", TEX_PB_ROOT + "tex_pb_grass_hill.png", 0.94)
	_add_textured("Mat_PB_UrbanPlaza", TEX_SJ_ROOT + "tex_urban_ground.png", 0.92)
	_add_textured("Mat_PB_Sidewalk", TEX_PB_ROOT + "tex_pb_sidewalk.png", 0.88)
	_add_textured("Mat_PB_Parking", TEX_PB_ROOT + "tex_pb_parking.png", 0.86)
	_add_textured("Mat_PB_BridgeRed", TEX_PB_ROOT + "tex_pb_bridge_red.png", 0.56)
	_add_textured("Mat_PB_Lighthouse", TEX_PB_ROOT + "tex_pb_lighthouse.png", 0.72)
	_add_textured("Mat_PB_PierWood", TEX_PB_ROOT + "tex_pb_pier_wood.png", 0.90)
	_add_textured("Mat_PB_PalmBark", TEX_PB_ROOT + "tex_pb_palm_bark.png", 0.92)
	_add_textured("Mat_PB_PalmLeaf", TEX_PB_ROOT + "tex_pb_palm_leaf.png", 0.82, "", true)
	_add_textured("Mat_PB_RoofSlate", TEX_SJ_ROOT + "tex_roof_slate.png", 0.88)
	_add_textured("Mat_PB_Awning", TEX_SJ_ROOT + "tex_awning.png", 0.78, "", true)
	_add_textured("Mat_PB_StopSign", TEX_SJ_ROOT + "tex_stop_sign.png", 0.65, "", true)

	var tlight := _add_textured("Mat_PB_TrafficLight", TEX_SJ_ROOT + "tex_traffic_light.png", 0.55)
	tlight.emission_enabled = true
	tlight.emission_texture = tlight.albedo_texture
	tlight.emission_energy_multiplier = 0.85

	# Neon billboards + illuminated skyscrapers + Painted Ladies
	_add_window("Mat_PB_DowntownGlass", "tex_pb_downtown_glass.png", "tex_pb_downtown_glass_emit.png", 0.34, 0.25)
	_add_window("Mat_PB_ArtDeco", "tex_pb_artdeco.png", "tex_pb_artdeco_emit.png", 0.78, 0.0)
	_add_window("Mat_PB_NeonShop", "tex_pb_neon_shop.png", "tex_pb_neon_shop_emit.png", 0.80, 0.0)
	_add_window("Mat_PB_VictorianCoral", "tex_pb_victorian_coral.png", "tex_pb_victorian_coral_emit.png", 0.82, 0.0)
	_add_window("Mat_PB_VictorianTeal", "tex_pb_victorian_teal.png", "tex_pb_victorian_teal_emit.png", 0.82, 0.0)
	_add_window("Mat_PB_VictorianYellow", "tex_pb_victorian_yellow.png", "tex_pb_victorian_yellow_emit.png", 0.82, 0.0)
	_add_window("Mat_PB_VictorianCream", "tex_pb_victorian_cream.png", "tex_pb_victorian_cream_emit.png", 0.82, 0.0)
	_add_window("Mat_PB_VictorianLavender", "tex_pb_victorian_lavender.png", "tex_pb_victorian_lavender_emit.png", 0.82, 0.0)
	_add_window("Mat_PB_Billboard1", "tex_pb_billboard_1.png", "tex_pb_billboard_1_emit.png", 0.52, 0.0, true)
	_add_window("Mat_PB_Billboard2", "tex_pb_billboard_2.png", "tex_pb_billboard_2_emit.png", 0.52, 0.0, true)

	_add_flat("Mat_PB_PineFoliage", Color(0.12, 0.30, 0.15), 0.90, true)
	_add_flat("Mat_PB_WoodTrim", Color(0.90, 0.87, 0.82), 0.80)
	_add_flat("Mat_PB_CarCrimson", Color(0.74, 0.18, 0.18), 0.42)
	_add_flat("Mat_PB_CarTeal", Color(0.16, 0.56, 0.60), 0.42)
	_add_flat("Mat_PB_CarCream", Color(0.88, 0.85, 0.76), 0.42)
	_add_flat("Mat_PB_CarNavy", Color(0.16, 0.24, 0.44), 0.42)

	var lamp := _add_flat("Mat_PB_LampGlow", Color(1.0, 0.82, 0.46), 0.35)
	lamp.emission_enabled = true
	lamp.emission = Color(1.0, 0.80, 0.40)
	lamp.emission_energy_multiplier = 1.8

	# Shader-driven roads with painted edge + centerline + 4-lane dashed markings!
	var road_shader := load("res://assets/shaders/asphalt_road.gdshader") as Shader
	if road_shader != null:
		shared_mats["Mat_PB_Asphalt4L"] = _make_road_shader_mat(road_shader, 4.0, 1.0, 2)
		shared_mats["Mat_PB_Asphalt2L"] = _make_road_shader_mat(road_shader, 2.0, 1.0, 1)
		shared_mats["Mat_PB_AsphaltPad"] = _make_road_shader_mat(road_shader, 2.0, 0.0, 3)

	var ocean_shader := load("res://assets/shaders/ocean_water.gdshader") as Shader
	if ocean_shader != null:
		ocean_mat = ShaderMaterial.new()
		ocean_mat.shader = ocean_shader
		shared_mats["Mat_PB_Ocean"] = ocean_mat


func _make_road_shader_mat(shader: Shader, lanes: float, markings: float, priority: int) -> ShaderMaterial:
	var sm := ShaderMaterial.new()
	sm.shader = shader
	sm.render_priority = priority
	sm.set_shader_parameter("lane_count", lanes)
	sm.set_shader_parameter("markings_enabled", markings)
	sm.set_shader_parameter("wetness", 0.0)
	road_shader_mats.append(sm)
	return sm


func _add_textured(mat_name: String, tex_path: String, rough: float, emit_path: String = "", double_sided: bool = false) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.resource_name = mat_name
	m.roughness = rough
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
	if double_sided:
		m.cull_mode = BaseMaterial3D.CULL_DISABLED
	if ResourceLoader.exists(tex_path):
		m.albedo_texture = load(tex_path) as Texture2D
	if emit_path != "" and ResourceLoader.exists(emit_path):
		m.emission_enabled = true
		m.emission_texture = load(emit_path) as Texture2D
	shared_mats[mat_name] = m
	return m


func _add_window(mat_name: String, tex_file: String, emit_file: String, rough: float, metallic: float, double_sided: bool = false) -> void:
	var m := _add_textured(mat_name, TEX_PB_ROOT + tex_file, rough, TEX_PB_ROOT + emit_file, double_sided)
	m.metallic = metallic
	window_mats.append(m)


func _add_flat(mat_name: String, col: Color, rough: float, double_sided: bool = false) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.resource_name = mat_name
	m.albedo_color = col
	m.roughness = rough
	if double_sided:
		m.cull_mode = BaseMaterial3D.CULL_DISABLED
	shared_mats[mat_name] = m
	return m


func _load_road_network() -> void:
	road_network = RoadNetworkScript.new()
	road_network.load_from_json(GRAPH_PATH)


func _load_world_glb() -> void:
	if not ResourceLoader.exists(GLB_PATH):
		push_warning("PacificBayWorld: missing GLB %s" % GLB_PATH)
		return
	var packed := load(GLB_PATH) as PackedScene
	if packed == null:
		return
	var inst := packed.instantiate()
	inst.name = "PacificBayGeometry"
	add_child(inst)
	_apply_shared_materials(inst)


func _apply_shared_materials(node: Node) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var src_mat := mi.mesh.surface_get_material(s)
				if src_mat == null:
					continue
				var cname := src_mat.resource_name.strip_edges()
				if cname == "" and mi.mesh.has_method("surface_get_name"):
					cname = str(mi.mesh.call("surface_get_name", s)).strip_edges()
				var dot_idx := cname.find(".")
				if dot_idx > 0:
					cname = cname.substr(0, dot_idx).strip_edges()
				if shared_mats.has(cname):
					mi.set_surface_override_material(s, shared_mats[cname])
	for child in node.get_children():
		_apply_shared_materials(child)


func _apply_spawn_transform() -> void:
	if road_network == null or road_network.spawn_info.is_empty() or car == null:
		return
	var p: Array = road_network.spawn_info.get("pos", [-60.0, 7.799, 214.8])
	var yaw := float(road_network.spawn_info.get("yaw_rad", PI * 0.5))
	var xf := Transform3D(Basis(Vector3.UP, yaw), Vector3(float(p[0]), float(p[1]), float(p[2])))
	car.global_transform = xf
	for prop in car.get_property_list():
		if StringName(prop.get("name", "")) == &"spawn_transform":
			car.set(&"spawn_transform", xf)
			break


func _build_traffic_signals() -> void:
	signal_mat_slots.clear()
	for axis in ["ns", "ew"]:
		signal_mat_slots["%s_red" % axis] = _make_sig_mat("Sig_%s_R" % axis, Color(1.0, 0.08, 0.04))
		signal_mat_slots["%s_amber" % axis] = _make_sig_mat("Sig_%s_A" % axis, Color(1.0, 0.50, 0.05))
		signal_mat_slots["%s_green" % axis] = _make_sig_mat("Sig_%s_G" % axis, Color(0.08, 1.0, 0.24))

	signal_lens_mesh = SphereMesh.new()
	signal_lens_mesh.radius = 0.14
	signal_lens_mesh.height = 0.28
	signal_lens_mesh.radial_segments = 8
	signal_lens_mesh.rings = 4

	signal_beacons_parent = Node3D.new()
	signal_beacons_parent.name = "SignalBeacons"
	add_child(signal_beacons_parent)

	if road_network == null:
		return
	var offsets := {"red": 0.28, "amber": 0.0, "green": -0.28}
	for i in range(road_network.signals.size()):
		var sd: Dictionary = road_network.signals[i]
		var p: Array = sd.get("pos", [0, 0, 0])
		var yaw := float(sd.get("yaw_rad", 0.0))
		var axis := "ns" if absf(cos(yaw)) >= 0.7071 else "ew"

		var beacon := Node3D.new()
		beacon.name = "Signal_%d" % i
		beacon.position = Vector3(float(p[0]), float(p[1]), float(p[2]))
		beacon.rotation.y = yaw
		for phase in ["red", "amber", "green"]:
			var lens := MeshInstance3D.new()
			lens.mesh = signal_lens_mesh
			lens.position = Vector3(0.0, float(offsets[phase]), 0.0)
			lens.set_surface_override_material(0, signal_mat_slots["%s_%s" % [axis, phase]])
			beacon.add_child(lens)
		signal_beacons_parent.add_child(beacon)


func _make_sig_mat(mat_name: String, col: Color) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.resource_name = mat_name
	m.albedo_color = col
	m.emission_enabled = true
	m.emission = col
	m.emission_energy_multiplier = 0.04
	m.set_meta("active_color", col)
	m.set_meta("dim_color", col * 0.16)
	return m


func _build_lighthouse_beacon() -> void:
	if road_network == null or road_network.lighthouse_info.is_empty():
		return
	var lp: Array = road_network.lighthouse_info.get("pos", [982.0, 75.0, -1018.0])
	lighthouse_pivot = Node3D.new()
	lighthouse_pivot.name = "LighthousePivot"
	lighthouse_pivot.position = Vector3(float(lp[0]), float(lp[1]), float(lp[2]))
	add_child(lighthouse_pivot)

	# Rotating warm volumetric-style translucent beam cone
	var cone_mesh := CylinderMesh.new()
	cone_mesh.top_radius = 12.0
	cone_mesh.bottom_radius = 0.45
	cone_mesh.height = 140.0
	cone_mesh.radial_segments = 12
	cone_mesh.cap_top = false
	cone_mesh.cap_bottom = false

	var cone_mat := StandardMaterial3D.new()
	cone_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	cone_mat.albedo_color = Color(1.0, 0.88, 0.48, 0.16)
	cone_mat.emission_enabled = true
	cone_mat.emission = Color(1.0, 0.86, 0.46)
	cone_mat.emission_energy_multiplier = 1.6
	cone_mat.cull_mode = BaseMaterial3D.CULL_DISABLED

	var beam := MeshInstance3D.new()
	beam.mesh = cone_mesh
	beam.rotation.x = PI * 0.5
	beam.position = Vector3(0.0, -1.5, 70.0)
	beam.set_surface_override_material(0, cone_mat)
	lighthouse_pivot.add_child(beam)

	lighthouse_spot = SpotLight3D.new()
	lighthouse_spot.light_color = Color(1.0, 0.88, 0.52)
	lighthouse_spot.light_energy = 7.5
	lighthouse_spot.spot_range = 240.0
	lighthouse_spot.spot_angle = 26.0
	lighthouse_spot.shadow_enabled = false
	lighthouse_spot.rotation.y = PI
	lighthouse_pivot.add_child(lighthouse_spot)


func _spawn_traffic() -> void:
	if road_network == null:
		return
	traffic_manager = TrafficManagerScript.new()
	traffic_manager.name = "TrafficManager"
	add_child(traffic_manager)
	traffic_manager.initialize(road_network, car, self)

	mission_manager = MissionManagerScript.new()
	mission_manager.name = "MissionManager"
	add_child(mission_manager)
	mission_manager.initialize(road_network, car, self)

	addon_manager = AddonManagerScript.new()
	addon_manager.name = "AddonManager"
	add_child(addon_manager)
	addon_manager.initialize(mission_manager)

	world_spawner = WorldAddonSpawnerScript.new() as Node3D
	world_spawner.name = "WorldAddonSpawner"
	add_child(world_spawner)
	world_spawner.call("initialize", addon_manager)

	city_hubs = PacificCityHubsScript.new() as Node3D
	city_hubs.name = "PacificCityHubs"
	add_child(city_hubs)


func _connect_environment_signals() -> void:
	if GameState == null:
		return
	if not GameState.environment_changed.is_connected(_update_environment_materials):
		GameState.environment_changed.connect(_update_environment_materials)
	if not GameState.settings_changed.is_connected(_update_environment_materials):
		GameState.settings_changed.connect(_update_environment_materials)


func _update_environment_materials() -> void:
	var tod: String = GameState.session.time_of_day if GameState != null else "golden_hour"
	var wx: String = GameState.session.weather if GameState != null else "clear"

	var win_energy := 0.25
	match tod:
		"morning":
			win_energy = 0.08
		"golden_hour":
			win_energy = 0.52
		"dawn_530":
			win_energy = 0.85
		"twilight":
			win_energy = 1.05
		"midnight_3am":
			win_energy = 1.35

	for wm in window_mats:
		wm.emission_energy_multiplier = win_energy

	var wet := 0.0
	match wx:
		"light_rain":
			wet = 0.85
		"foggy_gale":
			wet = 0.45
		"coastal_mist":
			wet = 0.16
		_:
			wet = 0.0
	for rm in road_shader_mats:
		rm.set_shader_parameter("wetness", wet)

	if lighthouse_pivot != null:
		lighthouse_pivot.visible = (tod != "morning" or wx != "clear")


func _process(delta: float) -> void:
	_update_signal_cycle()
	if lighthouse_pivot != null:
		lighthouse_pivot.rotation.y += 0.55 * delta


func _update_signal_cycle() -> void:
	var cycle := fmod(float(Time.get_ticks_msec()) / 1000.0, SIGNAL_CYCLE_SECONDS)
	var ns_active := "green"
	var ew_active := "red"
	if cycle < 10.0:
		ns_active = "green"
		ew_active = "red"
	elif cycle < 12.0:
		ns_active = "amber"
		ew_active = "red"
	elif cycle < 22.0:
		ns_active = "red"
		ew_active = "green"
	else:
		ns_active = "red"
		ew_active = "amber"

	for phase in ["red", "amber", "green"]:
		_set_lens_lit(signal_mat_slots.get("ns_%s" % phase), phase == ns_active)
		_set_lens_lit(signal_mat_slots.get("ew_%s" % phase), phase == ew_active)


func _set_lens_lit(mat: StandardMaterial3D, is_lit: bool) -> void:
	if mat == null:
		return
	var ac: Color = mat.get_meta("active_color", Color.WHITE)
	var dc: Color = mat.get_meta("dim_color", Color(0.1, 0.1, 0.1))
	mat.albedo_color = ac if is_lit else dc
	mat.emission_energy_multiplier = 2.4 if is_lit else 0.02


## Returns true if intersection node has a traffic signal currently RED for direction `fwd_xz`.
func is_signal_red_for_dir(node_id: int, fwd_xz: Vector3) -> bool:
	if road_network == null or not road_network.nodes.has(node_id):
		return false
	var nd: Dictionary = road_network.nodes[node_id]
	if not bool(nd.get("has_signal", false)):
		return false
	var cycle := fmod(float(Time.get_ticks_msec()) / 1000.0, SIGNAL_CYCLE_SECONDS)
	var ns_green := (cycle < 10.0)
	var ew_green := (cycle >= 12.0 and cycle < 22.0)
	var is_ns := absf(fwd_xz.z) >= absf(fwd_xz.x)
	return not (ns_green if is_ns else ew_green)


func is_signal_red_at(pos: Vector3, fwd_xz: Vector3) -> bool:
	return get_signal_state_at(pos, fwd_xz) == "RED"


func get_signal_state_at(pos: Vector3, fwd_xz: Vector3) -> String:
	if road_network == null:
		return "CLEAR"
	var flat_f := Vector3(fwd_xz.x, 0.0, fwd_xz.z).normalized()
	if flat_f.length_squared() < 1e-6:
		return "CLEAR"
	var cycle := fmod(float(Time.get_ticks_msec()) / 1000.0, SIGNAL_CYCLE_SECONDS)
	var is_ns := absf(flat_f.z) >= absf(flat_f.x)
	for nid_val in road_network.nodes.keys():
		var nd: Dictionary = road_network.nodes[nid_val]
		if not bool(nd.get("has_signal", false)):
			continue
		var np: Vector3 = nd["pos"]
		var to_node := np - pos
		var d := Vector2(to_node.x, to_node.z).length()
		if d > 8.0 and d < 26.0:
			var flat_to := Vector3(to_node.x, 0.0, to_node.z).normalized()
			if flat_to.dot(flat_f) > 0.78:
				if is_ns:
					if cycle < 10.0:
						return "GREEN"
					elif cycle < 12.0:
						return "AMBER"
					return "RED"
				else:
					if cycle >= 12.0 and cycle < 22.0:
						return "GREEN"
					elif cycle >= 22.0:
						return "AMBER"
					return "RED"
	return "CLEAR"


func get_road_network() -> RoadNetwork:
	return road_network


func get_traffic_manager() -> TrafficManager:
	return traffic_manager


func get_mission_manager() -> MissionManager:
	return mission_manager


func get_addon_manager() -> AddonManager:
	return addon_manager


func get_world_spawner() -> Node3D:
	return world_spawner


func get_city_hubs() -> Node3D:
	return city_hubs


func get_area_name_at(pos: Vector3) -> String:
	if road_network == null:
		return "Pacific Bay Coast"
	# Prioritize scenic landmark zones within 70m, else current street name!
	for lm in road_network.landmarks:
		var lp: Array = lm.get("park_pos", [0, 0, 0])
		if Vector2(pos.x - float(lp[0]), pos.z - float(lp[2])).length() < 65.0:
			return str(lm.get("name", "Pacific Bay"))
	var nearest := road_network.sample_nearest(pos)
	if not nearest.is_empty():
		return str(nearest.get("name", "Pacific Bay Coast"))
	return "Pacific Bay Coast"
