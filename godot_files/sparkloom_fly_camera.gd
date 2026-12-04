extends Camera3D
## Sparkloom · cámara libre para la escena de prueba.
## Ratón: mirar · WASD: moverse · Q/E: bajar/subir · Shift: rápido · P: post-proceso PSX on/off · Esc: soltar ratón

@export var speed := 6.0
@export var sensitivity := 0.003
var _yaw := 0.0
var _pitch := 0.0

func _ready() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	_yaw = rotation.y
	_pitch = rotation.x

func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		_yaw -= e.relative.x * sensitivity
		_pitch = clamp(_pitch - e.relative.y * sensitivity, -1.5, 1.5)
		rotation = Vector3(_pitch, _yaw, 0.0)
	elif e is InputEventKey and e.pressed and not e.echo:
		if e.keycode == KEY_ESCAPE:
			Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED else Input.MOUSE_MODE_CAPTURED
		elif e.keycode == KEY_P:
			var post := get_node_or_null("../PSX")
			if post:
				post.visible = not post.visible
	elif e is InputEventMouseButton and e.pressed:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED

func _process(dt: float) -> void:
	var d := Vector3.ZERO
	if Input.is_key_pressed(KEY_W): d -= transform.basis.z
	if Input.is_key_pressed(KEY_S): d += transform.basis.z
	if Input.is_key_pressed(KEY_A): d -= transform.basis.x
	if Input.is_key_pressed(KEY_D): d += transform.basis.x
	if Input.is_key_pressed(KEY_E): d += Vector3.UP
	if Input.is_key_pressed(KEY_Q): d -= Vector3.UP
	if d != Vector3.ZERO:
		var s := speed * (3.0 if Input.is_key_pressed(KEY_SHIFT) else 1.0)
		position += d.normalized() * s * dt
