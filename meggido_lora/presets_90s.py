#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Receitas de estilo de anime/mangá clássico (anos 80, 90 e 2000 — Seinen/Shonen)
para modelos base SDXL treinados em tags Danbooru (Animagine XL 3.1, Illustrious XL, NoobAI-XL).

Presets e referencias de estilo sao configuraveis em Configuracoes (lab_settings.json).
"""

BASE_MODELS = {
    "animagine-xl-3.1": {
        "hf_id": "cagliostrolab/animagine-xl-3.1",
        "vae_hf_id": "madebyollin/sdxl-vae-fp16-fix",
        "label": "Animagine XL 3.1 (aberto, leve no Colab, ótimo para anime/mangá)",
    },
    "illustrious-xl": {
        "hf_id": "OnomaAIResearch/Illustrious-xl-early-release-v0",
        "vae_hf_id": "madebyollin/sdxl-vae-fp16-fix",
        "label": "Illustrious XL v0.1 (domínio fortíssimo de traços anos 90/2000 e mangakás)",
    },
}

CLASSIC_REFERENCES = {}

STYLE_PRESETS = {}

ANTI_MODERN_NEGATIVE = (
    "lowres, worst quality, bad anatomy, bad hands, extra digits, blurry, watermark, text, signature, "
    "speech bubble, 3d, cgi, photorealistic, unreal engine, plastic skin, overly glossy hair, "
    "pastel moe, chibi, modern generic airbrush"
)

# Palavras de estilo que NÃO devem entrar nos .txt de treino de LoRA de estilo
# (para que o estilo seja absorvido pela trigger word!)
STYLE_WORDS_TO_STRIP = {
    "anime", "manga", "monochrome", "greyscale", "cel shading", "sketch", "lineart",
    "1990s (style)", "2000s (style)", "retro artstyle", "screentones", "crosshatching",
    "traditional media", "pencil", "watercolor", "colored pencil",
}


def build_prompt(
    scene_prompt: str,
    preset: str = "",
    trigger: str = "",
    include_artists: bool = True,
    extra_refs: list = None,
    presets_override: dict = None,
    refs_override: dict = None,
) -> dict:
    """Monta prompt positivo + negativo com o preset configurado + palavra de ativação da LoRA."""
    presets = presets_override if isinstance(presets_override, dict) else STYLE_PRESETS
    refs = refs_override if isinstance(refs_override, dict) else CLASSIC_REFERENCES
    cfg = presets.get(preset) if preset else None
    if not cfg and presets:
        preset = next(iter(presets))
        cfg = presets[preset]
    cfg = cfg or {}
    parts = []
    if trigger.strip():
        parts.append(trigger.strip())
    if cfg.get("positive_prefix"):
        parts.append(cfg["positive_prefix"])
    if include_artists and cfg.get("artist_blend"):
        parts.append(cfg["artist_blend"])
    for ref_key in (extra_refs or []):
        ref = refs.get(ref_key)
        if ref:
            if ref.get("tags"):
                parts.append(ref["tags"])
            if include_artists and ref.get("artist_hint"):
                parts.append(f"({ref['artist_hint']}:0.5)")
    if scene_prompt.strip():
        parts.append(scene_prompt.strip())
    return {
        "prompt": ", ".join(parts),
        "negative": ANTI_MODERN_NEGATIVE,
        "preset": preset,
    }
