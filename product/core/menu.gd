extends CanvasLayer

var data: Dictionary
var rows: Dictionary = {}
var row_states: Dictionary = {}
var panel := PanelContainer.new()
var note: Label
var tally: Label
var list_box := VBoxContainer.new()
var scroll := ScrollContainer.new()
var apply_button: Button
var refresh_button: Button
var compatibility_label: Label
var compatibility_button: Button
var compatibility_code := ""
const NativeCoop = preload("res://hood_loader/native_solo.gd")
var approval_box: PanelContainer
var approval_count := 0
var choice_icons: Dictionary = {}
var modal: ColorRect
var request_uid := ""
var requested := ""
var closing := false
var focus_modes: Dictionary = {}

func wording(value: String) -> String:
	return str(get_node("/root/HoodLoader").call("ui_text", value))

func issue_text(value: String, archive: bool = false) -> String:
	if value.begins_with("Approval required: "):
		return wording("Approval required: ") + value.trim_prefix("Approval required: ")
	if value == "A package changed since review. Refresh MODS and review the selection again.":
		return wording("A mod file changed. Refresh the list and try again.")
	if value.begins_with("Requires "):
		return wording("Requires: ") + value.trim_prefix("Requires ")
	if value.begins_with("Missing module: "):
		return wording("Missing mod: %s") % value.trim_prefix("Missing module: ")
	if value.begins_with("Dependency cycle: "):
		return wording("Dependency conflict: %s") % value.trim_prefix("Dependency cycle: ")
	var words := value.split(" ")
	if words.size() == 5 and words[1] == "requires" and words[3] == "==":
		return wording("%s requires %s %s.") % [words[0], words[2], words[4]]
	if value.begins_with("Duplicate module ID: ") or value.begins_with("Another managed package owns this ID: "):
		return wording("Mod ID is used by another ZIP: %s") % words[words.size()-1]
	if value.begins_with("Mods not loaded: "):
		return wording("Selected mods could not be loaded.") + " " + issue_text(value.trim_prefix("Mods not loaded: "))
	if value.begins_with("Resource collision: ") or value.begins_with("Overlapping method ") or value.begins_with("Conflicting declaration "):
		return wording("Two mods use the same resource or script.")
	# The full host diagnostics remain in the private reply/ZIP scan. Do not
	# mix raw English errors, filesystem paths or fingerprints into player UI.
	return wording("Mod could not be read. Check the ZIP and refresh." if archive else "Selection could not be validated. Refresh MODS and try again.")

func author_text(item: Dictionary) -> String:
	return str(item.author) if item.get("has_author", true) else wording("Not supplied")

func description_text(item: Dictionary) -> String:
	return str(item.description) if item.get("has_description", true) else wording("No description supplied.")

func label_for(message: String, parent: Node, size: int = 15, ink: Color = UIThemeLegacy.TEXT, title: bool = false, localize: bool = true) -> Label:
	var label := Label.new()
	label.auto_translate_mode = Node.AUTO_TRANSLATE_MODE_DISABLED
	label.text = wording(message) if localize else message
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(label)
	UIThemeLegacy.apply_label(label, title)
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_color", ink)
	return label

func margin_for(parent: Node, horizontal: int, vertical: int) -> MarginContainer:
	var margin := MarginContainer.new()
	for side in ["left", "right", "top", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, horizontal if side in ["left", "right"] else vertical)
	parent.add_child(margin)
	return margin

func box_for(parent: Node, gap: int) -> VBoxContainer:
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", gap)
	parent.add_child(box)
	return box

func button_for(caption: String, id: String, cb: Callable, parent: Node, primary: bool = false) -> Button:
	var button := Button.new()
	button.name = id
	button.auto_translate_mode = Node.AUTO_TRANSLATE_MODE_DISABLED
	button.text = wording(caption)
	parent.add_child(button)
	UIThemeLegacy.apply_text_button(button, 17)
	button.add_theme_stylebox_override("focus", UIThemeLegacy.flat(Color.TRANSPARENT, UIThemeLegacy.ACCENT, 1, 3))
	button.custom_minimum_size.y = 30
	if primary:
		button.flat = false
		button.add_theme_stylebox_override("normal", UIThemeLegacy.flat(UIThemeLegacy.PANEL_LIGHT, UIThemeLegacy.ACCENT, 1, 8))
		button.add_theme_stylebox_override("hover", UIThemeLegacy.flat(UIThemeLegacy.PANEL_HOVER, UIThemeLegacy.ACCENT, 1, 8))
		button.add_theme_stylebox_override("pressed", UIThemeLegacy.flat(UIThemeLegacy.PANEL_HOVER, UIThemeLegacy.ACCENT, 1, 8))
		button.add_theme_stylebox_override("disabled", UIThemeLegacy.flat(UIThemeLegacy.PANEL, UIThemeLegacy.BORDER, 1, 8))
		button.add_theme_color_override("font_disabled_color", UIThemeLegacy.TEXT_DIM)
	button.pressed.connect(func() -> void:
		Sfx.play_ui(&"ui_menu_click", -12.0)
		cb.call())
	return button

func _ready() -> void:
	layer = 120
	var veil := ColorRect.new()
	veil.color = Color(0, 0, 0, 0.75)
	veil.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(veil)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	veil.add_child(center)
	center.add_child(panel)
	panel.theme = UIThemeLegacy.get_theme()
	panel.add_theme_stylebox_override("panel", UIThemeLegacy.flat(UIThemeLegacy.PANEL, UIThemeLegacy.BORDER_LIT, 2))
	var box := box_for(margin_for(panel, 16, 9), 6)
	label_for("MODS", box, 30, UIThemeLegacy.ACCENT, true)
	label_for("Choose the mods you want to run. Changes take effect after restart.", box, 15, UIThemeLegacy.TEXT_DIM)
	tally = label_for("", box, 14, UIThemeLegacy.TEXT)
	box.add_child(HSeparator.new())

	scroll.name = "ModuleScroll"
	scroll.follow_focus = true
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.custom_minimum_size.y = 42
	scroll.get_v_scroll_bar().custom_minimum_size.x = 11
	box.add_child(scroll)
	list_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	list_box.add_theme_constant_override("separation", 6)
	scroll.add_child(list_box)

	box.add_child(HSeparator.new())
	var toolbar := HFlowContainer.new()
	toolbar.add_theme_constant_override("h_separation", 20)
	box.add_child(toolbar)
	button_for("Open mods folder", "OpenModsFolder", open_folder, toolbar)
	refresh_button = button_for("Refresh list", "RefreshMods", refresh, toolbar)
	compatibility_button = button_for("Copy multiplayer fingerprint", "CopyMultiplayerFingerprint", copy_multiplayer_fingerprint, toolbar)
	compatibility_label = label_for("", box, 14, UIThemeLegacy.TEXT_DIM)
	compatibility_label.name = "MultiplayerFingerprint"
	compatibility_label.autowrap_mode = TextServer.AUTOWRAP_ARBITRARY
	update_multiplayer_fingerprint()
	note = label_for("", box, 14, UIThemeLegacy.TEXT_DIM)
	note.hide()
	var actions := HFlowContainer.new()
	actions.add_theme_constant_override("h_separation", 18)
	box.add_child(actions)
	apply_button = button_for("Apply & restart", "ApplyRestart", submit_apply, actions, true)
	var close := button_for("Close", "CloseMods", queue_free, actions)

	render_entries()
	get_viewport().size_changed.connect(reflow)
	reflow()
	close.grab_focus()
	print("[HoodLoader] MODS PANEL rows=", rows.size())

func update_multiplayer_fingerprint() -> void:
	var loader := get_node("/root/HoodLoader")
	var manifest: Dictionary = loader.get("manifest")
	var content_sha := str(manifest.get("compatibility_base", ""))
	compatibility_code = content_sha if NativeCoop.valid_compatibility_sha(content_sha) else ""
	compatibility_button.disabled = compatibility_code.is_empty()
	if compatibility_code.is_empty():
		compatibility_label.text = wording("Multiplayer fingerprint unavailable: verified configuration is incomplete.")
		return
	compatibility_label.text = wording("Multiplayer fingerprint (running mods and packaged settings): %s") % compatibility_code
	compatibility_label.text += "\n" + wording("Save difficulty and friendly fire are set by the host and are not part of this code.")

func copy_multiplayer_fingerprint() -> void:
	update_multiplayer_fingerprint()
	if not compatibility_code.is_empty():
		DisplayServer.clipboard_set(compatibility_code)
		set_note(wording("Multiplayer fingerprint copied."))

func reflow() -> void:
	var screen := get_viewport().get_visible_rect().size
	panel.custom_minimum_size = Vector2(minf(960, screen.x * 0.94), minf(710, screen.y * 0.89))
	if is_instance_valid(approval_box):
		approval_box.custom_minimum_size.x = minf(570, screen.x * 0.91)
		var approved_list := approval_box.find_child("ApprovalScroll", true, false) as ScrollContainer
		approved_list.custom_minimum_size.y = minf(minf(172, screen.y * 0.28), 10.0 + approval_count * 22.0)

func choice_icon(key: String, ink: Color) -> Texture2D:
	if not choice_icons.has(key):
		# Use the same engine glyph as the game's options, retinted to remain
		# visible against the native module card (the stock empty glyph is black).
		var icon := ThemeDB.get_default_theme().get_icon(key, &"CheckBox").get_image()
		icon.convert(Image.FORMAT_RGBA8)
		for y in range(icon.get_height()):
			for x in range(icon.get_width()):
				var pixel := icon.get_pixel(x, y)
				if pixel.a <= 0.0:
					continue
				var shade := ink if key == "unchecked" else pixel.lerp(ink, 0.28)
				shade.a = pixel.a
				icon.set_pixel(x, y, shade)
		choice_icons[key] = ImageTexture.create_from_image(icon)
	return choice_icons[key]

func style_choice(box: CheckBox) -> void:
	# Default pressed text from the native Button theme is dark. Keep the native
	# checkbox icon and palette but use a light label on transparent backgrounds.
	for state in ["normal", "hover", "pressed", "hover_pressed", "disabled"]:
		box.add_theme_stylebox_override(state, UIThemeLegacy.empty(3))
	box.add_theme_stylebox_override("focus", UIThemeLegacy.flat(Color.TRANSPARENT, UIThemeLegacy.ACCENT, 1, 3))
	for state in ["font_color", "font_focus_color", "font_hover_color"]:
		box.add_theme_color_override(state, UIThemeLegacy.TEXT)
	for state in ["font_pressed_color", "font_hover_pressed_color"]:
		box.add_theme_color_override(state, UIThemeLegacy.ACCENT)
	box.add_theme_color_override("font_disabled_color", UIThemeLegacy.TEXT_DIM)
	box.add_theme_font_size_override("font_size", 18)
	box.add_theme_font_override("font", UIThemeLegacy.font_title())
	box.add_theme_constant_override("h_separation", 10)
	box.add_theme_icon_override("unchecked", choice_icon("unchecked", UIThemeLegacy.BORDER_LIT.lerp(UIThemeLegacy.TEXT, 0.52)))
	box.add_theme_icon_override("checked", choice_icon("checked", UIThemeLegacy.ACCENT))

func version_for(item: Dictionary, card: Node) -> void:
	var game: Dictionary = item.get("game", {})
	if game.is_empty():
		return
	var value := wording("Developed for HOOD: %s" if game.kind == "version" else "Declared Steam build(s): %s") % str(game.declared)
	var relation := str(game.relation)
	if relation == "exact":
		label_for(value, card, 13, UIThemeLegacy.TEXT_DIM)
		return
	var marker: String
	match relation:
		"older": marker = wording("Older than installed (%s)")
		"newer": marker = wording("Newer than installed (%s)")
		_: marker = wording("Different from installed (%s)")
	label_for(value + "  ·  " + (marker % str(game.installed)), card, 14, UIThemeLegacy.ERROR.lightened(0.24))

func render_entries(previous: Dictionary = {}) -> void:
	for child in list_box.get_children():
		list_box.remove_child(child)
		child.queue_free()
	rows.clear()
	row_states.clear()
	var active := 0
	if data.entries.is_empty():
		label_for("No modules installed. Place ZIP files in the mods folder.", list_box, 16, UIThemeLegacy.TEXT_DIM)
	for item: Dictionary in data.entries:
		var card := PanelContainer.new()
		card.mouse_filter = Control.MOUSE_FILTER_PASS
		card.add_theme_stylebox_override("panel", UIThemeLegacy.flat(UIThemeLegacy.PANEL_LIGHT, UIThemeLegacy.BORDER, 1, 0))
		list_box.add_child(card)
		var content := box_for(margin_for(card, 12, 5), 2)
		var row := CheckBox.new()
		style_choice(row)
		row.auto_translate_mode = Node.AUTO_TRANSLATE_MODE_DISABLED
		row.name = "Module_" + str(item.id).replace("-", "_")
		row.text = str(item.name)
		row.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		row.tooltip_text = "%s  %s  /  %s" % [item.name, item.version, author_text(item)]
		var old: Dictionary = previous.get(item.id, {})
		row.button_pressed = old.get("selected", item.root) if old.get("sha", "") == item.sha else item.root
		content.add_child(row)
		rows[item.id] = row
		var details := HBoxContainer.new()
		details.add_theme_constant_override("separation", 14)
		content.add_child(details)
		label_for(str(item.version) + "  ·  " + author_text(item), details, 13, UIThemeLegacy.TEXT_DIM, false, false)
		row_states[item.id] = label_for("", details, 14)
		row_states[item.id].horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		if item.active:
			active += 1
		label_for(description_text(item), content, 15, UIThemeLegacy.TEXT, false, false)
		version_for(item, content)
		for issue in item.issues:
			label_for(issue_text(str(issue)), content, 14, UIThemeLegacy.ERROR.lightened(0.24))
		row.toggled.connect(func(_on: bool) -> void:
			Sfx.play_ui(&"ui_menu_click", -12.0)
			set_note("")
			update_controls())
	for issue in data.alerts:
		var name_text := str(issue.name)
		if name_text == "Selected modules" and str(issue.message).begins_with("Mods not loaded: "):
			name_text = wording("Selected modules")
		label_for(name_text + ": " + issue_text(str(issue.message), name_text.to_lower().ends_with(".zip")), list_box, 14, UIThemeLegacy.WARN.lightened(0.12), false, false)
	tally.text = wording("%d installed  ·  %d active") % [rows.size(), active]
	update_controls()

func set_note(message: String, error: bool = false) -> void:
	note.text = message
	note.visible = not message.is_empty()
	note.add_theme_color_override("font_color", UIThemeLegacy.ERROR.lightened(0.24) if error else UIThemeLegacy.TEXT_DIM)

func collect(mid: String, seen: Dictionary, lookup: Dictionary) -> void:
	# Iterative traversal avoids recursive stack growth for hostile/long dependency graphs.
	var pending: Array[String] = [mid]
	while not pending.is_empty():
		var entry: String = pending.pop_back()
		if seen.has(entry):
			continue
		seen[entry] = true
		if lookup.has(entry):
			for dep in lookup[entry].dependencies:
				if not seen.has(str(dep)):
					pending.append(str(dep))

func selection() -> Dictionary:
	var roots: Array = []
	var required: Array = []
	var closure: Dictionary = {}
	var lookup: Dictionary = {}
	var changed := false
	for item: Dictionary in data.entries:
		lookup[item.id] = item
	for item: Dictionary in data.entries:
		var selected: bool = rows[item.id].button_pressed
		if selected != bool(item.root):
			changed = true
		if selected:
			roots.append([item.id, item.sha])
			collect(str(item.id), closure, lookup)
	for item: Dictionary in data.entries:
		if closure.has(item.id):
			if not item.trusted:
				required.append(item)
			if not item.active:
				changed = true
	return {"roots": roots, "required": required, "changed": changed, "closure": closure}

func update_controls() -> void:
	var picked := selection()
	apply_button.disabled = not picked.changed or not request_uid.is_empty() or is_instance_valid(modal)
	refresh_button.disabled = not request_uid.is_empty()
	for item: Dictionary in data.entries:
		var status: Label = row_states[item.id]
		var selected: bool = picked.closure.has(item.id)
		var msg := "Inactive"
		var ink := UIThemeLegacy.TEXT_DIM
		if not item.trusted:
			msg = "Approval required"
			ink = UIThemeLegacy.ACCENT
		elif selected and not item.active:
			msg = "Will enable"
			ink = UIThemeLegacy.ACCENT
		elif item.active and not selected:
			msg = "Will disable"
			ink = UIThemeLegacy.ACCENT
		elif item.active:
			msg = "Active dependency" if not item.root else "Active"
			ink = UIThemeLegacy.GOOD.lightened(0.15)
		status.text = wording(msg)
		status.add_theme_color_override("font_color", ink)

func open_folder() -> void:
	var path := OS.get_environment("HOOD_LOADER_INBOX")
	if path.is_empty() or not DirAccess.dir_exists_absolute(path) or OS.shell_open(path) != OK:
		set_note(wording("The mods folder is not available."), true)

func refresh() -> void:
	if not is_instance_valid(modal):
		send_request("refresh")

func submit_apply() -> void:
	if apply_button.disabled or not request_uid.is_empty() or is_instance_valid(modal):
		return
	var picked := selection()
	if picked.required.is_empty():
		send_request("apply", picked.roots)
	else:
		show_approval(picked)

func show_approval(picked: Dictionary) -> void:
	# This is a real modal: neither pointer nor tab traversal can change the
	# selection under the captured list of content digests.
	focus_modes.clear()
	for node in panel.find_children("*", "Control", true, false):
		var control := node as Control
		if control.focus_mode != Control.FOCUS_NONE:
			focus_modes[control] = control.focus_mode
			control.focus_mode = Control.FOCUS_NONE
	modal = ColorRect.new()
	modal.color = Color(0, 0, 0, 0.58)
	modal.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(modal)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	modal.add_child(center)
	approval_box = PanelContainer.new()
	approval_box.name = "ApproveModules"
	approval_box.theme = UIThemeLegacy.get_theme()
	approval_box.add_theme_stylebox_override("panel", UIThemeLegacy.flat(UIThemeLegacy.PANEL, UIThemeLegacy.ACCENT, 2))
	center.add_child(approval_box)
	var content := box_for(margin_for(approval_box, 13, 8), 8)
	label_for("Authorize mods", content, 22, UIThemeLegacy.ACCENT, true)
	label_for("Mods can run code on your computer. Only enable mods from developers you trust.", content, 15)
	var approved_list := ScrollContainer.new()
	approved_list.name = "ApprovalScroll"
	approved_list.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	approved_list.get_v_scroll_bar().custom_minimum_size.x = 11
	content.add_child(approved_list)
	var requested_mods := box_for(approved_list, 5)
	requested_mods.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var approved: Array = []
	approval_count = picked.required.size()
	for item: Dictionary in picked.required:
		label_for("%s %s  ·  %s" % [item.name, item.version, author_text(item)], requested_mods, 15, UIThemeLegacy.TEXT_DIM, false, false)
		approved.append([item.id, item.sha])
	var actions := HFlowContainer.new()
	actions.add_theme_constant_override("h_separation", 16)
	content.add_child(actions)
	button_for("Authorize & restart", "ApproveSelected", func() -> void:
		close_approval(false)
		send_request("apply", picked.roots, approved), actions, true)
	button_for("Cancel", "CancelApproval", close_approval, actions).grab_focus()
	reflow()
	update_controls()

func close_approval(focus_apply: bool = true) -> void:
	if not is_instance_valid(modal):
		return
	remove_child(modal)
	modal.queue_free()
	modal = null
	approval_box = null
	for control in focus_modes:
		if is_instance_valid(control):
			control.focus_mode = focus_modes[control]
	focus_modes.clear()
	update_controls()
	if focus_apply:
		apply_button.grab_focus()

func send_request(action: String, roots: Array = [], approved: Array = []) -> void:
	if not request_uid.is_empty():
		return
	request_uid = Crypto.new().generate_random_bytes(12).hex_encode()
	requested = action
	var file := FileAccess.open(OS.get_environment("HOOD_LOADER_INTENT"), FileAccess.WRITE)
	if not file:
		request_uid = ""
		set_note(wording("The private request could not be written."), true)
		update_controls()
		return
	file.store_string(JSON.stringify({"schema": 2, "uid": request_uid, "action": action, "from": data.resolution, "roots": roots, "approve": approved}))
	file.close()
	set_note(wording("Checking dependencies and package integrity…"))
	update_controls()

func _process(_dt: float) -> void:
	if request_uid.is_empty() or closing:
		return
	var path := OS.get_environment("HOOD_LOADER_CASE") + "/ux-reply.json"
	if not FileAccess.file_exists(path):
		return
	var reply: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not reply is Dictionary or reply.get("uid") != request_uid:
		return
	request_uid = ""
	if not reply.ok:
		set_note(wording("Cannot apply these changes: ") + issue_text(str(reply.message)), true)
		update_controls()
		return
	if requested == "refresh":
		var changed: Variant = JSON.parse_string(FileAccess.get_file_as_string(OS.get_environment("HOOD_LOADER_MENU")))
		if not changed is Dictionary or changed.get("resolution") != data.resolution:
			set_note(wording("The private request could not be written."), true)
			update_controls()
			return
		var previous: Dictionary = {}
		for item: Dictionary in data.entries:
			previous[item.id] = {"sha": item.sha, "selected": rows[item.id].button_pressed}
		data = changed
		update_multiplayer_fingerprint()
		render_entries(previous)
		set_note(wording("Mods list refreshed."))
		return
	if requested == "apply":
		closing = true
		print("[HoodLoader] MODS RESTART approved by host")
		get_tree().quit(42)

func record_visual_evidence() -> void:
	if OS.get_environment("HOOD_LOADER_MODE") != "verify-menu":
		return
	var styles: Array = []
	for mid in rows:
		var row: CheckBox = rows[mid]
		var colors: Dictionary = {}
		for key in ["font_color", "font_hover_color", "font_pressed_color", "font_hover_pressed_color", "font_focus_color", "font_disabled_color"]:
			colors[key] = row.get_theme_color(key).to_html(false)
		styles.append({"id": mid, "checked": row.button_pressed, "disabled": row.disabled, "colors": colors, "rect": str(row.get_global_rect())})
	var file := FileAccess.open(OS.get_environment("HOOD_LOADER_CASE") + "/native-choice-styles.json", FileAccess.WRITE)
	if file:
		file.store_string(JSON.stringify({"locale": Loc.current(), "panel": UIThemeLegacy.PANEL.to_html(false), "styles": styles}))
