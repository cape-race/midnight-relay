class_name DriverCharacter
extends CharacterBody3D

## Stylized third-person coastal driver character (GTA/V1 exploration on foot):
##  - Camera-relative walk / sprint / jump on Pacific Bay roads, sidewalks & overlooks
##  - Articulated 3D bomber-jacket rig with stride animation & footstep SFX
##  - Smooth spring-arm third-person chase camera with wall-avoidance raycast
##  - Seamless desktop (WASD + Shift + Space + RMB orbit) & Mobile Touch Joystick input

const DRIVER_GLB_PATH := "res://assets/models/driver_character.glb"
const WALK_SPEED := 5.0
const SPRINT_SPEED := 8.6
const JUMP_SPEED := 6.8
const GRAVITY := 21.0

var car_ref: Node3D = null
var car_audio: Node = null

# External input & MobileTouchHUD inputs
var touch_move: Vector2 = Vector2.ZERO
var touch_sprint: bool = false
var hud_move: Vector2 = Vector2.ZERO
var hud_sprint: bool = false
var touch_jump_queued: bool = false

var _cam_yaw: float = 0.0
var _cam_pitch: float = -0.22
var _cam_dist: float = 4.4
var _walk_phase: float = 0.0
var _step_accum: float = 0.0
var _idle_t: float = 0.0
var _cam_dragging: bool = false
var _manual_look_cooldown: float = 0.0

var _rig: Node3D
var _skel: Skeleton3D = null
var _bone_map: Dictionary = {}  # name -> { "idx": int, "rest_q": Quaternion, "rest_p": Vector3, "ax_x": Vector3, "ax_y": Vector3 }
var _torso: Node3D
var _head: Node3D
var _arm_l: Node3D
var _arm_r: Node3D
var _leg_l: Node3D
var _leg_r: Node3D


func _ready() -> void:
	floor_max_angle = deg_to_rad(50.0)
	floor_snap_length = 0.35
	_build_collider()
	_build_rig()


func configure(p_car: Node3D, p_audio: Node, init_cam_yaw: float) -> void:
	car_ref = p_car
	car_audio = p_audio
	_cam_yaw = init_cam_yaw
	_cam_pitch = -0.22
	_cam_dist = 4.4
	_cam_dragging = false
	_manual_look_cooldown = 0.0


func _is_ui_blocking() -> bool:
	if get_tree() != null and get_tree().paused:
		return true
	if car_ref != null and car_ref.has_method("is_ui_modal_open") and bool(car_ref.call("is_ui_modal_open")):
		return true
	return false


func _is_mobile_hud_owning_lmb() -> bool:
	return car_ref != null and car_ref.has_method("is_mobile_hud_active") and bool(car_ref.call("is_mobile_hud_active"))


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		_cam_dragging = false


func _input(event: InputEvent) -> void:
	if not visible:
		_cam_dragging = false
		return
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if not mb.pressed and (mb.button_index == MOUSE_BUTTON_LEFT or mb.button_index == MOUSE_BUTTON_RIGHT or mb.button_index == MOUSE_BUTTON_MIDDLE):
			_cam_dragging = false


func _build_collider() -> void:
	var cs := CollisionShape3D.new()
	var cap := CapsuleShape3D.new()
	cap.radius = 0.34
	cap.height = 1.72
	cs.shape = cap
	cs.position = Vector3(0.0, 0.86, 0.0)
	add_child(cs)


func _make_mat(col: Color, rough: float = 0.65, metal: float = 0.05) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = col
	m.roughness = rough
	m.metallic = metal
	return m


func _build_rig() -> void:
	_rig = Node3D.new()
	_rig.name = "DriverRig"
	add_child(_rig)

	if ResourceLoader.exists(DRIVER_GLB_PATH):
		var ps := load(DRIVER_GLB_PATH) as PackedScene
		if ps != null:
			var model := ps.instantiate() as Node3D
			if model != null:
				_rig.add_child(model)
				_setup_glb_skeleton(model)
				if _skel != null:
					return
				model.queue_free()

	_build_fallback_rig()


func _setup_glb_skeleton(root: Node3D) -> void:
	for mi in root.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		m.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON

	var skels := root.find_children("*", "Skeleton3D", true, false)
	if skels.is_empty():
		return
	_skel = skels[0] as Skeleton3D
	_bone_map.clear()
	for bname in ["Hips", "Spine", "NeckHead", "ShoulderL", "ForearmL", "ShoulderR", "ForearmR", "ThighL", "ShinL", "ThighR", "ShinR"]:
		var idx := _skel.find_bone(bname)
		if idx < 0:
			continue
		var rest_t: Transform3D = _skel.get_bone_rest(idx)
		var g_basis: Basis = _skel.get_bone_global_rest(idx).basis
		_bone_map[bname] = {
			"idx": idx,
			"rest_q": rest_t.basis.get_rotation_quaternion(),
			"rest_p": rest_t.origin,
			"ax_x": (g_basis.inverse() * Vector3.RIGHT).normalized(),
			"ax_y": (g_basis.inverse() * Vector3.UP).normalized(),
		}


func _pose_bone(bname: String, rot_x: float, rot_y: float = 0.0, blend: float = 1.0, pos_offset: Vector3 = Vector3.ZERO) -> void:
	if _skel == null or not _bone_map.has(bname):
		return
	var d: Dictionary = _bone_map[bname]
	var idx: int = int(d["idx"])
	var dq := Quaternion(d["ax_x"] as Vector3, rot_x) * Quaternion(d["ax_y"] as Vector3, rot_y)
	var target_q: Quaternion = (d["rest_q"] as Quaternion) * dq
	var cur_q: Quaternion = _skel.get_bone_pose_rotation(idx)
	_skel.set_bone_pose_rotation(idx, cur_q.slerp(target_q, clampf(blend, 0.0, 1.0)))
	if bname == "Hips" or pos_offset != Vector3.ZERO:
		_skel.set_bone_pose_position(idx, (d["rest_p"] as Vector3) + pos_offset)


func _build_fallback_rig() -> void:
	var mat_jacket := _make_mat(Color(0.11, 0.19, 0.34), 0.58, 0.08)
	var mat_stripe := _make_mat(Color(0.24, 0.78, 0.72), 0.48, 0.12)
	var mat_shirt := _make_mat(Color(0.92, 0.90, 0.85), 0.72, 0.0)
	var mat_pants := _make_mat(Color(0.14, 0.16, 0.21), 0.78, 0.02)
	var mat_shoe := _make_mat(Color(0.86, 0.84, 0.80), 0.65, 0.0)
	var mat_skin := _make_mat(Color(0.82, 0.64, 0.52), 0.58, 0.0)
	var mat_hair := _make_mat(Color(0.10, 0.08, 0.07), 0.70, 0.05)
	var mat_shades := _make_mat(Color(0.04, 0.05, 0.07), 0.12, 0.60)

	# Hips & Torso (+Z forward)
	_torso = Node3D.new()
	_torso.position = Vector3(0.0, 0.92, 0.0)
	_rig.add_child(_torso)

	var jacket := MeshInstance3D.new()
	var jm := CapsuleMesh.new()
	jm.radius = 0.19
	jm.height = 0.54
	jacket.mesh = jm
	jacket.scale = Vector3(1.12, 1.0, 0.78)
	jacket.position = Vector3(0.0, 0.24, 0.0)
	jacket.set_surface_override_material(0, mat_jacket)
	_torso.add_child(jacket)

	var stripe := MeshInstance3D.new()
	var sm := BoxMesh.new()
	sm.size = Vector3(0.43, 0.07, 0.27)
	stripe.mesh = sm
	stripe.position = Vector3(0.0, 0.31, 0.01)
	stripe.set_surface_override_material(0, mat_stripe)
	_torso.add_child(stripe)

	var collar := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 0.095
	cm.bottom_radius = 0.115
	cm.height = 0.10
	collar.mesh = cm
	collar.position = Vector3(0.0, 0.51, 0.01)
	collar.set_surface_override_material(0, mat_shirt)
	_torso.add_child(collar)

	# Head + Hair + Retro Sunglasses
	_head = Node3D.new()
	_head.position = Vector3(0.0, 0.64, 0.02)
	_torso.add_child(_head)

	var skull := MeshInstance3D.new()
	var hm := SphereMesh.new()
	hm.radius = 0.135
	hm.height = 0.28
	skull.mesh = hm
	skull.set_surface_override_material(0, mat_skin)
	_head.add_child(skull)

	var hair := MeshInstance3D.new()
	var hair_m := SphereMesh.new()
	hair_m.radius = 0.142
	hair_m.height = 0.22
	hair.mesh = hair_m
	hair.position = Vector3(0.0, 0.06, -0.02)
	hair.set_surface_override_material(0, mat_hair)
	_head.add_child(hair)

	var shades := MeshInstance3D.new()
	var shm := BoxMesh.new()
	shm.size = Vector3(0.20, 0.052, 0.06)
	shades.mesh = shm
	shades.position = Vector3(0.0, 0.02, 0.118)
	shades.set_surface_override_material(0, mat_shades)
	_head.add_child(shades)

	# Left & Right Arms
	_arm_l = _make_limb(Vector3(0.25, 0.44, 0.0), 0.065, 0.48, mat_jacket, mat_skin)
	_arm_r = _make_limb(Vector3(-0.25, 0.44, 0.0), 0.065, 0.48, mat_jacket, mat_skin)
	_torso.add_child(_arm_l)
	_torso.add_child(_arm_r)

	# Left & Right Legs + Shoes
	_leg_l = _make_leg(Vector3(0.11, 0.88, 0.0), mat_pants, mat_shoe)
	_leg_r = _make_leg(Vector3(-0.11, 0.88, 0.0), mat_pants, mat_shoe)
	_rig.add_child(_leg_l)
	_rig.add_child(_leg_r)


func _make_limb(pos: Vector3, rad: float, length: float, upper_mat: StandardMaterial3D, tip_mat: StandardMaterial3D) -> Node3D:
	var pivot := Node3D.new()
	pivot.position = pos
	var sleeve := MeshInstance3D.new()
	var cap := CapsuleMesh.new()
	cap.radius = rad
	cap.height = length
	sleeve.mesh = cap
	sleeve.position = Vector3(0.0, -length * 0.42, 0.0)
	sleeve.set_surface_override_material(0, upper_mat)
	pivot.add_child(sleeve)

	var hand := MeshInstance3D.new()
	var sp := SphereMesh.new()
	sp.radius = rad * 0.92
	sp.height = rad * 1.84
	hand.mesh = sp
	hand.position = Vector3(0.0, -length * 0.88, 0.0)
	hand.set_surface_override_material(0, tip_mat)
	pivot.add_child(hand)
	return pivot


func _make_leg(pos: Vector3, pant_mat: StandardMaterial3D, shoe_mat: StandardMaterial3D) -> Node3D:
	var pivot := Node3D.new()
	pivot.position = pos
	var leg := MeshInstance3D.new()
	var cap := CapsuleMesh.new()
	cap.radius = 0.086
	cap.height = 0.78
	leg.mesh = cap
	leg.position = Vector3(0.0, -0.40, 0.0)
	leg.set_surface_override_material(0, pant_mat)
	pivot.add_child(leg)

	var shoe := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(0.13, 0.11, 0.25)
	shoe.mesh = bm
	shoe.position = Vector3(0.0, -0.82, 0.04)
	shoe.set_surface_override_material(0, shoe_mat)
	pivot.add_child(shoe)
	return pivot


func _unhandled_input(event: InputEvent) -> void:
	if not visible or _is_ui_blocking():
		_cam_dragging = false
		return
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_WHEEL_UP:
			if mb.pressed:
				_cam_dist = clampf(_cam_dist - 0.35, 2.2, 7.5)
		elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			if mb.pressed:
				_cam_dist = clampf(_cam_dist + 0.35, 2.2, 7.5)
		elif mb.button_index == MOUSE_BUTTON_RIGHT or mb.button_index == MOUSE_BUTTON_MIDDLE:
			_cam_dragging = mb.pressed
		elif mb.button_index == MOUSE_BUTTON_LEFT:
			if mb.device != InputEvent.DEVICE_ID_EMULATION and not _is_mobile_hud_owning_lmb():
				_cam_dragging = mb.pressed
	elif event is InputEventMouseMotion and _cam_dragging:
		var mm := event as InputEventMouseMotion
		if mm.device != InputEvent.DEVICE_ID_EMULATION:
			add_camera_look(mm.relative.x, mm.relative.y)
	elif event is InputEventPanGesture:
		var pg := event as InputEventPanGesture
		add_camera_look(pg.delta.x * 16.0, pg.delta.y * 12.0)
	elif event is InputEventMagnifyGesture:
		var mg := event as InputEventMagnifyGesture
		if mg.factor > 0.01:
			_cam_dist = clampf(_cam_dist / mg.factor, 2.2, 7.5)


func add_camera_look(dx: float, dy: float) -> void:
	_cam_yaw -= dx * 0.0065
	_cam_pitch = clampf(_cam_pitch - dy * 0.0052, -0.75, 0.45)
	_manual_look_cooldown = 1.35


func recenter_camera() -> void:
	_cam_yaw = rotation.y
	_cam_pitch = -0.22
	_cam_dist = 4.4
	_manual_look_cooldown = 0.0


func _physics_process(delta: float) -> void:
	if not visible:
		_cam_dragging = false
		return

	_manual_look_cooldown = maxf(0.0, _manual_look_cooldown - delta)
	if not _is_ui_blocking():
		var key_orbit := (1.0 if Input.is_action_pressed("shift_down") else 0.0) - (1.0 if Input.is_action_pressed("shift_up") else 0.0)
		if absf(key_orbit) > 0.01:
			_cam_yaw += key_orbit * 2.0 * delta
			_manual_look_cooldown = 1.0

	if not is_on_floor():
		velocity.y -= GRAVITY * delta
	else:
		if velocity.y < 0.0:
			velocity.y = -0.4

	# Combined keyboard + external test + mobile joystick move vector (x = right+, y = forward+)
	var key_fwd := Input.get_axis("brake", "accelerate")
	var key_right := Input.get_axis("steer_left", "steer_right")
	var comb_touch := touch_move + hud_move
	var mv := Vector2(clampf(key_right + comb_touch.x, -1.0, 1.0), clampf(key_fwd + comb_touch.y, -1.0, 1.0))
	if mv.length() > 1.0:
		mv = mv.normalized()

	var jump_now := Input.is_action_just_pressed("handbrake") or touch_jump_queued
	touch_jump_queued = false
	if jump_now and is_on_floor():
		velocity.y = JUMP_SPEED

	var sprinting := Input.is_key_pressed(KEY_SHIFT) or touch_sprint or hud_sprint or (comb_touch.length() > 0.85)
	var move_speed := SPRINT_SPEED if sprinting else WALK_SPEED

	# Gentle lateral auto-follow when walking/strafing without active manual look
	if not _cam_dragging and _manual_look_cooldown <= 0.0 and mv.length() > 0.25 and absf(mv.x) > 0.25:
		_cam_yaw -= mv.x * 0.85 * delta

	# Camera-aligned XZ axes: _cam_yaw points from camera forward along (sin, 0, cos)
	var cam_fwd := Vector3(sin(_cam_yaw), 0.0, cos(_cam_yaw)).normalized()
	var cam_right := cam_fwd.cross(Vector3.UP).normalized()
	var wish_dir := (cam_fwd * mv.y + cam_right * mv.x)

	if wish_dir.length() > 0.08:
		var wn := wish_dir.normalized()
		var spd := move_speed * minf(mv.length(), 1.0)
		velocity.x = lerpf(velocity.x, wn.x * spd, clampf(12.0 * delta, 0.0, 1.0))
		velocity.z = lerpf(velocity.z, wn.z * spd, clampf(12.0 * delta, 0.0, 1.0))
		# Character faces +Z along movement direction cleanly
		var target_yaw := atan2(wn.x, wn.z)
		rotation.y = lerp_angle(rotation.y, target_yaw, clampf(11.0 * delta, 0.0, 1.0))
	else:
		velocity.x = lerpf(velocity.x, 0.0, clampf(11.0 * delta, 0.0, 1.0))
		velocity.z = lerpf(velocity.z, 0.0, clampf(11.0 * delta, 0.0, 1.0))

	move_and_slide()

	if global_position.y < -2.5 and not (get_meta("in_interior", false) == true):
		if car_ref != null:
			global_position = car_ref.global_transform * Vector3(1.85, 0.6, 0.0)
		velocity = Vector3.ZERO

	_animate_stride(delta, sprinting)


func _animate_stride(delta: float, sprinting: bool) -> void:
	var h_spd := Vector2(velocity.x, velocity.z).length()
	_idle_t += delta

	if _skel != null:
		var k_blend := clampf(14.0 * delta, 0.0, 1.0)
		if h_spd > 0.35 and is_on_floor():
			var freq := 10.6 if sprinting else 7.8
			_walk_phase += delta * freq
			var amp := clampf(h_spd / WALK_SPEED, 0.25, 1.2) * (0.64 if sprinting else 0.46)
			var swing := sin(_walk_phase) * amp
			# +X axis rotates downward limbs BACKWARD; negative X swings them FORWARD!
			var knee_l := maxf(0.0, sin(_walk_phase + 0.55)) * (0.95 if sprinting else 0.62) + 0.10
			var knee_r := maxf(0.0, -sin(_walk_phase + 0.55)) * (0.95 if sprinting else 0.62) + 0.10
			var elbow_base := -0.92 if sprinting else -0.48
			_pose_bone("Hips", 0.0, swing * 0.10, k_blend, Vector3(0.0, absf(cos(_walk_phase)) * 0.036 - 0.015, 0.0))
			_pose_bone("Spine", 0.16 if sprinting else 0.06, -swing * 0.16, k_blend)
			_pose_bone("NeckHead", -0.08 if sprinting else -0.02, swing * 0.08, k_blend)
			_pose_bone("ThighL", -swing, 0.0, k_blend)
			_pose_bone("ShinL", knee_l, 0.0, k_blend)
			_pose_bone("ThighR", swing, 0.0, k_blend)
			_pose_bone("ShinR", knee_r, 0.0, k_blend)
			_pose_bone("ShoulderL", swing * 0.78, 0.0, k_blend)
			_pose_bone("ForearmL", elbow_base - maxf(0.0, -swing) * 0.42, 0.0, k_blend)
			_pose_bone("ShoulderR", -swing * 0.78, 0.0, k_blend)
			_pose_bone("ForearmR", elbow_base - maxf(0.0, swing) * 0.42, 0.0, k_blend)

			_step_accum += h_spd * delta
			var stride_len := 1.55 if sprinting else 1.28
			if _step_accum >= stride_len:
				_step_accum = 0.0
				if car_audio != null and car_audio.has_method("play_footstep"):
					car_audio.call("play_footstep", sprinting)
		elif not is_on_floor():
			var air_blend := clampf(10.0 * delta, 0.0, 1.0)
			_pose_bone("Hips", 0.04, 0.0, air_blend, Vector3.ZERO)
			_pose_bone("Spine", 0.10, 0.0, air_blend)
			_pose_bone("NeckHead", -0.06, 0.0, air_blend)
			_pose_bone("ThighL", -0.46, 0.0, air_blend)
			_pose_bone("ShinL", 0.76, 0.0, air_blend)
			_pose_bone("ThighR", 0.30, 0.0, air_blend)
			_pose_bone("ShinR", 0.38, 0.0, air_blend)
			_pose_bone("ShoulderL", -0.42, 0.0, air_blend)
			_pose_bone("ForearmL", -0.65, 0.0, air_blend)
			_pose_bone("ShoulderR", -0.25, 0.0, air_blend)
			_pose_bone("ForearmR", -0.65, 0.0, air_blend)
		else:
			_step_accum = 0.65
			var id_blend := clampf(10.0 * delta, 0.0, 1.0)
			var breath := sin(_idle_t * 2.1) * 0.018
			_pose_bone("Hips", 0.0, 0.0, id_blend, Vector3(0.0, breath * 0.35, 0.0))
			_pose_bone("Spine", breath * 0.6, sin(_idle_t * 0.9) * 0.025, id_blend)
			_pose_bone("NeckHead", -breath * 0.4, -sin(_idle_t * 0.9) * 0.02, id_blend)
			_pose_bone("ThighL", -0.02, 0.0, id_blend)
			_pose_bone("ShinL", 0.05, 0.0, id_blend)
			_pose_bone("ThighR", 0.02, 0.0, id_blend)
			_pose_bone("ShinR", 0.05, 0.0, id_blend)
			_pose_bone("ShoulderL", sin(_idle_t * 1.8) * 0.025, 0.0, id_blend)
			_pose_bone("ForearmL", -0.18, 0.0, id_blend)
			_pose_bone("ShoulderR", -sin(_idle_t * 1.8) * 0.025, 0.0, id_blend)
			_pose_bone("ForearmR", -0.18, 0.0, id_blend)
		return

	if h_spd > 0.35 and is_on_floor():
		var freq := 10.5 if sprinting else 7.6
		_walk_phase += delta * freq
		var swing := clampf(h_spd / WALK_SPEED, 0.25, 1.2) * (0.68 if sprinting else 0.52)
		var leg_a := sin(_walk_phase) * swing
		_leg_l.rotation.x = leg_a
		_leg_r.rotation.x = -leg_a
		_arm_l.rotation.x = -leg_a * 0.85
		_arm_r.rotation.x = leg_a * 0.85
		_torso.position.y = 0.92 + absf(cos(_walk_phase)) * 0.032
		_torso.rotation.x = 0.10 if sprinting else 0.04

		_step_accum += h_spd * delta
		var stride_len := 1.55 if sprinting else 1.28
		if _step_accum >= stride_len:
			_step_accum = 0.0
			if car_audio != null and car_audio.has_method("play_footstep"):
				car_audio.call("play_footstep", sprinting)
	elif not is_on_floor():
		_leg_l.rotation.x = lerpf(_leg_l.rotation.x, 0.40, clampf(9.0 * delta, 0.0, 1.0))
		_leg_r.rotation.x = lerpf(_leg_r.rotation.x, -0.30, clampf(9.0 * delta, 0.0, 1.0))
		_arm_l.rotation.x = lerpf(_arm_l.rotation.x, -0.45, clampf(9.0 * delta, 0.0, 1.0))
		_arm_r.rotation.x = lerpf(_arm_r.rotation.x, -0.45, clampf(9.0 * delta, 0.0, 1.0))
	else:
		_step_accum = 0.65
		_leg_l.rotation.x = lerpf(_leg_l.rotation.x, 0.0, clampf(10.0 * delta, 0.0, 1.0))
		_leg_r.rotation.x = lerpf(_leg_r.rotation.x, 0.0, clampf(10.0 * delta, 0.0, 1.0))
		_arm_l.rotation.x = lerpf(_arm_l.rotation.x, sin(_idle_t * 1.8) * 0.03, clampf(10.0 * delta, 0.0, 1.0))
		_arm_r.rotation.x = lerpf(_arm_r.rotation.x, -sin(_idle_t * 1.8) * 0.03, clampf(10.0 * delta, 0.0, 1.0))
		_torso.position.y = 0.92 + sin(_idle_t * 2.2) * 0.01
		_torso.rotation.x = lerpf(_torso.rotation.x, 0.0, clampf(10.0 * delta, 0.0, 1.0))


func update_camera(cam: Camera3D, delta: float) -> void:
	if cam == null:
		return
	var inside: bool = (get_meta("in_interior", false) == true)
	var focus := global_position + Vector3(0.0, 1.38 if inside else 1.42, 0.0)
	var dist := clampf(_cam_dist, 1.9, 3.6) if inside else clampf(_cam_dist, 2.2, 7.5)
	var horiz := cos(_cam_pitch) * dist
	var back_dir := Vector3(sin(_cam_yaw), 0.0, cos(_cam_yaw))
	var offset := -back_dir * horiz + Vector3(0.0, -sin(_cam_pitch) * dist + (0.35 if inside else 0.55), 0.0)
	var desired := focus + offset

	# Wall/building occlusion pull-in raycast
	var space := get_world_3d().direct_space_state
	if space != null:
		var q := PhysicsRayQueryParameters3D.create(focus, desired)
		var excl: Array[RID] = [get_rid()]
		if car_ref is CollisionObject3D:
			excl.append((car_ref as CollisionObject3D).get_rid())
		q.exclude = excl
		var hit := space.intersect_ray(q)
		if not hit.is_empty():
			var hp: Vector3 = hit["position"]
			desired = hp.lerp(focus, 0.28)

	if inside and cam.global_position.distance_to(desired) > 12.0:
		cam.global_position = desired
	else:
		cam.global_position = cam.global_position.lerp(desired, clampf(10.0 * delta, 0.0, 1.0))
	cam.look_at(focus + Vector3(0.0, 0.08, 0.0), Vector3.UP)
