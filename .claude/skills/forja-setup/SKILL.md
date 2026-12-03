---
name: forja-setup
description: Instala y comprueba Forja en Windows (Python, ComfyUI con TRELLIS.2 y FLUX, Blender con addons, blender-mcp, Aseprite). Úsala la primera vez, cuando `forja doctor` falle o cuando el usuario pregunte qué instalar o comprar.
---

# Puesta en marcha de Forja

Equipo del usuario: Windows, RTX 5080 16 GB, 32 GB RAM. Todo va en local.

Haz los pasos en orden, comprobando cada uno. Lo que requiera clics del usuario (instaladores, compras, ComfyUI), díselo en una lista corta y espera.

1. **Python y dependencias**: `.\scripts\setup.ps1` (crea `.venv`, instala, crea `forja.toml` y pasa los tests).
2. **ComfyUI** (ComfyUI Desktop o portable), **actualizado**. Instala modelos desde las plantillas:
   - "Pixal3D & TRELLIS.2: Image to Model" (poner *Switch to Trellis2* = true).
   - Plantilla de texto a imagen de FLUX.2 klein.
   - LoRA `Limbicnation/pixel-art-lora` en `ComfyUI/models/loras/`.
3. **Workflows**: guía al usuario con `workflows/README.md` (títulos `FORJA_*` y *Export (API)*).
4. **Blender** 4.2+ y la ruta en `forja.toml`. Addons: Quad Remesher (licencia Pro) y, si lo compra, Auto-Rig Pro.
5. **blender-mcp** (opcional, para Quad Remesher en vivo): `uvx blender-mcp` como servidor MCP de Claude Code y el addon conectado en Blender (panel N > BlenderMCP > Connect).
6. **Aseprite + Retro Diffusion** para pixel art (instalación manual del usuario; Retro Diffusion pide Python y GPU NVIDIA).
7. **Godot**: ruta del proyecto en `forja.toml > [godot] project`.
8. `python -m forja doctor` hasta que diga `"listo": true`.

La lista de la compra con precios está en `COMPRAS.md`.

## Problemas típicos

- *"formato de interfaz, no de API"*: ha usado *Save* en vez de *Export (API)*.
- *"no tiene ningún nodo titulado FORJA_PROMPT"*: falta renombrar el nodo de texto.
- *No encuentra el GLB*: pon `[comfy] output_dir` con la carpeta `output` de ComfyUI.
- *Falta VRAM en TRELLIS.2*: cierra otras apps de GPU; baja la resolución en la plantilla.
- *QuadriFlow falló*: Forja usa decimate automáticamente; para personajes, Quad Remesher en vivo (skill forja-3d, paso 4).
- **Nunca** instales Hunyuan3D: su licencia no es válida en la UE.
