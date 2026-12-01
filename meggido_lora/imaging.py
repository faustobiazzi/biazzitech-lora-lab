#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tamanhos de treino sem distorcer: mesma proporção, lados múltiplos de 64 e área perto da resolução-alvo."""

from typing import Optional, Tuple

from PIL import Image

MAX_ASPECT = 4.0        # quadros mais compridos que 4:1 não servem para treino (viram tira fina)
MAX_UPSCALE = 2.0       # ampliar mais que 2x só inventa borrão


def fit_size(w: int, h: int, resolution: int = 1024) -> Optional[Tuple[int, int]]:
    """Tamanho de treino para uma imagem w x h, ou None se ela não serve (pequena ou comprida demais).

    Mantém a proporção (cada lado arredondado para múltiplo de 64) e mira na área resolution x resolution,
    como os 'buckets' de treino do SDXL (1024) e do SD 1.5 (512)."""
    if w <= 0 or h <= 0:
        return None
    if max(w, h) / float(min(w, h)) > MAX_ASPECT:
        return None
    scale = (resolution * resolution / float(w * h)) ** 0.5
    if scale > MAX_UPSCALE:
        return None
    nw = max(64, int(round(w * scale / 64.0)) * 64)
    nh = max(64, int(round(h * scale / 64.0)) * 64)
    return nw, nh


def resize_for_training(img: Image.Image, resolution: int = 1024) -> Optional[Image.Image]:
    """Redimensiona sem distorcer (recorta no máximo ~32 px do arredondamento); None se não serve."""
    size = fit_size(img.width, img.height, resolution)
    if not size:
        return None
    nw, nh = size
    scale = max(nw / float(img.width), nh / float(img.height))
    tw, th = max(nw, int(round(img.width * scale))), max(nh, int(round(img.height * scale)))
    resample = getattr(Image, "Resampling", Image).LANCZOS
    big = img.resize((tw, th), resample)
    left, top = (tw - nw) // 2, (th - nh) // 2
    return big.crop((left, top, left + nw, top + nh))
