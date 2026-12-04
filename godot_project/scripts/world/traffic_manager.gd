class_name TrafficManager
extends Node3D

## Spawns and drives lightweight stylized AI traffic cars along Pacific Bay's
## RoadNetwork, obeying red traffic signals and queuing safely behind other cars.

const CAR_COUNT := 20
const MAX_ACTIVE_RANGE := 750.0
const MIN_SPAWN_CLEARANCE := 36.0
const LANE_LOOKAHEAD := 8.0

const FLEET_GLB_PATH := "res://assets/models/traffic_fleet.glb"

const PAINT_PALETTE := [
	Color(0.80, 0.20, 0.18),
	Color(0.14, 0.54, 0.62),
	Color(0.90, 0.74, 0.24),
	Color(0.22, 0.34, 0.60),
	Color(0.86, 0.84, 0.78),
	Color(0.24, 0.56, 0.36),
	Color(0.68, 0.32, 0.44),
	Color(0.32, 0.44, 0.52),
]


class TrafficAgent:
	var root: Node3D
	var mesh_node: MeshInstance3D
	var tail_surface: int = -1
	var tail_lights: Array[MeshInstance3D] = []
	var seg: RoadNetwork.RoadSegment
	var forward: bool = true
	var lane_pref: int = 0
	var dist_s: float = 0.0
	var speed_mps: float = 11.0
	var base_speed_mps: float = 11.5
	var braking: bool = false
	var world_pos: Vector3 = Vector3.ZERO
	var world_fwd: Vector3 = Vector3.FORWARD


var road_network: RoadNetwork = null
var player_car: Node3D = null
var world_controller: Node = null

var _agents: Array[TrafficAgent] = []
var _rng := RandomNumberGenerator.new()
var _fleet_meshes: Array[Mesh] = []
var _wheel_mesh: CylinderMesh
var _cabin_mat: StandardMaterial3D
var _wheel_mat: StandardMaterial3D
var _head_mat: StandardMaterial3D
var _tail_mat: StandardMaterial3D
var _brake_tail_mat: StandardMaterial3D
var _paint_mats: Array[StandardMaterial3D] = []


func initialize(network: RoadNetwork, player: Node3D, controller: Node) -> void:
	road_network = network
	player_car = player
	world_controller = controller
	_rng.seed = 20261203

	_build_shared_car_meshes()
	_spawn_initial_cars()


func _build_shared_car_meshes() -> void:
	_paint_mats.clear()
	for idx in range(PAINT_PALETTE.size()):
		var pm := StandardMaterial3D.new()
		pm.albedo_color = PAINT_PALETTE[idx]
		pm.roughness = 0.24
		pm.metallic = 0.36
		_paint_mats.append(pm)

	_cabin_mat = StandardMaterial3D.new()
	_cabin_mat.albedo_color = Color(0.11, 0.14, 0.19)
	_cabin_mat.roughness = 0.22

	_wheel_mat = StandardMaterial3D.new()
	_wheel_mat.albedo_color = Color(0.08, 0.08, 0.09)
	_wheel_mat.roughness = 0.88

	_head_mat = StandardMaterial3D.new()
	_head_mat.albedo_color = Color(1.0, 0.94, 0.78)
	_head_mat.emission_enabled = true
	_head_mat.emission = Color(1.0, 0.92, 0.72)
	_head_mat.emission_energy_multiplier = 1.6

	_tail_mat = StandardMaterial3D.new()
	_tail_mat.albedo_color = Color(0.68, 0.09, 0.07)
	_tail_mat.emission_enabled = true
	_tail_mat.emission = Color(0.75, 0.08, 0.06)
	_tail_mat.emission_energy_multiplier = 0.65

	_brake_tail_mat = StandardMaterial3D.new()
	_brake_tail_mat.albedo_color = Color(1.0, 0.18, 0.12)
	_brake_tail_mat.emission_enabled = true
	_brake_tail_mat.emission = Color(1.0, 0.14, 0.10)
	_brake_tail_mat.emission_energy_multiplier = 3.2

	_wheel_mesh = CylinderMesh.new()
	_wheel_mesh.top_radius = 0.31
	_wheel_mesh.bottom_radius = 0.31
	_wheel_mesh.height = 0.22
	_wheel_mesh.radial_segments = 10

	_fleet_meshes.clear()
	if ResourceLoader.exists(FLEET_GLB_PATH):
		var packed: PackedScene = load(FLEET_GLB_PATH) as PackedScene
		if packed != null:
			var inst := packed.instantiate()
			for n_name in ["TrafficSedan", "TrafficCoupe", "TrafficHatch", "TrafficSUV"]:
				var mi := inst.find_child(n_name, true, false) as MeshInstance3D
				if mi != null and mi.mesh != null:
					_fleet_meshes.append(mi.mesh)
			if _fleet_meshes.is_empty():
				_collect_meshes(inst, _fleet_meshes)
			inst.queue_free()


func _collect_meshes(node: Node, out: Array[Mesh]) -> void:
	if node is MeshInstance3D and (node as MeshInstance3D).mesh != null:
		out.append((node as MeshInstance3D).mesh)
	for c in node.get_children():
		_collect_meshes(c, out)


func _create_car_visual(variant: int, agent: TrafficAgent) -> Node3D:
	var root_n := Node3D.new()
	root_n.name = "TrafficCar_%d" % _agents.size()
	var paint_mat: StandardMaterial3D = _paint_mats[variant % _paint_mats.size()]

	if not _fleet_meshes.is_empty():
		var car_mi := MeshInstance3D.new()
		car_mi.mesh = _fleet_meshes[variant % _fleet_meshes.size()]
		car_mi.layers = 1
		var scount: int = car_mi.mesh.get_surface_count()
		for s in range(scount):
			var smat := car_mi.mesh.surface_get_material(s)
			var rname: String = smat.resource_name if smat != null else ""
			if rname.contains("Paint") or s == 0:
				car_mi.set_surface_override_material(s, paint_mat)
			elif rname.contains("Taillight") or s == 6:
				agent.tail_surface = s
				car_mi.set_surface_override_material(s, _tail_mat)
		agent.mesh_node = car_mi
		root_n.add_child(car_mi)
		return root_n

	var chassis := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3(1.76, 0.62, 4.10)
	chassis.mesh = box
	chassis.position = Vector3(0.0, 0.56, 0.0)
	chassis.set_surface_override_material(0, paint_mat)
	root_n.add_child(chassis)

	var cabin := MeshInstance3D.new()
	var cab_box := BoxMesh.new()
	cab_box.size = Vector3(1.48, 0.48, 1.95)
	cabin.mesh = cab_box
	cabin.position = Vector3(0.0, 1.08, -0.15)
	cabin.set_surface_override_material(0, _cabin_mat)
	root_n.add_child(cabin)

	for wx in [-0.80, 0.80]:
		for wz in [-1.22, 1.22]:
			var w := MeshInstance3D.new()
			w.mesh = _wheel_mesh
			w.rotation.z = PI * 0.5
			w.position = Vector3(wx, 0.31, wz)
			w.set_surface_override_material(0, _wheel_mat)
			root_n.add_child(w)

	for lx in [-0.58, 0.58]:
		var hl := MeshInstance3D.new()
		var lm := BoxMesh.new()
		lm.size = Vector3(0.32, 0.14, 0.06)
		hl.mesh = lm
		hl.position = Vector3(lx, 0.58, 2.05)
		hl.set_surface_override_material(0, _head_mat)
		root_n.add_child(hl)

		var tl := MeshInstance3D.new()
		tl.mesh = lm
		tl.position = Vector3(lx, 0.62, -2.05)
		tl.set_surface_override_material(0, _tail_mat)
		agent.tail_lights.append(tl)
		root_n.add_child(tl)

	return root_n


func _spawn_initial_cars() -> void:
	if road_network == null or road_network.segments.is_empty():
		return
	var seg_ids := road_network.segments.keys()
	var ppos := player_car.global_position if player_car != null else Vector3(-60.0, 7.5, 214.8)

	var attempts := 0
	while _agents.size() < CAR_COUNT and attempts < 240:
		attempts += 1
		var sid: int = int(seg_ids[_rng.randi() % seg_ids.size()])
		var seg := road_network.segments[sid] as RoadNetwork.RoadSegment
		if seg.length < 30.0:
			continue
		var fwd := (_rng.randf() < 0.5) if not seg.one_way else true
		var lane_pref := _agents.size() % 2
		var use_lane := lane_pref if seg.lanes >= 4 else 0
		var dist_s := _rng.randf_range(8.0, seg.length - 8.0)
		var pose := road_network.sample_lane_pose(seg, dist_s, fwd, use_lane)
		if pose.is_empty():
			continue
		var wp: Vector3 = pose["pos"]
		if wp.distance_to(ppos) < MIN_SPAWN_CLEARANCE:
			continue
		var too_close := false
		for a in _agents:
			if a.world_pos.distance_to(wp) < 28.0:
				too_close = true
				break
		if too_close:
			continue

		var agent := TrafficAgent.new()
		agent.seg = seg
		agent.forward = fwd
		agent.lane_pref = lane_pref
		agent.dist_s = dist_s
		agent.base_speed_mps = clampf(seg.speed_limit_kmh / 3.6 * _rng.randf_range(0.68, 0.88), 7.5, 16.5)
		agent.speed_mps = agent.base_speed_mps
		agent.world_pos = wp
		agent.world_fwd = pose["flat_forward"]
		agent.root = _create_car_visual(_agents.size(), agent)
		add_child(agent.root)
		_place_agent(agent, pose)
		_agents.append(agent)


func _place_agent(agent: TrafficAgent, pose: Dictionary) -> void:
	var wp: Vector3 = pose["pos"]
	var fwd: Vector3 = pose["forward"]
	agent.world_pos = wp
	agent.world_fwd = pose["flat_forward"]
	agent.root.global_position = wp + Vector3(0.0, 0.02, 0.0)
	if fwd.length_squared() > 1e-6:
		# look_at aligns -Z; retro sedan mesh faces +Z so look at wp - fwd!
		var up := Vector3.UP
		var tgt := agent.root.global_position - fwd
		if absf(fwd.dot(up)) < 0.99:
			agent.root.look_at(tgt, up)


func _physics_process(delta: float) -> void:
	if road_network == null or _agents.is_empty():
		return
	var ppos := player_car.global_position if player_car != null else Vector3.ZERO
	var pfwd := player_car.global_transform.basis.z if player_car != null else Vector3.FORWARD

	for agent in _agents:
		if agent.seg == null:
			continue
		var target_speed := agent.base_speed_mps

		# 1. Slow or stop ahead of traffic signals
		var exit_node := agent.seg.end_node if agent.forward else agent.seg.start_node
		var dist_to_end := agent.seg.length - agent.dist_s
		if dist_to_end > 2.0 and dist_to_end < 24.0 and world_controller != null:
			if world_controller.has_method("is_signal_red_for_dir") and world_controller.call("is_signal_red_for_dir", exit_node, agent.world_fwd):
				target_speed = 0.0

		# 2. Keep safe following gap behind player car or another traffic car in same lane
		if target_speed > 0.0:
			var right_v := agent.world_fwd.cross(Vector3.UP).normalized()
			if player_car != null:
				var to_player := ppos - agent.world_pos
				var d_p := to_player.length()
				var lat_p := absf(to_player.dot(right_v))
				if d_p < 18.0 and d_p > 0.2 and lat_p < 2.2 and agent.world_fwd.dot(to_player / d_p) > 0.80:
					if d_p < 10.0:
						target_speed = 0.0
					else:
						target_speed = minf(target_speed, agent.base_speed_mps * 0.35)

			for other in _agents:
				if other == agent:
					continue
				var to_other := other.world_pos - agent.world_pos
				var d_o := to_other.length()
				var lat_o := absf(to_other.dot(right_v))
				if d_o < 16.0 and d_o > 0.2 and lat_o < 2.2 and agent.world_fwd.dot(to_other / d_o) > 0.84 and agent.world_fwd.dot(other.world_fwd) > 0.55:
					if d_o < 9.5:
						target_speed = 0.0
					else:
						target_speed = minf(target_speed, other.speed_mps * 0.85)
					break

		var is_braking := target_speed < agent.speed_mps - 1.2 or target_speed < 0.5
		if is_braking != agent.braking:
			agent.braking = is_braking
			var t_mat: StandardMaterial3D = _brake_tail_mat if is_braking else _tail_mat
			if agent.mesh_node != null and agent.tail_surface >= 0:
				agent.mesh_node.set_surface_override_material(agent.tail_surface, t_mat)
			else:
				for tl in agent.tail_lights:
					tl.set_surface_override_material(0, t_mat)

		var accel_rate := 10.0 if target_speed < agent.speed_mps else 4.5
		agent.speed_mps = move_toward(agent.speed_mps, target_speed, accel_rate * delta)
		agent.dist_s += agent.speed_mps * delta

		if agent.dist_s >= agent.seg.length:
			var over := agent.dist_s - agent.seg.length
			var prev_start := agent.seg.start_node if agent.forward else agent.seg.end_node
			var nxt_edge := road_network.pick_next_edge(agent.seg, agent.forward, _rng, prev_start)
			if not nxt_edge.is_empty():
				agent.seg = road_network.segments[int(nxt_edge["seg_id"])]
				agent.forward = bool(nxt_edge["forward"])
				agent.dist_s = clampf(over, 0.0, maxf(0.0, agent.seg.length - 1.0))
				agent.base_speed_mps = clampf(agent.seg.speed_limit_kmh / 3.6 * _rng.randf_range(0.68, 0.88), 7.5, 16.5)
			else:
				agent.forward = not agent.forward
				agent.dist_s = 0.0

		var use_lane := agent.lane_pref if agent.seg.lanes >= 4 else 0
		var pose := road_network.sample_lane_pose(agent.seg, agent.dist_s, agent.forward, use_lane)
		if not pose.is_empty():
			_place_agent(agent, pose)


func get_nearest_lead_vehicle(pos: Vector3, fwd: Vector3, max_dist: float = 48.0, ego_speed_mps: float = 0.0) -> Dictionary:
	var best_d := max_dist
	var best_agent: TrafficAgent = null
	var f_flat := Vector3(fwd.x, 0.0, fwd.z).normalized()
	if f_flat.length_squared() < 1e-6:
		return {}
	for a in _agents:
		var delta_v := a.world_pos - pos
		delta_v.y = 0.0
		var d := delta_v.length()
		if d < 0.8 or d >= best_d:
			continue
		var dir := delta_v / d
		var along := dir.dot(f_flat)
		if along > 0.78:
			# Lateral offset < ~4.2m -> same lane ahead
			var lat := absf(f_flat.x * delta_v.z - f_flat.z * delta_v.x)
			if lat < 3.8:
				best_d = d
				best_agent = a
	if best_agent == null:
		return {}
	var rel_v := maxf(0.0, ego_speed_mps - best_agent.speed_mps)
	var ttc := (best_d / rel_v) if rel_v > 0.4 else 99.0
	return {
		"dist": best_d,
		"speed_mps": best_agent.speed_mps,
		"rel_speed_mps": ego_speed_mps - best_agent.speed_mps,
		"ttc": ttc,
	}


func get_traffic_snapshots() -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for a in _agents:
		out.append({
			"pos": a.world_pos,
			"forward": a.world_fwd,
			"speed_mps": a.speed_mps,
		})
	return out
