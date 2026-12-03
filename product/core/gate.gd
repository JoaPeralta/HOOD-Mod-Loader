extends Node
func _ready() -> void:
	call_deferred("enter")
func enter() -> void:
	var core:=get_node_or_null("/root/HoodLoader")
	if not core or not core.get("overlay_verified"):
		get_tree().quit(26)
		return
	var entitled:=Net.steam_available() and Steam.has_method("getAppID") and int(Steam.call("getAppID"))==5165390 and Steam.has_method("isSubscribedApp") and bool(Steam.call("isSubscribedApp",5165390))
	if entitled:
		var account_pref := str(bool(Steam.call("isCloudEnabledForAccount"))) if Steam.has_method("isCloudEnabledForAccount") else "unknown"
		var app_pref := str(bool(Steam.call("isCloudEnabledForApp"))) if Steam.has_method("isCloudEnabledForApp") else "unknown"
		print("[HoodLoader] CLOUD account=",account_pref," app=",app_pref)
	print("[HoodLoader] STEAM BACKEND logged_on=",entitled and Steam.has_method("loggedOn") and bool(Steam.call("loggedOn")))
	print("[HoodLoader] NATIVE BOOT entitled=",entitled)
	if get_tree().change_scene_to_file("res://scenes/boot.tscn")!=OK:
		get_tree().quit(27)
		return
	if entitled:
		core.call_deferred("authentic_boot_passed")
