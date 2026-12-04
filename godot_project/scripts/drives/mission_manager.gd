class_name MissionManager
extends Node3D

## Manages optional coastal driving tasks / missions in Pacific Bay Coast.
## Never blocks endless free-roam; draws one lightweight 3D golden waypoint
## beacon at the active objective and advances cleanly on arrival.

signal mission_updated(status: Dictionary)
signal mission_completed(title: String, completed_count: int, total_count: int)

const ARRIVE_STOP_SPEED_KMH := 6.5

var road_network: RoadNetwork = null
var player_car: Node3D = null
var world_controller: Node = null

var _missions: Array[Dictionary] = []
var _active_idx: int = -1
var _step_idx: int = 0
var _beacon_root: Node3D = null
var _beacon_ring: MeshInstance3D = null
var _beacon_beam: MeshInstance3D = null


func initialize(network: RoadNetwork, car: Node3D, world: Node) -> void:
	road_network = network
	player_car = car
	world_controller = world
	_build_missions_catalog()
	_build_beacon()
	_refresh_beacon()


func _lm_pos(lm_id: String, fallback: Vector3) -> Vector3:
	if road_network == null:
		return fallback
	for lm in road_network.landmarks:
		if str(lm.get("id", "")) == lm_id:
			var pp: Array = lm.get("park_pos", [fallback.x, fallback.y, fallback.z])
			return Vector3(float(pp[0]), float(pp[1]), float(pp[2]))
	return fallback


func _build_missions_catalog() -> void:
	var p_beach := _lm_pos("sunset_beach", Vector3(190.0, 7.5, 232.0))
	var p_marina := _lm_pos("marina_pier", Vector3(666.0, 12.0, -135.0))
	var p_ladies := _lm_pos("painted_ladies", Vector3(-536.0, 46.0, -135.0))
	var p_bridge := _lm_pos("bay_bridge", Vector3(640.0, 16.0, -480.0))
	var p_lighthouse := _lm_pos("lighthouse", Vector3(1015.0, 56.0, -1045.0))
	var p_downtown := _lm_pos("neon_downtown", Vector3(40.0, 9.5, -20.0))

	_missions = [
		{
			"id": "sunset_cruise",
			"title": "Sunset Beach Cruise",
			"subtitle": "Set Cruise Control [T] along Ocean Blvd & park at the beach turnout.",
			"completed": false,
			"steps": [
				{
					"landmark_id": "sunset_beach",
					"label": "Park at Sunset Beach Turnout",
					"pos": p_beach,
					"radius": 18.0,
					"require_stop": true,
					"hint": "Try Cruise Control [T] + [ / ]",
				},
			],
		},
		{
			"id": "lighthouse_adas",
			"title": "Autonomous Lighthouse Run",
			"subtitle": "Engage Self-Driving [Z] up to Point Pacific Lighthouse Overlook.",
			"completed": false,
			"steps": [
				{
					"landmark_id": "bay_bridge",
					"label": "Approach Pacific Bay Bridge Span",
					"pos": p_bridge,
					"radius": 28.0,
					"require_stop": false,
					"hint": "Watch ADAS cues along bridge curve",
				},
				{
					"landmark_id": "lighthouse",
					"label": "Park at Point Pacific Lighthouse",
					"pos": p_lighthouse,
					"radius": 22.0,
					"require_stop": true,
					"hint": "Pull into cliffside bay",
				},
			],
		},
		{
			"id": "victorian_paddles",
			"title": "Painted Ladies Hill Climb",
			"subtitle": "Shift with Paddles [Q / F] up steep Castro Crest to the overlook.",
			"completed": false,
			"steps": [
				{
					"landmark_id": "painted_ladies",
					"label": "Reach Painted Ladies Hilltop Vista",
					"pos": p_ladies,
					"radius": 18.0,
					"require_stop": true,
					"hint": "Use M2 / M3 torque [Q / F]",
				},
			],
		},
		{
			"id": "bay_bridge_run",
			"title": "Vermilion Bridge Span",
			"subtitle": "Cross Pacific Bay Bridge from Embarcadero onto the North Headland.",
			"completed": false,
			"steps": [
				{
					"landmark_id": "bay_bridge",
					"label": "Enter South Bridge Ramp",
					"pos": p_bridge,
					"radius": 26.0,
					"require_stop": false,
					"hint": "Build speed up the approach",
				},
				{
					"landmark_id": "lighthouse",
					"label": "Arrive on Lighthouse Bluff",
					"pos": p_lighthouse,
					"radius": 28.0,
					"require_stop": false,
					"hint": "Cruise across suspended deck",
				},
			],
		},
		{
			"id": "neon_to_marina",
			"title": "Neon Strip to Marina Pier",
			"subtitle": "Thread downtown traffic signals and park by the sailboat pier.",
			"completed": false,
			"steps": [
				{
					"landmark_id": "neon_downtown",
					"label": "Pass Sunset Strip & Neon Core",
					"pos": p_downtown,
					"radius": 28.0,
					"require_stop": false,
					"hint": "Mind active intersections",
				},
				{
					"landmark_id": "marina_pier",
					"label": "Park at Marina Boardwalk Pier",
					"pos": p_marina,
					"radius": 20.0,
					"require_stop": true,
					"hint": "Turn right onto Embarcadero",
				},
			],
		},
		{
			"id": "coastal_photo_tour",
			"title": "3-Spot Coastal Photo Loop",
			"subtitle": "Visit Sunset Beach, Painted Ladies Vista & Point Pacific Lighthouse.",
			"completed": false,
			"steps": [
				{
					"landmark_id": "sunset_beach",
					"label": "Stop 1: Sunset Beach Turnout",
					"pos": p_beach,
					"radius": 20.0,
					"require_stop": true,
					"hint": "Coastal stop 1 of 3",
				},
				{
					"landmark_id": "painted_ladies",
					"label": "Stop 2: Painted Ladies Vista",
					"pos": p_ladies,
					"radius": 20.0,
					"require_stop": true,
					"hint": "Hilltop overlook 2 of 3",
				},
				{
					"landmark_id": "lighthouse",
					"label": "Stop 3: Point Pacific Lighthouse",
					"pos": p_lighthouse,
					"radius": 22.0,
					"require_stop": true,
					"hint": "Final headland vista 3 of 3",
				},
			],
		},
	]


func _build_beacon() -> void:
	_beacon_root = Node3D.new()
	_beacon_root.name = "MissionBeacon"
	_beacon_root.visible = false
	add_child(_beacon_root)

	var ring_mat := StandardMaterial3D.new()
	ring_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	ring_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	ring_mat.albedo_color = Color(1.0, 0.82, 0.24, 0.88)
	ring_mat.cull_mode = BaseMaterial3D.CULL_DISABLED

	var ring_mesh := CylinderMesh.new()
	ring_mesh.top_radius = 6.5
	ring_mesh.bottom_radius = 6.5
	ring_mesh.height = 0.28
	ring_mesh.radial_segments = 24
	ring_mesh.rings = 1
	ring_mesh.cap_top = false
	ring_mesh.cap_bottom = false

	_beacon_ring = MeshInstance3D.new()
	_beacon_ring.mesh = ring_mesh
	_beacon_ring.position = Vector3(0.0, 0.25, 0.0)
	_beacon_ring.set_surface_override_material(0, ring_mat)
	_beacon_root.add_child(_beacon_ring)

	var beam_mat := StandardMaterial3D.new()
	beam_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	beam_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	beam_mat.albedo_color = Color(1.0, 0.86, 0.34, 0.20)
	beam_mat.cull_mode = BaseMaterial3D.CULL_DISABLED

	var beam_mesh := CylinderMesh.new()
	beam_mesh.top_radius = 1.6
	beam_mesh.bottom_radius = 3.2
	beam_mesh.height = 46.0
	beam_mesh.radial_segments = 12
	beam_mesh.rings = 1
	beam_mesh.cap_top = false
	beam_mesh.cap_bottom = false

	_beacon_beam = MeshInstance3D.new()
	_beacon_beam.mesh = beam_mesh
	_beacon_beam.position = Vector3(0.0, 23.0, 0.0)
	_beacon_beam.set_surface_override_material(0, beam_mat)
	_beacon_root.add_child(_beacon_beam)


func get_landmark_pos(lm_id: String, fallback: Vector3 = Vector3(190.0, 7.5, 232.0)) -> Vector3:
	return _lm_pos(lm_id, fallback)


func register_community_missions(pack_id: String, mission_dicts: Array) -> int:
	unregister_pack_missions(pack_id)
	var added := 0
	for raw_item in mission_dicts:
		if not (raw_item is Dictionary):
			continue
		var d: Dictionary = raw_item as Dictionary
		var mid: String = str(d.get("id", ""))
		if mid == "":
			continue
		var raw_steps: Variant = d.get("steps", [])
		if not (raw_steps is Array) or (raw_steps as Array).is_empty():
			continue
		var norm_steps: Array = []
		for raw_s in (raw_steps as Array):
			if not (raw_s is Dictionary):
				continue
			var sd: Dictionary = raw_s as Dictionary
			var pos_val: Variant = sd.get("pos", [190.0, 7.5, 232.0])
			var vpos := Vector3(190.0, 7.5, 232.0)
			if pos_val is Vector3:
				vpos = pos_val as Vector3
			elif pos_val is Array and (pos_val as Array).size() >= 3:
				var pa: Array = pos_val as Array
				vpos = Vector3(float(pa[0]), float(pa[1]), float(pa[2]))
			norm_steps.append({
				"landmark_id": str(sd.get("landmark_id", "")),
				"label": str(sd.get("label", "Drive to Waypoint")),
				"pos": vpos,
				"radius": float(sd.get("radius", 22.0)),
				"require_stop": bool(sd.get("require_stop", true)),
				"hint": str(sd.get("hint", "")),
			})
		if norm_steps.is_empty():
			continue
		_missions.append({
			"id": mid,
			"title": str(d.get("title", mid)),
			"subtitle": str(d.get("subtitle", "")),
			"author": str(d.get("author", "Community")),
			"source_pack": pack_id,
			"completed": false,
			"steps": norm_steps,
		})
		added += 1
	mission_updated.emit(get_active_status())
	return added


func unregister_pack_missions(pack_id: String) -> void:
	for i in range(_missions.size() - 1, -1, -1):
		if str(_missions[i].get("source_pack", "")) == pack_id:
			if i == _active_idx:
				cancel_mission()
			elif i < _active_idx:
				_active_idx -= 1
			_missions.remove_at(i)
	mission_updated.emit(get_active_status())


func get_missions() -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for idx in range(_missions.size()):
		var m: Dictionary = _missions[idx]
		out.append({
			"id": str(m["id"]),
			"title": str(m["title"]),
			"subtitle": str(m["subtitle"]),
			"author": str(m.get("author", "Core")),
			"source_pack": str(m.get("source_pack", "")),
			"completed": bool(m["completed"]),
			"active": (idx == _active_idx),
			"step_count": (m["steps"] as Array).size(),
		})
	return out


func start_mission(mission_id: String) -> bool:
	for idx in range(_missions.size()):
		var m: Dictionary = _missions[idx]
		if str(m["id"]) == mission_id:
			_active_idx = idx
			_step_idx = 0
			_apply_current_step_gps()
			_refresh_beacon()
			mission_updated.emit(get_active_status())
			return true
	return false


func cancel_mission() -> void:
	_active_idx = -1
	_step_idx = 0
	_refresh_beacon()
	if player_car != null and player_car.has_method("_on_route_cleared"):
		player_car.call("_on_route_cleared")
	mission_updated.emit(get_active_status())


func _apply_current_step_gps() -> void:
	if _active_idx < 0 or _active_idx >= _missions.size() or player_car == null:
		return
	var steps: Array = _missions[_active_idx]["steps"]
	if _step_idx < 0 or _step_idx >= steps.size():
		return
	var st: Dictionary = steps[_step_idx]
	var lm_id := str(st.get("landmark_id", ""))
	if lm_id != "" and player_car.has_method("set_gps_destination"):
		player_car.call("set_gps_destination", lm_id, false)


func _refresh_beacon() -> void:
	if _beacon_root == null:
		return
	if _active_idx < 0 or _active_idx >= _missions.size():
		_beacon_root.visible = false
		return
	var steps: Array = _missions[_active_idx]["steps"]
	if _step_idx < 0 or _step_idx >= steps.size():
		_beacon_root.visible = false
		return
	var st: Dictionary = steps[_step_idx]
	_beacon_root.global_position = st["pos"]
	_beacon_root.visible = true


func get_active_status() -> Dictionary:
	var comp_cnt := 0
	for m in _missions:
		if bool(m["completed"]):
			comp_cnt += 1
	if _active_idx < 0 or _active_idx >= _missions.size():
		return {
			"active": false,
			"id": "",
			"title": "Endless Coastal Free-Roam",
			"step_label": "Explore Pacific Bay or open Tasks [J]",
			"hint": "",
			"step_idx": 0,
			"step_count": 0,
			"dist_m": 0.0,
			"target_pos": Vector3.ZERO,
			"completed_count": comp_cnt,
			"total_count": _missions.size(),
		}
	var m: Dictionary = _missions[_active_idx]
	var steps: Array = m["steps"]
	var st: Dictionary = steps[clampi(_step_idx, 0, steps.size() - 1)]
	var tpos: Vector3 = st["pos"]
	var d_m := 0.0
	if player_car != null:
		var actor_pos: Vector3 = player_car.call("get_active_actor_position") if player_car.has_method("get_active_actor_position") else player_car.global_position
		d_m = Vector2(tpos.x - actor_pos.x, tpos.z - actor_pos.z).length()
	return {
		"active": true,
		"id": str(m["id"]),
		"title": str(m["title"]),
		"step_label": str(st["label"]),
		"hint": str(st.get("hint", "")),
		"step_idx": _step_idx,
		"step_count": steps.size(),
		"dist_m": d_m,
		"target_pos": tpos,
		"completed_count": comp_cnt,
		"total_count": _missions.size(),
	}


func _process(delta: float) -> void:
	if _beacon_root != null and _beacon_root.visible:
		_beacon_root.rotation.y += 1.4 * delta
		if _beacon_ring != null:
			var sc := 1.0 + 0.08 * sin(float(Time.get_ticks_msec()) * 0.004)
			_beacon_ring.scale = Vector3(sc, 1.0, sc)

	if _active_idx < 0 or _active_idx >= _missions.size() or player_car == null:
		return

	var m: Dictionary = _missions[_active_idx]
	var steps: Array = m["steps"]
	if _step_idx >= steps.size():
		return
	var st: Dictionary = steps[_step_idx]
	var tpos: Vector3 = st["pos"]
	var actor_pos: Vector3 = player_car.call("get_active_actor_position") if player_car.has_method("get_active_actor_position") else player_car.global_position
	var dist := Vector2(tpos.x - actor_pos.x, tpos.z - actor_pos.z).length()
	var radius := float(st.get("radius", 20.0))
	var req_stop := bool(st.get("require_stop", false))
	var spd_kmh := 0.0
	var on_foot := player_car.has_method("is_on_foot") and bool(player_car.call("is_on_foot"))
	if on_foot:
		spd_kmh = 0.0
	elif player_car is RigidBody3D:
		spd_kmh = (player_car as RigidBody3D).linear_velocity.length() * 3.6

	if dist <= radius and (not req_stop or spd_kmh <= ARRIVE_STOP_SPEED_KMH):
		_step_idx += 1
		if _step_idx >= steps.size():
			m["completed"] = true
			var done_title := str(m["title"])
			_active_idx = -1
			_step_idx = 0
			_refresh_beacon()
			var audio := player_car.get_node_or_null("CarAudio")
			if audio != null and audio.has_method("play_mission_complete"):
				audio.call("play_mission_complete")
			var st_after := get_active_status()
			mission_updated.emit(st_after)
			mission_completed.emit(done_title, int(st_after["completed_count"]), int(st_after["total_count"]))
		else:
			_apply_current_step_gps()
			_refresh_beacon()
			mission_updated.emit(get_active_status())
