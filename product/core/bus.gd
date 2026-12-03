extends Node
var listeners: Dictionary = {}
var instances: Dictionary = {}
var base: Dictionary = {}
func configure(hooks: Array, context: Dictionary) -> bool:
	base=context.duplicate(true)
	for h: Dictionary in hooks:
		var p: String="res://"+str(h.script)
		if not instances.has(p):
			var script := load(p) as GDScript
			if not script or not script.can_instantiate() or not ClassDB.is_parent_class(script.get_instance_base_type(), "Node"):
				return false
			var instance: Node=script.new()
			instances[p]=instance
			add_child(instance)
		var obj: Node=instances[p]
		if not obj.has_method(h.method):
			return false
		if not listeners.has(h.event): listeners[h.event]=[]
		listeners[h.event].append(Callable(obj,h.method))
	return true
func dispatch(event: String, extra: Dictionary) -> void:
	var payload:=base.duplicate(true)
	payload.merge(extra,true)
	payload["event"]=event
	for fn: Callable in listeners.get(event,[]):
		fn.call(payload.duplicate(true))
