extends Node

# This is the only script referenced by the permanent Steam sidecar. Before
# validating a handoff it changes no settings and loads no game/mod scripts.
var _prepared := false
var _managed: Node
var _directory := ""

# Only used if the verified managed implementation cannot start. It must not
# depend on a game or managed class, which may be the component that failed.
const STARTUP_FAILURE := {
	"en": "A loader component could not start. Close HOOD and choose Recover original game in HOOD Mod Loader Setup.",
	"es": "No se pudo iniciar un componente del cargador. Cierra HOOD y elige Recover original game en el instalador de HOOD Mod Loader.",
	"de": "Eine Loader-Komponente konnte nicht starten. Schließe HOOD und wähle Recover original game im Installationsprogramm von HOOD Mod Loader.",
	"fr": "Impossible de démarrer un composant du chargeur. Fermez HOOD et choisissez Recover original game dans le programme d’installation de HOOD Mod Loader.",
	"it": "Impossibile avviare un componente del loader. Chiudi HOOD e scegli Recover original game nel programma di installazione di HOOD Mod Loader.",
	"ja": "ローダーの構成要素を起動できませんでした。HOOD を閉じ、HOOD Mod Loader のインストーラーで Recover original game を選択してください。",
	"ko": "로더 구성 요소를 시작할 수 없습니다. HOOD를 닫은 다음 HOOD Mod Loader 설치 프로그램에서 Recover original game을 선택하세요.",
	"pt": "Não foi possível iniciar um componente do carregador. Feche HOOD e escolha Recover original game no instalador do HOOD Mod Loader.",
	"ru": "Не удалось запустить компонент загрузчика. Закройте HOOD и выберите Recover original game в установщике HOOD Mod Loader.",
	"tr": "Bir yükleyici bileşeni başlatılamadı. HOOD’u kapatıp HOOD Mod Loader kurulumunda Recover original game seçeneğini kullanın.",
	"zh_cn": "无法启动加载器组件。请关闭 HOOD，并在 HOOD Mod Loader 安装程序中选择 Recover original game。",
	"zh_tw": "無法啟動載入器元件。請關閉 HOOD，並在 HOOD Mod Loader 安裝程式中選擇 Recover original game。",
}

func _startup_failure_text(locale: String) -> String:
	var parts:=locale.to_lower().replace("-","_").split("_",false)
	var language:=parts[0] if not parts.is_empty() else "en"
	if language=="zh":language="zh_tw" if parts.has("tw") or parts.has("hant") or parts.has("hk") or parts.has("mo") else "zh_cn"
	return STARTUP_FAILURE.get(language,STARTUP_FAILURE.en)

var active: bool:
	get: return is_instance_valid(_managed) and _managed.get("active") == true
var overlay_verified: bool:
	get: return is_instance_valid(_managed) and _managed.get("overlay_verified") == true
var manifest: Dictionary:
	get: return _managed.get("manifest") if is_instance_valid(_managed) else {}

func _fallback(reason: String) -> void:
	print("[HoodLoader] VANILLA ", reason)

func _read(path: String) -> Variant:
	if not FileAccess.file_exists(path):
		return null
	var file := FileAccess.open(path, FileAccess.READ)
	if not file or file.get_length() > 262144:
		return null
	return JSON.parse_string(file.get_as_text())

func _init() -> void:
	var gd_path: String = get_script().resource_path
	var root := gd_path.get_base_dir().get_base_dir()
	var exe := OS.get_executable_path().replace("\\", "/")
	var python := root.path_join("runtime/pythonw.exe")
	var helper := root.path_join("permanent.py")
	if not FileAccess.file_exists(python) or not FileAccess.file_exists(helper):
		_fallback("Startup helper is missing")
		return
	var token := Crypto.new().generate_random_bytes(16).hex_encode()
	var case_dir := root.get_base_dir().path_join(root.get_file() + " - Private").path_join("sessions/steam-" + token)
	var start := OS.create_process(python, PackedStringArray(["-I", "-B", helper, "prepare", token, str(OS.get_process_id()), exe]))
	if start <= 0:
		_fallback("Could not start the helper")
		return
	var deadline := Time.get_ticks_msec() + 28000
	var doc: Variant
	while Time.get_ticks_msec() < deadline:
		doc = _read(case_dir.path_join("startup.json"))
		if doc != null:
			break
		if not OS.is_process_running(start):
			doc = _read(case_dir.path_join("startup.json"))
			break
		OS.delay_msec(35)
	if not doc is Dictionary or doc.get("token") != token or doc.get("pid") != OS.get_process_id() or doc.get("ok") != true:
		_fallback(str(doc.get("reason","No valid startup response")) if doc is Dictionary else "No valid startup response")
		return
	if not doc.get("env") is Dictionary or not doc.get("targets") is Array:
		_fallback("Invalid helper handoff")
		return
	var descriptor: Dictionary = doc.env
	var pack: String = str(descriptor.get("HOOD_LOADER_OVERLAY",""))
	var expected_hash: String = str(descriptor.get("HOOD_LOADER_HASH",""))
	var staging: String = str(doc.get("private_roaming",""))
	for key in descriptor:
		if not (key.begins_with("HOOD_LOADER_") or key.begins_with("HOOD_SLOT_") or key.begins_with("HOOD_NATIVE_")) or typeof(descriptor[key]) != TYPE_STRING:
			_fallback("Invalid helper environment")
			return
	if not pack.get_base_dir().simplify_path().replace("\\","/").to_lower() == root.get_base_dir().path_join(root.get_file()+" - Private/cache").simplify_path().replace("\\","/").to_lower() or expected_hash.length()!=64 or FileAccess.get_sha256(pack)!=expected_hash:
		_fallback("Generated pack verification failed")
		return
	var managed_script := root.path_join("core/bootstrap.gd")
	if not FileAccess.file_exists(managed_script) or FileAccess.get_sha256(managed_script)!=str(doc.get("core_sha","")):
		_fallback("Managed script verification failed")
		return
	for target in doc.targets:
		if not target is String or not target.begins_with("res://") or ResourceLoader.has_cached(target):
			_fallback("Game resource has already been loaded")
			return

	# Isolate managed settings/legacy conversion. Numbered saves are routed
	# by the overlay to the absolute Steam-synchronized path captured by Python.
	var settings_before := OS.get_environment("APPDATA")
	var dir_enabled: Variant = ProjectSettings.get_setting("application/config/use_custom_user_dir",false)
	var dir_name: Variant = ProjectSettings.get_setting("application/config/custom_user_dir_name","")
	OS.set_environment("APPDATA",staging)
	ProjectSettings.set_setting("application/config/use_custom_user_dir",true)
	ProjectSettings.set_setting("application/config/custom_user_dir_name","HoodPublicSolo")
	if OS.get_user_data_dir().replace("\\","/").to_lower() != str(descriptor.get("HOOD_LOADER_USERDIR","")).replace("\\","/").to_lower() or not ProjectSettings.load_resource_pack(pack,true):
		OS.set_environment("APPDATA",settings_before)
		ProjectSettings.set_setting("application/config/use_custom_user_dir",dir_enabled)
		ProjectSettings.set_setting("application/config/custom_user_dir_name",dir_name)
		_fallback("Managed user directory or pack mount was unavailable")
		return
	for key in descriptor:
		OS.set_environment(key,descriptor[key])
	_prepared=true
	_directory=managed_script
	var ack := FileAccess.open(case_dir.path_join("permanent-mounted.json"),FileAccess.WRITE)
	if ack:
		ack.store_string(JSON.stringify({"token":token,"pid":OS.get_process_id()}))
		ack.close()
	print("[HoodLoader] PERMANENT MOUNTED ",expected_hash)

func _ready() -> void:
	if not _prepared:
		return
	var script: Variant=load(_directory)
	if not script is GDScript or not script.can_instantiate():
		printerr("[HoodLoader] Managed script failed after mount. Use Setup > Recover.")
		if DisplayServer.get_name() != "headless":
			OS.alert(_startup_failure_text(TranslationServer.get_locale()),"HOOD Mod Loader")
		get_tree().quit(26)
		return
	_managed=script.new(true)
	_managed.name="ManagedRuntime"
	add_child(_managed)

func native_boot_verified() -> void:
	if is_instance_valid(_managed):
		_managed.call_deferred("authentic_boot_passed")

func hud_observed(hud: Node) -> void:
	if is_instance_valid(_managed):
		_managed.call("hud_observed",hud)

func ui_text(text: String) -> String:
	return str(_managed.call("ui_text",text)) if is_instance_valid(_managed) else text

func open_mods() -> void:
	if is_instance_valid(_managed):
		_managed.call("open_mods")

func authorize_slot(slot: int,retry: Callable) -> bool:
	return is_instance_valid(_managed) and _managed.call("authorize_slot",slot,retry)

func take_coop_slot() -> Dictionary:
	return _managed.call("take_coop_slot") if is_instance_valid(_managed) else {}

func decorate_slot_tile(tile: Control,slot: int) -> void:
	if is_instance_valid(_managed) and _managed.has_method("decorate_slot_tile"):
		_managed.call("decorate_slot_tile",tile,slot)

func can_replace_save_header(header: Variant,slot: int) -> bool:
	return is_instance_valid(_managed) and _managed.call("can_replace_save_header",header,slot)
