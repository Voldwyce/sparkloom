extends Node
class_name SparkloomLipsync
## Sparkloom · mueve la boca de un personaje con el JSON de labios (<línea>_labios.json, formato Rhubarb).
## Pon este nodo como hijo del personaje y asigna:
##   player: AudioStreamPlayer(2D/3D) que reproduce la línea
##   mouth: AnimatedSprite2D con una animación "boca" cuyos frames son A, B, C, D, E, F, G, H, X (en ese orden)
##          o un Sprite2D/TextureRect y la tabla `textures` {"A": tex, ...}
##   Uso: $Lipsync.say(preload("res://.../linea.ogg"), "res://.../linea_labios.json")

const ORDER := ["A", "B", "C", "D", "E", "F", "G", "H", "X"]
@export var player: Node
@export var mouth: Node
@export var textures: Dictionary = {}
var _cues: Array = []


func say(stream: AudioStream, cues_json: String) -> void:
	var f := FileAccess.open(cues_json, FileAccess.READ)
	_cues = (JSON.parse_string(f.get_as_text()) as Dictionary).get("mouthCues", []) if f else []
	player.stream = stream
	player.play()


func _process(_delta: float) -> void:
	if player == null or not player.playing or _cues.is_empty():
		_set("X")
		return
	var t: float = player.get_playback_position() + AudioServer.get_time_since_last_mix()
	for c in _cues:
		if t >= c["start"] and t < c["end"]:
			_set(c["value"])
			return


func _set(shape: String) -> void:
	if mouth is AnimatedSprite2D:
		mouth.animation = "boca"
		mouth.frame = max(0, ORDER.find(shape))
	elif textures.has(shape) and "texture" in mouth:
		mouth.texture = textures[shape]
