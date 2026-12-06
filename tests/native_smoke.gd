extends SceneTree

const Boot = preload("res://native_boot.gd")
const Save = preload("res://native_save.gd")
const Solo = preload("res://native_solo.gd")
const UI = preload("res://native_ui.gd")

class Facade extends Node:
	var active := false
	var permit_replace := false
	var manifest := {"save_header": {"format": "hood-modular.slot", "schema": 1, "modules": []}}
	var seen_hud: Node
	var accepted := false
	var received_slot := 0
	var retry: Callable
	var mod_calls := 0
	var coop_proof: Dictionary = {}
	var overlay_verified := true

	func take_coop_slot() -> Dictionary:
		var proof := coop_proof
		coop_proof = {}
		return proof

	func can_replace_save_header(_previous: Variant, _slot: int) -> bool:
		return permit_replace

	func hud_observed(hud: Node) -> void:
		seen_hud = hud

	func authorize_slot(slot: int, callback: Callable) -> bool:
		received_slot = slot
		retry = callback
		return accepted

	func open_mods() -> void:
		mod_calls += 1

class NativeSlots extends Node:
	var slot_index := 1

class NativeStatus extends RefCounted:
	var available := true
	func steam_available() -> bool:
		return available

class Account extends RefCounted:
	var app := 5165390
	var subscribed := false
	func getAppID() -> int:
		return app
	func isSubscribedApp(id: int) -> bool:
		return subscribed and id == app

class LocaleRules extends RefCounted:
	static var automatic := "en"

	static func os_locale() -> String:
		return automatic

class LocaleSettings extends RefCounted:
	var language := ""
	var _locale_override := false
	var display_locale := "en"
	var applied_engine_locale := ""
	var applied := 0

	func locale() -> String:
		return display_locale

	func _apply_language() -> void:
		display_locale = LocaleRules.os_locale()
		TranslationServer.set_locale(display_locale)
		applied_engine_locale = TranslationServer.get_locale()
		applied += 1

var failures := 0

func expect(condition: bool, label: String) -> void:
	if not condition:
		failures += 1
		printerr("FAIL: ", label)

func test_automatic_locale() -> void:
	var initial_locale := TranslationServer.get_locale()
	var fresh := LocaleSettings.new()
	LocaleRules.automatic = "es"
	TranslationServer.set_locale("es_AR")
	Boot.sync_automatic_locale(fresh, LocaleRules, "es-AR")
	expect(fresh.locale() == "es" and fresh.applied == 1 and fresh.language.is_empty(),
		"fresh automatic regional Spanish synchronizes once without changing the preference")
	expect(fresh.applied_engine_locale == "es" and TranslationServer.get_locale() == "es_AR",
		"native Spanish application is retained for the dropdown while the engine region is restored")
	Boot.sync_automatic_locale(fresh, LocaleRules, "es_AR")
	expect(fresh.applied == 1 and TranslationServer.get_locale() == "es_AR",
		"already synchronized Spanish is unchanged")

	var normalized := LocaleSettings.new()
	TranslationServer.set_locale("es")
	Boot.sync_automatic_locale(normalized, LocaleRules, "es_AR")
	expect(normalized.locale() == "es" and normalized.applied == 1 and TranslationServer.get_locale() == "es",
		"engine language-only automatic Spanish can synchronize without changing engine language")

	var explicit := LocaleSettings.new()
	explicit.language = "en"
	TranslationServer.set_locale("es_AR")
	Boot.sync_automatic_locale(explicit, LocaleRules, "es_AR")
	expect(explicit.applied == 0 and explicit.language == "en" and TranslationServer.get_locale() == "es_AR",
		"saved explicit English is untouched")
	explicit.language = ""
	explicit._locale_override = true
	Boot.sync_automatic_locale(explicit, LocaleRules, "es_AR")
	expect(explicit.applied == 0 and TranslationServer.get_locale() == "es_AR",
		"native CLI or pseudo locale override is untouched")

	var engine_override := LocaleSettings.new()
	TranslationServer.set_locale("ja")
	Boot.sync_automatic_locale(engine_override, LocaleRules, "es_AR")
	expect(engine_override.applied == 0 and TranslationServer.get_locale() == "ja",
		"different explicit engine language is untouched")
	TranslationServer.set_locale("es_ES")
	Boot.sync_automatic_locale(engine_override, LocaleRules, "es_AR")
	expect(engine_override.applied == 0 and TranslationServer.get_locale() == "es_ES",
		"different explicit engine region is untouched")

	LocaleRules.automatic = "pt_BR"
	var portuguese := LocaleSettings.new()
	TranslationServer.set_locale("pt_PT")
	Boot.sync_automatic_locale(portuguese, LocaleRules, "pt_PT")
	expect(portuguese.locale() == "pt_BR" and portuguese.applied == 1 and portuguese.applied_engine_locale == "pt_BR",
		"stock Portuguese fallback remains the native dropdown language")
	expect(TranslationServer.get_locale() == "pt_PT", "Portuguese engine region survives the stock apply")
	Boot.sync_automatic_locale(portuguese, LocaleRules, "pt_PT")
	expect(portuguese.applied == 1 and TranslationServer.get_locale() == "pt_PT", "Portuguese apply does not repeat")

	LocaleRules.automatic = "en"
	var english := LocaleSettings.new()
	TranslationServer.set_locale("en")
	Boot.sync_automatic_locale(english, LocaleRules, "en-US")
	expect(english.applied == 0 and english.language.is_empty(), "matching automatic English is untouched")
	Boot.sync_automatic_locale(english, null, "en")
	expect(english.applied == 0, "missing native locale helper does not change preferences")
	TranslationServer.set_locale(initial_locale)

func _initialize() -> void:
	call_deferred("run")

func run() -> void:
	var args := OS.get_cmdline_user_args()
	if args.has("--missing-account") or args.has("--wrong-profile"):
		if args.has("--missing-account"):
			OS.set_environment("HOOD_LOADER_USERDIR", OS.get_user_data_dir())
		var boot := Node.new()
		root.add_child(boot)
		if Boot.allow_boot(boot):
			printerr("FAIL: denied boot continued")
			quit(99)
		return
	test_automatic_locale()
	var account := Account.new()
	var network := NativeStatus.new()
	expect(not Boot.entitled(network, null), "missing account service")
	expect(not Boot.entitled(network, RefCounted.new()), "unknown account service")
	expect(not Boot.entitled(network, account), "unowned app")
	account.subscribed = true
	account.app = 987654
	expect(not Boot.entitled(network, account), "wrong app ID")
	account.app = 5165390
	network.available = false
	expect(not Boot.entitled(network, account), "unavailable native service")
	network.available = true
	expect(Boot.entitled(network, account), "subscribed to exact app")
	expect(Boot.report_preference(account, &"loggedOn") == "unknown", "optional Cloud/account method")
	expect(Boot.isolated_profile("C:\\Example\\ROAMING", "c:/example/roaming/"), "profile normalization")
	expect(not Boot.isolated_profile("", "C:/Example"), "unverified empty profile")
	expect(not Boot.isolated_profile("C:/One", "C:/Two"), "incorrect verified profile")

	var facade := Facade.new()
	facade.name = &"HoodLoader"
	root.add_child(facade)
	var subject := Node.new()
	root.add_child(subject)
	UI.observe_hud(subject)
	expect(facade.seen_hud == null, "HUD delivery must be deferred")
	await process_frame
	expect(facade.seen_hud == subject, "HUD identity reaches facade")
	var retries := [0]
	expect(not UI.request_slot(subject, 2, func() -> void: retries[0] += 1), "pending slot denial")
	expect(facade.received_slot == 2 and retries[0] == 0, "decline must not invoke retry")
	facade.retry.call()
	expect(retries[0] == 1, "retry callable preserved")
	facade.accepted = true
	expect(UI.request_slot(subject, 2, Callable()), "authorized slot can continue")

	var siblings := VBoxContainer.new()
	root.add_child(siblings)
	var stock_row := Control.new()
	stock_row.name = &"ReferenceRow"
	siblings.add_child(stock_row)
	var stock_button := Button.new()
	stock_button.name = &"ReferenceButton"
	stock_button.text = "Reference"
	stock_row.add_child(stock_button)
	var icon := Button.new()
	var nav_targets: Array[Control] = [stock_row, icon]
	UI.insert_mods_nav_target(nav_targets, stock_row)
	expect(nav_targets == [stock_row, icon], "keyboard targets are unchanged without a Mods row")
	var binding := func(row: Control, _button: Button, action: Callable, flag: bool) -> void:
		expect(not flag, "clone must use the alternate native route")
		row.gui_input.connect(func(_event: InputEvent) -> void: action.call())
	UI.attach_mods_row(subject, stock_row, stock_button, binding)
	UI.attach_mods_row(subject, stock_row, stock_button, binding)
	var added := siblings.get_node_or_null("ModsRow") as Control
	if added:
		UI.insert_mods_nav_target(nav_targets, stock_row)
		UI.insert_mods_nav_target(nav_targets, stock_row)
		expect(nav_targets == [added, stock_row, icon], "keyboard target is inserted once in native row order")
		var button := added.get_node_or_null("ModsButton") as Button
		expect(button != null and button.text == "MODS", "native Mods button name and copy")
		expect(stock_button.text == "Reference" and added.get_index() == 0 and siblings.get_child_count() == 2, "clone keeps reference and original order")
		if button:
			button.pressed.emit()
		added.gui_input.emit(InputEventMouseButton.new())
		expect(facade.mod_calls == 2, "button and row each dispatch one action")
	else:
		expect(false, "clone must exist")
	icon.free()

	expect(Solo.valid_compatibility_sha("b".repeat(64)), "a complete SHA-256 is comparable")
	expect(not Solo.valid_compatibility_sha("x".repeat(64)) and not Solo.valid_compatibility_sha(""), "invalid or unknown compatibility metadata cannot be shared")
	expect(not Solo.steam_mode() and not Solo.steam_allowed(subject), "ordinary local tests cannot activate Steam")
	OS.set_environment("HOOD_LOADER_INSTALL_MODE", "steam-permanent")
	OS.set_environment("HOOD_LOADER_MODE", "play")
	expect(Solo.steam_mode() and not Solo.steam_allowed(subject), "launch mode is insufficient without Steam entitlement")
	OS.unset_environment("HOOD_LOADER_INSTALL_MODE")
	OS.unset_environment("HOOD_LOADER_MODE")

	var directory := ProjectSettings.globalize_path("res://scratch")
	var case_directory := directory.path_join("session")
	expect(DirAccess.make_dir_recursive_absolute(case_directory) == OK, "isolated scratch directories")
	OS.set_environment("HOOD_NATIVE_SLOTS", directory)
	OS.set_environment("HOOD_LOADER_CASE", case_directory)
	var session := "fedcba98765432100123456789abcdef"
	OS.set_environment("HOOD_SLOT_SESSION", session)
	expect(Save.external_slot(subject, 1).is_empty(), "inactive loader never redirects saves")
	var fresh := {}
	Save.retain_header(subject, fresh, true, null, 1)
	expect(fresh.has("hood_modular") and fresh.hood_modular == null, "retain exact null presence when inactive")
	facade.active = true
	OS.unset_environment("HOOD_SLOT_SESSION")
	expect(Save.external_slot(subject, 1).is_empty(), "private session ignores a stray shared directory")
	OS.set_environment("HOOD_SLOT_SESSION", "invalid")
	expect(Save.external_slot(subject, 1).is_empty(), "malformed session must not reroute saves")
	OS.set_environment("HOOD_SLOT_SESSION", session)
	var path := Save.external_slot(subject, 1)
	expect(path == directory.path_join("slot_1.json") and Save.external_slot(subject, 5).is_empty(), "only numbered slots route externally")
	Save.retain_header(subject, fresh, true, ["unknown"], 1)
	expect(fresh.hood_modular == ["unknown"], "unrecognized header is preserved")
	facade.permit_replace = true
	Save.retain_header(subject, fresh, true, {}, 1)
	expect(fresh.hood_modular == facade.manifest.save_header, "permitted header replaced")
	fresh.hood_modular.modules.append("fixture-only")
	expect(facade.manifest.save_header.modules.is_empty(), "header output is a deep copy")
	var absent := {}
	Save.retain_header(subject, absent, false, null, 0)
	expect(not absent.has("hood_modular"), "unidentified slot remains untouched")
	Save.retain_header(subject, absent, false, null, 4)
	expect(absent.hood_modular == facade.manifest.save_header, "valid slot without prior header gets provenance")
	# The production session manifest is loaded with JSON.parse_string.
	facade.manifest = JSON.parse_string('{"save_header":{"format":"hood-modular.slot","schema":1,"modules":[{"module_id":"mobile-command-center","version":"1.0.3"}]}}')
	var parsed_header: Dictionary = facade.manifest.save_header
	expect(typeof(parsed_header.schema) == TYPE_FLOAT, "parsed session JSON schema is a float")
	var canonical := {}
	Save.retain_header(subject, canonical, false, null, 4)
	var wire := JSON.stringify(canonical)
	expect(typeof(canonical.hood_modular.schema) == TYPE_INT and wire.contains('"schema":1}'), "attached schema serializes as the exact integer token")
	expect(typeof(parsed_header.schema) == TYPE_FLOAT and canonical.hood_modular.modules == parsed_header.modules, "canonical output does not mutate session manifest")

	var slots := NativeSlots.new()
	slots.name = &"SaveGame"
	root.add_child(slots)
	facade.coop_proof = {"slot": 1, "sha256": ""}
	expect(not Solo.take_host_slot(subject).is_empty(), "authorized empty slot can be consumed")
	expect(Solo.take_host_slot(subject).is_empty(), "authority is one-shot")
	facade.coop_proof = {"slot": 1, "sha256": ""}
	slots.slot_index = 2
	expect(Solo.take_host_slot(subject).is_empty(), "different selected slot invalidates and consumes authority")
	slots.slot_index = 1
	expect(Solo.take_host_slot(subject).is_empty(), "failed attempt cannot reuse authority")
	facade.coop_proof = {"slot": 1, "sha256": ""}
	var in_progress := FileAccess.open(path + ".tmp", FileAccess.WRITE)
	if in_progress:
		in_progress.close()
		expect(Solo.take_host_slot(subject).is_empty(), "an in-progress save cannot be used to host")
		DirAccess.remove_absolute(path + ".tmp")

	var receipt := case_directory.path_join("slot-write-1.json")
	var content := "{\"input\":\"niño\"}\n"
	Save.record_write(path, content)
	Save.record_write(case_directory.path_join("slot_1.json"), content)
	expect(not FileAccess.file_exists(receipt), "no receipt for absent or unrelated writes")
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file:
		expect(file.store_string(content), "synthetic disk write")
		file.close()
		facade.coop_proof = {"slot": 1, "sha256": ""}
		expect(Solo.take_host_slot(subject).is_empty(), "a changed slot invalidates authorization")
		facade.coop_proof = {"slot": 1, "sha256": content.sha256_text()}
		expect(not Solo.take_host_slot(subject).is_empty(), "unchanged verified content can be consumed")
		Save.record_write(path, "stale contents")
		expect(not FileAccess.file_exists(receipt), "no receipt for writes that do not verify")
		Save.record_write(path, content)
		var record: Variant = JSON.parse_string(FileAccess.get_file_as_string(receipt))
		expect(record is Dictionary and record.get("session") == session and record.get("slot") == 1 and record.get("sha") == content.sha256_text(), "commit receipt has exact keys and UTF-8 SHA-256")
		var changed := FileAccess.open(path, FileAccess.WRITE)
		if changed:
			expect(changed.store_string("second save"), "synthetic follow-up write")
			changed.close()
			Save.record_write(path, "second save")
			var latest: Variant = JSON.parse_string(FileAccess.get_file_as_string(receipt))
			expect(latest is Dictionary and latest.get("sha") == "second save".sha256_text(), "commit receipt updates without stale proof")
		else:
			expect(false, "synthetic follow-up write could not open")
	else:
		expect(false, "synthetic save could not open")

	var peer := ENetMultiplayerPeer.new()
	expect(Solo.start_loopback(peer) == OK, "solo startup on an ephemeral loopback socket")
	expect(peer.host != null and peer.host.get_local_port() > 0 and peer.refuse_new_connections, "new peers refused before registration")
	peer.close()
	if failures == 0:
		print("PASS: inert Godot adapter smoke checks")
	quit(0 if failures == 0 else 1)
