## Ayudas para personajes VRM (VRoid) en Godot con el importador godot-vrm (V-Sekai, MIT) y su MToon.
##   SparkloomVRM.preparar(vrm)   # tras instanciar el .vrm: corrige el sombreado y lo marca como personaje
##
## Por qué: godot-vrm copia el shadingShift/shadingToony de un VRM 1.0 (MToon 1.0) tal cual al _ShadeShift/
## _ShadeToony de su shader, que sigue la fórmula de MToon 0.x, donde el signo y la escala son otros. Un VRM de
## VRoid trae shadingShift 0.71 en la cara para que casi nunca quede en sombra; leído como 0.x pasa lo contrario y la
## cara sale casi entera en el color de sombra (rosa). Aquí se convierte:
##   MToon 1.0: luz = linearstep(-1 + toony, 1 - toony, N·L + shift)
##   MToon 0.x: luz = (N·L - s0) / (mix(1, s0, t0) - s0)
##   => s0 = -1 + toony - shift ; t0 = 1 - 2 (1 - toony) / (1 - s0)
## Comprobado en Godot 4.7.2 con un VRM 1.0 de VRoid Studio 2.16 (2026-12-08).
class_name SparkloomVRM
extends RefCounted

const META := "_sparkloom_mtoon10"


## Corrige el sombreado (si es VRM 1.0) y pone el nodo en el grupo de personajes (SparkloomLuzPersonaje, estilo).
static func preparar(raiz: Node) -> int:
	raiz.add_to_group("personaje_anime")
	raiz.add_to_group("sparkloom_personaje")
	if not es_vrm1(raiz):
		return 0
	return corregir_mtoon(raiz)


static func es_vrm1(raiz: Node) -> bool:
	var meta = raiz.get("vrm_meta")
	if meta == null:
		return true   # sin metadatos a mano: los VRM de VRoid actuales son 1.0
	return String(meta.get("spec_version")).begins_with("1")


## Convierte los valores de MToon 1.0 a la fórmula del shader 0.x. No se aplica dos veces al mismo material.
static func corregir_mtoon(raiz: Node) -> int:
	var n := 0
	for mi in raiz.find_children("*", "MeshInstance3D", true, false):
		for s in mi.mesh.get_surface_count():
			var m = mi.get_active_material(s)
			while m is ShaderMaterial:
				if not m.has_meta(META) and m.get_shader_parameter("_ShadeShift") != null:
					var shift: float = m.get_shader_parameter("_ShadeShift")
					var toony: float = m.get_shader_parameter("_ShadeToony")
					var s0 := -1.0 + toony - shift
					var t0: float = 1.0 - 2.0 * (1.0 - toony) / maxf(1.0 - s0, 0.001)
					m.set_shader_parameter("_ShadeShift", clampf(s0, -1.0, 1.0))
					m.set_shader_parameter("_ShadeToony", clampf(t0, 0.0, 1.0))
					m.set_meta(META, true)
					n += 1
				m = m.next_pass
	return n
