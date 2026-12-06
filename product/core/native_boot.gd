extends RefCounted

const STEAM_APP: int = 5165390

static func isolated_profile(expected: String, actual: String) -> bool:
	if expected.is_empty() or actual.is_empty():
		return false
	return expected.replace("\\", "/").simplify_path().nocasecmp_to(actual.replace("\\", "/").simplify_path()) == 0

static func entitled(net: Object, steam: Object) -> bool:
	return is_instance_valid(net) and net.has_method("steam_available") and bool(net.call("steam_available")) \
		and is_instance_valid(steam) and steam.has_method("getAppID") and int(steam.call("getAppID")) == STEAM_APP \
		and steam.has_method("isSubscribedApp") and bool(steam.call("isSubscribedApp", STEAM_APP))

static func report_preference(steam: Object, method: StringName) -> String:
	if not is_instance_valid(steam) or not steam.has_method(method):
		return "unknown"
	return str(bool(steam.call(method)))

static func sync_automatic_locale(config: Object, locale_rules: Script, system_locale: String) -> void:
	if not is_instance_valid(config) or config.get("language") != "" or config.get("_locale_override") != false:
		return
	if not config.has_method("locale") or not config.has_method("_apply_language"):
		return
	if not is_instance_valid(locale_rules) or not locale_rules.has_method("os_locale"):
		return
	var target: Variant = locale_rules.call("os_locale")
	if not target is String or target.is_empty() or config.call("locale") == target:
		return
	var effective_locale := TranslationServer.get_locale()
	if system_locale.is_empty() or effective_locale.is_empty():
		return
	var effective := TranslationServer.standardize_locale(effective_locale)
	var native_locale := TranslationServer.standardize_locale(target)
	# Godot consumes its own language flags before the script sees them.
	# Do not replace a different engine locale. Reapplying the exact native
	# target is also safe if the engine has already reduced the system locale.
	if effective != TranslationServer.standardize_locale(system_locale) and effective != native_locale:
		return
	# A fresh managed profile skips native load_settings' locale apply.
	# Run the stock in-memory hook without setting or saving the preference.
	config.call("_apply_language")
	# Stock Loc uses the game's supported language code. Keep the engine's
	# previous region after updating the native selection and fonts.
	if effective != native_locale and TranslationServer.get_locale() == native_locale:
		TranslationServer.set_locale(effective_locale)

static func allow_boot(boot: Node) -> bool:
	var tree := boot.get_tree()
	if not isolated_profile(OS.get_environment("HOOD_LOADER_USERDIR"), OS.get_user_data_dir()):
		printerr("[HoodLoader] REFUSED Native startup profile does not match the verified profile")
		tree.quit(24)
		return false
	var steam := Engine.get_singleton("Steam") if Engine.has_singleton("Steam") else null
	var allowed := entitled(boot.get_node_or_null("/root/Net"), steam)
	if allowed:
		print("[HoodLoader] CLOUD account=", report_preference(steam, &"isCloudEnabledForAccount"), " app=", report_preference(steam, &"isCloudEnabledForApp"))
	print("[HoodLoader] STEAM BACKEND logged_on=", allowed and report_preference(steam, &"loggedOn") == "true")
	print("[HoodLoader] NATIVE BOOT entitled=", allowed)
	if not allowed:
		# The host inspector consumes this stable, non-localized diagnostic.
		printerr("[HoodLoader] REFUSED Could not verify access to the Steam app")
		if DisplayServer.get_name() != "headless":
			var message := "Open HOOD from Steam while signed in to an account that owns the game."
			if TranslationServer.get_locale().left(2) == "es":
				message = "Abre HOOD desde Steam con una cuenta que tenga el juego."
			OS.alert(message, "HOOD Mod Loader")
		tree.quit(23)
		return false
	if OS.get_environment("HOOD_LOADER_INSTALL_MODE") == "steam-permanent":
		var loader := boot.get_node_or_null("/root/HoodLoader")
		if not is_instance_valid(loader) or not loader.has_method("native_boot_verified"):
			printerr("[HoodLoader] REFUSED Native startup facade is missing")
			tree.quit(24)
			return false
		if loader.get("overlay_verified") == true:
			var locale_rules := load("res://scripts/core/loc.gd") as Script
			sync_automatic_locale(boot.get_node_or_null("/root/GameConfig"), locale_rules, OS.get_locale())
		loader.call_deferred("native_boot_verified")
	return true
