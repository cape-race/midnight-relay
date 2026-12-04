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
	return sample_lane_pose_blended(seg, dist_along, forward, 1.0 if lane_index >= 1 else 0.0)


## Smoothly blended lane pose where lane_blend=0.0 is outer right cruising lane and 1.0 is inner passing/turn lane on 4+ lane roads.
func sample_lane_pose_blended(seg: RoadSegment, dist_along: float, forward: bool, lane_blend: float) -> Dictionary:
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
	var blend_c := clampf(lane_blend, 0.0, 1.0)
	var offset_ratio := lerpf(0.342, 0.128, blend_c) if seg.lanes >= 4 else 0.234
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
		"lane_blend": blend_c,
	}


## Classifies intersection turn direction, lane preparation, and setback trims between seg_a and seg_b.
func get_turn_info(seg_a: RoadSegment, fwd_a: bool, seg_b: RoadSegment, fwd_b: bool) -> Dictionary:
	if seg_a == null or seg_b == null:
		return {"turn_dir": "straight", "angle_rad": 0.0, "in_lane": 0, "out_lane": 0, "trim_in": 0.0, "trim_out": 0.0}
	var p_in := sample_lane_pose(seg_a, seg_a.length, fwd_a)
	var p_out := sample_lane_pose(seg_b, 0.0, fwd_b)
	var in_dir: Vector3 = p_in.get("flat_forward", Vector3.FORWARD)
	var out_dir: Vector3 = p_out.get("flat_forward", Vector3.FORWARD)
	var angle_rad := in_dir.signed_angle_to(out_dir, Vector3.UP)
	var turn_dir := "left" if angle_rad > 0.42 else ("right" if angle_rad < -0.42 else "straight")
	if turn_dir == "straight":
		return {"turn_dir": "straight", "angle_rad": angle_rad, "in_lane": 0, "out_lane": 0, "trim_in": 0.0, "trim_out": 0.0}
	var in_lane := 1 if (turn_dir == "left" and seg_a.lanes >= 4) else 0
	var out_lane := 1 if (turn_dir == "left" and seg_b.lanes >= 4) else 0
	var trim_in := clampf(seg_b.width * 0.5 + 1.8, 5.5, minf(seg_a.length * 0.35, 11.5))
	var trim_out := clampf(seg_a.width * 0.5 + 1.8, 5.5, minf(seg_b.length * 0.35, 11.5))
	return {
		"turn_dir": turn_dir,
		"angle_rad": angle_rad,
		"in_lane": in_lane,
		"out_lane": out_lane,
		"trim_in": trim_in,
		"trim_out": trim_out,
	}


## Generates a smooth swept Quadratic Bezier intersection arc from lane_a on seg_a to lane_b on seg_b.
func build_turn_arc(seg_a: RoadSegment, fwd_a: bool, lane_a: int, seg_b: RoadSegment, fwd_b: bool, lane_b: int, steps: int = 10) -> PackedVector3Array:
	var arc := PackedVector3Array()
	if seg_a == null or seg_b == null:
		return arc
	var ti := get_turn_info(seg_a, fwd_a, seg_b, fwd_b)
	var pose0 := sample_lane_pose(seg_a, maxf(0.0, seg_a.length - float(ti["trim_in"])), fwd_a, lane_a)
	var pose2 := sample_lane_pose(seg_b, minf(seg_b.length, float(ti["trim_out"])), fwd_b, lane_b)
	if pose0.is_empty() or pose2.is_empty():
		return arc
	var p0: Vector3 = pose0["pos"]
	var d0: Vector3 = pose0["flat_forward"]
	var p2: Vector3 = pose2["pos"]
	var d2: Vector3 = pose2["flat_forward"]
	var det := d0.x * d2.z - d0.z * d2.x
	var p_ctrl := p0.lerp(p2, 0.5)
	if absf(det) > 0.08:
		var t := ((p2.x - p0.x) * d2.z - (p2.z - p0.z) * d2.x) / det
		t = clampf(t, 2.0, float(ti["trim_in"]) + seg_b.width * 0.65)
		p_ctrl = Vector3(p0.x + d0.x * t, (p0.y + p2.y) * 0.5, p0.z + d0.z * t)
	var count := maxi(4, steps)
	for i in range(count + 1):
		var k := float(i) / float(count)
		var omt := 1.0 - k
		var pt := (omt * omt) * p0 + (2.0 * omt * k) * p_ctrl + (k * k) * p2
		pt.y = lerpf(p0.y, p2.y, k)
		arc.append(pt)
	return arc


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

	var seg_chain: Array = [{"seg": start_seg, "fwd": start_fwd, "s_start": float(nearest["s"])}]
	for edge in edge_chain:
		seg_chain.append({"seg": segments[int(edge["seg_id"])] as RoadSegment, "fwd": bool(edge["forward"]), "s_start": 0.0})

	var turn_infos: Array = []
	for i in range(seg_chain.size() - 1):
		var cur_rec: Dictionary = seg_chain[i]
		var nxt_rec: Dictionary = seg_chain[i + 1]
		turn_infos.append(get_turn_info(cur_rec["seg"], bool(cur_rec["fwd"]), nxt_rec["seg"], bool(nxt_rec["fwd"])))

	var route_pts := PackedVector3Array()
	var total_m := 0.0
	var step_m := 4.0

	for i in range(seg_chain.size()):
		var cur_rec: Dictionary = seg_chain[i]
		var seg := cur_rec["seg"] as RoadSegment
		var fwd := bool(cur_rec["fwd"])
		var entry_s := float(cur_rec["s_start"])
		var entry_lane := 0.0
		if i > 0:
			var prev_ti: Dictionary = turn_infos[i - 1]
			entry_s = float(prev_ti["trim_out"]) if str(prev_ti["turn_dir"]) != "straight" else 0.0
			entry_lane = float(prev_ti["out_lane"])
		var exit_s := seg.length
		var next_ti: Dictionary = {}
		if i < turn_infos.size():
			next_ti = turn_infos[i]
			if str(next_ti["turn_dir"]) != "straight":
				exit_s = maxf(entry_s, seg.length - float(next_ti["trim_in"]))

		var s_walk := entry_s
		while s_walk <= exit_s:
			var blend := 0.0
			if seg.lanes >= 4:
				if entry_lane > 0.5:
					var recover_t := clampf((s_walk - entry_s) / 28.0, 0.0, 1.0)
					blend = maxf(blend, 1.0 - recover_t)
				if not next_ti.is_empty() and int(next_ti.get("in_lane", 0)) == 1:
					var prep_start := maxf(entry_s, exit_s - 55.0)
					if s_walk >= prep_start:
						var prep_t := clampf((s_walk - prep_start) / maxf(exit_s - prep_start, 8.0), 0.0, 1.0)
						blend = maxf(blend, prep_t)
			var pose := sample_lane_pose_blended(seg, s_walk, fwd, blend)
			if not pose.is_empty():
				var p: Vector3 = pose["pos"]
				if route_pts.is_empty() or route_pts[-1].distance_to(p) > 1.8:
					if not route_pts.is_empty():
						total_m += route_pts[-1].distance_to(p)
					route_pts.append(p)
			s_walk += step_m

		if not next_ti.is_empty():
			var nxt_rec: Dictionary = seg_chain[i + 1]
			if str(next_ti["turn_dir"]) != "straight":
				var arc := build_turn_arc(seg, fwd, int(next_ti["in_lane"]), nxt_rec["seg"], bool(nxt_rec["fwd"]), int(next_ti["out_lane"]), 10)
				for ap in arc:
					if route_pts.is_empty() or route_pts[-1].distance_to(ap) > 1.2:
						if not route_pts.is_empty():
							total_m += route_pts[-1].distance_to(ap)
						route_pts.append(ap)
			else:
				var end_pose := sample_lane_pose_blended(seg, exit_s, fwd, 0.0)
				if not end_pose.is_empty():
					var ep: Vector3 = end_pose["pos"]
					if route_pts.is_empty() or route_pts[-1].distance_to(ep) > 1.2:
						if not route_pts.is_empty():
							total_m += route_pts[-1].distance_to(ep)
						route_pts.append(ep)
		else:
			var tail_pose := sample_lane_pose_blended(seg, seg.length, fwd, 0.0)
			if not tail_pose.is_empty():
				var tp: Vector3 = tail_pose["pos"]
				if route_pts.is_empty() or route_pts[-1].distance_to(tp) > 1.2:
					if not route_pts.is_empty():
						total_m += route_pts[-1].distance_to(tp)
					route_pts.append(tp)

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
