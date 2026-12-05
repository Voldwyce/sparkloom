"""Texturas repetibles (mosaico) para cualquier modelo de ComfyUI, también DiT (Z-Image, FLUX).

- SparkloomSeamlessModel: en cada paso del muestreo desplaza el latente una cantidad al azar (con vuelta por los
  bordes) y deshace el desplazamiento a la salida. El modelo ve siempre la costura en un sitio distinto, así que
  la imagen sale continua de un borde al opuesto.
- SparkloomCircularVAEDecode: decodifica con el latente rellenado circularmente y recorta, para que los bordes
  encajen también al píxel.
Código propio de Sparkloom (MIT).
"""
import random

import torch
import torch.nn.functional as F


class SparkloomSeamlessModel:
    CATEGORY = "Sparkloom/textura"
    RETURN_TYPES = ("MODEL",)
    FUNCTION = "patch"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model": ("MODEL",),
                             "tile_x": ("BOOLEAN", {"default": True}),
                             "tile_y": ("BOOLEAN", {"default": True})}}

    def patch(self, model, tile_x, tile_y):
        m = model.clone()
        rng = random.Random(0)

        def wrapper(apply_model, args):
            x, t, c = args["input"], args["timestep"], args["c"]
            h, w = x.shape[-2:]
            dy = rng.randrange(0, h, 2) if tile_y else 0  # pares: no rompe los parches 2x2 de los DiT
            dx = rng.randrange(0, w, 2) if tile_x else 0
            out = apply_model(torch.roll(x, (dy, dx), (-2, -1)), t, **c)
            return torch.roll(out, (-dy, -dx), (-2, -1))

        m.set_model_unet_function_wrapper(wrapper)
        return (m,)


class SparkloomCircularVAEDecode:
    CATEGORY = "Sparkloom/textura"
    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "decode"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"samples": ("LATENT",), "vae": ("VAE",),
                             "pad": ("INT", {"default": 8, "min": 1, "max": 64})}}

    def decode(self, samples, vae, pad):
        z = samples["samples"]
        zp = F.pad(z, (pad, pad, pad, pad), mode="circular")
        img = vae.decode(zp)
        if img.dim() == 5:  # algunos VAE devuelven [B, T, H, W, C]
            img = img.reshape(-1, *img.shape[-3:])
        f = img.shape[1] // zp.shape[-2]  # píxeles por celda del latente
        p = pad * f
        return (img[:, p:img.shape[1] - p, p:img.shape[2] - p, :],)


NODE_CLASS_MAPPINGS = {"SparkloomSeamlessModel": SparkloomSeamlessModel,
                       "SparkloomCircularVAEDecode": SparkloomCircularVAEDecode}
NODE_DISPLAY_NAME_MAPPINGS = {"SparkloomSeamlessModel": "Modelo en mosaico (Sparkloom)",
                              "SparkloomCircularVAEDecode": "Decodificar VAE en mosaico (Sparkloom)"}
