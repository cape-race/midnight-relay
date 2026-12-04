class_name VehicleTelemetryData
extends RefCounted

## Real-time powertrain, Adaptive Cruise Control (ACC), and Self-Driving / ADAS telemetry.

# Powertrain
var speed_kmh: float = 0.0
var forward_speed_mps: float = 0.0
var longitudinal_accel_mps2: float = 0.0
var transmission_manual: bool = false
var gear: int = 1  # -1 = R, 1..5
var gear_label: String = "D1"
var gear_ratio: float = 3.45
var rpm: float = 900.0
var rpm_norm: float = 0.14
var torque_nm: float = 0.0
var throttle_pct: float = 0.0
var brake_pct: float = 0.0
var fuel_pct: float = 100.0
var steer_wheel_deg: float = 0.0
var rev_limiter_hit: bool = false
var shift_hint: String = ""  # "", "UP", "DOWN"
var shift_window_norm: float = 0.0
var shift_timing_state: String = "BUILDING"  # "BUILDING", "OPTIMAL", "REDLINE", "LUGGING"
var last_shift_feedback: String = ""
var last_shift_ms: int = 0
var last_shift_timer: float = 0.0
var gear_speed_lo_kmh: float = 0.0
var gear_speed_hi_kmh: float = 52.0

# Adaptive Cruise Control (ACC)
var cruise_active: bool = false
var cruise_set_kmh: float = 60.0
var cruise_error_kmh: float = 0.0
var acc_lead_dist_m: float = -1.0  # -1 = clear lane ahead
var acc_lead_speed_kmh: float = 0.0
var acc_headway_sec: float = 9.9
var acc_target_kmh: float = 60.0
var acc_braking: bool = false

# Self-Driving & Tesla-Style Driver Assistance Warnings
var sd_active: bool = false
var lane_offset_m: float = 0.0
var heading_error_deg: float = 0.0
var path_curvature_deg_m: float = 0.0
var lookahead_dist_m: float = 12.0
var signal_state: String = "CLEAR"  # CLEAR / GREEN / AMBER / RED
var sd_confidence_pct: float = 100.0
var hands_off_sec: float = 0.0
var adas_alert_level: int = 0  # 0 = NOMINAL, 1 = ATTENTION, 2 = TAKEOVER
var adas_alert_reason: String = ""
var adas_min_risk_braking: bool = false

# GT Drift telemetry
var is_drifting: bool = false
var drift_angle_deg: float = 0.0
var drift_score: float = 0.0


func to_dict() -> Dictionary:
	return {
		"speed_kmh": speed_kmh,
		"longitudinal_accel_mps2": longitudinal_accel_mps2,
		"transmission_manual": transmission_manual,
		"gear": gear,
		"gear_label": gear_label,
		"gear_ratio": gear_ratio,
		"rpm": rpm,
		"rpm_norm": rpm_norm,
		"torque_nm": torque_nm,
		"throttle_pct": throttle_pct,
		"brake_pct": brake_pct,
		"fuel_pct": fuel_pct,
		"steer_wheel_deg": steer_wheel_deg,
		"rev_limiter_hit": rev_limiter_hit,
		"shift_hint": shift_hint,
		"shift_window_norm": shift_window_norm,
		"shift_timing_state": shift_timing_state,
		"last_shift_feedback": last_shift_feedback,
		"last_shift_ms": last_shift_ms,
		"last_shift_timer": last_shift_timer,
		"gear_speed_lo_kmh": gear_speed_lo_kmh,
		"gear_speed_hi_kmh": gear_speed_hi_kmh,
		"cruise_active": cruise_active,
		"cruise_set_kmh": cruise_set_kmh,
		"cruise_error_kmh": cruise_error_kmh,
		"acc_lead_dist_m": acc_lead_dist_m,
		"acc_lead_speed_kmh": acc_lead_speed_kmh,
		"acc_headway_sec": acc_headway_sec,
		"acc_target_kmh": acc_target_kmh,
		"acc_braking": acc_braking,
		"sd_active": sd_active,
		"lane_offset_m": lane_offset_m,
		"heading_error_deg": heading_error_deg,
		"path_curvature_deg_m": path_curvature_deg_m,
		"lookahead_dist_m": lookahead_dist_m,
		"signal_state": signal_state,
		"sd_confidence_pct": sd_confidence_pct,
		"hands_off_sec": hands_off_sec,
		"adas_alert_level": adas_alert_level,
		"adas_alert_reason": adas_alert_reason,
		"adas_min_risk_braking": adas_min_risk_braking,
		"is_drifting": is_drifting,
		"drift_angle_deg": drift_angle_deg,
		"drift_score": drift_score,
	}
