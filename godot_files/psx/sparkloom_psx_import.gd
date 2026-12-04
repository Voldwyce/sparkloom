@tool
extends EditorScenePostImport
## Sparkloom · script de importación PSX (opcional, para modelos animados u otros GLB).
## En el panel Import del .glb: Import Script > este archivo > Reimport.
## Cambia cada material por el shader PSX conservando su textura de color.

const PSX_SHADER := preload("res://assets/sparkloom/_psx/psx_lit.gdshader")

func _post_import(scene: Node) -> Object:
	_apply(scene)
	return scene

func _apply(node: Node) -> void:
	if node is MeshInstance3D and node.mesh:
		for i in node.mesh.get_surface_count():
			var old := node.mesh.surface_get_material(i)
			var mat := ShaderMaterial.new()
			mat.shader = PSX_SHADER
			if old is BaseMaterial3D and old.albedo_texture:
				mat.set_shader_parameter("albedo_tex", old.albedo_texture)
			node.mesh.surface_set_material(i, mat)
	for child in node.get_children():
		_apply(child)
