@tool
extends Node2D
class_name SparkloomLevel
## Sparkloom · construye un nivel generado (sparkloom level) en Godot 4.
## Añade este nodo, asigna `level_json` (el .json del nivel), `tile_set` (el TileSet de Sparkloom con terreno)
## y, si quieres, escenas para las entidades. Pulsa "Construir" en el inspector o llama a build() en _ready.
##   entity_scenes = {"inicio": preload("res://jugador.tscn"), "enemigo": preload("res://slime.tscn"), ...}

@export_file("*.json") var level_json: String
@export var tile_set: TileSet
@export var entity_scenes: Dictionary = {}
@export var build_on_ready := true
@export var construir := false:
	set(v):
		if v:
			build()

var tile_size := Vector2i(16, 16)


func _ready() -> void:
	if build_on_ready and not Engine.is_editor_hint():
		build()


func build() -> void:
	var f := FileAccess.open(level_json, FileAccess.READ)
	if f == null:
		push_error("SparkloomLevel: no encuentro " + level_json)
		return
	var data: Dictionary = JSON.parse_string(f.get_as_text())
	for c in get_children():
		c.queue_free()
	var layer := TileMapLayer.new()
	layer.name = "Terreno"
	layer.tile_set = tile_set
	add_child(layer)
	if tile_set:
		tile_size = tile_set.tile_size
	var grid: Array = data["rejilla"]
	var cells: Array[Vector2i] = []
	for y in grid.size():
		for x in grid[y].size():
			if int(grid[y][x]) == 1:
				cells.append(Vector2i(x, y))
	# el autotile de Godot elige cada pieza según sus vecinos (terreno 0 del conjunto 0)
	layer.set_cells_terrain_connect(cells, 0, 0)
	for e in data.get("entidades", []):
		var scene: PackedScene = entity_scenes.get(e["tipo"])
		var pos := Vector2(e["x"] * tile_size.x + tile_size.x / 2.0, e["y"] * tile_size.y + tile_size.y / 2.0)
		var node: Node2D
		if scene:
			node = scene.instantiate()
		else:
			node = Marker2D.new()
		node.name = "%s_%d_%d" % [e["tipo"], e["x"], e["y"]]
		node.position = pos
		node.set_meta("sparkloom_tipo", e["tipo"])
		add_child(node)
	if Engine.is_editor_hint():
		for c in get_children():
			c.owner = get_tree().edited_scene_root
