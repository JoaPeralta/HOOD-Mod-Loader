extends RefCounted

const HEADER := "hood_modular"

static func slot_name(slot: int) -> String:
	return "slot_%d.json" % slot

static func slot_number(path: String) -> int:
	var filename := path.replace("\\", "/").get_file()
	for slot in range(1, 5):
		if filename == slot_name(slot):
			return slot
	return 0

static func portable_path(path: String) -> String:
	return path.replace("\\", "/").simplify_path().to_lower()

static func valid_session(session: String) -> bool:
	if session.length() != 32:
		return false
	for character in session:
		if not "0123456789abcdef".contains(character):
			return false
	return true

static func absolute_disk_path(path: String) -> bool:
	var normalized := path.replace("\\", "/")
	return normalized.is_absolute_path() and not normalized.contains("://")

static func external_slot(save: Node, slot: int) -> String:
	var loader := save.get_node_or_null("/root/HoodLoader")
	var directory := OS.get_environment("HOOD_NATIVE_SLOTS")
	if slot < 1 or slot > 4 or not valid_session(OS.get_environment("HOOD_SLOT_SESSION")) or not absolute_disk_path(directory):
		return ""
	if not is_instance_valid(loader) or loader.get("active") != true:
		return ""
	return directory.path_join(slot_name(slot))

static func retain_header(save: Node, fresh: Dictionary, present: bool, previous: Variant, slot: int) -> void:
	if present:
		fresh[HEADER] = previous
	var loader := save.get_node_or_null("/root/HoodLoader")
	if slot < 1 or slot > 4 or not is_instance_valid(loader) or loader.get("active") != true:
		return
	if present and (not loader.has_method("can_replace_save_header") or loader.call("can_replace_save_header", previous, slot) != true):
		return
	var manifest: Variant = loader.get("manifest")
	if not manifest is Dictionary:
		return
	var owned: Variant = manifest.get("save_header")
	if owned is Dictionary and owned.get("format") == "hood-modular.slot":
		var schema: Variant = owned.get("schema")
		if (typeof(schema) == TYPE_INT or typeof(schema) == TYPE_FLOAT) and schema == 1:
			var header: Dictionary = owned.duplicate(true)
			header["schema"] = 1
			fresh[HEADER] = header

static func record_write(destination: String, contents: String) -> void:
	var session := OS.get_environment("HOOD_SLOT_SESSION")
	var directory := OS.get_environment("HOOD_NATIVE_SLOTS")
	var case_directory := OS.get_environment("HOOD_LOADER_CASE")
	if not valid_session(session) or not absolute_disk_path(directory) or not absolute_disk_path(case_directory):
		return
	var slot := slot_number(destination)
	if slot == 0 or portable_path(destination) != portable_path(directory.path_join(slot_name(slot))):
		return
	var sha := contents.sha256_text()
	if FileAccess.get_sha256(destination) != sha:
		return
	var final_path := case_directory.path_join("slot-write-%d.json" % slot)
	var scratch_path := final_path + "." + Crypto.new().generate_random_bytes(16).hex_encode() + ".tmp"
	var file := FileAccess.open(scratch_path, FileAccess.WRITE)
	if not file:
		return
	var stored := file.store_string(JSON.stringify({"session": session, "sha": sha, "slot": slot}))
	file.close()
	if not stored or DirAccess.rename_absolute(scratch_path, final_path) != OK:
		DirAccess.remove_absolute(scratch_path)
