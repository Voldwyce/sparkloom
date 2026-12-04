extends Node
## Sparkloom · "juice": sacudida de cámara, pausa al golpear, destello, aplastar y estirar, números flotantes.
## Añádelo como autoload con el nombre Juice (Proyecto > Configuración > Autoload) y úsalo así:
##   Juice.shake(8.0, 0.25)                 # sacude la cámara activa (2D o 3D)
##   Juice.hitstop(0.06)                    # congela el juego un instante al golpear
##   Juice.flash($Sprite2D, Color.WHITE)    # destello de daño
##   Juice.squash($Sprite2D)                # aplastar y estirar (saltos, aterrizajes)
##   Juice.popup_text("-12", global_position, Color.RED)
##   Juice.burst(preload("res://.../explosion.tscn"), global_position)

var _trauma := 0.0
var _shake_strength := 0.0
var _noise := FastNoiseLite.new()
var _t := 0.0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_noise.frequency = 2.0


func shake(strength: float = 6.0, duration: float = 0.2) -> void:
	_shake_strength = max(_shake_strength, strength)
	_trauma = max(_trauma, duration)


func hitstop(duration: float = 0.05, time_scale: float = 0.05) -> void:
	Engine.time_scale = time_scale
	await get_tree().create_timer(duration, true, false, true).timeout
	Engine.time_scale = 1.0


func flash(node: CanvasItem, color: Color = Color.WHITE, duration: float = 0.1) -> void:
	if node == null:
		return
	var original := node.modulate
	node.modulate = color * 2.0
	var tw := create_tween()
	tw.tween_property(node, "modulate", original, duration)


func squash(node: Node, amount: float = 0.25, duration: float = 0.18) -> void:
	if node == null or not ("scale" in node):
		return
	var base = node.scale
	var tw := create_tween().set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	if base is Vector2:
		node.scale = base * Vector2(1.0 + amount, 1.0 - amount)
	else:
		node.scale = base * Vector3(1.0 + amount, 1.0 - amount, 1.0 + amount)
	tw.tween_property(node, "scale", base, duration)


func popup_text(text: String, at: Vector2, color: Color = Color.WHITE, parent: Node = null) -> void:
	var label := Label.new()
	label.text = text
	label.modulate = color
	label.position = at
	label.z_index = 100
	(parent if parent else get_tree().current_scene).add_child(label)
	var tw := create_tween().set_parallel(true)
	tw.tween_property(label, "position", at + Vector2(0, -24), 0.6).set_ease(Tween.EASE_OUT)
	tw.tween_property(label, "modulate:a", 0.0, 0.6).set_delay(0.2)
	tw.chain().tween_callback(label.queue_free)


func burst(scene: PackedScene, at, parent: Node = null) -> Node:
	var fx := scene.instantiate()
	(parent if parent else get_tree().current_scene).add_child(fx)
	if "global_position" in fx:
		fx.global_position = at
	if fx is GPUParticles2D or fx is GPUParticles3D or fx is CPUParticles2D:
		fx.emitting = true
		fx.finished.connect(fx.queue_free)
	elif fx is AnimatedSprite2D:
		fx.play()
		fx.animation_finished.connect(fx.queue_free)
	return fx


func _process(delta: float) -> void:
	if _trauma <= 0.0:
		return
	_t += delta * 60.0
	_trauma -= delta
	var k := _shake_strength * clamp(_trauma * 5.0, 0.0, 1.0)
	var off := Vector2(_noise.get_noise_2d(_t, 0.0), _noise.get_noise_2d(0.0, _t)) * k
	var cam2 := get_viewport().get_camera_2d()
	if cam2:
		cam2.offset = off if _trauma > 0.0 else Vector2.ZERO
	var cam3 := get_viewport().get_camera_3d()
	if cam3:
		cam3.h_offset = off.x * 0.01
		cam3.v_offset = off.y * 0.01
	if _trauma <= 0.0:
		_shake_strength = 0.0
		if cam2:
			cam2.offset = Vector2.ZERO
		if cam3:
			cam3.h_offset = 0.0
			cam3.v_offset = 0.0
