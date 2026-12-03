---
name: forja-setup
description: Instala y comprueba Forja en Windows (Python, ComfyUI con TRELLIS.2 y FLUX, Blender con addons, blender-mcp, Aseprite). Úsala la primera vez, cuando `forja doctor` falle o cuando el usuario pregunte qué instalar o comprar.
---

# Puesta en marcha de Forja

Equipo del usuario: Windows, RTX 5080 16 GB, 32 GB RAM. Todo va en local.

Haz los pasos en orden, comprobando cada uno. Lo que requiera clics del usuario (instaladores, compras, ComfyUI), díselo en una lista corta y espera.

1. **Python y dependencias**: `.\scripts\setup.ps1` (crea `.venv`, instala, crea `forja.toml` y pasa los tests).
2. **ComfyUI** (Desktop o portable), **actualizado**. Desde *Templates* y *Manager* instala:
   - "Pixal3D & TRELLIS.2: Image to Model" (poner *Switch to Trellis2* = true).
   - Z-Image Turbo (plantilla oficial) y sus LoRAs `tarn59/pixel_art_style_lora_z_image_turbo` y `reverentelusarca/elusarca-pixel-art-style-lora-zimage-turbo`.
   - SDXL 1.0 base + `nerijs/pixel-art-xl` (recomendado: píxeles más auténticos).
   - Opcional: FLUX.2 klein 4B + `Limbicnation/pixel-art-lora`.
   - Pack **ComfyUI-BrainDead** (nodo *BD AutoRig (Make-It-Animatable)*) y, para criaturas, **ComfyUI-UniRig**.
   - Modelo de edición para `edit_api.json` (referencias, refinado y vistas): FLUX.2 klein 4B con referencia.
3. **Workflows**: guía al usuario con `workflows/README.md` (títulos `FORJA_*` y *Export (API)*). Si ComfyUI está abierto, puedes revisar tú los JSON exportados y corregir títulos.
4. **Blender** 4.2+ (ruta en `forja.toml`) + addon **Quad Remesher** (licencia Pro).
5. **MCP** (ya declarados en `.mcp.json`; Claude Code pedirá aprobarlos):
   - `blender`: `uvx blender-mcp` + addon de blender-mcp en Blender (panel N > BlenderMCP > Connect).
   - `aseprite`: `uvx aseprite-live-mcp` (funciona sin abrir Aseprite; para el modo en vivo, su README explica el script puente).
6. **Aseprite** (Steam) y su ruta en `forja.toml > [aseprite] exe`.
7. **Biblioteca de animaciones**: carpeta con FBX de Mixamo (ver README) en `[animations] library`.
8. **ai-toolkit** (opcional, para el LoRA de estilo): clónalo de github.com/ostris/ai-toolkit, sigue su instalación de Windows y pon la carpeta en `[training] ai_toolkit` y la de LoRAs de ComfyUI en `comfy_loras_dir`.
9. **Godot**: `[godot] project` en `forja.toml` o, mejor, en cada perfil de `profiles/` (uno por juego).
10. `python -m forja doctor` hasta `"listo": true`.
11. **Prueba de arranque**: `python -m forja --profile <juego> selftest` (o `--quick` sin 3D). Genera un asset mínimo de cada tipo, lo instala en Godot y crea la escena de prueba. Lee `pasos`: para cada `FALLO` aplica el `arreglo` indicado y repite hasta que no quede ninguno. Los `opcional` no bloquean.
12. Dile al usuario que abra `assets/forja/_demo/forja_demo.tscn` en Godot y pulse F6 para verlo todo (ratón + WASD, P para el filtro PSX).

La lista de la compra con precios está en `COMPRAS.md`.

## Problemas típicos

- *"formato de interfaz, no de API"*: ha usado *Save* en vez de *Export (API)*.
- *"no tiene ningún nodo titulado FORJA_PROMPT"*: falta renombrar el nodo de texto.
- *No encuentra el GLB*: pon `[comfy] output_dir` con la carpeta `output` de ComfyUI.
- *Falta VRAM en TRELLIS.2*: cierra otras apps de GPU; baja la resolución en la plantilla.
- *QuadriFlow falló*: Forja usa decimate automáticamente; para personajes, Quad Remesher en vivo (skill forja-3d, paso 4).
- *El rig sale raro*: la malla debe estar en A-pose o T-pose y de pie; repite el concepto con esa pose.
- *Animaciones desplazadas o gigantes*: revisa `escala_cadera` en el JSON de `animate`; baja las animaciones de Mixamo con el mismo personaje y en 30 fps.
- **Nunca** instales Hunyuan3D: su licencia no es válida en la UE.
