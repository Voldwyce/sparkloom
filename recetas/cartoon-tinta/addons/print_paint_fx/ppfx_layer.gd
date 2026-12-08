@tool
class_name PPFXLayer
extends CanvasLayer
## Drop-in full-screen layer for Print & Paint FX screen effects.
##
## Add this node (or instance ppfx_layer.tscn) to any 2D or 3D scene and assign a
## ShaderMaterial from addons/print_paint_fx/presets/ to [member effect].
## Optionally assign a second material to [member finish] (for example
## paper_finish_default.tres); a BackBufferCopy is inserted between the two so the
## finish pass sees the first effect's output.
## Put your game UI on a CanvasLayer with a higher layer number if it should not be filtered.

## Main screen effect (a ShaderMaterial using one of the pack's canvas_item shaders).
@export var effect: ShaderMaterial:
	set(value):
		effect = value
		_sync()

## Optional second pass drawn on top of the effect (e.g. Paper Finish).
@export var finish: ShaderMaterial:
	set(value):
		finish = value
		_sync()

## Turns the whole layer on or off.
@export var enabled: bool = true:
	set(value):
		enabled = value
		_sync()

var _effect_rect: ColorRect
var _copy: BackBufferCopy
var _finish_rect: ColorRect


func _init() -> void:
	if layer == 1:
		layer = 50


func _ready() -> void:
	_build()
	_sync()


func _build() -> void:
	if _effect_rect:
		return
	_effect_rect = _make_rect("EffectRect")
	_copy = BackBufferCopy.new()
	_copy.name = "FinishCopy"
	_copy.copy_mode = BackBufferCopy.COPY_MODE_VIEWPORT
	add_child(_copy, false, Node.INTERNAL_MODE_BACK)
	_finish_rect = _make_rect("FinishRect")


func _make_rect(rect_name: String) -> ColorRect:
	var r := ColorRect.new()
	r.name = rect_name
	r.mouse_filter = Control.MOUSE_FILTER_IGNORE
	r.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(r, false, Node.INTERNAL_MODE_BACK)
	return r


func _sync() -> void:
	if not is_inside_tree() or _effect_rect == null:
		return
	_effect_rect.material = effect
	_effect_rect.visible = enabled and effect != null
	_copy.visible = enabled and finish != null
	_finish_rect.material = finish
	_finish_rect.visible = enabled and finish != null


## Returns the ColorRect that draws the main effect (useful for split-screen comparisons).
func get_effect_rect() -> ColorRect:
	return _effect_rect


## Returns the ColorRect that draws the finish pass.
func get_finish_rect() -> ColorRect:
	return _finish_rect
