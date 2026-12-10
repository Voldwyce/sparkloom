@tool
class_name SparkloomSombras2D
extends CanvasGroup
## Sombras por silueta para juegos 2D (vista cenital o 3/4): cada sprite de `objetivos` proyecta su propia silueta,
## del fotograma que esté mostrando, aplastada e inclinada según la hora del día.
## - Ponlo una vez en el mundo, por debajo de los sprites (z_index -1 respecto a ellos, encima del suelo).
## - Las sombras se juntan en el grupo: donde se solapan no se oscurecen el doble, y nunca tapan a otro sprite.
## - Vale para Sprite2D y AnimatedSprite2D (sigue el fotograma, la animación y el volteo).
## - La hora: `hora` (0–24) o `poner_hora(h)`; de noche no hay sombra de sol.
## Idea de SDV-Radiance (MIT) estudiada en el vault; código propio de Sparkloom.

@export_range(0.0, 24.0, 0.1) var hora := 15.0
@export var objetivos: Array[NodePath] = []
@export var color := Color(0.06, 0.07, 0.13)
@export_range(0.0, 1.0) var opacidad := 0.45
@export var amanecer := 6.0
@export var anochecer := 19.5
@export var inclinacion_max := 1.3   ## cuánto se tumba la sombra hacia un lado al amanecer y al anochecer
@export var largo_mediodia := 0.35   ## alto de la sombra respecto al sprite cuando el sol está arriba
@export var largo_ocaso := 1.1
@export var pies := 0.0              ## píxeles transparentes bajo los pies, si el sprite los trae

var _siluetas := {}   # nodo objetivo -> Sprite2D con su silueta
var _material: ShaderMaterial


func _ready() -> void:
	z_index = -1
	_material = ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = """shader_type canvas_item;
uniform vec4 tono : source_color;
void fragment() {
	// silueta opaca (el grupo pone la transparencia): así dos sombras juntas no se oscurecen el doble
	COLOR = vec4(tono.rgb, step(0.5, texture(TEXTURE, UV).a));
}"""
	_material.shader = sh
	for ruta in objetivos:
		var n := get_node_or_null(ruta)
		if n:
			agregar(n)


## Añade un sprite (Sprite2D o AnimatedSprite2D) que proyecte sombra.
func agregar(nodo: Node2D) -> void:
	if _siluetas.has(nodo) or not (nodo is Sprite2D or nodo is AnimatedSprite2D):
		return
	var s := Sprite2D.new()
	s.centered = false
	s.material = _material
	s.texture_filter = nodo.texture_filter
	add_child(s)
	_siluetas[nodo] = s
	nodo.tree_exiting.connect(quitar.bind(nodo))


func quitar(nodo: Node2D) -> void:
	if _siluetas.has(nodo):
		_siluetas[nodo].queue_free()
		_siluetas.erase(nodo)


func poner_hora(h: float) -> void:
	hora = fposmod(h, 24.0)


## Inclinación (lado), largo (alto relativo) y fuerza (0–1) del sol a esta hora.
func sol() -> Dictionary:
	if hora < amanecer or hora > anochecer:
		return {"inclinacion": 0.0, "largo": 0.0, "fuerza": 0.0}
	var t := (hora - amanecer) / (anochecer - amanecer)      # 0 al salir el sol, 1 al ponerse
	var alto := sin(PI * t)                                  # 0 en el horizonte, 1 a mediodía
	return {"inclinacion": lerpf(inclinacion_max, -inclinacion_max, t),
		"largo": lerpf(largo_ocaso, largo_mediodia, alto),
		"fuerza": smoothstep(0.0, 0.3, alto)}


func _process(_delta: float) -> void:
	if _material == null:
		return
	var s := sol()
	_material.set_shader_parameter("tono", color)
	self_modulate = Color(1, 1, 1, opacidad * s["fuerza"])
	for nodo in _siluetas:
		var sil: Sprite2D = _siluetas[nodo]
		if not is_instance_valid(nodo) or not nodo.is_visible_in_tree() or s["fuerza"] <= 0.0:
			sil.visible = false
			continue
		var tex: Texture2D
		var rect: Rect2
		if nodo is AnimatedSprite2D:
			var a: AnimatedSprite2D = nodo
			if a.sprite_frames == null:
				sil.visible = false
				continue
			tex = a.sprite_frames.get_frame_texture(a.animation, a.frame)
			var tam := tex.get_size()
			rect = Rect2((-tam / 2.0 if a.centered else Vector2.ZERO) + a.offset, tam)
			sil.flip_h = a.flip_h
		else:
			var sp: Sprite2D = nodo
			tex = sp.texture
			rect = sp.get_rect()
			sil.region_enabled = sp.region_enabled
			sil.region_rect = sp.region_rect
			sil.hframes = sp.hframes
			sil.vframes = sp.vframes
			sil.frame = sp.frame
			sil.flip_h = sp.flip_h
		if tex == null:
			sil.visible = false
			continue
		sil.visible = true
		sil.texture = tex
		sil.offset = Vector2(-rect.size.x / 2.0, -rect.size.y + pies)
		# los pies del sprite (centro de su borde de abajo), en coordenadas del grupo
		var pies_mundo: Vector2 = nodo.global_transform * Vector2(rect.position.x + rect.size.x / 2.0, rect.end.y - pies)
		var esc: Vector2 = nodo.global_transform.get_scale()
		# aplastada hacia atrás (arriba en pantalla) y tumbada hacia un lado; el ancho no cambia
		var x := Vector2(esc.x, 0.0)
		var y := Vector2(-s["inclinacion"] * esc.y, s["largo"] * esc.y)
		sil.global_transform = Transform2D(x, y, pies_mundo)
