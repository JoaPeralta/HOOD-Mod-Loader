extends RefCounted

const MODE_LABEL := "Solo (loopback)"
const DENIAL := "Multiplayer is unavailable in a managed solo session."

static func start_loopback(peer: ENetMultiplayerPeer) -> Error:
	peer.set_bind_ip("127.0.0.1")
	var result := peer.create_server(0, 1)
	if result == OK:
		peer.refuse_new_connections = true
	return result
