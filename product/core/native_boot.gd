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
		loader.call_deferred("native_boot_verified")
	return true
