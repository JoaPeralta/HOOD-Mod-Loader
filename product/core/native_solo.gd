extends RefCounted

const Boot = preload("native_boot.gd")
const Save = preload("native_save.gd")

const MODE_LABEL := "Solo (loopback)"
const DENIAL := "Multiplayer is unavailable in a managed solo session."

static func start_loopback(peer: ENetMultiplayerPeer) -> Error:
	peer.set_bind_ip("127.0.0.1")
	var result := peer.create_server(0, 1)
	if result == OK:
		peer.refuse_new_connections = true
	return result

static func steam_mode() -> bool:
	return OS.get_environment("HOOD_LOADER_INSTALL_MODE") == "steam-permanent" \
		and OS.get_environment("HOOD_LOADER_MODE") == "play"

static func steam_allowed(net: Node) -> bool:
	if not steam_mode() or not is_instance_valid(net):
		return false
	var loader := net.get_node_or_null("/root/HoodLoader")
	var steam := Engine.get_singleton("Steam") if Engine.has_singleton("Steam") else null
	return is_instance_valid(loader) and loader.get("active") == true and loader.get("overlay_verified") == true \
		and Save.valid_session(OS.get_environment("HOOD_SLOT_SESSION")) and Boot.entitled(net, steam)

static func current_slot_proof(node: Node) -> Dictionary:
	var saved := node.get_node_or_null("/root/SaveGame")
	if not is_instance_valid(saved):
		return {}
	var selected: Variant = saved.get("slot_index")
	if typeof(selected) != TYPE_INT or selected < 1 or selected > 4:
		return {}
	return slot_proof(saved, selected)

static func slot_proof(node: Node, slot: int) -> Dictionary:
	var path := Save.external_slot(node, slot)
	if path.is_empty() or FileAccess.file_exists(path + ".tmp"):
		return {}
	var exists := FileAccess.file_exists(path)
	var content := FileAccess.get_sha256(path) if exists else ""
	if exists and content.length() != 64:
		return {}
	return {"slot": slot, "sha256": content}

static func take_host_slot(net: Node) -> Dictionary:
	var loader := net.get_node_or_null("/root/HoodLoader")
	var proof: Dictionary = loader.call("take_coop_slot") if is_instance_valid(loader) and loader.has_method("take_coop_slot") else {}
	return proof if not proof.is_empty() and proof == current_slot_proof(net) else {}

static func valid_compatibility_sha(value: String) -> bool:
	if value.length() != 64:
		return false
	for character in value:
		if not "0123456789abcdef".contains(character):
			return false
	return true
