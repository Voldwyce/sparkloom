@tool
extends EditorScript
## Sparkloom · crea un MeshLibrary para GridMap con todas las piezas de un kit modular.
## Abre este script en el editor de scripts de Godot y pulsa File > Run (Ctrl+Shift+X).
## Lee la carpeta del kit (KIT_DIR) y guarda <kit>.meshlib.tres al lado.

const KIT_DIR := "res://assets/sparkloom/kits/KIT_NAME"

func _run() -> void:
	var lib := MeshLibrary.new()
	var dir := DirAccess.open(KIT_DIR)
	if dir == null:
		push_error("Sparkloom: no existe " + KIT_DIR)
		return
	var id := 0
	for f in dir.get_files():
		if not f.ends_with(".glb"):
			continue
		var scene: PackedScene = load(KIT_DIR + "/" + f)
		var root := scene.instantiate()
		var mesh_node := _find_mesh(root)
		if mesh_node == null:
			root.free()
			continue
		lib.create_item(id)
		lib.set_item_name(id, f.get_basename())
		lib.set_item_mesh(id, mesh_node.mesh)
		lib.set_item_mesh_transform(id, mesh_node.transform)
		var shapes := []
		for body in _find_bodies(root):
			for shape_node in body.get_children():
				if shape_node is CollisionShape3D and shape_node.shape:
					shapes.append(shape_node.shape)
					shapes.append(body.transform * shape_node.transform)
		lib.set_item_shapes(id, shapes)
		root.free()
		id += 1
	var out := KIT_DIR + "/" + KIT_DIR.get_file() + ".meshlib.tres"
	ResourceSaver.save(lib, out)
	print("Sparkloom: MeshLibrary con %d piezas -> %s" % [id, out])

func _find_mesh(n: Node) -> MeshInstance3D:
	if n is MeshInstance3D:
		return n
	for c in n.get_children():
		var m := _find_mesh(c)
		if m:
			return m
	return null

func _find_bodies(n: Node) -> Array:
	var out := []
	if n is StaticBody3D:
		out.append(n)
	for c in n.get_children():
		out += _find_bodies(c)
	return out
