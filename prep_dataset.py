#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Preparador de Dataset (Python + OpenCV + Pillow) para LoRAs do projeto.

Funções principais:
1. --extract-panels : Fatia páginas escaneadas de HQ/mangá em quadros individuais automaticamente.
2. --split-sheets   : Separa cada pose de um Character/Pose Sheet em imagens isoladas (ignorando textos pequenos).
3. --clean-lineart  : Limpa papel sulfite cinza/amarelado e grafite fraco de scanner, deixando nanquim nítido no branco puro.
4. --resolution: 1024 (LoRA SDXL) ou 512 (LoRA SD 1.5, para o SD local de PC simples).
5. --mode           : 'style' (usa as Fichas do BiazziTech AI Studio para descrever os personagens e isolar só o traço)
                      ou 'character' (isola a identidade de um personagem específico).
6. --zip            : Empacota tudo num .zip pronto para Google Colab, Kaggle, Civitai ou PixAI.
"""

import argparse
import os
import re
import zipfile
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageOps

try:
    import cv2
    import numpy as np
    HAS_CV2 = True
except ImportError:
    cv2 = None
    np = None
    HAS_CV2 = False

from meggido_lora.imaging import resize_for_training
from meggido_lora.studio_bridge import build_caption, load_studio_characters, slugify

VALID_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def clean_scanned_lineart(pil_img: Image.Image, black_point: int = 115, white_point: int = 215) -> Image.Image:
    """Remove fundo cinza de scanner e marcas leves de lápis, preservando o nanquim ou lápis de cor forte."""
    if HAS_CV2:
        arr = np.array(pil_img.convert("RGB"))
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        # Verifica se a imagem tem saturação real (colorida) ou se é P&B escaneado
        hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV)
        colored_ratio = float(np.mean(hsv[:, :, 1] > 45))
        if colored_ratio < 0.04:
            # Denoise proporcional à resolução (em 512px usa filtro leve para não comer hachuras finas)
            short_side = min(arr.shape[0], arr.shape[1])
            dn_h = 3 if short_side <= 640 else 6
            win_t = 5 if short_side <= 640 else 7
            win_s = 15 if short_side <= 640 else 21
            denoised = cv2.fastNlMeansDenoising(gray, None, h=dn_h, templateWindowSize=win_t, searchWindowSize=win_s)
            scaled = np.clip((denoised.astype(np.float32) - black_point) * (255.0 / max(1, white_point - black_point)), 0, 255)
            out = scaled.astype(np.uint8)
            return Image.fromarray(out, mode="L").convert("RGB")
        # Página colorida a lápis: clareia apenas o papel de fundo pouco saturado
        paper_mask = (hsv[:, :, 1] < 30) & (gray > white_point)
        cleaned = arr.copy()
        cleaned[paper_mask] = [255, 255, 255]
        return Image.fromarray(cleaned, mode="RGB")

    # Fallback puro em Pillow caso o OpenCV ainda não esteja instalado
    gray = ImageOps.grayscale(pil_img)
    lut = [
        0 if i <= black_point else (255 if i >= white_point else int((i - black_point) * 255 / max(1, white_point - black_point)))
        for i in range(256)
    ]
    return gray.point(lut).convert("RGB")


def _trim_panel_frame(pil_img: Image.Image) -> Image.Image:
    """Remove resíduos de linhas pretas da moldura nas 4 bordas do quadro recortado (até 4% por lado)."""
    if not HAS_CV2:
        return pil_img
    gray = cv2.cvtColor(np.array(pil_img.convert("RGB")), cv2.COLOR_RGB2GRAY)
    h, w = gray.shape
    if h < 120 or w < 120:
        return pil_img
    dark = gray < 155  # pixels escuros de tinta/moldura
    max_y = max(4, int(h * 0.04))
    max_x = max(4, int(w * 0.04))

    top = 0
    for y in range(max_y):
        if float(np.mean(dark[y, :])) > 0.55:
            top = y + 2
    bottom = h
    for y in range(h - 1, h - 1 - max_y, -1):
        if float(np.mean(dark[y, :])) > 0.55:
            bottom = y - 1
    left = 0
    for x in range(max_x):
        if float(np.mean(dark[:, x])) > 0.55:
            left = x + 2
    right = w
    for x in range(w - 1, w - 1 - max_x, -1):
        if float(np.mean(dark[:, x])) > 0.55:
            right = x - 1

    top, left = min(top, max_y + 2), min(left, max_x + 2)
    bottom, right = max(bottom, h - max_y - 2), max(right, w - max_x - 2)
    if right - left < 80 or bottom - top < 80:
        return pil_img
    if top == 0 and left == 0 and bottom == h and right == w:
        return pil_img
    return pil_img.crop((left, top, right, bottom))


def extract_comic_panels(pil_img: Image.Image, min_area_ratio: float = 0.04) -> List[Image.Image]:
    """Detecta quadros retangulares/poligonais em páginas de mangá escaneadas usando OpenCV."""
    if not HAS_CV2:
        return [pil_img]
    rgb = np.array(pil_img.convert("RGB"))
    h, w = rgb.shape[:2]
    page_area = float(w * h)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    # Binariza destacando as bordas escuras dos quadros
    inv = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 51, 12)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    closed = cv2.morphologyEx(inv, cv2.MORPH_CLOSE, kernel, iterations=2)
    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    boxes: List[Tuple[int, int, int, int]] = []
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        area = bw * bh
        if area < page_area * min_area_ratio:
            continue
        if bw < 140 or bh < 140:
            continue
        # Corte interno proporcional à largura do quadro (cobre traços grossos de páginas em 300 dpi)
        pad_x = max(6, min(28, bw // 45))
        pad_y = max(6, min(28, bh // 45))
        boxes.append((x + pad_x, y + pad_y, x + bw - pad_x, y + bh - pad_y))

    if len(boxes) <= 1:
        return [pil_img]

    # Ordena de cima para baixo, da esquerda para a direita, e apara restos de linha da moldura
    boxes.sort(key=lambda b: (b[1] // max(1, h // 8), b[0]))
    return [_trim_panel_frame(pil_img.crop(b)) for b in boxes]


def split_pose_sheet(pil_img: Image.Image, min_area_ratio: float = 0.035) -> List[Image.Image]:
    """Separa poses individuais de um Model/Pose Sheet de fundo claro, ignorando rótulos de texto pequenos."""
    if not HAS_CV2:
        return [pil_img]
    rgb = np.array(pil_img.convert("RGB"))
    h, w = rgb.shape[:2]
    total_area = float(w * h)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    # Máscara de tudo que não é fundo branco
    _, mask = cv2.threshold(gray, 242, 255, cv2.THRESH_BINARY_INV)
    # Dilata moderadamente para unir partes de uma mesma pose sem colar nos textos distantes
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    merged = cv2.dilate(mask, kernel, iterations=2)
    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    crops: List[Tuple[int, int, int, int]] = []
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        area = bw * bh
        aspect = bw / max(1.0, float(bh))
        # Descarta blocos de texto horizontais rasos ou pequenos demais
        if area < total_area * min_area_ratio or bh < int(h * 0.16) or aspect > 3.2:
            continue
        margin = 12
        crops.append((max(0, x - margin), max(0, y - margin), min(w, x + bw + margin), min(h, y + bh + margin)))

    if len(crops) <= 1:
        return [pil_img]
    crops.sort(key=lambda b: (b[1] // max(1, h // 5), b[0]))
    return [pil_img.crop(b) for b in crops]


def process_folder(
    input_dir: str,
    output_dir: str,
    trigger: str,
    mode: str = "style",
    extract_panels: bool = False,
    split_sheets: bool = False,
    clean_lineart: bool = False,
    extra_tags: str = "",
    studio_json: Optional[str] = None,
    character_id: Optional[str] = None,
    make_zip: bool = True,
    max_images: int = 0,
    resolution: int = 1024,
) -> dict:
    in_path = Path(input_dir)
    out_path = Path(output_dir) / slugify(trigger)
    out_path.mkdir(parents=True, exist_ok=True)

    studio_chars = load_studio_characters(studio_json)
    files = sorted(
        [p for p in in_path.rglob("*") if p.is_file() and p.suffix.lower() in VALID_EXTS],
        key=lambda p: str(p).lower(),
    )

    saved_count = 0
    skipped = []
    for src in files:
        if max_images and saved_count >= max_images:
            break
        try:
            base_img = Image.open(src).convert("RGB")
        except Exception:
            continue

        if extract_panels:
            pieces = extract_comic_panels(base_img)
        elif split_sheets:
            pieces = split_pose_sheet(base_img)
        else:
            pieces = [base_img]

        rel_hint = f"{src.parent.name} {src.stem}"
        for n_piece, piece in enumerate(pieces, 1):
            if max_images and saved_count >= max_images:
                break
            sized = resize_for_training(piece, resolution)
            if sized is None:
                skipped.append(f"{src.name} (parte {n_piece}: {piece.width}x{piece.height})")
                continue
            piece = clean_scanned_lineart(sized) if clean_lineart else sized
            saved_count += 1
            stem_name = f"{slugify(trigger)}_{saved_count:03d}"
            img_dest = out_path / f"{stem_name}.png"
            txt_dest = out_path / f"{stem_name}.txt"
            piece.save(img_dest, format="PNG", optimize=True)
            caption = build_caption(
                mode=mode,
                trigger=trigger,
                source_hint=rel_hint,
                extra_tags=extra_tags,
                characters=studio_chars,
                character_id=character_id,
            )
            txt_dest.write_text(caption, encoding="utf-8")

    zip_file = None
    if make_zip and saved_count > 0:
        zip_file = Path(output_dir) / f"dataset_{slugify(trigger)}.zip"
        with zipfile.ZipFile(zip_file, "w", zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(out_path.iterdir()):
                if item.is_file():
                    zf.write(item, f"{slugify(trigger)}/{item.name}")

    return {
        "saved": saved_count,
        "skipped": skipped,
        "output_dir": str(out_path),
        "zip_path": str(zip_file) if zip_file else None,
        "opencv_active": HAS_CV2,
        "studio_characters_loaded": len(studio_chars),
    }


def main():
    ap = argparse.ArgumentParser(description="Preparador de Dataset OpenCV + BiazziTech AI Studio para LoRAs do projeto")
    ap.add_argument("--input", "-i", required=True, help="Pasta com os desenhos/páginas ou pose sheets")
    ap.add_argument("--output", "-o", default="datasets/processed", help="Pasta de saída do dataset limpo")
    ap.add_argument("--trigger", "-t", default="my_style", help="Palavra de ativação da LoRA (ex.: my_style ou sam_char)")
    ap.add_argument("--mode", choices=["style", "character"], default="style", help="'style' (traço autoral) ou 'character' (personagem)")
    ap.add_argument("--character-id", default="", help="ID da ficha no Studio (quando --mode character)")
    ap.add_argument("--extract-panels", action="store_true", help="Fatia páginas de quadrinhos em quadros individuais")
    ap.add_argument("--split-sheets", action="store_true", help="Separa poses individuais de model sheets")
    ap.add_argument("--clean-lineart", action="store_true", help="Limpa fundo cinza/grafite de páginas escaneadas")
    ap.add_argument("--extra-tags", default="", help="Tags extras fixas de cenário/mídia, se desejar")
    ap.add_argument("--studio-json", default="", help="Caminho opcional do personagens.json do BiazziTech AI Studio")
    ap.add_argument("--resolution", type=int, default=1024,
                    help="1024 para LoRA SDXL (Animagine/Illustrious); 512 para LoRA SD 1.5 (roda no SD local de PC simples)")
    ap.add_argument("--max-images", type=int, default=0, help="Limite opcional de recortes gerados (0 = sem limite)")
    ap.add_argument("--no-zip", action="store_true", help="Não gera o arquivo .zip final")
    args = ap.parse_args()

    res = process_folder(
        input_dir=args.input,
        output_dir=args.output,
        trigger=args.trigger,
        mode=args.mode,
        extract_panels=args.extract_panels,
        split_sheets=args.split_sheets,
        clean_lineart=args.clean_lineart,
        extra_tags=args.extra_tags,
        studio_json=args.studio_json or None,
        character_id=args.character_id or None,
        make_zip=not args.no_zip,
        max_images=args.max_images,
        resolution=args.resolution,
    )
    print(f"[Projeto Dataset] Concluído! {res['saved']} imagens preparadas em: {res['output_dir']}")
    if res["skipped"]:
        print(f"  Ignoradas {len(res['skipped'])} (pequenas demais ou compridas demais para treino):")
        for item in res["skipped"][:20]:
            print(f"    - {item}")
    print(f"  OpenCV ativo: {'SIM' if res['opencv_active'] else 'NÃO (usando fallback Pillow)'}")
    print(f"  Fichas lidas do BiazziTech AI Studio: {res['studio_characters_loaded']}")
    if res["zip_path"]:
        print(f"  Pacote ZIP pronto: {res['zip_path']}")


if __name__ == "__main__":
    main()
