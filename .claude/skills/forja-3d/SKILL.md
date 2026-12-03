---
name: forja-3d
description: Crea modelos 3D listos para Godot en local (concepto, malla con TRELLIS.2, limpieza, retopología, UVs, bake, rig automático y animaciones). Úsala cuando el usuario pida un modelo, prop, personaje o asset 3D para sus juegos.
---

# Forja 3D: de una descripción a un GLB listo para Godot

Todo corre en local con `python -m forja` (desde la raíz del repo; en Windows `.venv\Scripts\python -m forja`). Cada comando imprime JSON con rutas: léelo, no adivines rutas.

## 0. Antes de empezar

- Si es la primera vez en la sesión: `python -m forja doctor`. Si algo sale "NO", usa la skill `forja-setup` y para.
- Decide con el usuario (o deduce del proyecto) estos tres datos. Si no están claros, pregunta UNA vez y sigue:
  - **Preset**: `prop` (escenario), `hero` (se ve de cerca), `character` (se va a riggear), `psx` / `psx_character` (juego de terror estilo PS1).
  - **Altura real en metros** (`--height`). Una silla 0.9, una puerta 2.1, una persona 1.75. Sin esto la escala en Godot sale mal.
  - **Estilo del concepto**: `hd`, `psx` o `stylized`.

## 1. Concepto (texto -> imagen)

```
python -m forja concept "rusty metal oil barrel with dents" --kind prop --style psx --n 4 --name barril
```

- Escribe la descripción **en inglés**, concreta y visual (material, estado, colores, forma). Nada de escenas ni varios objetos.
- Abre `concept/_contact.png` con Read y elige la mejor según esta lista, en este orden:
  1. Un solo objeto, entero, sin cortar, centrado.
  2. Silueta clara y fondo liso (TRELLIS.2 falla con fondos cargados).
  3. Vista 3/4 que enseñe volumen (props) o A-pose frontal simétrica (personajes).
  4. Fiel a lo que pidió el usuario.
- Si ninguna pasa: ajusta el prompt (`--extra "..."`) y genera otras 4. Máximo 3 rondas; luego enséñale las mejores al usuario.
- Si el usuario trae su propia imagen, sáltate este paso.

## 2. Malla (imagen -> 3D)

```
python -m forja model3d out/barril/concept/concept_02.png --name barril --n 2
```

- `--n 2` genera dos variantes con semillas distintas. Pasa ambas por el paso 3 y quédate con la mejor.
- **Nunca** uses Hunyuan3D: su licencia excluye la UE (el usuario vive en España).

## 3. Limpieza y optimización (Blender)

```
python -m forja process out/barril/raw/raw_00.glb --preset psx --height 0.9 --name barril
```

Qué hace: une mallas, quita basura flotante, escala a la altura real, pone el origen en la base, retopologiza (decimate / vóxel / QuadriFlow), desenvuelve UVs, hornea color (y normales salvo en PSX), exporta GLB y renderiza vistas.

### Revisión obligatoria (no te la saltes)

Abre `preview/_contact.png` con Read (frente, 3/4, lado, espalda y alambre) y comprueba:

| Mirar | Mal | Arreglo |
|---|---|---|
| Forma | trozos que faltan, agujeros, "derretido" | otra variante del paso 2, o mejor concepto |
| Textura | manchas negras, zonas estiradas | `--tex` mayor; si persiste, la variante no vale |
| Alambre | demasiado denso o triángulos rotos en zonas planas | bajar `--tris` o `--retopo voxel` |
| Silueta | se pierde detalle importante | subir `--tris` |
| JSON `result.dims_m` | no cuadra con la altura pedida | revisar `--height` |
| JSON `non_manifold_edges` | > 0 en un personaje | `--retopo quadriflow` |

Presupuestos orientativos de triángulos: PSX 300 a 800 (props) y 800 a 1500 (personajes); prop normal 1.500 a 5.000; hero 10.000 a 20.000; personaje 6.000 a 12.000.

Máximo 3 iteraciones de ajuste. Después enseña al usuario el `_contact.png` y el JSON resumido.

## 4. Personajes: retopología fina con Quad Remesher (opcional)

Si el preset es `character` y el usuario tiene Quad Remesher, mejor topología para animar usando Blender ABIERTO vía blender-mcp (`execute_code`), en llamadas separadas:

```python
exec(open(r"<repo>/blender_scripts/qr_live.py", encoding="utf-8").read())
forja_qr_set_dir(r"<repo>/blender_scripts")
forja_qr_prepare(r"<repo>/out/nombre/raw/raw_00.glb", "nombre", height=1.75)
forja_qr_remesh("nombre", tris=8000, symmetry_x=True)
```
Luego llama a `forja_qr_status("nombre")` cada ~10 s hasta que diga `listo`, y entonces:
```python
forja_qr_finish("nombre", r"<repo>/out/nombre/nombre.glb", tex=2048)
```
Revisa las previews igual que en el paso 3.

## 5. Personajes: rig y animaciones automáticos

Con la malla del paso 3 o 4 (personaje humanoide en A-pose o T-pose):

```
python -m forja rig out/nombre/nombre.glb --name nombre
python -m forja animate out/nombre/rig/<archivo>.fbx --name nombre
```
o todo de una vez desde la malla en bruto:
```
python -m forja character out/nombre/raw/raw_00.glb --height 1.75 --name nombre
```

- El rig lo hace Make-It-Animatable (workflow `rig_mia`): esqueleto compatible con Mixamo, sin marcadores.
- `animate` aplica la biblioteca de FBX de Mixamo del usuario (`[animations] library`) emparejando huesos por nombre y exporta `nombre_animated.glb` con una animación por archivo.
- Revisa el JSON: `huesos_sin_pareja` debe estar vacío y `escala_cadera` ser razonable (0,5 a 2). Si algo falla, renderiza un par de frames con `python -m forja sprites3d ... --dirs 1 --size 128 --max-frames 4` y míralos.
- Si no hay biblioteca, dile al usuario qué animaciones bajar de Mixamo (ver README) y sigue con el resto.
- Para criaturas no humanoides: UniRig (workflow aparte); avisa de que la calidad varía.

## 6. A Godot

```
python -m forja godot out/barril/barril.glb
python -m forja godot out/nombre/nombre_animated.glb
```
Copia a `<proyecto>/assets/forja/models/<nombre>/`. Godot genera LODs solo al importar. Para estética PSX, la textura ya va con filtrado "nearest".

## Atajo

`python -m forja make3d "desc" --preset prop --height 1.0` genera conceptos y para; tras elegir, `--pick N` hace malla y proceso. Úsalo cuando el usuario tenga prisa, pero haz igualmente la revisión del paso 3.

## Reglas

- Responde al usuario en español y con poco texto: qué has generado, la imagen de revisión y el siguiente paso.
- Deja todo en `out/<nombre>/` (el historial está en `forja_log.jsonl`).
- No borres variantes descartadas: el usuario puede querer otra.
