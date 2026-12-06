extends Node


var active := false
var overlay_verified := false
var manifest: Dictionary
var bus: Node
var waiting: Array[WeakRef] = []
var coop_slot: Dictionary = {}
var coop_slot_generation := 0

func refuse(reason: String) -> void:
	printerr("[HoodLoader] REFUSED ", reason)
	OS.kill(OS.get_process_id())

func _init(permanent_prepared: bool=false) -> void:
	if permanent_prepared:
		manifest=JSON.parse_string(FileAccess.get_file_as_string("res://hood_loader/session.json"))
		print("[HoodLoader] MOUNTED ", OS.get_environment("HOOD_LOADER_HASH"), " modules=", manifest.modules)
		return
	var steam_ticket:=str(ProjectSettings.get_setting("hood_modular/steam_session",""))
	if not steam_ticket.is_empty():
		if not OS.get_cmdline_user_args().has("--hood-session-"+steam_ticket):
			refuse("Unmarked launch during a Steam-client handoff")
			return
		var desc:Variant=JSON.parse_string(FileAccess.get_file_as_string(str(ProjectSettings.get_setting("hood_modular/steam_descriptor",""))))
		if typeof(desc)!=TYPE_DICTIONARY or desc.get("token")!=steam_ticket or str(desc.get("exe","")).replace("\\","/").to_lower()!=OS.get_executable_path().replace("\\","/").to_lower() or typeof(desc.get("env"))!=TYPE_DICTIONARY:
			refuse("Invalid client handoff")
			return
		for key in desc.env:
			if not (key.begins_with("HOOD_LOADER_") or key.begins_with("HOOD_SLOT_") or key.begins_with("HOOD_NATIVE_") or key.begins_with("HOOD_QA_")) or typeof(desc.env[key])!=TYPE_STRING:
				refuse("Unexpected session data")
				return
			OS.set_environment(key,desc.env[key])
	var expected := OS.get_environment("HOOD_LOADER_USERDIR").replace("\\","/")
	if expected.is_empty() or expected.to_lower() != OS.get_user_data_dir().replace("\\","/").to_lower():
		refuse("Isolated profile mismatch")
		return
	for path in OS.get_environment("HOOD_LOADER_TARGETS").split("|",false):
		if ResourceLoader.has_cached(path):
			refuse("Native resource already cached: "+path)
			return
	var pack := OS.get_environment("HOOD_LOADER_OVERLAY")
	if pack.is_empty() or FileAccess.get_sha256(pack) != OS.get_environment("HOOD_LOADER_HASH") or not ProjectSettings.load_resource_pack(pack,true):
		refuse("Overlay verification failed")
		return
	if OS.get_environment("HOOD_LOADER_INSTALL_MODE")=="direct":
		var ack:=FileAccess.open(OS.get_environment("HOOD_LOADER_ACK"),FileAccess.WRITE)
		if not ack:
			refuse("Missing direct launch receipt")
			return
		ack.store_string(JSON.stringify({"pid":OS.get_process_id(),"token":steam_ticket}) if not steam_ticket.is_empty() else OS.get_environment("HOOD_LOADER_TOKEN"))
		ack.close()
		print("[HoodLoader] DIRECT exe=",OS.get_executable_path())
	manifest=JSON.parse_string(FileAccess.get_file_as_string("res://hood_loader/session.json"))
	print("[HoodLoader] MOUNTED ", FileAccess.get_sha256(pack), " modules=", manifest.modules)

func _ready() -> void:
	for target in manifest.native:
		var p: String="res://"+str(target)
		var sc:=load(p) as Script
		if not sc or not sc.can_instantiate() or sc.source_code.is_empty() or sc.source_code!=FileAccess.get_file_as_string(p):
			refuse("Unexpected native source: "+p)
			return
	if OS.get_environment("HOOD_LOADER_MODE")=="inspect":
		for owned_path in ["res://hood_loader/menu.gd","res://hood_loader/visual_probe.gd"]:
			var owned_script=load(owned_path)
			if not owned_script is GDScript or not owned_script.can_instantiate():
				refuse("Post-mount platform script failed to compile")
				return
		print("[HoodLoader] PLATFORM SCRIPTS OK")
	overlay_verified=true
	print("[HoodLoader] EFFECTIVE ", manifest.native)

var auth_starting := false

func authentic_boot_passed() -> void:
	if auth_starting: return
	auth_starting=true
	await get_tree().process_frame
	await get_tree().process_frame
	if not is_instance_valid(get_tree().current_scene) or get_tree().current_scene.scene_file_path=="res://hood_loader/gate.tscn":
		return
	var net:=get_node_or_null("/root/Net")
	var steam:=Engine.get_singleton("Steam")
	if not net or not net.call("steam_available") or not steam or int(steam.call("getAppID"))!=5165390 or not steam.call("isSubscribedApp",5165390):
		refuse("Session no longer eligible")
		return
	if OS.get_environment("HOOD_LOADER_INSTALL_MODE")=="steam-permanent":
		var auth:=FileAccess.open(OS.get_environment("HOOD_LOADER_CASE")+"/permanent-auth.json",FileAccess.WRITE)
		if not auth:
			refuse("Could not record native Steam authorization")
			return
		auth.store_string(JSON.stringify({"token":OS.get_environment("HOOD_LOADER_PERMANENT_TOKEN"),"pid":OS.get_process_id()}))
		auth.close()
		var cloud:=FileAccess.open(OS.get_environment("HOOD_LOADER_CASE")+"/permanent-cloud.json",FileAccess.WRITE)
		if cloud:
			cloud.store_string(JSON.stringify({"app":5165390,"entitled":true,"logged_on":bool(steam.call("loggedOn")) if steam.has_method("loggedOn") else null,"cloud_account":bool(steam.call("isCloudEnabledForAccount")) if steam.has_method("isCloudEnabledForAccount") else null,"cloud_app":bool(steam.call("isCloudEnabledForApp")) if steam.has_method("isCloudEnabledForApp") else null}))
			cloud.close()
	bus=load("res://hood_loader/bus.gd").new()
	add_child(bus)
	var context := {"api":1,"profile":OS.get_environment("HOOD_LOADER_PROFILE"),"modules":manifest.modules,"resolution":OS.get_environment("HOOD_LOADER_RESOLUTION"),"user_dir":OS.get_user_data_dir()}
	if not bus.call("configure",manifest.hooks,context):
		refuse("Hook entry failed to initialize")
		return
	if OS.get_environment("HOOD_NATIVE_LEGACY")=="1":
		var base_path:=OS.get_environment("HOOD_LOADER_CASE")
		var signal_file:=FileAccess.open(base_path+"/legacy-auth.json",FileAccess.WRITE)
		if not signal_file:
			refuse("Cannot confirm private native legacy conversion")
			return
		signal_file.store_string(JSON.stringify({"session":OS.get_environment("HOOD_SLOT_SESSION")}))
		signal_file.close()
		var until:=Time.get_ticks_msec()+25000
		while not FileAccess.file_exists(base_path+"/legacy-published.json") and Time.get_ticks_msec()<until:await get_tree().process_frame
		if not FileAccess.file_exists(base_path+"/legacy-published.json"):
			refuse("Native conversion was not committed; original household preserved")
			return
	active=true
	if OS.get_environment("HOOD_LOADER_MODE")=="verify-menu" and OS.get_environment("HOOD_QA_MENU_SECOND")!="1":call_deferred("check_main_menu")
	bus.call("dispatch","session.ready",{})
	if OS.get_environment("HOOD_QA_MENU_SECOND")=="1":
		print("[HoodLoader] MODS RESTART VERIFIED ",OS.get_environment("HOOD_QA_MODULE"))
		get_tree().quit(0)
		return
	for item in waiting:
		var hud: Node=item.get_ref()
		if is_instance_valid(hud) and hud.is_inside_tree():
			hud_observed(hud)
	waiting.clear()
	# The stock boot scene now owns the join/disconnect signals. Bind Steam only
	# after entitlement, the private overlay, and native slot setup have passed.
	if load("res://hood_loader/native_solo.gd").steam_allowed(net):
		net.call("_bind_steam")

func hud_observed(hud: Node) -> void:
	if not active:
		waiting.append(weakref(hud))
	elif is_instance_valid(hud) and hud.is_inside_tree():
		bus.call("dispatch","hud.ready",{"subject":hud.get_path()})

var preserve_header_slots:Dictionary={}
var mods_panel
func open_mods() -> void:
	if not active or is_instance_valid(mods_panel):
		return
	var info:Variant=JSON.parse_string(FileAccess.get_file_as_string(OS.get_environment("HOOD_LOADER_MENU")))
	if not info is Dictionary or info.get("profile")!=OS.get_environment("HOOD_LOADER_PROFILE") or info.get("resolution")!=OS.get_environment("HOOD_LOADER_RESOLUTION"):
		return
	mods_panel=load("res://hood_loader/menu.gd").new()
	mods_panel.data=info
	add_child(mods_panel)


# Generated from ui-locales.json. Keep bootstrap independent of native classes.
const UI_LOCALE_JSON := """
{
  "de": {
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "Wähle die Mods aus, die du verwenden möchtest. Änderungen gelten nach dem Neustart.",
    "Open mods folder": "Mod-Ordner öffnen",
    "Refresh list": "Liste aktualisieren",
    "A mod file changed. Refresh the list and try again.": "Eine Mod-Datei wurde geändert. Aktualisiere die Liste und versuche es erneut.",
    "Mods list refreshed.": "Die Mod-Liste wurde aktualisiert.",
    "The mods folder is not available.": "Der Mod-Ordner ist nicht verfügbar.",
    "No modules installed. Place ZIP files in the mods folder.": "Keine Mods installiert. Lege die ZIP-Dateien im Mod-Ordner ab.",
    "Developed for HOOD: %s": "Entwickelt für HOOD: %s",
    "Declared Steam build(s): %s": "Angegebene Steam-Builds: %s",
    "Older than installed (%s)": "Älter als installiert (%s)",
    "Newer than installed (%s)": "Neuer als installiert (%s)",
    "Different from installed (%s)": "Abweichend von installiert (%s)",
    "Approval required": "Freigabe erforderlich",
    "Approval required: ": "Freigabe erforderlich: ",
    "Requires: ": "Benötigt: ",
    "Checking dependencies and package integrity…": "Abhängigkeiten und Paketintegrität werden geprüft …",
    "Active": "Aktiv",
    "Inactive": "Inaktiv",
    "Active dependency": "Aktive Abhängigkeit",
    "Will enable": "Wird aktiviert",
    "Will disable": "Wird deaktiviert",
    "%d installed  ·  %d active": "%d installiert  ·  %d aktiv",
    "Selected: %d": "Ausgewählt: %d",
    "Apply & restart": "Anwenden und neu starten",
    "No description supplied.": "Keine Beschreibung angegeben.",
    "Not supplied": "Nicht angegeben",
    "Authorize mods": "Mods freigeben",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "Mods können Code auf deinem Computer ausführen. Aktiviere nur Mods von Entwicklern, denen du vertraust.",
    "Authorize & restart": "Freigeben und neu starten",
    "The private request could not be written.": "Die Anfrage konnte nicht gespeichert werden.",
    "Cannot apply these changes: ": "Änderungen können nicht angewendet werden: ",
    "Cancel": "Abbrechen",
    "Close": "Schließen",
    "Installed mod %s targets HOOD %s (installed game: %s).": "Die installierte Mod %s ist für HOOD %s vorgesehen (Spielversion: %s).",
    "%s and %d more; see MODS.": "%s und %d weitere; siehe MODS.",
    "MOD VERSION NOTICE": "HINWEIS ZUR MOD-VERSION",
    "CHECK SAVE  /  SLOT %d": "SPIELSTAND PRÜFEN  /  PLATZ %d",
    "Missing modules: ": "Fehlende Mods: ",
    "This slot previously contained recorded mod history; the current save has none.": "Dieser Speicherplatz enthielt zuvor einen Mod-Verlauf. Im aktuellen Spielstand fehlt er.",
    "The mod history in this save could not be read. Its original format will be preserved.": "Der Mod-Verlauf dieses Spielstands konnte nicht gelesen werden. Das Originalformat bleibt erhalten.",
    "Continuing may affect your progress.": "Wenn du fortfährst, kann das deinen Spielfortschritt beeinflussen.",
    "VERIFIED AUTOMATIC BACKUP": "GEPRÜFTE AUTOMATISCHE SICHERUNG",
    "Slot %d • %s": "Platz %d • %s",
    "Go back": "Zurück",
    "Continue": "Fortfahren",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "Zum Wiederherstellen öffne „Backups“ im Installationsprogramm von HOOD Mod Loader.",
    "Vanilla": "Ohne Mods",
    "1 mod": "1 Mod",
    "%d mods": "%d Mods",
    "%d missing": "%d fehlen",
    "Version mismatch": "Andere Version",
    "Mod history unknown": "Mod-Verlauf unbekannt",
    "Missing mods": "Fehlende Mods",
    "Continuing may change your save or remove mod-dependent progress.": "Beim Fortfahren können sich der Spielstand oder von Mods abhängige Fortschritte ändern.",
    "Backup verified": "Sicherung geprüft",
    "Slot %d": "Speicherplatz %d",
    "Reason: %s": "Grund: %s",
    "Missing or inactive mods": "Fehlende oder inaktive Mods",
    "Mod history was removed": "Mod-Verlauf wurde entfernt",
    "Unreadable mod history": "Mod-Verlauf nicht lesbar",
    "Automatic safeguard": "Automatische Sicherung",
    "Show backup details": "Sicherungsdetails anzeigen",
    "Hide backup details": "Sicherungsdetails ausblenden",
    "File: %s": "Datei: %s",
    "Folder: %s": "Ordner: %s",
    "Local time unavailable": "Ortszeit nicht verfügbar",
    "Selected modules": "Ausgewählte Mods",
    "Mod could not be read. Check the ZIP and refresh.": "Die Mod konnte nicht gelesen werden. Prüfe die ZIP-Datei und aktualisiere die Liste.",
    "Selection could not be validated. Refresh MODS and try again.": "Die Auswahl konnte nicht geprüft werden. Aktualisiere MODS und versuche es erneut.",
    "Missing mod: %s": "Fehlende Mod: %s",
    "Dependency conflict: %s": "Abhängigkeitskonflikt: %s",
    "%s requires %s %s.": "%s benötigt %s %s.",
    "Mod ID is used by another ZIP: %s": "Eine andere ZIP-Datei verwendet die Mod-ID %s.",
    "Selected mods could not be loaded.": "Die ausgewählten Mods konnten nicht geladen werden.",
    "Two mods use the same resource or script.": "Zwei Mods verwenden dieselbe Ressource oder dasselbe Skript.",
    "1 missing": "1 fehlt"
  },
  "es": {
    "Select modules for this game. Changes take effect after restart.": "Selecciona los mods. Los cambios se aplicarán al reiniciar.",
    "Review changes": "Revisar cambios",
    "Apply & restart": "Aplicar y reiniciar",
    "Close": "Cerrar",
    "Review the new selection before restarting.": "Revisa la selección antes de reiniciar.",
    "AUTHORIZE NEW CODE": "AUTORIZAR NUEVOS MODS",
    "Only approve authors you trust. A mod can access files with your Windows account. Changed packages require new approval.": "Autoriza solo a desarrolladores de confianza. Un mod puede acceder a los archivos de tu cuenta de Windows. Si el paquete cambia, se pedirá autorización de nuevo.",
    "Approve selected modules": "Autorizar selección",
    "Cancel": "Cancelar",
    "The private request could not be written.": "No se pudo iniciar la operación.",
    "Checking compatibility and package integrity...": "Comprobando compatibilidad e integridad de los paquetes…",
    "Requires: ": "Requiere: ",
    "Active dependency": "Dependencia activa",
    "Unsupported HOOD build": "Versión de HOOD incompatible",
    "Not supplied": "Sin autor indicado",
    "No description supplied.": "Sin descripción.",
    "Ready: ": "Listo: ",
    "No mods": "Sin mods",
    "Cannot apply these changes: ": "No se pueden aplicar estos cambios: ",
    "CHECK SAVE  /  SLOT %d": "REVISAR PARTIDA  /  RANURA %d",
    "Missing modules: ": "Faltan estos mods: ",
    "Installed mod %s targets HOOD %s (installed game: %s).": "El mod instalado %s es para HOOD %s (juego instalado: %s).",
    "This slot previously contained recorded mod history; the current save has none.": "Esta ranura tenía un registro de mods, pero la partida actual no lo contiene.",
    "The mod history in this save could not be read. Its original format will be preserved.": "No se pudo leer el historial de mods de esta partida. Se conservará su formato original.",
    "Continuing may affect your progress.": "Continuar podría afectar tu progreso.",
    "VERIFIED AUTOMATIC BACKUP": "RESPALDO AUTOMÁTICO VERIFICADO",
    "Slot %d • %s": "Ranura %d • %s",
    "MOD VERSION NOTICE": "AVISO DE VERSIÓN DE MODS",
    "%s and %d more; see MODS.": "%s y %d más; consulta MODS.",
    "Go back": "Volver",
    "Continue": "Continuar",
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "Elige los mods que quieres usar. Los cambios se aplican al reiniciar.",
    "Open mods folder": "Abrir carpeta mods",
    "Refresh list": "Actualizar lista",
    "A mod file changed. Refresh the list and try again.": "Cambió un archivo de mod. Actualiza la lista y vuelve a intentarlo.",
    "Mods list refreshed.": "Lista de mods actualizada.",
    "The mods folder is not available.": "La carpeta mods no está disponible.",
    "No modules installed. Place ZIP files in the mods folder.": "No hay mods instalados. Coloca los ZIP en la carpeta mods.",
    "Developed for HOOD: %s": "Desarrollado para HOOD: %s",
    "Declared Steam build(s): %s": "Builds de Steam declaradas: %s",
    "Older than installed (%s)": "Anterior a la instalada (%s)",
    "Newer than installed (%s)": "Posterior a la instalada (%s)",
    "Different from installed (%s)": "Distinta de la instalada (%s)",
    "Approval required": "Pendiente de autorización",
    "Approval required: ": "Pendiente de autorización: ",
    "Checking dependencies and package integrity…": "Comprobando dependencias e integridad de los paquetes…",
    "Active": "Activo",
    "Inactive": "Inactivo",
    "Will enable": "Se activará",
    "Will disable": "Se desactivará",
    "%d installed  ·  %d active": "%d instalados  ·  %d activos",
    "Selected: %d": "Seleccionados: %d",
    "Authorize mods": "Autorizar mods",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "Los mods pueden ejecutar código en tu computadora. Activa solo los mods de desarrolladores en quienes confíes.",
    "Authorize & restart": "Autorizar y reiniciar",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "Para restaurarlo, abre Respaldos (Backups) en el instalador de HOOD Mod Loader.",
    "Vanilla": "Sin mods",
    "1 mod": "1 mod",
    "%d mods": "%d mods",
    "%d missing": "%d faltantes",
    "Version mismatch": "Versión distinta",
    "Mod history unknown": "Historial de mods desconocido",
    "Missing mods": "Mods faltantes",
    "Continuing may change your save or remove mod-dependent progress.": "Continuar puede cambiar la partida o eliminar el progreso que dependa de los mods.",
    "Backup verified": "Respaldo verificado",
    "Slot %d": "Ranura %d",
    "Reason: %s": "Motivo: %s",
    "Missing or inactive mods": "Mods faltantes o inactivos",
    "Mod history was removed": "Se eliminaron los metadatos de mods",
    "Unreadable mod history": "Historial de mods ilegible",
    "Automatic safeguard": "Protección automática",
    "Show backup details": "Mostrar detalles del respaldo",
    "Hide backup details": "Ocultar detalles del respaldo",
    "File: %s": "Archivo: %s",
    "Folder: %s": "Carpeta: %s",
    "Local time unavailable": "Hora local no disponible",
    "Selected modules": "Módulos seleccionados",
    "Mod could not be read. Check the ZIP and refresh.": "No se pudo leer el mod. Revisa el ZIP y actualiza la lista.",
    "Selection could not be validated. Refresh MODS and try again.": "No se pudo validar la selección. Actualiza MODS y vuelve a intentarlo.",
    "Missing mod: %s": "Mod faltante: %s",
    "Dependency conflict: %s": "Conflicto de dependencias: %s",
    "%s requires %s %s.": "%s requiere %s %s.",
    "Mod ID is used by another ZIP: %s": "Otro ZIP usa el ID de mod %s.",
    "Selected mods could not be loaded.": "No se pudieron cargar los mods seleccionados.",
    "Two mods use the same resource or script.": "Dos mods usan el mismo recurso o script.",
    "1 missing": "1 faltante"
  },
  "fr": {
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "Choisissez les mods à utiliser. Les changements s’appliqueront après le redémarrage.",
    "Open mods folder": "Ouvrir le dossier des mods",
    "Refresh list": "Actualiser la liste",
    "A mod file changed. Refresh the list and try again.": "Un fichier de mod a changé. Actualisez la liste et réessayez.",
    "Mods list refreshed.": "Liste des mods actualisée.",
    "The mods folder is not available.": "Le dossier des mods est indisponible.",
    "No modules installed. Place ZIP files in the mods folder.": "Aucun mod installé. Placez les ZIP dans le dossier des mods.",
    "Developed for HOOD: %s": "Développé pour HOOD : %s",
    "Declared Steam build(s): %s": "Builds Steam déclarées : %s",
    "Older than installed (%s)": "Antérieure à la version installée (%s)",
    "Newer than installed (%s)": "Plus récente que la version installée (%s)",
    "Different from installed (%s)": "Différente de la version installée (%s)",
    "Approval required": "Autorisation requise",
    "Approval required: ": "Autorisation requise : ",
    "Requires: ": "Requiert : ",
    "Checking dependencies and package integrity…": "Vérification des dépendances et de l’intégrité des paquets…",
    "Active": "Actif",
    "Inactive": "Inactif",
    "Active dependency": "Dépendance active",
    "Will enable": "Sera activé",
    "Will disable": "Sera désactivé",
    "%d installed  ·  %d active": "%d installé(s)  ·  %d actif(s)",
    "Selected: %d": "Sélection : %d",
    "Apply & restart": "Appliquer et redémarrer",
    "No description supplied.": "Aucune description fournie.",
    "Not supplied": "Non indiqué",
    "Authorize mods": "Autoriser les mods",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "Les mods peuvent exécuter du code sur votre ordinateur. N’activez que les mods de développeurs de confiance.",
    "Authorize & restart": "Autoriser et redémarrer",
    "The private request could not be written.": "La demande n’a pas pu être enregistrée.",
    "Cannot apply these changes: ": "Impossible d’appliquer les changements : ",
    "Cancel": "Annuler",
    "Close": "Fermer",
    "Installed mod %s targets HOOD %s (installed game: %s).": "Le mod installé %s cible HOOD %s (jeu installé : %s).",
    "%s and %d more; see MODS.": "%s et %d de plus ; voir MODS.",
    "MOD VERSION NOTICE": "AVIS DE VERSION DES MODS",
    "CHECK SAVE  /  SLOT %d": "VÉRIFIER LA SAUVEGARDE  /  EMPLACEMENT %d",
    "Missing modules: ": "Mods manquants : ",
    "This slot previously contained recorded mod history; the current save has none.": "Cet emplacement contenait auparavant un historique des mods. La sauvegarde actuelle n’en contient pas.",
    "The mod history in this save could not be read. Its original format will be preserved.": "L’historique des mods de cette sauvegarde est illisible. Son format d’origine sera conservé.",
    "Continuing may affect your progress.": "Continuer peut affecter votre progression.",
    "VERIFIED AUTOMATIC BACKUP": "COPIE AUTOMATIQUE VÉRIFIÉE",
    "Slot %d • %s": "Emplacement %d • %s",
    "Go back": "Retour",
    "Continue": "Continuer",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "Pour la restaurer, ouvrez « Backups » dans le programme d’installation de HOOD Mod Loader.",
    "Vanilla": "Sans mods",
    "1 mod": "1 mod",
    "%d mods": "%d mods",
    "%d missing": "%d manquant(s)",
    "Version mismatch": "Version différente",
    "Mod history unknown": "Historique des mods inconnu",
    "Missing mods": "Mods manquants",
    "Continuing may change your save or remove mod-dependent progress.": "Continuer peut modifier la sauvegarde ou supprimer la progression liée aux mods.",
    "Backup verified": "Copie vérifiée",
    "Slot %d": "Emplacement %d",
    "Reason: %s": "Motif : %s",
    "Missing or inactive mods": "Mods manquants ou inactifs",
    "Mod history was removed": "Historique des mods supprimé",
    "Unreadable mod history": "Historique des mods illisible",
    "Automatic safeguard": "Protection automatique",
    "Show backup details": "Afficher les détails de la copie",
    "Hide backup details": "Masquer les détails de la copie",
    "File: %s": "Fichier : %s",
    "Folder: %s": "Dossier : %s",
    "Local time unavailable": "Heure locale indisponible",
    "Selected modules": "Mods sélectionnés",
    "Mod could not be read. Check the ZIP and refresh.": "Impossible de lire le mod. Vérifiez le ZIP puis actualisez la liste.",
    "Selection could not be validated. Refresh MODS and try again.": "Impossible de valider la sélection. Actualisez MODS et réessayez.",
    "Missing mod: %s": "Mod manquant : %s",
    "Dependency conflict: %s": "Conflit de dépendances : %s",
    "%s requires %s %s.": "%s nécessite %s %s.",
    "Mod ID is used by another ZIP: %s": "Un autre ZIP utilise l’identifiant %s.",
    "Selected mods could not be loaded.": "Impossible de charger les mods sélectionnés.",
    "Two mods use the same resource or script.": "Deux mods utilisent la même ressource ou le même script.",
    "1 missing": "1 manquant"
  },
  "it": {
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "Scegli le mod da usare. Le modifiche avranno effetto dopo il riavvio.",
    "Open mods folder": "Apri cartella delle mod",
    "Refresh list": "Aggiorna elenco",
    "A mod file changed. Refresh the list and try again.": "Un file di una mod è cambiato. Aggiorna l’elenco e riprova.",
    "Mods list refreshed.": "Elenco delle mod aggiornato.",
    "The mods folder is not available.": "La cartella delle mod non è disponibile.",
    "No modules installed. Place ZIP files in the mods folder.": "Nessuna mod installata. Inserisci i file ZIP nella cartella delle mod.",
    "Developed for HOOD: %s": "Sviluppata per HOOD: %s",
    "Declared Steam build(s): %s": "Build di Steam dichiarate: %s",
    "Older than installed (%s)": "Precedente alla versione installata (%s)",
    "Newer than installed (%s)": "Successiva alla versione installata (%s)",
    "Different from installed (%s)": "Diversa dalla versione installata (%s)",
    "Approval required": "Autorizzazione richiesta",
    "Approval required: ": "Autorizzazione richiesta: ",
    "Requires: ": "Richiede: ",
    "Checking dependencies and package integrity…": "Verifica delle dipendenze e dell’integrità dei pacchetti…",
    "Active": "Attiva",
    "Inactive": "Inattiva",
    "Active dependency": "Dipendenza attiva",
    "Will enable": "Verrà attivata",
    "Will disable": "Verrà disattivata",
    "%d installed  ·  %d active": "%d installate  ·  %d attive",
    "Selected: %d": "Selezionate: %d",
    "Apply & restart": "Applica e riavvia",
    "No description supplied.": "Nessuna descrizione disponibile.",
    "Not supplied": "Non indicato",
    "Authorize mods": "Autorizza le mod",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "Le mod possono eseguire codice sul tuo computer. Attiva solo mod di sviluppatori di cui ti fidi.",
    "Authorize & restart": "Autorizza e riavvia",
    "The private request could not be written.": "Impossibile registrare la richiesta.",
    "Cannot apply these changes: ": "Impossibile applicare le modifiche: ",
    "Cancel": "Annulla",
    "Close": "Chiudi",
    "Installed mod %s targets HOOD %s (installed game: %s).": "La mod installata %s è pensata per HOOD %s (versione installata: %s).",
    "%s and %d more; see MODS.": "%s e altre %d; vedi MODS.",
    "MOD VERSION NOTICE": "AVVISO SULLA VERSIONE DELLE MOD",
    "CHECK SAVE  /  SLOT %d": "VERIFICA SALVATAGGIO  /  SLOT %d",
    "Missing modules: ": "Mod mancanti: ",
    "This slot previously contained recorded mod history; the current save has none.": "In questo slot era registrata la cronologia delle mod. Nel salvataggio attuale è assente.",
    "The mod history in this save could not be read. Its original format will be preserved.": "Impossibile leggere la cronologia delle mod per questo salvataggio. Il formato originale verrà mantenuto.",
    "Continuing may affect your progress.": "Continuare potrebbe influire sui tuoi progressi.",
    "VERIFIED AUTOMATIC BACKUP": "BACKUP AUTOMATICO VERIFICATO",
    "Slot %d • %s": "Slot %d • %s",
    "Go back": "Indietro",
    "Continue": "Continua",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "Per ripristinarlo, apri «Backups» nel programma di installazione di HOOD Mod Loader.",
    "Vanilla": "Senza mod",
    "1 mod": "1 mod",
    "%d mods": "%d mod",
    "%d missing": "%d mancanti",
    "Version mismatch": "Versione diversa",
    "Mod history unknown": "Cronologia mod sconosciuta",
    "Missing mods": "Mod mancanti",
    "Continuing may change your save or remove mod-dependent progress.": "Continuare può modificare il salvataggio o rimuovere i progressi legati alle mod.",
    "Backup verified": "Backup verificato",
    "Slot %d": "Slot %d",
    "Reason: %s": "Motivo: %s",
    "Missing or inactive mods": "Mod mancanti o inattive",
    "Mod history was removed": "Cronologia mod rimossa",
    "Unreadable mod history": "Cronologia mod illeggibile",
    "Automatic safeguard": "Protezione automatica",
    "Show backup details": "Mostra dettagli del backup",
    "Hide backup details": "Nascondi dettagli del backup",
    "File: %s": "File: %s",
    "Folder: %s": "Cartella: %s",
    "Local time unavailable": "Ora locale non disponibile",
    "Selected modules": "Mod selezionate",
    "Mod could not be read. Check the ZIP and refresh.": "Impossibile leggere la mod. Controlla lo ZIP e aggiorna l’elenco.",
    "Selection could not be validated. Refresh MODS and try again.": "Impossibile verificare la selezione. Aggiorna MODS e riprova.",
    "Missing mod: %s": "Mod mancante: %s",
    "Dependency conflict: %s": "Conflitto di dipendenze: %s",
    "%s requires %s %s.": "%s richiede %s %s.",
    "Mod ID is used by another ZIP: %s": "Un altro ZIP usa l’ID mod %s.",
    "Selected mods could not be loaded.": "Impossibile caricare le mod selezionate.",
    "Two mods use the same resource or script.": "Due mod usano la stessa risorsa o lo stesso script.",
    "1 missing": "1 mancante"
  },
  "ja": {
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "使用するMODを選択してください。変更は再起動後に反映されます。",
    "Open mods folder": "MODフォルダを開く",
    "Refresh list": "一覧を更新",
    "A mod file changed. Refresh the list and try again.": "MODファイルが変更されました。一覧を更新してからやり直してください。",
    "Mods list refreshed.": "MOD一覧を更新しました。",
    "The mods folder is not available.": "MODフォルダを利用できません。",
    "No modules installed. Place ZIP files in the mods folder.": "MODがインストールされていません。ZIPファイルをMODフォルダに入れてください。",
    "Developed for HOOD: %s": "開発対象のHOOD：%s",
    "Declared Steam build(s): %s": "指定されたSteamビルド：%s",
    "Older than installed (%s)": "インストール済みの版（%s）より古い",
    "Newer than installed (%s)": "インストール済みの版（%s）より新しい",
    "Different from installed (%s)": "インストール済みの版（%s）と異なる",
    "Approval required": "承認が必要",
    "Approval required: ": "承認が必要：",
    "Requires: ": "必要なMOD：",
    "Checking dependencies and package integrity…": "依存関係とパッケージの整合性を確認中…",
    "Active": "有効",
    "Inactive": "無効",
    "Active dependency": "有効な依存MOD",
    "Will enable": "有効にする予定",
    "Will disable": "無効にする予定",
    "%d installed  ·  %d active": "インストール済み %d 件  ·  有効 %d 件",
    "Selected: %d": "選択中：%d 件",
    "Apply & restart": "適用して再起動",
    "No description supplied.": "説明はありません。",
    "Not supplied": "記載なし",
    "Authorize mods": "MODを承認",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "MODはこのコンピューター上でコードを実行できます。信頼できる開発者のMODだけを有効にしてください。",
    "Authorize & restart": "承認して再起動",
    "The private request could not be written.": "リクエストを保存できませんでした。",
    "Cannot apply these changes: ": "変更を適用できません：",
    "Cancel": "キャンセル",
    "Close": "閉じる",
    "Installed mod %s targets HOOD %s (installed game: %s).": "インストール済みのMOD「%s」はHOOD %s向けです（インストール済みのゲーム：%s）。",
    "%s and %d more; see MODS.": "%s、ほか %d 件。詳しくはMODSを確認してください。",
    "MOD VERSION NOTICE": "MODバージョンの警告",
    "CHECK SAVE  /  SLOT %d": "セーブを確認  /  スロット %d",
    "Missing modules: ": "不足しているMOD：",
    "This slot previously contained recorded mod history; the current save has none.": "以前このスロットにはMODの使用履歴が記録されていましたが、現在のセーブにはありません。",
    "The mod history in this save could not be read. Its original format will be preserved.": "このセーブのMOD履歴を読み取れませんでした。元の形式は保持されます。",
    "Continuing may affect your progress.": "続行すると、進行状況に影響する可能性があります。",
    "VERIFIED AUTOMATIC BACKUP": "確認済みの自動バックアップ",
    "Slot %d • %s": "スロット %d • %s",
    "Go back": "戻る",
    "Continue": "続行",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "復元するには、HOOD Mod Loaderのセットアップで「Backups」を開いてください。",
    "Vanilla": "MOD なし",
    "1 mod": "MOD 1 個",
    "%d mods": "MOD %d 個",
    "%d missing": "不足 %d 個",
    "Version mismatch": "バージョンが異なります",
    "Mod history unknown": "MOD 履歴は不明",
    "Missing mods": "不足している MOD",
    "Continuing may change your save or remove mod-dependent progress.": "続行すると、セーブ内容が変わったり、MOD に依存する進行が失われたりすることがあります。",
    "Backup verified": "バックアップ確認済み",
    "Slot %d": "スロット %d",
    "Reason: %s": "理由：%s",
    "Missing or inactive mods": "不足または無効な MOD",
    "Mod history was removed": "MOD 履歴が削除されました",
    "Unreadable mod history": "MOD 履歴を読み取れません",
    "Automatic safeguard": "自動保護",
    "Show backup details": "バックアップ詳細を表示",
    "Hide backup details": "バックアップ詳細を非表示",
    "File: %s": "ファイル：%s",
    "Folder: %s": "フォルダー：%s",
    "Local time unavailable": "現地時刻を取得できません",
    "Selected modules": "選択した MOD",
    "Mod could not be read. Check the ZIP and refresh.": "MOD を読み取れません。ZIP を確認し、一覧を更新してください。",
    "Selection could not be validated. Refresh MODS and try again.": "選択を検証できません。MOD 一覧を更新して再試行してください。",
    "Missing mod: %s": "不足している MOD：%s",
    "Dependency conflict: %s": "依存関係の競合：%s",
    "%s requires %s %s.": "%s には %s %s が必要です。",
    "Mod ID is used by another ZIP: %s": "別の ZIP が MOD ID %s を使用しています。",
    "Selected mods could not be loaded.": "選択した MOD を読み込めませんでした。",
    "Two mods use the same resource or script.": "複数の MOD が同じリソースまたはスクリプトを使用しています。",
    "1 missing": "不足 1 個"
  },
  "ko": {
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "사용할 모드를 선택하세요. 변경 사항은 재시작 후 적용됩니다.",
    "Open mods folder": "모드 폴더 열기",
    "Refresh list": "목록 새로 고침",
    "A mod file changed. Refresh the list and try again.": "모드 파일이 변경되었습니다. 목록을 새로 고친 후 다시 시도하세요.",
    "Mods list refreshed.": "모드 목록을 새로 고쳤습니다.",
    "The mods folder is not available.": "모드 폴더를 사용할 수 없습니다.",
    "No modules installed. Place ZIP files in the mods folder.": "설치된 모드가 없습니다. ZIP 파일을 모드 폴더에 넣으세요.",
    "Developed for HOOD: %s": "개발 대상 HOOD: %s",
    "Declared Steam build(s): %s": "지정된 Steam 빌드: %s",
    "Older than installed (%s)": "설치된 버전(%s)보다 이전",
    "Newer than installed (%s)": "설치된 버전(%s)보다 최신",
    "Different from installed (%s)": "설치된 버전(%s)과 다름",
    "Approval required": "승인 필요",
    "Approval required: ": "승인 필요: ",
    "Requires: ": "필요한 모드: ",
    "Checking dependencies and package integrity…": "의존성과 패키지 무결성을 확인하는 중…",
    "Active": "활성",
    "Inactive": "비활성",
    "Active dependency": "활성 의존 모드",
    "Will enable": "활성화 예정",
    "Will disable": "비활성화 예정",
    "%d installed  ·  %d active": "설치 %d개  ·  활성 %d개",
    "Selected: %d": "선택: %d개",
    "Apply & restart": "적용 후 재시작",
    "No description supplied.": "설명이 없습니다.",
    "Not supplied": "표시되지 않음",
    "Authorize mods": "모드 승인",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "모드는 이 컴퓨터에서 코드를 실행할 수 있습니다. 신뢰하는 개발자의 모드만 활성화하세요.",
    "Authorize & restart": "승인 후 재시작",
    "The private request could not be written.": "요청을 저장할 수 없습니다.",
    "Cannot apply these changes: ": "변경 사항을 적용할 수 없습니다: ",
    "Cancel": "취소",
    "Close": "닫기",
    "Installed mod %s targets HOOD %s (installed game: %s).": "설치된 %s 모드는 HOOD %s용입니다(설치된 게임: %s).",
    "%s and %d more; see MODS.": "%s 외 %d개. MODS에서 확인하세요.",
    "MOD VERSION NOTICE": "모드 버전 알림",
    "CHECK SAVE  /  SLOT %d": "저장 파일 확인  /  슬롯 %d",
    "Missing modules: ": "누락된 모드: ",
    "This slot previously contained recorded mod history; the current save has none.": "이 슬롯에 모드 사용 기록이 있었지만 현재 저장 파일에는 없습니다.",
    "The mod history in this save could not be read. Its original format will be preserved.": "이 저장 파일의 모드 기록을 읽을 수 없습니다. 원래 형식은 유지됩니다.",
    "Continuing may affect your progress.": "계속하면 진행 상황에 영향을 줄 수 있습니다.",
    "VERIFIED AUTOMATIC BACKUP": "검증된 자동 백업",
    "Slot %d • %s": "슬롯 %d • %s",
    "Go back": "뒤로",
    "Continue": "계속",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "복원하려면 HOOD Mod Loader 설치 프로그램에서 ‘Backups’를 여세요.",
    "Vanilla": "모드 없음",
    "1 mod": "모드 1개",
    "%d mods": "모드 %d개",
    "%d missing": "누락 %d개",
    "Version mismatch": "버전 불일치",
    "Mod history unknown": "모드 기록을 알 수 없음",
    "Missing mods": "누락된 모드",
    "Continuing may change your save or remove mod-dependent progress.": "계속하면 저장이 변경되거나 모드 관련 진행 상황이 사라질 수 있습니다.",
    "Backup verified": "백업 확인됨",
    "Slot %d": "슬롯 %d",
    "Reason: %s": "이유: %s",
    "Missing or inactive mods": "누락되었거나 비활성화된 모드",
    "Mod history was removed": "모드 기록이 삭제됨",
    "Unreadable mod history": "모드 기록을 읽을 수 없음",
    "Automatic safeguard": "자동 보호",
    "Show backup details": "백업 세부 정보 표시",
    "Hide backup details": "백업 세부 정보 숨기기",
    "File: %s": "파일: %s",
    "Folder: %s": "폴더: %s",
    "Local time unavailable": "현지 시간을 확인할 수 없음",
    "Selected modules": "선택한 모드",
    "Mod could not be read. Check the ZIP and refresh.": "모드를 읽을 수 없습니다. ZIP을 확인하고 목록을 새로 고치세요.",
    "Selection could not be validated. Refresh MODS and try again.": "선택을 확인할 수 없습니다. MODS 목록을 새로 고치고 다시 시도하세요.",
    "Missing mod: %s": "누락된 모드: %s",
    "Dependency conflict: %s": "종속성 충돌: %s",
    "%s requires %s %s.": "%s에는 %s %s이(가) 필요합니다.",
    "Mod ID is used by another ZIP: %s": "다른 ZIP이 모드 ID %s을(를) 사용합니다.",
    "Selected mods could not be loaded.": "선택한 모드를 불러오지 못했습니다.",
    "Two mods use the same resource or script.": "두 모드가 같은 리소스 또는 스크립트를 사용합니다.",
    "1 missing": "누락 1개"
  },
  "pt_BR": {
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "Escolha os mods que quer usar. As alterações terão efeito após reiniciar.",
    "Open mods folder": "Abrir pasta de mods",
    "Refresh list": "Atualizar lista",
    "A mod file changed. Refresh the list and try again.": "Um arquivo de mod foi alterado. Atualize a lista e tente novamente.",
    "Mods list refreshed.": "Lista de mods atualizada.",
    "The mods folder is not available.": "A pasta de mods não está disponível.",
    "No modules installed. Place ZIP files in the mods folder.": "Nenhum mod instalado. Coloque os arquivos ZIP na pasta de mods.",
    "Developed for HOOD: %s": "Desenvolvido para HOOD: %s",
    "Declared Steam build(s): %s": "Builds da Steam declaradas: %s",
    "Older than installed (%s)": "Anterior à versão instalada (%s)",
    "Newer than installed (%s)": "Posterior à versão instalada (%s)",
    "Different from installed (%s)": "Diferente da versão instalada (%s)",
    "Approval required": "Autorização necessária",
    "Approval required: ": "Autorização necessária: ",
    "Requires: ": "Requer: ",
    "Checking dependencies and package integrity…": "Verificando dependências e a integridade dos pacotes…",
    "Active": "Ativo",
    "Inactive": "Inativo",
    "Active dependency": "Dependência ativa",
    "Will enable": "Será ativado",
    "Will disable": "Será desativado",
    "%d installed  ·  %d active": "%d instalados  ·  %d ativos",
    "Selected: %d": "Selecionados: %d",
    "Apply & restart": "Aplicar e reiniciar",
    "No description supplied.": "Nenhuma descrição informada.",
    "Not supplied": "Não informado",
    "Authorize mods": "Autorizar mods",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "Mods podem executar código no seu computador. Ative apenas mods de desenvolvedores em que você confia.",
    "Authorize & restart": "Autorizar e reiniciar",
    "The private request could not be written.": "Não foi possível salvar a solicitação.",
    "Cannot apply these changes: ": "Não foi possível aplicar as alterações: ",
    "Cancel": "Cancelar",
    "Close": "Fechar",
    "Installed mod %s targets HOOD %s (installed game: %s).": "O mod instalado %s foi feito para HOOD %s (jogo instalado: %s).",
    "%s and %d more; see MODS.": "%s e mais %d; confira em MODS.",
    "MOD VERSION NOTICE": "AVISO DE VERSÃO DOS MODS",
    "CHECK SAVE  /  SLOT %d": "VERIFICAR JOGO SALVO  /  SLOT %d",
    "Missing modules: ": "Mods ausentes: ",
    "This slot previously contained recorded mod history; the current save has none.": "Este slot já teve um histórico de mods, que não consta no jogo salvo atual.",
    "The mod history in this save could not be read. Its original format will be preserved.": "Não foi possível ler o histórico de mods deste jogo salvo. Seu formato original será mantido.",
    "Continuing may affect your progress.": "Continuar pode afetar seu progresso.",
    "VERIFIED AUTOMATIC BACKUP": "BACKUP AUTOMÁTICO VERIFICADO",
    "Slot %d • %s": "Slot %d • %s",
    "Go back": "Voltar",
    "Continue": "Continuar",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "Para restaurá-lo, abra “Backups” no instalador do HOOD Mod Loader.",
    "Vanilla": "Sem mods",
    "1 mod": "1 mod",
    "%d mods": "%d mods",
    "%d missing": "%d ausentes",
    "Version mismatch": "Versão diferente",
    "Mod history unknown": "Histórico de mods desconhecido",
    "Missing mods": "Mods ausentes",
    "Continuing may change your save or remove mod-dependent progress.": "Continuar pode alterar o jogo salvo ou remover o progresso que depende de mods.",
    "Backup verified": "Backup verificado",
    "Slot %d": "Espaço %d",
    "Reason: %s": "Motivo: %s",
    "Missing or inactive mods": "Mods ausentes ou desativados",
    "Mod history was removed": "Histórico de mods removido",
    "Unreadable mod history": "Histórico de mods ilegível",
    "Automatic safeguard": "Proteção automática",
    "Show backup details": "Mostrar detalhes do backup",
    "Hide backup details": "Ocultar detalhes do backup",
    "File: %s": "Arquivo: %s",
    "Folder: %s": "Pasta: %s",
    "Local time unavailable": "Hora local indisponível",
    "Selected modules": "Mods selecionados",
    "Mod could not be read. Check the ZIP and refresh.": "Não foi possível ler o mod. Confira o ZIP e atualize a lista.",
    "Selection could not be validated. Refresh MODS and try again.": "Não foi possível validar a seleção. Atualize MODS e tente novamente.",
    "Missing mod: %s": "Mod ausente: %s",
    "Dependency conflict: %s": "Conflito de dependências: %s",
    "%s requires %s %s.": "%s requer %s %s.",
    "Mod ID is used by another ZIP: %s": "Outro ZIP usa o ID de mod %s.",
    "Selected mods could not be loaded.": "Não foi possível carregar os mods selecionados.",
    "Two mods use the same resource or script.": "Dois mods usam o mesmo recurso ou script.",
    "1 missing": "1 ausente"
  },
  "ru": {
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "Выберите моды, которые хотите использовать. Изменения вступят в силу после перезапуска.",
    "Open mods folder": "Открыть папку модов",
    "Refresh list": "Обновить список",
    "A mod file changed. Refresh the list and try again.": "Файл мода изменился. Обновите список и повторите попытку.",
    "Mods list refreshed.": "Список модов обновлён.",
    "The mods folder is not available.": "Папка модов недоступна.",
    "No modules installed. Place ZIP files in the mods folder.": "Моды не установлены. Поместите ZIP-файлы в папку модов.",
    "Developed for HOOD: %s": "Разработано для HOOD: %s",
    "Declared Steam build(s): %s": "Указанные сборки Steam: %s",
    "Older than installed (%s)": "Старше установленной версии (%s)",
    "Newer than installed (%s)": "Новее установленной версии (%s)",
    "Different from installed (%s)": "Отличается от установленной версии (%s)",
    "Approval required": "Требуется разрешение",
    "Approval required: ": "Требуется разрешение: ",
    "Requires: ": "Требуется: ",
    "Checking dependencies and package integrity…": "Проверка зависимостей и целостности пакетов…",
    "Active": "Включено",
    "Inactive": "Отключено",
    "Active dependency": "Включено как зависимость",
    "Will enable": "Будет включено",
    "Will disable": "Будет отключено",
    "%d installed  ·  %d active": "Установлено: %d  ·  Включено: %d",
    "Selected: %d": "Выбрано: %d",
    "Apply & restart": "Применить и перезапустить",
    "No description supplied.": "Описание отсутствует.",
    "Not supplied": "Не указано",
    "Authorize mods": "Разрешить моды",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "Моды могут выполнять код на вашем компьютере. Включайте моды только от разработчиков, которым доверяете.",
    "Authorize & restart": "Разрешить и перезапустить",
    "The private request could not be written.": "Не удалось сохранить запрос.",
    "Cannot apply these changes: ": "Не удалось применить изменения: ",
    "Cancel": "Отмена",
    "Close": "Закрыть",
    "Installed mod %s targets HOOD %s (installed game: %s).": "Установленный мод %s предназначен для HOOD %s (установленная версия игры: %s).",
    "%s and %d more; see MODS.": "%s и ещё %d; см. MODS.",
    "MOD VERSION NOTICE": "ПРЕДУПРЕЖДЕНИЕ О ВЕРСИИ МОДОВ",
    "CHECK SAVE  /  SLOT %d": "ПРОВЕРКА СОХРАНЕНИЯ  /  ЯЧЕЙКА %d",
    "Missing modules: ": "Отсутствуют моды: ",
    "This slot previously contained recorded mod history; the current save has none.": "Ранее в этой ячейке была история модов. В текущем сохранении её нет.",
    "The mod history in this save could not be read. Its original format will be preserved.": "Не удалось прочитать историю модов этого сохранения. Исходный формат будет сохранён.",
    "Continuing may affect your progress.": "Если продолжить, это может повлиять на ваш прогресс.",
    "VERIFIED AUTOMATIC BACKUP": "ПРОВЕРЕННАЯ АВТОМАТИЧЕСКАЯ КОПИЯ",
    "Slot %d • %s": "Ячейка %d • %s",
    "Go back": "Назад",
    "Continue": "Продолжить",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "Для восстановления откройте «Backups» в установщике HOOD Mod Loader.",
    "Vanilla": "Без модов",
    "1 mod": "1 мод",
    "%d mods": "Модов: %d",
    "%d missing": "Не хватает: %d",
    "Version mismatch": "Другая версия",
    "Mod history unknown": "История модов неизвестна",
    "Missing mods": "Отсутствующие моды",
    "Continuing may change your save or remove mod-dependent progress.": "Продолжение может изменить сохранение или удалить прогресс, связанный с модами.",
    "Backup verified": "Резервная копия проверена",
    "Slot %d": "Ячейка %d",
    "Reason: %s": "Причина: %s",
    "Missing or inactive mods": "Моды отсутствуют или отключены",
    "Mod history was removed": "История модов удалена",
    "Unreadable mod history": "Не удалось прочитать историю модов",
    "Automatic safeguard": "Автоматическая защита",
    "Show backup details": "Показать сведения о копии",
    "Hide backup details": "Скрыть сведения о копии",
    "File: %s": "Файл: %s",
    "Folder: %s": "Папка: %s",
    "Local time unavailable": "Местное время недоступно",
    "Selected modules": "Выбранные моды",
    "Mod could not be read. Check the ZIP and refresh.": "Не удалось прочитать мод. Проверьте ZIP и обновите список.",
    "Selection could not be validated. Refresh MODS and try again.": "Не удалось проверить выбор. Обновите список модов и повторите попытку.",
    "Missing mod: %s": "Отсутствует мод: %s",
    "Dependency conflict: %s": "Конфликт зависимостей: %s",
    "%s requires %s %s.": "Для %s требуется %s %s.",
    "Mod ID is used by another ZIP: %s": "Идентификатор мода %s уже используется в другом ZIP.",
    "Selected mods could not be loaded.": "Не удалось загрузить выбранные моды.",
    "Two mods use the same resource or script.": "Два мода используют один и тот же ресурс или скрипт.",
    "1 missing": "Не хватает: 1"
  },
  "tr": {
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "Kullanmak istediğin modları seç. Değişiklikler yeniden başlatıldıktan sonra geçerli olur.",
    "Open mods folder": "Mod klasörünü aç",
    "Refresh list": "Listeyi yenile",
    "A mod file changed. Refresh the list and try again.": "Bir mod dosyası değişti. Listeyi yenile ve tekrar dene.",
    "Mods list refreshed.": "Mod listesi yenilendi.",
    "The mods folder is not available.": "Mod klasörü kullanılamıyor.",
    "No modules installed. Place ZIP files in the mods folder.": "Yüklü mod yok. ZIP dosyalarını mod klasörüne yerleştir.",
    "Developed for HOOD: %s": "Geliştirildiği HOOD sürümü: %s",
    "Declared Steam build(s): %s": "Belirtilen Steam derlemeleri: %s",
    "Older than installed (%s)": "Yüklü sürümden eski (%s)",
    "Newer than installed (%s)": "Yüklü sürümden yeni (%s)",
    "Different from installed (%s)": "Yüklü sürümden farklı (%s)",
    "Approval required": "Onay gerekli",
    "Approval required: ": "Onay gerekli: ",
    "Requires: ": "Gerekenler: ",
    "Checking dependencies and package integrity…": "Bağımlılıklar ve paket bütünlüğü denetleniyor…",
    "Active": "Etkin",
    "Inactive": "Devre dışı",
    "Active dependency": "Etkin bağımlılık",
    "Will enable": "Etkinleştirilecek",
    "Will disable": "Devre dışı bırakılacak",
    "%d installed  ·  %d active": "%d yüklü  ·  %d etkin",
    "Selected: %d": "Seçilen: %d",
    "Apply & restart": "Uygula ve yeniden başlat",
    "No description supplied.": "Açıklama eklenmemiş.",
    "Not supplied": "Belirtilmemiş",
    "Authorize mods": "Modlara izin ver",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "Modlar bilgisayarında kod çalıştırabilir. Yalnızca güvendiğin geliştiricilerin modlarını etkinleştir.",
    "Authorize & restart": "İzin ver ve yeniden başlat",
    "The private request could not be written.": "İstek kaydedilemedi.",
    "Cannot apply these changes: ": "Değişiklikler uygulanamadı: ",
    "Cancel": "İptal",
    "Close": "Kapat",
    "Installed mod %s targets HOOD %s (installed game: %s).": "Yüklü %s modu HOOD %s için geliştirilmiştir (yüklü oyun sürümü: %s).",
    "%s and %d more; see MODS.": "%s ve %d mod daha; ayrıntılar MODS menüsünde.",
    "MOD VERSION NOTICE": "MOD SÜRÜMÜ BİLDİRİMİ",
    "CHECK SAVE  /  SLOT %d": "KAYDI DENETLE  /  YUVA %d",
    "Missing modules: ": "Eksik modlar: ",
    "This slot previously contained recorded mod history; the current save has none.": "Bu yuvada daha önce mod geçmişi kayıtlıydı. Şu anki kayıtta bu geçmiş yok.",
    "The mod history in this save could not be read. Its original format will be preserved.": "Bu kaydın mod geçmişi okunamadı. Özgün biçimi korunacak.",
    "Continuing may affect your progress.": "Devam edersen ilerlemen etkilenebilir.",
    "VERIFIED AUTOMATIC BACKUP": "DOĞRULANMIŞ OTOMATİK YEDEK",
    "Slot %d • %s": "Yuva %d • %s",
    "Go back": "Geri dön",
    "Continue": "Devam et",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "Geri yüklemek için HOOD Mod Loader kurulumunda “Backups” bölümünü aç.",
    "Vanilla": "Modsuz",
    "1 mod": "1 mod",
    "%d mods": "%d mod",
    "%d missing": "%d eksik",
    "Version mismatch": "Sürüm farklı",
    "Mod history unknown": "Mod geçmişi bilinmiyor",
    "Missing mods": "Eksik modlar",
    "Continuing may change your save or remove mod-dependent progress.": "Devam etmek kaydı değiştirebilir veya modlara bağlı ilerlemeyi silebilir.",
    "Backup verified": "Yedek doğrulandı",
    "Slot %d": "Kayıt yuvası %d",
    "Reason: %s": "Neden: %s",
    "Missing or inactive mods": "Eksik veya devre dışı modlar",
    "Mod history was removed": "Mod geçmişi kaldırıldı",
    "Unreadable mod history": "Mod geçmişi okunamadı",
    "Automatic safeguard": "Otomatik koruma",
    "Show backup details": "Yedek ayrıntılarını göster",
    "Hide backup details": "Yedek ayrıntılarını gizle",
    "File: %s": "Dosya: %s",
    "Folder: %s": "Klasör: %s",
    "Local time unavailable": "Yerel saat kullanılamıyor",
    "Selected modules": "Seçili modlar",
    "Mod could not be read. Check the ZIP and refresh.": "Mod okunamadı. ZIP dosyasını kontrol edip listeyi yenile.",
    "Selection could not be validated. Refresh MODS and try again.": "Seçim doğrulanamadı. MODS listesini yenileyip yeniden dene.",
    "Missing mod: %s": "Eksik mod: %s",
    "Dependency conflict: %s": "Bağımlılık çakışması: %s",
    "%s requires %s %s.": "%s için %s %s gerekli.",
    "Mod ID is used by another ZIP: %s": "Başka bir ZIP %s mod kimliğini kullanıyor.",
    "Selected mods could not be loaded.": "Seçili modlar yüklenemedi.",
    "Two mods use the same resource or script.": "İki mod aynı kaynağı veya betiği kullanıyor.",
    "1 missing": "1 eksik"
  },
  "zh_CN": {
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "选择要使用的模组。更改将在重启后生效。",
    "Open mods folder": "打开模组文件夹",
    "Refresh list": "刷新列表",
    "A mod file changed. Refresh the list and try again.": "模组文件已更改。请刷新列表后重试。",
    "Mods list refreshed.": "模组列表已刷新。",
    "The mods folder is not available.": "模组文件夹不可用。",
    "No modules installed. Place ZIP files in the mods folder.": "未安装模组。请将 ZIP 文件放入模组文件夹。",
    "Developed for HOOD: %s": "适用的 HOOD 版本：%s",
    "Declared Steam build(s): %s": "声明的 Steam 构建版本：%s",
    "Older than installed (%s)": "早于已安装版本（%s）",
    "Newer than installed (%s)": "晚于已安装版本（%s）",
    "Different from installed (%s)": "与已安装版本不同（%s）",
    "Approval required": "需要授权",
    "Approval required: ": "需要授权：",
    "Requires: ": "需要：",
    "Checking dependencies and package integrity…": "正在检查依赖项和软件包完整性…",
    "Active": "已启用",
    "Inactive": "未启用",
    "Active dependency": "已启用的依赖项",
    "Will enable": "将启用",
    "Will disable": "将停用",
    "%d installed  ·  %d active": "已安装 %d 个  ·  已启用 %d 个",
    "Selected: %d": "已选 %d 个",
    "Apply & restart": "应用并重启",
    "No description supplied.": "未提供描述。",
    "Not supplied": "未注明",
    "Authorize mods": "授权模组",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "模组可以在你的电脑上运行代码。请只启用你信任的开发者制作的模组。",
    "Authorize & restart": "授权并重启",
    "The private request could not be written.": "无法保存请求。",
    "Cannot apply these changes: ": "无法应用更改：",
    "Cancel": "取消",
    "Close": "关闭",
    "Installed mod %s targets HOOD %s (installed game: %s).": "已安装的模组 %s 适用于 HOOD %s（已安装游戏版本：%s）。",
    "%s and %d more; see MODS.": "%s，另有 %d 个；请查看 MODS。",
    "MOD VERSION NOTICE": "模组版本提示",
    "CHECK SAVE  /  SLOT %d": "检查存档  /  栏位 %d",
    "Missing modules: ": "缺少模组：",
    "This slot previously contained recorded mod history; the current save has none.": "此栏位以前有模组使用记录，当前存档中没有该记录。",
    "The mod history in this save could not be read. Its original format will be preserved.": "无法读取此存档的模组记录。将保留其原始格式。",
    "Continuing may affect your progress.": "继续可能影响你的游戏进度。",
    "VERIFIED AUTOMATIC BACKUP": "已验证的自动备份",
    "Slot %d • %s": "栏位 %d • %s",
    "Go back": "返回",
    "Continue": "继续",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "如需恢复，请在 HOOD Mod Loader 安装程序中打开“Backups”。",
    "Vanilla": "无模组",
    "1 mod": "1 个模组",
    "%d mods": "%d 个模组",
    "%d missing": "缺少 %d 个",
    "Version mismatch": "版本不匹配",
    "Mod history unknown": "模组历史未知",
    "Missing mods": "缺少的模组",
    "Continuing may change your save or remove mod-dependent progress.": "继续可能更改存档，或丢失依赖模组的进度。",
    "Backup verified": "备份已验证",
    "Slot %d": "存档栏位 %d",
    "Reason: %s": "原因：%s",
    "Missing or inactive mods": "模组缺少或未启用",
    "Mod history was removed": "模组历史已移除",
    "Unreadable mod history": "无法读取模组历史",
    "Automatic safeguard": "自动保护",
    "Show backup details": "显示备份详情",
    "Hide backup details": "隐藏备份详情",
    "File: %s": "文件：%s",
    "Folder: %s": "文件夹：%s",
    "Local time unavailable": "无法获取本地时间",
    "Selected modules": "所选模组",
    "Mod could not be read. Check the ZIP and refresh.": "无法读取模组。请检查 ZIP 文件并刷新列表。",
    "Selection could not be validated. Refresh MODS and try again.": "无法验证所选模组。请刷新模组列表并重试。",
    "Missing mod: %s": "缺少的模组：%s",
    "Dependency conflict: %s": "依赖冲突：%s",
    "%s requires %s %s.": "%s 需要 %s %s。",
    "Mod ID is used by another ZIP: %s": "另一个 ZIP 正在使用模组 ID %s。",
    "Selected mods could not be loaded.": "无法加载所选模组。",
    "Two mods use the same resource or script.": "两个模组使用了相同的资源或脚本。",
    "1 missing": "缺少 1 个"
  },
  "zh_TW": {
    "MODS": "MODS",
    "Choose the mods you want to run. Changes take effect after restart.": "選擇要使用的模組。變更將在重新啟動後生效。",
    "Open mods folder": "開啟模組資料夾",
    "Refresh list": "重新整理清單",
    "A mod file changed. Refresh the list and try again.": "模組檔案已變更。請重新整理清單後再試一次。",
    "Mods list refreshed.": "模組清單已重新整理。",
    "The mods folder is not available.": "模組資料夾無法使用。",
    "No modules installed. Place ZIP files in the mods folder.": "尚未安裝模組。請將 ZIP 檔案放入模組資料夾。",
    "Developed for HOOD: %s": "適用的 HOOD 版本：%s",
    "Declared Steam build(s): %s": "宣告的 Steam 組建版本：%s",
    "Older than installed (%s)": "早於已安裝版本（%s）",
    "Newer than installed (%s)": "晚於已安裝版本（%s）",
    "Different from installed (%s)": "與已安裝版本不同（%s）",
    "Approval required": "需要授權",
    "Approval required: ": "需要授權：",
    "Requires: ": "需要：",
    "Checking dependencies and package integrity…": "正在檢查相依性及套件完整性…",
    "Active": "已啟用",
    "Inactive": "未啟用",
    "Active dependency": "已啟用的相依項目",
    "Will enable": "將啟用",
    "Will disable": "將停用",
    "%d installed  ·  %d active": "已安裝 %d 個  ·  已啟用 %d 個",
    "Selected: %d": "已選取 %d 個",
    "Apply & restart": "套用並重新啟動",
    "No description supplied.": "未提供說明。",
    "Not supplied": "未註明",
    "Authorize mods": "授權模組",
    "Mods can run code on your computer. Only enable mods from developers you trust.": "模組可以在你的電腦上執行程式碼。請只啟用你信任的開發者所製作的模組。",
    "Authorize & restart": "授權並重新啟動",
    "The private request could not be written.": "無法儲存要求。",
    "Cannot apply these changes: ": "無法套用變更：",
    "Cancel": "取消",
    "Close": "關閉",
    "Installed mod %s targets HOOD %s (installed game: %s).": "已安裝的模組 %s 適用於 HOOD %s（已安裝遊戲版本：%s）。",
    "%s and %d more; see MODS.": "%s，另有 %d 個；請查看 MODS。",
    "MOD VERSION NOTICE": "模組版本提示",
    "CHECK SAVE  /  SLOT %d": "檢查存檔  /  欄位 %d",
    "Missing modules: ": "缺少模組：",
    "This slot previously contained recorded mod history; the current save has none.": "這個欄位以前有模組使用記錄，目前的存檔沒有該記錄。",
    "The mod history in this save could not be read. Its original format will be preserved.": "無法讀取此存檔的模組記錄。將保留原始格式。",
    "Continuing may affect your progress.": "繼續可能影響你的遊戲進度。",
    "VERIFIED AUTOMATIC BACKUP": "已驗證的自動備份",
    "Slot %d • %s": "欄位 %d • %s",
    "Go back": "返回",
    "Continue": "繼續",
    "To restore it, open Backups in HOOD Mod Loader Setup.": "如要還原，請在 HOOD Mod Loader 安裝程式中開啟「Backups」。",
    "Vanilla": "無模組",
    "1 mod": "1 個模組",
    "%d mods": "%d 個模組",
    "%d missing": "缺少 %d 個",
    "Version mismatch": "版本不符",
    "Mod history unknown": "模組歷程未知",
    "Missing mods": "缺少的模組",
    "Continuing may change your save or remove mod-dependent progress.": "繼續可能變更存檔，或失去依賴模組的進度。",
    "Backup verified": "已驗證備份",
    "Slot %d": "存檔欄位 %d",
    "Reason: %s": "原因：%s",
    "Missing or inactive mods": "模組缺少或未啟用",
    "Mod history was removed": "模組歷程已移除",
    "Unreadable mod history": "無法讀取模組歷程",
    "Automatic safeguard": "自動保護",
    "Show backup details": "顯示備份詳細資料",
    "Hide backup details": "隱藏備份詳細資料",
    "File: %s": "檔案：%s",
    "Folder: %s": "資料夾：%s",
    "Local time unavailable": "無法取得本地時間",
    "Selected modules": "所選模組",
    "Mod could not be read. Check the ZIP and refresh.": "無法讀取模組。請檢查 ZIP 檔案並重新整理清單。",
    "Selection could not be validated. Refresh MODS and try again.": "無法驗證所選模組。請重新整理模組清單並重試。",
    "Missing mod: %s": "缺少的模組：%s",
    "Dependency conflict: %s": "相依性衝突：%s",
    "%s requires %s %s.": "%s 需要 %s %s。",
    "Mod ID is used by another ZIP: %s": "另一個 ZIP 正在使用模組 ID %s。",
    "Selected mods could not be loaded.": "無法載入所選模組。",
    "Two mods use the same resource or script.": "兩個模組使用了相同的資源或指令碼。",
    "1 missing": "缺少 1 個"
  }
}
"""
var ui_locale_catalog: Dictionary = {}

func normalized_ui_locale(locale: String) -> String:
	var parts := locale.to_lower().replace("-", "_").split("_", false)
	if parts.is_empty():
		return ""
	var language := parts[0]
	if language == "zh":
		if parts.has("hant") or parts.has("tw") or parts.has("hk") or parts.has("mo"):
			return "zh_TW"
		return "zh_CN"
	if language == "pt":
		return "pt_BR"
	return language

func ui_text(value: String) -> String:
	var locale := normalized_ui_locale(TranslationServer.get_locale())
	if locale.is_empty() or locale == "en":
		return value
	if ui_locale_catalog.is_empty():
		var parsed: Variant = JSON.parse_string(UI_LOCALE_JSON)
		if not parsed is Dictionary:
			return value
		ui_locale_catalog = parsed
	var table: Dictionary = ui_locale_catalog.get(locale, {})
	return str(table.get(value, value))

var accepted_slots:Dictionary={}
var warning_layer:CanvasLayer
var version_notice_layer:CanvasLayer
var noticed_slot_versions:Dictionary={}

func slot_display_state(slot:int) -> Dictionary:
	var session:=OS.get_environment("HOOD_SLOT_SESSION")
	if session.is_empty():return {}
	var case_path:=OS.get_environment("HOOD_LOADER_CASE")
	var receipt:Variant=JSON.parse_string(FileAccess.get_file_as_string(case_path.path_join("slot-session.json")))
	if not receipt is Dictionary or receipt.get("id")!=session:return {}
	var native_path:=OS.get_environment("HOOD_NATIVE_SLOTS").path_join("slot_%d.json"%slot)
	if not FileAccess.file_exists(native_path):return {}
	var current:=FileAccess.get_sha256(native_path)
	if current.length()!=64:return {}
	var key:=str(slot)
	if receipt.get("original",{}).get(key)==current:
		return receipt.get("risk",{}).get(key,{}).get("display",{})
	var latest_path:=case_path.path_join("slot-display-%d.json"%slot)
	if not FileAccess.file_exists(latest_path):return {}
	var latest:Variant=JSON.parse_string(FileAccess.get_file_as_string(latest_path))
	if latest is Dictionary and latest.get("session")==session and latest.get("slot")==slot and latest.get("sha")==current:
		return latest.get("display",{})
	return {}

func decorate_slot_tile(tile:Control,slot:int) -> void:
	if not active:return
	var info:=slot_display_state(slot)
	var count:Variant=info.get("count")
	var body:=ui_text("Mod history unknown")
	var ui_theme=load("res://scripts/ui/ui_theme.gd")
	var ink:Color=ui_theme.TEXT_DIM
	if count!=null:
		if int(count)==0:body=ui_text("Vanilla")
		elif int(count)==1:body=ui_text("1 mod")
		else:body=ui_text("%d mods")%int(count)
		var missing:=int(info.get("missing",0))
		if missing>0:
			body+=" · "+(ui_text("1 missing") if missing==1 else ui_text("%d missing")%missing)
			ink=ui_theme.ERROR.lightened(0.20)
	var different:=bool(info.get("different",false))
	var indicators:=VBoxContainer.new()
	indicators.name="HoodModStatus"
	indicators.mouse_filter=Control.MOUSE_FILTER_IGNORE
	indicators.add_theme_constant_override("separation",0)
	tile.add_child(indicators)
	indicators.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	indicators.offset_left=10
	indicators.offset_right=-10
	indicators.offset_top=-57 if different else -41
	indicators.offset_bottom=-24
	var font:Font=ui_theme.font_body()
	add_slot_indicator(indicators,body,font,ink)
	if different:add_slot_indicator(indicators,ui_text("Version mismatch"),font,ui_theme.WARN.lightened(0.14))
	# HubTile paints its own summary; reserve one or two additional text rows
	# here rather than changing its script or applying offsets to all stock tiles.
	var fit:=func() -> void:
		if tile.size.y<1:return
		var fs:=clampi(int(tile.size.x*0.085),20,40)
		var hs:=clampi(int(fs*0.42),12,16)
		var u:=clampf(minf(tile.size.x,tile.size.y)*0.13,30,78)
		var summary_height:=u*1.6+36.0+fs+hs+2.0*font.get_height(hs)
		var room:=tile.size.y+indicators.offset_top-5.0-summary_height
		tile.set("plate_y",clampf(room/tile.size.y,0.29,0.56))
		tile.queue_redraw()
	tile.resized.connect(fit)
	fit.call_deferred()

func add_slot_indicator(parent:Control,value:String,font:Font,ink:Color) -> void:
	var item:=slot_label(parent,value)
	item.mouse_filter=Control.MOUSE_FILTER_IGNORE
	item.horizontal_alignment=HORIZONTAL_ALIGNMENT_CENTER
	item.autowrap_mode=TextServer.AUTOWRAP_OFF
	item.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
	item.add_theme_font_override("font",font)
	item.add_theme_font_size_override("font_size",14)
	item.add_theme_color_override("font_color",ink)

func remember_coop_slot(slot: int, actual: String) -> void:
	if not active or OS.get_environment("HOOD_LOADER_INSTALL_MODE") != "steam-permanent":
		return
	coop_slot = {"slot": slot, "sha256": actual}
	coop_slot_generation += 1
	var generation := coop_slot_generation
	# Native slot selection emits slot_chosen synchronously. A solo, failed or
	# cancelled selection cannot leave approval for another attempt.
	var clear_approval := func() -> void:
		if generation == coop_slot_generation:
			coop_slot.clear()
	get_tree().process_frame.connect(clear_approval, CONNECT_ONE_SHOT)

func take_coop_slot() -> Dictionary:
	var proof := coop_slot
	coop_slot = {}
	return proof

func authorize_slot(slot:int,retry:Callable) -> bool:
	if OS.get_environment("HOOD_SLOT_SESSION")=="":return true
	var receipt:Variant=JSON.parse_string(FileAccess.get_file_as_string(OS.get_environment("HOOD_LOADER_CASE")+"/slot-session.json"))
	if not receipt is Dictionary or receipt.get("id")!=OS.get_environment("HOOD_SLOT_SESSION"):
		refuse("Unverified slot backup session")
		return false
	var risk:Dictionary=receipt.risk.get(str(slot),{})
	preserve_header_slots[slot]=risk.get("header_status","") in ["protected","unreadable"]
	var file_path:=OS.get_environment("HOOD_NATIVE_SLOTS").path_join("slot_%d.json"%slot)
	var actual:=FileAccess.get_sha256(file_path) if FileAccess.file_exists(file_path) else ""
	var baseline:Variant=receipt.original.get(str(slot))
	var proof_path:=OS.get_environment("HOOD_LOADER_CASE")+"/slot-write-%d.json"%slot
	if FileAccess.file_exists(proof_path):
		var proof:Variant=JSON.parse_string(FileAccess.get_file_as_string(proof_path))
		if proof is Dictionary and proof.get("session")==receipt.id and proof.get("slot")==slot and proof.get("sha")==actual:
			remember_coop_slot(slot, actual)
			return true
	if actual!=(str(baseline) if baseline!=null else ""):
		refuse("Slot changed outside this launch; reopen to refresh backups")
		return false
	var version_notes:Array=risk.get("version_warnings",[])
	var missing:Array=risk.get("missing",[])
	var requires_warning:bool=not missing.is_empty() or risk.get("unknown",false)
	if risk.get("backup")!=null or requires_warning or risk.get("first",false):
		if not slot_backup_verified(receipt,risk,slot,actual):
			refuse("A required slot backup was not verified")
			return false
	if accepted_slots.get(slot,null)==actual:
		accepted_slots.erase(slot)
		remember_coop_slot(slot, actual)
		return true
	if is_instance_valid(warning_layer):return false
	if not requires_warning:
		if not version_notes.is_empty() and noticed_slot_versions.get(slot)!=actual:
			noticed_slot_versions[slot]=actual
			show_slot_version_notice(slot,version_notes)
		remember_coop_slot(slot, actual)
		return true
	show_slot_warning(slot,risk,actual,retry)
	return false

func normalized_backup_path(value:String) -> String:
	return value.replace("\\","/").simplify_path().to_lower()

func slot_backup_verified(receipt:Dictionary,risk:Dictionary,slot:int,actual:String) -> bool:
	var info:Variant=risk.get("backup_info")
	var key:Variant=risk.get("backup")
	if not info is Dictionary or not key is String or not RegEx.create_from_string("^[a-f0-9]{32}$").search(key):
		return false
	if info.get("id")!=key or info.get("slot")!=slot or info.get("sha")!=actual or actual.length()!=64:
		return false
	var case_path:=OS.get_environment("HOOD_LOADER_CASE").replace("\\","/")
	var native_root:=case_path.get_base_dir().get_base_dir()
	var vault:=native_root.path_join("shared-slots")
	var nonce:Variant=receipt.get("nonce")
	if nonce!=null:
		if not nonce is String or not RegEx.create_from_string("^[a-z0-9][a-z0-9-]{7,55}$").search(nonce):return false
		vault=native_root.path_join("qa-shared").path_join(nonce)
	var location:=vault.path_join("blobs")
	var filename:=actual+".bin"
	var payload:=location.path_join(filename)
	var record_path:=vault.path_join("backups").path_join(key+".json")
	if info.get("filename")!=filename or normalized_backup_path(str(info.get("location","")))!=normalized_backup_path(location) or normalized_backup_path(str(info.get("path","")))!=normalized_backup_path(payload) or normalized_backup_path(str(info.get("record_path","")))!=normalized_backup_path(record_path):
		return false
	if not FileAccess.file_exists(record_path) or not FileAccess.file_exists(payload):return false
	var record:Variant=JSON.parse_string(FileAccess.get_file_as_string(record_path))
	return record is Dictionary and record.get("slot")==slot and record.get("sha")==actual and record.get("reason")==info.get("reason") and record.get("utc")==info.get("utc") and FileAccess.get_sha256(payload)==actual

func slot_click() -> void:
	var audio:=get_node_or_null("/root/Sfx")
	if audio and audio.has_method("play_ui"):
		audio.call("play_ui",&"ui_menu_click",-12.0)

func slot_label(parent:Control, value:String) -> Label:
	var item:=Label.new()
	item.auto_translate_mode=Node.AUTO_TRANSLATE_MODE_DISABLED
	item.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
	item.text=value
	parent.add_child(item)
	return item

func slot_version_text(notes:Array,max_rows:int=128) -> String:
	var lines:=PackedStringArray()
	for i in range(mini(notes.size(),max_rows)):
		var item:Dictionary=notes[i]
		lines.append(ui_text("Installed mod %s targets HOOD %s (installed game: %s).")%[item.name,item.declared,item.installed])
	var message:="\n".join(lines)
	if notes.size()>max_rows:
		return ui_text("%s and %d more; see MODS.")%[message,notes.size()-max_rows]
	return message

func show_slot_version_notice(slot:int,notes:Array) -> void:
	if is_instance_valid(version_notice_layer):version_notice_layer.queue_free()
	var layer:=CanvasLayer.new()
	version_notice_layer=layer
	layer.name="HoodSlotVersionAdvisory"
	layer.layer=124
	add_child(layer)
	var pad:=MarginContainer.new()
	pad.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	pad.mouse_filter=Control.MOUSE_FILTER_IGNORE
	pad.add_theme_constant_override("margin_right",20)
	pad.add_theme_constant_override("margin_top",20)
	layer.add_child(pad)
	var panel:=PanelContainer.new()
	panel.mouse_filter=Control.MOUSE_FILTER_IGNORE
	panel.size_flags_horizontal=Control.SIZE_SHRINK_END
	panel.size_flags_vertical=Control.SIZE_SHRINK_BEGIN
	var ui_theme=load("res://scripts/ui/ui_theme_legacy.gd")
	panel.theme=ui_theme.get_theme()
	pad.add_child(panel)
	var box:=VBoxContainer.new()
	box.mouse_filter=Control.MOUSE_FILTER_IGNORE
	box.custom_minimum_size.x=minf(470,maxf(200,get_viewport().get_visible_rect().size.x-70))
	panel.add_child(box)
	var title:=slot_label(box,ui_text("MOD VERSION NOTICE"))
	var message:=slot_label(box,slot_version_text(notes,3))
	title.mouse_filter=Control.MOUSE_FILTER_IGNORE
	message.mouse_filter=Control.MOUSE_FILTER_IGNORE
	ui_theme.apply_label(title,true)
	ui_theme.apply_tree(panel)
	message.add_theme_color_override("font_color",Color(0.98,0.40,0.41))
	get_tree().create_timer(7.0).timeout.connect(func() -> void:
		if is_instance_valid(layer):layer.queue_free())
	print("[HoodLoader] SLOT VERSION ADVISORY ",slot)

func show_slot_warning(slot:int,risk:Dictionary,actual:String,retry:Callable) -> void:
	var info:Dictionary=risk.backup_info
	var layer:=CanvasLayer.new()
	warning_layer=layer
	layer.name="HoodSlotWarning"
	layer.layer=125
	add_child(layer)
	var dim:=ColorRect.new()
	dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	dim.color=Color(0,0,0,0.78)
	layer.add_child(dim)
	var center:=CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	center.mouse_filter=Control.MOUSE_FILTER_IGNORE
	dim.add_child(center)
	var container:=PanelContainer.new()
	container.name="SaveWarningPanel"
	var ui_theme=load("res://scripts/ui/ui_theme_legacy.gd")
	container.theme=ui_theme.get_theme()
	center.add_child(container)
	var box:=VBoxContainer.new()
	var viewport_size:=get_viewport().get_visible_rect().size
	box.custom_minimum_size.x=clampf(viewport_size.x-58,220,510)
	box.add_theme_constant_override("separation",8)
	container.add_child(box)
	var title:=slot_label(box,ui_text("CHECK SAVE  /  SLOT %d")%slot)
	title.name="SaveWarningTitle"
	ui_theme.apply_label(title,true)
	var scroll:=ScrollContainer.new()
	scroll.name="SaveWarningScroll"
	scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
	scroll.follow_focus=true
	box.add_child(scroll)
	var body:=VBoxContainer.new()
	body.size_flags_horizontal=Control.SIZE_EXPAND_FILL
	body.add_theme_constant_override("separation",5)
	scroll.add_child(body)
	var missing_label:Label
	if not risk.missing.is_empty():
		missing_label=slot_label(body,ui_text("Missing mods")+": "+", ".join(risk.get("names",risk.missing)))
		missing_label.name="MissingMods"
	if risk.get("history_lost",false):
		slot_label(body,ui_text("This slot previously contained recorded mod history; the current save has none."))
	elif risk.unknown:
		slot_label(body,ui_text("The mod history in this save could not be read. Its original format will be preserved."))
	var version_text:=slot_version_text(risk.get("version_warnings",[]),3)
	var versions:Label
	if not version_text.is_empty():versions=slot_label(body,version_text)
	slot_label(body,ui_text("Continuing may change your save or remove mod-dependent progress."))
	body.add_child(HSeparator.new())
	var backup_title:=slot_label(body,ui_text("Backup verified"))
	backup_title.name="BackupVerified"
	var stamp:=str(info.get("local_time",""))
	var backup_date:=slot_label(body,(ui_text("Slot %d")%slot)+" · "+(ui_text("Local time unavailable") if stamp.is_empty() else stamp))
	backup_date.name="BackupLocalTime"
	var reason:=slot_label(body,ui_text("Reason: %s")%backup_reason(str(info.reason)))
	reason.name="BackupReason"
	slot_label(body,ui_text("To restore it, open Backups in HOOD Mod Loader Setup."))
	var disclosure:=Button.new()
	disclosure.name="ToggleBackupDetails"
	disclosure.auto_translate_mode=Node.AUTO_TRANSLATE_MODE_DISABLED
	disclosure.text=ui_text("Show backup details")
	disclosure.size_flags_horizontal=Control.SIZE_SHRINK_BEGIN
	body.add_child(disclosure)
	var details:=VBoxContainer.new()
	details.name="BackupDetails"
	details.add_theme_constant_override("separation",3)
	body.add_child(details)
	var backup_name:=slot_label(details,ui_text("File: %s")%str(info.filename))
	var backup_location:=slot_label(details,ui_text("Folder: %s")%str(info.location))
	backup_name.autowrap_mode=TextServer.AUTOWRAP_ARBITRARY
	backup_location.autowrap_mode=TextServer.AUTOWRAP_ARBITRARY
	details.hide()
	var buttons:=HFlowContainer.new()
	buttons.alignment=FlowContainer.ALIGNMENT_END
	buttons.add_theme_constant_override("h_separation",10)
	box.add_child(buttons)
	var cancel:=Button.new()
	cancel.name="CancelSlot"
	cancel.auto_translate_mode=Node.AUTO_TRANSLATE_MODE_DISABLED
	cancel.text=ui_text("Go back")
	cancel.pressed.connect(func() -> void:
		slot_click()
		layer.queue_free()
		print("[HoodLoader] SLOT CANCEL ",slot))
	buttons.add_child(cancel)
	var yes:=Button.new()
	yes.name="ContinueSlot"
	yes.auto_translate_mode=Node.AUTO_TRANSLATE_MODE_DISABLED
	yes.text=ui_text("Continue")
	yes.pressed.connect(func() -> void:
		slot_click()
		accepted_slots[slot]=actual
		# Release the input shield before native retry; authorize_slot re-verifies the backup.
		layer.hide()
		layer.queue_free()
		print("[HoodLoader] SLOT CONTINUE ",slot)
		retry.call_deferred())
	buttons.add_child(yes)
	ui_theme.apply_tree(container)
	if missing_label:missing_label.add_theme_color_override("font_color",ui_theme.ERROR.lightened(0.24))
	if versions:versions.add_theme_color_override("font_color",ui_theme.WARN.lightened(0.18))
	backup_title.add_theme_color_override("font_color",ui_theme.GOOD.lightened(0.18))
	for item:Label in [backup_date,reason,backup_name,backup_location]:
		item.add_theme_color_override("font_color",ui_theme.TEXT_DIM)
	var fit:=func() -> void:
		if not is_instance_valid(container):return
		var screen:=get_viewport().get_visible_rect().size
		box.custom_minimum_size.x=clampf(screen.x-58,220,510)
		scroll.custom_minimum_size.y=clampf(ceilf(body.get_combined_minimum_size().y),1,maxf(80,screen.y-155))
		container.reset_size()
	body.minimum_size_changed.connect(func() -> void:fit.call_deferred())
	var viewport:=container.get_viewport()
	viewport.size_changed.connect(fit)
	layer.tree_exiting.connect(func() -> void:
		if viewport.size_changed.is_connected(fit):viewport.size_changed.disconnect(fit))
	disclosure.pressed.connect(func() -> void:
		slot_click()
		details.visible=not details.visible
		disclosure.text=ui_text("Hide backup details" if details.visible else "Show backup details")
		fit.call_deferred()
		if details.visible:scroll.ensure_control_visible.call_deferred(backup_location))
	fit.call_deferred()
	cancel.grab_focus()
	print("[HoodLoader] SLOT WARNING ",slot," missing=",risk.missing," history_lost=",risk.get("history_lost",false))
	call_deferred("capture_qa","native-slot-warning")

func backup_reason(reason:String) -> String:
	match reason:
		"missing-modules":return ui_text("Missing or inactive mods")
		"lost-module-history":return ui_text("Mod history was removed")
		"unknown-provenance":return ui_text("Unreadable mod history")
		_:return ui_text("Automatic safeguard")


func capture_qa(name:String) -> void:
	if OS.get_environment("HOOD_QA_RENDER")!="1" or DisplayServer.get_name()=="headless":return
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(OS.get_environment("HOOD_LOADER_CASE")+"/"+name+".png")

func check_main_menu() -> void:
	# No native class or autoload reference in the early, pre-pack GDScript compilation unit.
	if not active:return
	var probe=load("res://hood_loader/visual_probe.gd").new()
	add_child(probe)
	probe.call_deferred("run")

# A conflicting/future namespace is not ours to destroy. Godot JSON numbers are floats.
func can_replace_save_header(h:Variant,slot:int) -> bool:
	if preserve_header_slots.get(slot,false):return false
	if typeof(h)!=TYPE_DICTIONARY or h.size()!=3 or h.get("format")!="hood-modular.slot" or not (typeof(h.get("schema")) in [TYPE_INT,TYPE_FLOAT]) or h.get("schema")!=1 or typeof(h.get("modules"))!=TYPE_ARRAY or h.modules.size()>128:return false
	var ids:Dictionary={}
	var rid:=RegEx.create_from_string("^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
	var ver:=RegEx.create_from_string("^(0|[1-9][0-9]*)[.](0|[1-9][0-9]*)[.](0|[1-9][0-9]*)$")
	for row in h.modules:
		if typeof(row)!=TYPE_DICTIONARY or row.size()!=2 or typeof(row.get("module_id"))!=TYPE_STRING or typeof(row.get("version"))!=TYPE_STRING:return false
		if row.module_id.length()>48 or row.version.length()>48 or row.module_id.strip_edges()!=row.module_id or row.version.strip_edges()!=row.version or not rid.search(row.module_id) or not ver.search(row.version) or ids.has(row.module_id):return false
		ids[row.module_id]=true
	return true
