extends Node
# Loaded only after authentic boot and established resource replacement.
func run() -> void:
	var core=get_parent()
	var until:=Time.get_ticks_msec()+90000
	while Time.get_ticks_msec()<until:
		await get_tree().process_frame
		var main=UIManager.find_window(&"main_menu")
		var loading=get_tree().root.find_child("LoadingScreen",true,false)
		if not is_instance_valid(main) or not main.get("is_open") or not is_instance_valid(WorldRuntime.current) or not is_instance_valid(loading) or loading.call("is_active") or loading.get("visible"):continue
		if main.has_method("is_flying_in") and main.call("is_flying_in"):continue
		var b:Button=get_tree().root.find_child("ModsButton",true,false) as Button
		if not b or not b.is_visible_in_tree():continue
		var row:Node=b.get_parent()
		while row and row.name!="ModsRow":row=row.get_parent()
		if not row or not row.get_parent().find_child("PlayRow",false,false) or not row.get_parent().find_child("SettingsRow",false,false):break
		if OS.get_environment("HOOD_QA_RENDER")=="1":
			for drawn in 12:await RenderingServer.frame_post_draw
		await core.capture_qa("native-first-level")
		var click:=InputEventMouseButton.new()
		click.button_index=MOUSE_BUTTON_LEFT
		click.pressed=true
		row.gui_input.emit(click)
		if not is_instance_valid(core.mods_panel) or core.mods_panel.panel.theme!=UIThemeLegacy.get_theme():break
		for item in core.mods_panel.data.entries:
			if not item.issues.is_empty() and not core.mods_panel.rows[item.id].disabled:
				printerr("[HoodLoader] Incompatible row was enabled")
				get_tree().quit(29)
				return
		core.mods_panel.record_visual_evidence()
		await core.capture_qa("native-mods")
		core.mods_panel.find_child("CloseMods",true,false).pressed.emit()
		await get_tree().process_frame
		await get_tree().process_frame
		if is_instance_valid(core.mods_panel) or FileAccess.file_exists(OS.get_environment("HOOD_LOADER_INTENT")):break
		row.gui_input.emit(click)
		var desired:=OS.get_environment("HOOD_QA_MODULE")
		var selected:=false
		for item in core.mods_panel.data.entries:
			var check:CheckBox=core.mods_panel.rows[item.id]
			if not check.disabled and (desired.is_empty() or desired==item.id):
				check.button_pressed=not check.button_pressed
				selected=true
				break
		if not selected:break
		print("[HoodLoader] MODS CANCEL PASS native row, native theme, no write, checkbox edited=true")
		core.mods_panel.review()
		if is_instance_valid(core.mods_panel.approve_button):
			await core.capture_qa("native-approval")
			core.mods_panel.approve_button.pressed.emit()
		for attempt in 2000:
			await get_tree().process_frame
			if core.mods_panel.reviewed:break
		if not core.mods_panel.reviewed:break
		print("[HoodLoader] MODS MENU PASS real first-level native row, consent, reviewed changes; unchanged live graph")
		core.mods_panel.apply_button.pressed.emit()
		return
	printerr("[HoodLoader] MODS MENU FAIL")
	get_tree().quit(29)
