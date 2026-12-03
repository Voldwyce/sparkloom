---
name: forja-lote
description: Prepara y lanza lotes de Forja para generar muchos assets (3D, sprites, iconos, tilesets, cartas) sin supervisión, por ejemplo de noche, y revisa el informe después. Úsala cuando el usuario pida varios assets de golpe, una lista para su juego o "déjalo generando".
---

# Forja en lote

## 1. Preparar la lista

Escribe `lotes/<juego>-<fecha>.toml` a partir de `lotes/ejemplo.toml`:
- Una entrada por asset: `[[model]]`, `[[sprite]]`, `[[icon]]`, `[[tileset]]` o `[[cards]]`.
- `desc` en inglés, concreta. `kind` y `height` en los modelos (ver tabla de la skill `forja-3d`).
- `views = true` en personajes y criaturas importantes. `part_names` en vehículos.
- `[defaults] godot = true` si el usuario quiere que todo acabe directamente en el proyecto.
- Si el usuario da una lista informal ("necesito 10 muebles de una casa abandonada"), conviértela tú en entradas concretas, enséñale la lista (nombres y descripciones) en 5-10 líneas y confirma con AskUserQuestion: "Lanzar" / "Cambiar algo". Es la única confirmación que pides. Los lotes son personales: git los ignora.

## 2. Lanzar

```
python -m forja --profile <juego> batch lotes/<archivo>.toml
```
- Cada asset elige solo el mejor concepto/variante por puntuación.
- Un fallo no para el lote: queda anotado y sigue.
- Lo ya hecho se salta (`--force` para rehacer, `--only nombre` para uno).
- Calcula unos 2 a 5 minutos por modelo 3D y 1 minuto por sprite en una RTX 5080. Avisa al usuario si el lote es largo.

## 3. Revisar

Lo más cómodo para el usuario: arranca `python -m forja --profile <juego> review` y dale la URL para revisar desde el móvil; luego trabaja con `review --pending`. Si prefieres revisar tú primero:


1. Abre `out/<perfil>/_lotes/<fecha>/report.png` con Read (miniatura de cada resultado) y `report.json`.
2. Para cada asset dudoso, abre su `preview/_contact.png` o `px/_contact.png`.
3. Rehaz los malos con `--only nombre --force` (cambiando `desc` si hace falta) o con los comandos de `forja-3d` / `forja-pixel`.
4. Resumen al usuario: cuántos bien, cuáles rehiciste y por qué, y los que necesitan su opinión. Con las imágenes, sin rollos.
