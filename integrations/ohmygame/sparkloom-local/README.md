# Sparkloom (modelos locales) para OhMyGame

Proveedor de medios para [OhMyGame](https://github.com/WhiteTowerAI/ohmygame): genera imágenes, pixel art, efectos de
sonido, música y modelos 3D con **tus modelos locales** a través de [Sparkloom](../../../README.md) (ComfyUI y Blender),
en vez de con servicios de pago en la nube. Nada sale de tu PC y no pagas por generación.

## Usarlo

1. Ten Sparkloom configurado (`sparkloom doctor` en verde para lo que vayas a usar) y ComfyUI abierto.
2. Arranca el puente: `sparkloom servir` (escucha solo en `127.0.0.1:8765`).
3. En OhMyGame: **Plugins → Añadir → Carpeta** y elige esta carpeta (`integrations/ohmygame/sparkloom-local`). Aprueba
   el acceso a `127.0.0.1:8765`.
4. En **Settings → Providers** aparece **Sparkloom local**: elige sus modelos en el canvas o deja que el agente los use.

## Qué ofrece

| Tipo | Modelo | Con qué |
|---|---|---|
| Imagen | Sparkloom · concepto | El modelo de imagen de tu perfil (Z-Image, FLUX.2 klein 4B, SDXL...) |
| Imagen | Sparkloom · pixel art | Pipeline de pixel art de Sparkloom (rejilla real, paleta, contorno) |
| Audio | Sparkloom · efectos de sonido | MOSS-SoundEffect v2.0 o Stable Audio |
| Audio | Sparkloom · música | ACE-Step 1.5 (bucles sin corte) |
| 3D | Sparkloom · 3D | TRELLIS.2 + limpieza en Blender, desde texto o imagen |

Las generaciones van de una en una (la GPU es una). La primera de cada tipo puede tardar mientras carga el modelo.

Licencia: MIT. Los modelos que use Sparkloom tienen sus propias licencias (ver `COMPRAS.md` y el README de Sparkloom).
