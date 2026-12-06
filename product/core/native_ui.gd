extends RefCounted

static func observe_hud(hud: Node) -> void:
	var loader := hud.get_node_or_null("/root/HoodLoader")
	if is_instance_valid(loader) and loader.has_method("hud_observed"):
		loader.call_deferred("hud_observed", hud)

static func request_slot(menu: Node, slot: int, retry: Callable) -> bool:
	var loader := menu.get_node_or_null("/root/HoodLoader")
	if not is_instance_valid(loader):
		return OS.get_environment("HOOD_SLOT_SESSION").is_empty()
	return loader.has_method("authorize_slot") and loader.call("authorize_slot", slot, retry) == true

static func decorate_slot(menu: Node, tile: Control, slot: int) -> void:
	var loader := menu.get_node_or_null("/root/HoodLoader")
	if is_instance_valid(loader) and loader.has_method("decorate_slot_tile"):
		loader.call("decorate_slot_tile", tile, slot)

static func attach_mods_row(menu: Node, stock_row: Control, stock_button: Button, bind_route: Callable) -> void:
	var loader := menu.get_node_or_null("/root/HoodLoader")
	if not is_instance_valid(loader) or not loader.has_method("open_mods"):
		return
	if not stock_row.is_ancestor_of(stock_button) or not bind_route.is_valid():
		return
	var parent := stock_row.get_parent()
	if not is_instance_valid(parent) or parent.has_node("ModsRow"):
		return
	var row := stock_row.duplicate(0) as Control
	if not is_instance_valid(row):
		return
	var button := row.get_node_or_null(stock_row.get_path_to(stock_button)) as Button
	if not is_instance_valid(button):
		row.free()
		return
	row.unique_name_in_owner = false
	row.name = &"ModsRow"
	button.unique_name_in_owner = false
	button.name = &"ModsButton"
	button.text = "MODS"
	var index := stock_row.get_index()
	parent.add_child(row)
	parent.move_child(row, index)
	var open_mods := Callable(loader, &"open_mods")
	bind_route.call(row, button, open_mods, false)
	if not button.pressed.is_connected(open_mods):
		button.pressed.connect(open_mods)

static func insert_mods_nav_target(targets: Array[Control], stock_row: Control) -> void:
	var index := targets.find(stock_row)
	if index < 0 or not is_instance_valid(stock_row) or not is_instance_valid(stock_row.get_parent()):
		return
	var row := stock_row.get_parent().get_node_or_null("ModsRow") as Control
	if is_instance_valid(row) and not targets.has(row):
		targets.insert(index, row)
