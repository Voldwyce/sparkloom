# Origen

Skill `sprite-stacking` copiada sin cambios de [danielwh2/sprite-stacking](https://github.com/danielwh2/sprite-stacking)
(carpeta `skills/sprite-stacking`, commit 9cdad390731c235c1fab6f743f5e1c0d6647e23d), con licencia MIT (ver `LICENSE`).

En Sparkloom:
- **Si hay modelo 3D**, la tira de capas sale mejor con `sparkloom apilar modelo.glb`: corta el modelo exacto en Blender
  (huecos y bajos incluidos), en vez de deducir el volumen de cuatro vistas dibujadas.
- **Si no hay modelo**, sigue esta skill: hoja de 4 vistas (con `sparkloom pixel` o `sparkloom concept --ref`) y `views_to_slices.py`.
- `sparkloom apilar tira.png --capas N` hornea cualquier tira en N direcciones y hace la vista previa.
- Para pintarla girando en tiempo real en Godot, web, Unity o Phaser: `references/engines.md` de esta skill.
