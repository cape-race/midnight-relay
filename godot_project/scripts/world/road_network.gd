class_name RoadNetwork
extends RefCounted

## Unified directed/bidirectional road graph, right-hand lane sampler, and A*
## GPS pathfinder loaded from road_graph.json. Powers both AI traffic and
## lane-following Self-Driving autopilot + GTA rotating minimap.

class RoadSegment:
	var id: int = -1
	var name: String = ""
	var start_node: int = 0
	var end_node: int = 0
	var width: float = 11.0
	var lanes: int = 2
	var speed_limit_kmh: float = 55.0
	var one_way: bool = false
	var is_bridge: bool = false
	var points: PackedVector3Array = PackedVector3Array()
	var length: float = 0.0
	var cum_dist: PackedFloat32Array = PackedFloat32Array()


class StreetNameTracker:
	extends RefCounted
	var settle_time: float = 0.60
	var _announced: String = ""
	var _candidate: String = ""
	var _candidate_time: float = 0.0

	func update(street_name: String, delta: float) -> String:
		if street_name == "" or street_name == _announced:
			_candidate = ""
			_candidate_time = 0.0
			return ""
		if street_name != _candidate:
			_candidate = street_name
			_candidate_time = 0.0
		_candidate_time += delta
		if _candidate_time < settle_time:
			return ""
		_announced = street_name
		_candidate = ""
		_candidate_time = 0.0
		return street_name

	func reset() -> void:
		_announced = ""
		_candidate = ""
		_candidate_time = 0.0


var spawn_info: Dictionary = {}
var lighthouse_info: Dictionary = {}
var nodes: Dictionary = {}       # int -> { id, pos: Vector3, has_signal: bool }
var segments: Dictionary = {}    # int -> RoadSegment
var node_edges: Dictionary = {}  # int -> Array[{ seg_id: int, forward: bool, other_node: int }]
var signals: Array = []
var landmarks: Array = []
var minimap_meta: Dictionary = {}


func load_from_json(path: String) -> bool:
	if not FileAccess.file_exists(path):
		push_warning("RoadNetwork: missing file %s" % path)
		return false
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not parsed is Dictionary:
		push_warning("RoadNetwork: invalid JSON in %s" % path)
		return false

	var data := parsed as Dictionary
	spawn_info = data.get("spawn", {})
	lighthouse_info = data.get("lighthouse", {})
	signals = data.get("signals", [])
	landmarks = data.get("landmarks", [])
	minimap_meta = data.get("minimap", {})

	nodes.clear()
	segments.clear()
	node_edges.clear()

	var raw_nodes: Dictionary = data.get("nodes", {})
	for key in raw_nodes.keys():
		var nd: Dictionary = raw_nodes[key]
		var nid: int = int(nd.get("id", int(str(key))))
		var p: Array = nd.get("pos", [0, 0, 0])
		nodes[nid] = {
			"id": nid,
			"pos": Vector3(float(p[0]), float(p[1]), float(p[2])),
			"has_signal": bool(nd.get("has_signal", false)),
		}
		node_edges[nid] = []

	var raw_segs: Array = data.get("segments", [])
	for sd in raw_segs:
		if not sd is Dictionary:
			continue
		var seg := RoadSegment.new()
		seg.id = int(sd.get("id", segments.size()))
		seg.name = str(sd.get("name", "Road"))
		seg.start_node = int(sd.get("start_node", 0))
		seg.end_node = int(sd.get("end_node", 0))
		seg.width = float(sd.get("width", 11.0))
		seg.lanes = int(sd.get("lanes", 2))
		seg.speed_limit_kmh = float(sd.get("speed_limit_kmh", 55.0))
		seg.one_way = bool(sd.get("one_way", false))
		seg.is_bridge = bool(sd.get("is_bridge", false))

		var pts_arr: Array = sd.get("points", [])
		var packed := PackedVector3Array()
		var cums := PackedFloat32Array()
		var total_len: float = 0.0
		for i in range(pts_arr.size()):
			var pa: Array = pts_arr[i]
			var v := Vector3(float(pa[0]), float(pa[1]), float(pa[2]))
			if i > 0:
				total_len += packed[i - 1].distance_to(v)
			packed.append(v)
			cums.append(total_len)
		seg.points = packed
		seg.cum_dist = cums
		seg.length = total_len

		segments[seg.id] = seg
		if node_edges.has(seg.start_node):
			node_edges[seg.start_node].append({
				"seg_id": seg.id, "forward": true, "other_node": seg.end_node
			})
		if not seg.one_way and node_edges.has(seg.end_node):
			node_edges[seg.end_node].append({
				"seg_id": seg.id, "forward": false, "other_node": seg.start_node
			})

	return not segments.is_empty()


## Returns right-hand lane point & tangent at distance s (meters from start_node or end_node if !forward).
## lane_index: 0 = outer right cruising lane (exact center between dashed/edge or centerline/edge), 1 = inner passing lane on 4+ lane roads.
func sample_lane_pose(seg: RoadSegment, dist_along: float, forward: bool, lane_index: int = 0) -> Dictionary:
	if seg == null or seg.points.size() < 2:
		return {}
	var s := clampf(dist_along, 0.0, seg.length)
	var target_c := s if forward else (seg.length - s)
	var idx := 0
	var count := seg.points.size()
	while idx < count - 2 and seg.cum_dist[idx + 1] < target_c:
		idx += 1

	var c0 := seg.cum_dist[idx]
	var c1 := seg.cum_dist[idx + 1]
	var t := clampf((target_c - c0) / maxf(c1 - c0, 0.001), 0.0, 1.0)
	var center := seg.points[idx].lerp(seg.points[idx + 1], t)

	var tangent := (seg.points[idx + 1] - seg.points[idx])
	if not forward:
		tangent = -tangent
	var flat_tan := Vector3(tangent.x, 0.0, tangent.z)
	if flat_tan.length_squared() < 1e-6:
		flat_tan = Vector3(1.0, 0.0, 0.0)
	else:
		flat_tan = flat_tan.normalized()

	var full_tan := tangent.normalized() if tangent.length_squared() > 1e-6 else Vector3.FORWARD
	# Right-hand offset in Godot (+Y up): forward x UP gives right vector!
	# Shader lines: yellow double center at 0.482/0.518, dashed divider at 0.735 (4-lane), edge at 0.95.
	var right_vec := flat_tan.cross(Vector3.UP).normalized()
	var offset_ratio := 0.234
	if seg.lanes >= 4:
		offset_ratio = 0.342 if lane_index == 0 else 0.128
	var lane_offset := seg.width * offset_ratio
	var lane_pos := center + right_vec * lane_offset

	return {
		"pos": lane_pos,
		"center": center,
		"forward": full_tan,
		"flat_forward": flat_tan,
		"right": right_vec,
		"s": s,
		"segment": seg,
		"forward_dir": forward,
	}


## Projects world pos onto nearest road segment (preferring aligned heading if provided).
func sample_nearest(pos: Vector3, heading: Vector3 = Vector3.ZERO) -> Dictionary:
	var best_score := 1e12
	var best_seg: RoadSegment = null
	var best_s := 0.0
	var best_forward := true
	var best_dist := 1e9
	var h_flat := Vector3(heading.x, 0.0, heading.z)
	var use_h := h_flat.length_squared() > 0.05
	if use_h:
		h_flat = h_flat.normalized()

	for seg_val in segments.values():
		var seg := seg_val as RoadSegment
		var pts := seg.points
		for i in range(pts.size() - 1):
			var a := pts[i]
			var b := pts[i + 1]
			var ab := b - a
			var len2 := ab.x * ab.x + ab.z * ab.z
			var u := 0.0
			if len2 > 1e-6:
				u = clampf(((pos.x - a.x) * ab.x + (pos.z - a.z) * ab.z) / len2, 0.0, 1.0)
			var proj := a.lerp(b, u)
			var dx := pos.x - proj.x
			var dz := pos.z - proj.z
			var dy := pos.y - proj.y
			var dist := sqrt(dx * dx + dz * dz + dy * dy * 0.35)
			var fwd := true
			var score := dist
			if use_h and len2 > 1e-6:
				var seg_t := Vector3(ab.x, 0.0, ab.z).normalized()
				var ddot := seg_t.dot(h_flat)
				if not seg.one_way and ddot < 0.0:
					fwd = false
					ddot = -ddot
				score += (1.0 - maxf(ddot, -1.0)) * 5.0
			if score < best_score:
				best_score = score
				best_seg = seg
				best_dist = dist
				best_s = lerp(seg.cum_dist[i], seg.cum_dist[i + 1], u) if fwd else (seg.length - lerp(seg.cum_dist[i], seg.cum_dist[i + 1], u))
				best_forward = fwd

	if best_seg == null:
		return {}
	var pose := sample_lane_pose(best_seg, best_s, best_forward)
	pose["dist"] = best_dist
	pose["seg_id"] = best_seg.id
	pose["name"] = best_seg.name
	return pose


## Chooses a smooth continuing segment at the exit node (avoiding U-turns when possible).
func pick_next_edge(seg: RoadSegment, moving_forward: bool, rng: RandomNumberGenerator, avoid_node: int = -1) -> Dictionary:
	var exit_node := seg.end_node if moving_forward else seg.start_node
	var arrive_node := seg.start_node if moving_forward else seg.end_node
	var edges: Array = node_edges.get(exit_node, [])
	if edges.is_empty():
		return {}

	var last_pose := sample_lane_pose(seg, seg.length, moving_forward)
	var in_dir: Vector3 = last_pose.get("flat_forward", Vector3.FORWARD)

	var candidates: Array = []
	for e in edges:
		if int(e["seg_id"]) == seg.id and edges.size() > 1:
			continue
		if avoid_node >= 0 and int(e["other_node"]) == avoid_node and edges.size() > 1:
			continue
		var nxt := segments[int(e["seg_id"])] as RoadSegment
		var nxt_pose := sample_lane_pose(nxt, 0.0, bool(e["forward"]))
		var out_dir: Vector3 = nxt_pose.get("flat_forward", Vector3.FORWARD)
		var align := in_dir.dot(out_dir)
		if align > -0.75:
			candidates.append({"edge": e, "weight": maxf(0.15, align + 1.15)})

	if candidates.is_empty():
		# Allow any outgoing except direct reverse unless single edge
		for e in edges:
			if int(e["other_node"]) != arrive_node or edges.size() == 1:
				candidates.append({"edge": e, "weight": 1.0})
	if candidates.is_empty():
		return edges[0]

	var total_w := 0.0
	for c in candidates:
		total_w += float(c["weight"])
	var pick := rng.randf() * total_w
	for c in candidates:
		pick -= float(c["weight"])
		if pick <= 0.0:
			return c["edge"]
	return candidates[-1]["edge"]


## Computes an A* shortest drivable right-hand lane polyline to a target graph node.
func find_route_to_node(start_pos: Vector3, heading: Vector3, target_node_id: int, final_park_pos: Vector3 = Vector3.ZERO) -> Dictionary:
	if not nodes.has(target_node_id):
		return {}
	var nearest := sample_nearest(start_pos, heading)
	if nearest.is_empty():
		return {}

	var start_seg := nearest["segment"] as RoadSegment
	var start_fwd := bool(nearest["forward_dir"])
	var start_node := start_seg.end_node if start_fwd else start_seg.start_node
	var target_pos: Vector3 = nodes[target_node_id]["pos"]

	var g_cost := {start_node: 0.0}
	var parent: Dictionary = {}
	var open := [start_node]
	var closed := {}

	while not open.is_empty():
		var best_idx := 0
		var best_f := 1e12
		for i in range(open.size()):
			var nid: int = open[i]
			var h: float = nodes[nid]["pos"].distance_to(target_pos)
			var f := float(g_cost.get(nid, 1e12)) + h
			if f < best_f:
				best_f = f
				best_idx = i
		var cur: int = open[best_idx]
		open.remove_at(best_idx)
		if cur == target_node_id:
			break
		if closed.has(cur):
			continue
		closed[cur] = true

		for e in node_edges.get(cur, []):
			var nxt_node: int = int(e["other_node"])
			if closed.has(nxt_node):
				continue
			var seg := segments[int(e["seg_id"])] as RoadSegment
			var cand_g := float(g_cost[cur]) + seg.length
			if cand_g < float(g_cost.get(nxt_node, 1e12)):
				g_cost[nxt_node] = cand_g
				parent[nxt_node] = {"prev": cur, "seg_id": seg.id, "forward": bool(e["forward"])}
				if not open.has(nxt_node):
					open.append(nxt_node)

	var edge_chain: Array = []
	var walk := target_node_id
	if walk != start_node and not parent.has(walk):
		return {}
	while walk != start_node and parent.has(walk):
		var rec: Dictionary = parent[walk]
		edge_chain.push_front(rec)
		walk = int(rec["prev"])

	var route_pts := PackedVector3Array()
	var total_m := 0.0
	var s0 := float(nearest["s"])
	var step_m := 6.0

	# First finish current segment cleanly
	var s_walk := s0
	while s_walk < start_seg.length:
		var pose := sample_lane_pose(start_seg, s_walk, start_fwd)
		var p: Vector3 = pose["pos"]
		if route_pts.is_empty() or route_pts[-1].distance_to(p) > 2.5:
			if not route_pts.is_empty():
				total_m += route_pts[-1].distance_to(p)
			route_pts.append(p)
		s_walk += step_m
	var end_pose := sample_lane_pose(start_seg, start_seg.length, start_fwd)
	if not end_pose.is_empty():
		var ep: Vector3 = end_pose["pos"]
		if route_pts.is_empty() or route_pts[-1].distance_to(ep) > 1.0:
			if not route_pts.is_empty():
				total_m += route_pts[-1].distance_to(ep)
			route_pts.append(ep)

	for edge in edge_chain:
		var seg := segments[int(edge["seg_id"])] as RoadSegment
		var fwd := bool(edge["forward"])
		var sw := 0.0
		while sw <= seg.length:
			var pose := sample_lane_pose(seg, sw, fwd)
			var p: Vector3 = pose["pos"]
			if route_pts.is_empty() or route_pts[-1].distance_to(p) > 2.5:
				if not route_pts.is_empty():
					total_m += route_pts[-1].distance_to(p)
				route_pts.append(p)
			sw += step_m
		var e_end := sample_lane_pose(seg, seg.length, fwd)
		if not e_end.is_empty():
			var p_end: Vector3 = e_end["pos"]
			if route_pts.is_empty() or route_pts[-1].distance_to(p_end) > 1.0:
				if not route_pts.is_empty():
					total_m += route_pts[-1].distance_to(p_end)
				route_pts.append(p_end)

	if final_park_pos != Vector3.ZERO:
		if route_pts.is_empty() or route_pts[-1].distance_to(final_park_pos) > 2.0:
			if not route_pts.is_empty():
				total_m += route_pts[-1].distance_to(final_park_pos)
			route_pts.append(final_park_pos)

	return {
		"points": route_pts,
		"total_distance_m": total_m,
		"target_node_id": target_node_id,
	}
