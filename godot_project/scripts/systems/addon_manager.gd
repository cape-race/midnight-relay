class_name AddonManager
extends Node

## Manages Zero-Bloat Base Core + On-Demand Modular CDN & Community Packs:
##  - Fetches / caches remote catalog manifests (HTTPRequest) or local catalog.json
##  - Mounts .pck resource packs via ProjectSettings.load_resource_pack()
##  - Registers sandboxed JSON community missions with MissionManager
##  - Tracks progressive capabilities (buildings interiors, NPCs, marine boats, vehicles)
##  - Supports user://community_missions/ creation, local .json/.pck import & cache clearing

signal catalog_updated
signal world_content_changed
signal pack_state_changed(pack_id: String, installed: bool, message: String)

const CATALOG_PATH := "res://data/addons/catalog.json"
const ADDONS_DIR := "user://addons"
const INSTALLED_INDEX_PATH := "user://addons/installed.json"
const COMMUNITY_MISSIONS_DIR := "user://community_missions"

var mission_manager: MissionManager = null
var catalog_data: Dictionary = {}
var packs: Array[Dictionary] = []
var installed_map: Dictionary = {}
var world_placements: Dictionary = {}
var capabilities: Dictionary = {
	"core_driving": true,
	"pacific_bay": true,
	"st_johns": true,
	"mission_packs": false,
	"marine": false,
	"interiors": false,
	"characters": false,
	"vehicles": false,
}

var _http: HTTPRequest = null
var _busy_pack_id: String = ""


func _exit_tree() -> void:
	if _http != null and is_instance_valid(_http):
		_http.cancel_request()


func initialize(mgr: MissionManager) -> void:
	mission_manager = mgr
	DirAccess.make_dir_recursive_absolute(ADDONS_DIR)
	DirAccess.make_dir_recursive_absolute(COMMUNITY_MISSIONS_DIR)
	_load_catalog()
	_load_installed_index()
	_mount_existing_installed()
	_load_user_community_missions()
	_rebuild_capabilities()
	catalog_updated.emit()


func _read_text(path: String) -> String:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return ""
	var txt := f.get_as_text()
	f.close()
	return txt


func _load_catalog() -> void:
	packs.clear()
	if not FileAccess.file_exists(CATALOG_PATH):
		return
	var txt := _read_text(CATALOG_PATH)
	var parsed: Variant = JSON.parse_string(txt)
	if parsed is Dictionary:
		catalog_data = parsed as Dictionary
		var arr: Variant = catalog_data.get("packs", [])
		if arr is Array:
			for item in arr:
				if item is Dictionary:
					packs.append(item as Dictionary)


func _load_installed_index() -> void:
	installed_map.clear()
	if not FileAccess.file_exists(INSTALLED_INDEX_PATH):
		return
	var txt := _read_text(INSTALLED_INDEX_PATH)
	var parsed: Variant = JSON.parse_string(txt)
	if parsed is Dictionary:
		installed_map = parsed as Dictionary


func _save_installed_index() -> void:
	DirAccess.make_dir_recursive_absolute(ADDONS_DIR)
	var f := FileAccess.open(INSTALLED_INDEX_PATH, FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(installed_map, "\t"))
		f.close()


func _mount_existing_installed() -> void:
	for pid_val in installed_map.keys():
		var pid := str(pid_val)
		var rec: Dictionary = installed_map[pid]
		var local_file := str(rec.get("local_path", ""))
		if local_file != "" and FileAccess.file_exists(local_file):
			_mount_pack_file(pid, local_file)


func _load_user_community_missions() -> void:
	var da := DirAccess.open(COMMUNITY_MISSIONS_DIR)
	if da == null:
		return
	da.list_dir_begin()
	var fname := da.get_next()
	while fname != "":
		if not da.current_is_dir() and fname.to_lower().ends_with(".json"):
			var fpath := COMMUNITY_MISSIONS_DIR.path_join(fname)
			_mount_json_pack("user_" + fname.get_basename(), fpath)
		fname = da.get_next()
	da.list_dir_end()


func _rebuild_capabilities() -> void:
	capabilities = {
		"core_driving": true,
		"pacific_bay": true,
		"st_johns": true,
		"mission_packs": false,
		"marine": false,
		"interiors": false,
		"characters": false,
		"vehicles": false,
	}
	for pid_val in installed_map.keys():
		var rec: Dictionary = installed_map[str(pid_val)]
		var caps: Variant = rec.get("capabilities", [])
		if caps is Array:
			for c in caps:
				capabilities[str(c)] = true


func get_capabilities() -> Dictionary:
	return capabilities.duplicate()


func get_world_placements() -> Dictionary:
	return world_placements.duplicate(true)


func get_catalog_packs() -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for p in packs:
		var d := p.duplicate(true)
		var pid := str(d.get("id", ""))
		d["installed"] = installed_map.has(pid)
		if installed_map.has(pid):
			var rec: Dictionary = installed_map[pid]
			d["sha256"] = str(rec.get("sha256", ""))
		out.append(d)
	return out


func is_pack_installed(pack_id: String) -> bool:
	return installed_map.has(pack_id)


func install_pack(pack_id: String) -> Dictionary:
	var spec: Dictionary = {}
	for p in packs:
		if str(p.get("id", "")) == pack_id:
			spec = p
			break
	if spec.is_empty():
		return {"ok": false, "message": "Unknown pack '%s'" % pack_id}

	var delivery := str(spec.get("delivery", "cdn_preview"))
	var dl_url := str(spec.get("download_url", ""))
	if delivery == "local_bundle":
		var src := str(spec.get("bundle_path", ""))
		if src == "" or not FileAccess.file_exists(src):
			return {"ok": false, "message": "Missing bundle: %s" % src}
		var dest_dir := ADDONS_DIR.path_join(pack_id)
		DirAccess.make_dir_recursive_absolute(dest_dir)
		var dest := dest_dir.path_join(src.get_file())
		var bytes := FileAccess.get_file_as_bytes(src)
		var wf := FileAccess.open(dest, FileAccess.WRITE)
		if wf != null:
			wf.store_buffer(bytes)
			wf.close()
		var sha := FileAccess.get_sha256(dest)
		var count := _mount_pack_file(pack_id, dest)
		installed_map[pack_id] = {
			"local_path": dest,
			"sha256": sha,
			"capabilities": spec.get("capabilities", []),
			"version": str(spec.get("version", "1.0.0")),
		}
		_save_installed_index()
		_rebuild_capabilities()
		var msg := "Installed %s (%d missions mounted)" % [str(spec.get("title", pack_id)), count]
		pack_state_changed.emit(pack_id, true, msg)
		catalog_updated.emit()
		return {"ok": true, "message": msg, "missions_added": count}

	elif dl_url != "":
		return _start_cdn_download(pack_id, spec, dl_url)

	var preview_msg := "CDN Module Ready — point catalog download_url to live Cloudflare R2 / GitHub Release .pck to stream (%s)" % str(spec.get("size_label", ""))
	pack_state_changed.emit(pack_id, false, preview_msg)
	return {"ok": false, "preview": true, "message": preview_msg}


func _start_cdn_download(pack_id: String, spec: Dictionary, url: String) -> Dictionary:
	if _busy_pack_id != "":
		return {"ok": false, "message": "Download already in progress (%s)" % _busy_pack_id}
	if _http == null:
		_http = HTTPRequest.new()
		_http.timeout = 20.0
		add_child(_http)
	_busy_pack_id = pack_id
	var dest_dir := ADDONS_DIR.path_join(pack_id)
	DirAccess.make_dir_recursive_absolute(dest_dir)
	var ext := url.get_extension()
	if ext == "":
		ext = "pck"
	var dest := dest_dir.path_join(pack_id + "." + ext)
	_http.download_file = dest
	for conn in _http.request_completed.get_connections():
		_http.request_completed.disconnect(conn["callable"])
	_http.request_completed.connect(func(result: int, code: int, _hdrs: PackedStringArray, _body: PackedByteArray) -> void:
		_on_pack_downloaded(pack_id, spec, dest, result, code)
	)
	var err := _http.request(url)
	if err != OK:
		_busy_pack_id = ""
		return {"ok": false, "message": "HTTP request error: %d" % err}
	return {"ok": true, "downloading": true, "message": "Streaming %s from CDN..." % pack_id}


func _on_pack_downloaded(pack_id: String, spec: Dictionary, dest: String, result: int, code: int) -> void:
	_busy_pack_id = ""
	if result != HTTPRequest.RESULT_SUCCESS or code < 200 or code >= 300:
		pack_state_changed.emit(pack_id, false, "CDN fetch failed (HTTP %d)" % code)
		return
	var expected_sha := str(spec.get("sha256", ""))
	var actual_sha := FileAccess.get_sha256(dest)
	if expected_sha != "" and expected_sha != actual_sha:
		DirAccess.remove_absolute(dest)
		pack_state_changed.emit(pack_id, false, "Checksum mismatch — rejected")
		return
	var count := _mount_pack_file(pack_id, dest)
	installed_map[pack_id] = {
		"local_path": dest,
		"sha256": actual_sha,
		"capabilities": spec.get("capabilities", []),
		"version": str(spec.get("version", "1.0.0")),
	}
	_save_installed_index()
	_rebuild_capabilities()
	pack_state_changed.emit(pack_id, true, "Downloaded & mounted %s (%d missions)" % [pack_id, count])
	catalog_updated.emit()


func sync_remote_catalog(url: String) -> Dictionary:
	if url == "":
		return {"ok": false, "message": "Provide a CDN catalog.json URL to sync live."}
	if _http == null:
		_http = HTTPRequest.new()
		_http.timeout = 12.0
		add_child(_http)
	_http.download_file = ""
	for conn in _http.request_completed.get_connections():
		_http.request_completed.disconnect(conn["callable"])
	_http.request_completed.connect(func(result: int, code: int, _hdrs: PackedStringArray, body: PackedByteArray) -> void:
		if result != HTTPRequest.RESULT_SUCCESS or code < 200 or code >= 300:
			pack_state_changed.emit("", false, "Catalog sync offline (HTTP %d)" % code)
			return
		var parsed: Variant = JSON.parse_string(body.get_string_from_utf8())
		if parsed is Dictionary and (parsed as Dictionary).has("packs"):
			catalog_data = parsed as Dictionary
			packs.clear()
			for item in catalog_data.get("packs", []):
				if item is Dictionary:
					packs.append(item as Dictionary)
			catalog_updated.emit()
			pack_state_changed.emit("", true, "Synced %d packs from CDN" % packs.size())
	)
	var err := _http.request(url)
	if err != OK:
		return {"ok": false, "message": "Sync failed (%d)" % err}
	return {"ok": true, "message": "Syncing CDN catalog..."}


func uninstall_pack(pack_id: String) -> bool:
	if not installed_map.has(pack_id):
		return false
	var rec: Dictionary = installed_map[pack_id]
	var local_file := str(rec.get("local_path", ""))
	if local_file != "" and FileAccess.file_exists(local_file):
		DirAccess.remove_absolute(local_file)
	var pdir := ADDONS_DIR.path_join(pack_id)
	if DirAccess.dir_exists_absolute(pdir):
		DirAccess.remove_absolute(pdir)
	installed_map.erase(pack_id)
	world_placements.erase(pack_id)
	_save_installed_index()
	if mission_manager != null:
		mission_manager.unregister_pack_missions(pack_id)
	_rebuild_capabilities()
	world_content_changed.emit()
	pack_state_changed.emit(pack_id, false, "Cleared cached pack: %s" % pack_id)
	catalog_updated.emit()
	return true


func import_external_pack(abs_path: String) -> Dictionary:
	if abs_path == "" or not FileAccess.file_exists(abs_path):
		return {"ok": false, "message": "File not found"}
	var low := abs_path.to_lower()
	if low.ends_with(".pck"):
		var ok := ProjectSettings.load_resource_pack(abs_path, false)
		if ok:
			var pid := "pck_" + abs_path.get_file().get_basename()
			installed_map[pid] = {
				"local_path": abs_path,
				"sha256": FileAccess.get_sha256(abs_path),
				"capabilities": ["vehicles", "mission_packs"],
				"version": "1.0.0",
			}
			_save_installed_index()
			_rebuild_capabilities()
			catalog_updated.emit()
			return {"ok": true, "message": "Mounted .pck asset pack: " + abs_path.get_file()}
		return {"ok": false, "message": "Failed to mount .pck resource pack"}
	elif low.ends_with(".json"):
		var bytes := FileAccess.get_file_as_bytes(abs_path)
		var dest := COMMUNITY_MISSIONS_DIR.path_join(abs_path.get_file())
		var wf := FileAccess.open(dest, FileAccess.WRITE)
		if wf != null:
			wf.store_buffer(bytes)
			wf.close()
		var pid := "user_" + abs_path.get_file().get_basename()
		var cnt := _mount_json_pack(pid, dest)
		_rebuild_capabilities()
		catalog_updated.emit()
		return {"ok": cnt > 0, "message": "Imported %d missions from %s" % [cnt, abs_path.get_file()]}
	return {"ok": false, "message": "Expected .json or .pck pack"}


func create_community_mission(title: String, author: String, subtitle: String, pos: Vector3, landmark_id: String = "") -> Dictionary:
	var clean_title := title.strip_edges()
	if clean_title == "":
		return {"ok": false, "message": "Mission title required"}
	var clean_author := author.strip_edges()
	if clean_author == "":
		clean_author = "Community Driver"
	var clean_sub := subtitle.strip_edges()
	if clean_sub == "":
		clean_sub = "Custom Pacific Bay community destination by %s." % clean_author

	var slug := clean_title.to_lower().replace(" ", "_")
	for ch in ["/", "\\", ":", ".", "?", "*", "\""]:
		slug = slug.replace(ch, "")
	if slug == "":
		slug = "custom_drive"
	var mid := "user_%s_%d" % [slug.substr(0, 18), int(Time.get_unix_time_from_system()) % 10000]

	var doc := {
		"schema_version": 1,
		"pack_id": mid,
		"title": clean_title,
		"author": clean_author,
		"capabilities": ["mission_packs"],
		"missions": [
			{
				"id": mid,
				"title": clean_title,
				"author": clean_author,
				"subtitle": clean_sub,
				"requires_packs": [],
				"steps": [
					{
						"landmark_id": landmark_id,
						"label": "Drive to " + clean_title,
						"pos": [snappedf(pos.x, 0.1), snappedf(pos.y, 0.1), snappedf(pos.z, 0.1)],
						"radius": 22.0,
						"require_stop": true,
						"hint": "Created by " + clean_author,
					}
				],
			}
		],
	}
	DirAccess.make_dir_recursive_absolute(COMMUNITY_MISSIONS_DIR)
	var path := COMMUNITY_MISSIONS_DIR.path_join(mid + ".json")
	var wf := FileAccess.open(path, FileAccess.WRITE)
	if wf == null:
		return {"ok": false, "message": "Could not write %s" % path}
	wf.store_string(JSON.stringify(doc, "\t"))
	wf.close()
	var cnt := _mount_json_pack(mid, path)
	capabilities["mission_packs"] = true
	catalog_updated.emit()
	return {"ok": cnt > 0, "id": mid, "path": path, "message": "Saved & live in Tasks [J]: " + path.get_file()}


func delete_user_mission_file(path: String) -> void:
	if path != "" and FileAccess.file_exists(path):
		DirAccess.remove_absolute(path)


func _mount_pack_file(pack_id: String, file_path: String) -> int:
	var low := file_path.to_lower()
	if low.ends_with(".pck"):
		var ok := ProjectSettings.load_resource_pack(file_path, false)
		if not ok:
			return 0
		var manifest := "res://addons/%s/manifest.json" % pack_id
		if FileAccess.file_exists(manifest):
			return _mount_json_pack(pack_id, manifest)
		return 1
	elif low.ends_with(".json"):
		return _mount_json_pack(pack_id, file_path)
	return 0


func _mount_json_pack(pack_id: String, json_path: String) -> int:
	if not FileAccess.file_exists(json_path):
		return 0
	var txt := _read_text(json_path)
	var parsed: Variant = JSON.parse_string(txt)
	if not (parsed is Dictionary):
		return 0
	var d := parsed as Dictionary
	if int(d.get("schema_version", 1)) != 1:
		return 0
	var total := 0
	var arr: Variant = d.get("missions", [])
	if arr is Array and mission_manager != null:
		total += mission_manager.register_community_missions(pack_id, arr as Array)
	var objs: Variant = d.get("world_objects", [])
	var ints: Variant = d.get("interiors", [])
	var obj_arr: Array = objs as Array if objs is Array else []
	var int_arr: Array = ints as Array if ints is Array else []
	if not obj_arr.is_empty() or not int_arr.is_empty():
		world_placements[pack_id] = {
			"world_objects": obj_arr,
			"interiors": int_arr,
		}
		total += obj_arr.size() + int_arr.size()
		world_content_changed.emit()
	return total
