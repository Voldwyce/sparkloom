---
name: forja-ccgs
description: Conecta Forja con un proyecto de Claude-Code-Game-Studios (CCGS) para generar en local los assets de sus fichas (/asset-spec), con el estilo de su art bible, y devolverle el estado y la procedencia de cada archivo. Úsala en un proyecto CCGS cuando haya fichas en "Needed", cuando el usuario pida producir los assets del juego o después de /asset-spec.
---

# Forja dentro de Claude-Code-Game-Studios

CCGS diseña (art bible, fichas de assets, manifiesto); Forja produce. Esta skill las une sin romper las convenciones de CCGS: nombres en minúsculas con guion bajo en `assets/`, una línea por archivo en `assets/provenance.yaml` y estados `Needed → In Progress → Done/Approved`.

Requiere el comando `forja` en el PATH (lo instala `scripts/setup.ps1` de Forja). Si no responde, pide al usuario que instale Forja (skill `forja-setup` en su repo) y para.

## 0. Juego nuevo

`forja new "Nombre" --engine <motor>` clona CCGS, activa este plugin y crea el perfil de una vez. Luego, en el proyecto: `/setup-engine` y `/start`. Si `/setup-engine` acaba en otro motor del que se dijo, `forja link . --force`.

## 1. Enlazar (proyecto CCGS que ya existe)

`forja link .` en la raíz del proyecto:
- Crea el perfil (motor desde `project.yaml`: Godot, Web, Unity o Unreal; carpeta `assets/`, `Assets/Forja` o `Content/Forja`; nombres `snake` o `pascal`; en Web detecta Three.js, Phaser, PixiJS... por `package.json`), saca la paleta de `design/art/art-bible.md` y, en Godot, instala el autoload de playtest.
- Lee tú el art bible y rellena `[style]` del perfil (archivo indicado en la salida): `concept` (estética 3D/ilustración en inglés, 10-20 palabras), `pixel`, `audio` y `music`. Si el art bible dice PSX/low-poly, pon `[godot] psx = true`. Enséñale el `[style]` al usuario en 4 líneas.
- Dentro del proyecto, `forja` usa ese perfil sin `--profile`.

## 2. De fichas a assets

1. `forja ccgs specs` → lista de fichas y estado.
2. `forja ccgs batch` → lote con las que están en `Needed` (usa su *Generation Prompt*, su *Naming* y sus dimensiones) y una lista `a_mano` con lo que no se genera solo (p. ej. voces sin reparto: hazlas con la skill `forja-sonido`).
3. Enséñale al usuario el resumen y confirma con AskUserQuestion: "Lanzar" / "Cambiar algo".
4. `forja batch <lote>` (largo: en segundo plano). Cada asset generado e instalado pasa a **In Progress** en la ficha y en el manifiesto, y queda su línea en `assets/provenance.yaml` (`origin: ai`, herramienta y modelos).
5. Revisión: `forja review` (URL para el móvil). Aprobados: `forja ccgs status ASSET-NNN Done` (el usuario o el art-director pueden pasarlo luego a Approved). Rehacer: ajusta el prompt y repite ese asset con `batch --only <nombre> --force`.

## 3. Resto del juego

- Sonido: `forja-sonido` (el sound-designer de CCGS puede escribir los prompts desde su documento de audio).
- Probar y vídeo: `forja-jugar` (Godot y Web; complementa `/smoke-check` y `/playtest-report` con capturas reales).
- Antes de `/release-checklist` o `/launch-checklist`: `forja-publicar` (créditos, declaración de IA, secretos).

No edites otros documentos de CCGS: solo el campo Status de fichas y manifiesto y `assets/provenance.yaml`.
