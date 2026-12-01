#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ponte com as Fichas de Personagem do BiazziTech AI Studio (~/.biazzitech/personagens.json).

Permite:
1. Ler todas as fichas cadastradas no painel (nome, apelidos, aparência em inglês 'look', trigger, LoRA).
2. Detectar automaticamente quais personagens aparecem pelo nome do arquivo/pasta/notas
   (ex.: 'Lucas vs Sam.jpg' -> injeta as aparências de Lucas e Sam).
3. Gerar legendas (.txt) corretas tanto para:
   - LoRA de ESTILO ('style'): mantém a descrição física ('look') dos personagens no .txt para que
     a trigger word aprenda APENAS o traço/estilo do desenho e não vicie num rosto único.
   - LoRA de PERSONAGEM ('character'): coloca a trigger word do personagem + o que varia na cena,
     omitindo os traços fixos para forçar a trigger a memorizar o rosto/cabelo do personagem.
4. Gravar de volta na ficha do Studio o arquivo .safetensors e a trigger word após o treino.
"""

import json
import os
import re
import time
import unicodedata
from typing import Dict, List, Optional

from .presets_90s import STYLE_WORDS_TO_STRIP


def default_studio_characters_file() -> str:
    home = os.environ.get("BIAZZITECH_HOME") or os.path.join(
        os.environ.get("USERPROFILE") or os.path.expanduser("~"), ".biazzitech"
    )
    return os.path.join(home, "personagens.json")


def plain_text(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", plain_text(name)).strip("_")[:30]
    return s or "item"


def load_studio_characters(json_path: Optional[str] = None) -> List[Dict]:
    path = json_path or default_studio_characters_file()
    if not path or not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [c for c in data.get("characters", []) if isinstance(c, dict) and c.get("id") and c.get("name")]
    except Exception:
        return []


def _first_name(name: str) -> str:
    """Primeiro nome com 3+ letras ('Alex Silva' -> 'Alex'); arquivos costumam usar só ele."""
    parts = (name or "").split()
    return parts[0] if len(parts) > 1 and len(plain_text(parts[0])) >= 3 else ""


def detect_characters_in_text(text: str, characters: List[Dict]) -> List[Dict]:
    """Detecta personagens cujo nome, primeiro nome ou apelido aparece como palavra inteira
    (sem diferenciar acentos/underscores)."""
    normalized = re.sub(r"[_\-./\\()]+", " ", plain_text(text))
    hay = f" {normalized} "
    matched = []
    for c in characters:
        labels = [c.get("name", ""), _first_name(c.get("name", ""))] + list(c.get("aliases") or [])
        for lab in labels:
            clean = plain_text(lab).strip()
            if clean and re.search(r"(?<![a-z0-9])" + re.escape(clean) + r"(?![a-z0-9])", hay):
                matched.append(c)
                break
    return matched


def clean_style_terms(tags_text: str) -> str:
    """Remove menções ao estilo artístico nas legendas de treino de LoRA de estilo."""
    if not tags_text:
        return ""
    tokens = [t.strip() for t in tags_text.split(",") if t.strip()]
    kept = [t for t in tokens if plain_text(t) not in STYLE_WORDS_TO_STRIP]
    return ", ".join(kept)


def build_caption(
    mode: str,
    trigger: str,
    source_hint: str = "",
    extra_tags: str = "",
    characters: Optional[List[Dict]] = None,
    character_id: Optional[str] = None,
) -> str:
    """Gera a legenda .txt ideal para 'style' ou 'character'."""
    chars = characters or []
    trig = (trigger or "").strip()

    if mode == "character":
        target = next((c for c in chars if c.get("id") == character_id), None)
        if not trig and target:
            trig = (target.get("trigger") or "").strip() or f"{slugify(target['name'])}_char"
        parts = [p for p in [trig or "char_lora", extra_tags.strip()] if p]
        return ", ".join(parts)

    # Modo 'style': descreve QUEM está na cena (usando as fichas!) + ação/cenário, omitindo o estilo visual
    found = detect_characters_in_text(source_hint, chars)
    parts = []
    if trig:
        parts.append(trig)
    if len(found) == 1:
        look = clean_style_terms(found[0].get("look") or "")
        if look:
            parts.append(look)
    elif len(found) > 1:
        parts.append(f"{len(found)}characters, multiple characters")
        for c in found[:3]:
            look = clean_style_terms(c.get("look") or "")
            if look:
                parts.append(look)
    cleaned_extra = clean_style_terms(extra_tags)
    if cleaned_extra:
        parts.append(cleaned_extra)
    if len(parts) == 1 and trig:
        parts.append("character focus, simple background")
    return ", ".join(parts)


def register_lora_in_studio(
    character_id: str,
    lora_filename: str,
    trigger: str,
    weight: float = 0.8,
    json_path: Optional[str] = None,
) -> bool:
    """Atualiza a ficha do personagem no BiazziTech AI Studio com o nome do .safetensors e a trigger word."""
    path = json_path or default_studio_characters_file()
    if not os.path.isfile(path):
        return False
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    updated = False
    for c in data.get("characters", []):
        if c.get("id") == character_id or slugify(c.get("name", "")) == slugify(character_id):
            c["lora"] = lora_filename
            c["trigger"] = trigger
            c["lora_weight"] = float(weight)
            c["updated"] = time.time()
            updated = True
            break
    if updated:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    return updated
