#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Treinador enxuto de LoRA para Google Colab / Kaggle (GPU T4 16 GB):
- SDXL (Animagine XL 3.1 / Illustrious XL), resolução 1024: melhor qualidade; no PC simples só pela ponte do Colab.
- SD 1.5 (qualquer modelo base anime de SD 1.5), resolução 512: roda no SD local (Vulkan) de PC simples.

Por que cabe numa GPU gratuita:
1. Pré-calcula os embeddings de texto e os latentes do VAE e tira text encoders + VAE da GPU antes do treino.
2. Treina só os adaptadores LoRA da UNet (PEFT) com gradient checkpointing + AdamW 8-bit (bitsandbytes).

Saída: .safetensors no formato kohya (lora_unet_*), o que o stable-diffusion.cpp (SD local do Studio),
o AUTOMATIC1111/Forge e o diffusers carregam. O alpha já vai aplicado nos pesos (escala 1 no arquivo).
"""

import argparse
import gc
import random
from pathlib import Path

from PIL import Image

from meggido_lora.imaging import resize_for_training


def collect_pairs(dataset_dir: str):
    root = Path(dataset_dir)
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    pairs = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in exts:
            txt = p.with_suffix(".txt")
            caption = txt.read_text(encoding="utf-8").strip() if txt.is_file() else root.name
            pairs.append((p, caption))
    if not pairs:
        raise RuntimeError(f"Nenhuma imagem encontrada em: {dataset_dir}")
    return pairs


def detect_family(base_model: str, family: str = "auto") -> str:
    if family in ("sdxl", "sd15"):
        return family
    return "sdxl" if "xl" in (base_model or "").lower() else "sd15"


def kohya_state_dict(peft_state_dict, rank: int, alpha: float):
    """PEFT (UNet) -> kohya. O fator alpha/rank do treino vai para os pesos 'up', e o alpha salvo = rank (escala 1)."""
    from diffusers.utils import convert_state_dict_to_kohya

    scale = float(alpha) / float(rank)
    sd = {}
    for k, v in peft_state_dict.items():
        v = v.detach().float().cpu().contiguous()
        if ".lora_B." in k and scale != 1.0:
            v = v * scale
        sd["unet." + k] = v.half()
    return convert_state_dict_to_kohya(sd)


def train(args):
    import torch
    import torch.nn.functional as F
    from torchvision import transforms
    from diffusers import AutoencoderKL, DDPMScheduler, StableDiffusionPipeline, StableDiffusionXLPipeline
    from peft import LoraConfig, get_peft_model_state_dict
    from safetensors.torch import save_file

    family = detect_family(args.base_model, args.family)
    resolution = args.resolution or (1024 if family == "sdxl" else 512)
    if torch.cuda.is_available():
        device, dtype = "cuda", torch.float16
    elif args.allow_cpu:
        device, dtype = "cpu", torch.float32  # só para testes com modelos minúsculos
    else:
        raise RuntimeError("GPU CUDA não detectada! Rode no Google Colab ou Kaggle com acelerador GPU T4 ligado.")

    pairs = collect_pairs(args.dataset)
    print(f"[1/4] Dataset: {len(pairs)} imagens de '{args.dataset}' | {family.upper()} em {resolution}px")

    print(f"[2/4] Carregando VAE e text encoders de '{args.base_model}' para pré-calcular latentes...")
    if family == "sdxl":
        extra = {}
        if args.vae_model:
            extra["vae"] = AutoencoderKL.from_pretrained(args.vae_model, torch_dtype=dtype)
        pipe = StableDiffusionXLPipeline.from_pretrained(args.base_model, torch_dtype=dtype, **extra)
        encoders = [pipe.text_encoder, pipe.text_encoder_2]
    else:
        pipe = StableDiffusionPipeline.from_pretrained(args.base_model, torch_dtype=dtype, safety_checker=None,
                                                       requires_safety_checker=False)
        encoders = [pipe.text_encoder]
    vae = pipe.vae.to(device)
    for m in [vae] + encoders:
        m.to(device)
        m.requires_grad_(False)

    to_tensor = transforms.Compose([transforms.ToTensor(), transforms.Normalize([0.5], [0.5])])
    cached, skipped = [], 0
    with torch.no_grad():
        for img_path, caption in pairs:
            im = resize_for_training(Image.open(img_path).convert("RGB"), resolution)
            if im is None:
                skipped += 1
                continue
            nw, nh = im.size
            px = to_tensor(im).unsqueeze(0).to(device, dtype=dtype)
            latents = vae.encode(px).latent_dist.sample() * vae.config.scaling_factor
            item = {"latents": latents.cpu()}
            if family == "sdxl":
                prompt_embeds, _, pooled, _ = pipe.encode_prompt(
                    prompt=caption, device=device, num_images_per_prompt=1, do_classifier_free_guidance=False)
                item["pooled_embeds"] = pooled.cpu()
                item["time_ids"] = torch.tensor([[nh, nw, 0, 0, nh, nw]], dtype=dtype)
            else:
                prompt_embeds, _ = pipe.encode_prompt(caption, device, 1, False)
            item["prompt_embeds"] = prompt_embeds.cpu()
            cached.append(item)
    if not cached:
        raise RuntimeError("Nenhuma imagem serviu para treino (todas pequenas ou compridas demais).")
    if skipped:
        print(f"  {skipped} imagem(ns) ignorada(s): pequenas ou compridas demais para {resolution}px.")

    unet = pipe.unet
    noise_scheduler = DDPMScheduler.from_pretrained(args.base_model, subfolder="scheduler")
    del pipe, vae, encoders
    gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()

    print(f"[3/4] LoRA na UNet (rank={args.rank}, alpha={args.alpha}, lr={args.lr})...")
    unet.to(device, dtype=dtype)
    unet.requires_grad_(False)
    if device == "cuda":
        unet.enable_gradient_checkpointing()
    unet.add_adapter(LoraConfig(r=args.rank, lora_alpha=args.alpha, init_lora_weights="gaussian",
                                target_modules=["to_k", "to_q", "to_v", "to_out.0"]))
    trainable = [p for p in unet.parameters() if p.requires_grad]
    for p in trainable:
        p.data = p.data.float()  # pesos treináveis em fp32 para estabilidade

    try:
        import bitsandbytes as bnb
        if device != "cuda":
            raise ImportError
        optimizer = bnb.optim.AdamW8bit(trainable, lr=args.lr, weight_decay=1e-2)
    except Exception:
        optimizer = torch.optim.AdamW(trainable, lr=args.lr, weight_decay=1e-2)

    use_amp = device == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    def save_lora(tag: str):
        sd = kohya_state_dict(get_peft_model_state_dict(unet), args.rank, args.alpha)
        target = out_dir / f"{args.output_name}{tag}.safetensors"
        save_file(sd, str(target), metadata={
            "ss_network_module": "networks.lora", "ss_network_dim": str(args.rank), "ss_network_alpha": str(args.rank),
            "ss_base_model_version": "sdxl_base_v1-0" if family == "sdxl" else "sd_v1",
            "ss_sd_model_name": args.base_model, "my_style_trained_alpha": str(args.alpha),
        })
        print(f"  -> LoRA salva: {target}")
        return target

    total_steps = args.epochs * len(cached)
    print(f"[4/4] Treinando: {args.epochs} épocas ({total_steps} passos)...")
    step = 0
    unet.train()
    for epoch in range(1, args.epochs + 1):
        random.shuffle(cached)
        epoch_loss = 0.0
        optimizer.zero_grad(set_to_none=True)
        for idx, item in enumerate(cached, 1):
            latents = item["latents"].to(device, dtype=dtype)
            noise = torch.randn_like(latents)
            timesteps = torch.randint(0, noise_scheduler.config.num_train_timesteps, (1,), device=device).long()
            noisy = noise_scheduler.add_noise(latents, noise, timesteps)
            kwargs = {}
            if family == "sdxl":
                kwargs["added_cond_kwargs"] = {"text_embeds": item["pooled_embeds"].to(device, dtype=dtype),
                                               "time_ids": item["time_ids"].to(device, dtype=dtype)}
            with torch.autocast(device_type=device, dtype=dtype, enabled=use_amp):
                pred = unet(noisy, timesteps, encoder_hidden_states=item["prompt_embeds"].to(device, dtype=dtype),
                            **kwargs).sample
            if noise_scheduler.config.prediction_type == "epsilon":
                target = noise
            else:
                target = noise_scheduler.get_velocity(latents, noise, timesteps)
            loss = F.mse_loss(pred.float(), target.float()) / args.grad_accum
            scaler.scale(loss).backward()
            epoch_loss += loss.item() * args.grad_accum
            step += 1
            if idx % args.grad_accum == 0 or idx == len(cached):
                scaler.step(optimizer)
                scaler.update()
                optimizer.zero_grad(set_to_none=True)
        print(f"  Época {epoch:02d}/{args.epochs:02d} | passo {step}/{total_steps} | loss médio: {epoch_loss / len(cached):.4f}")
        if args.save_every > 0 and epoch % args.save_every == 0 and epoch < args.epochs:
            save_lora(f"_ep{epoch:02d}")

    final = save_lora("")
    print(f"\nTreino finalizado! LoRA {family.upper()} pronta em: {final}")
    if family == "sd15":
        print("Para o SD local do Studio: copie para ~/.biazzitech/sdlocal/models/loras e use com um modelo SD 1.5.")
    return {"lora": str(final), "family": family, "unet": unet, "images": len(cached)}


def build_parser():
    ap = argparse.ArgumentParser(description="Treinador enxuto de LoRA SDXL / SD 1.5 para Projeto (Colab / Kaggle)")
    ap.add_argument("--dataset", "-d", required=True, help="Pasta com as imagens e legendas .txt")
    ap.add_argument("--base-model", default="cagliostrolab/animagine-xl-3.1",
                    help="Modelo base do HuggingFace (SDXL: cagliostrolab/animagine-xl-3.1; SD 1.5: um modelo anime SD 1.5)")
    ap.add_argument("--family", choices=["auto", "sdxl", "sd15"], default="auto",
                    help="auto = SDXL se o nome do modelo tiver 'xl'")
    ap.add_argument("--vae-model", default="madebyollin/sdxl-vae-fp16-fix", help="VAE do SDXL (ignorado no SD 1.5)")
    ap.add_argument("--output-dir", "-o", default="output", help="Pasta onde salvar os .safetensors")
    ap.add_argument("--output-name", "-n", default="my_style", help="Nome do arquivo .safetensors final")
    ap.add_argument("--resolution", type=int, default=0, help="0 = 1024 (SDXL) ou 512 (SD 1.5)")
    ap.add_argument("--rank", type=int, default=32, help="Rank da LoRA (16 p/ personagem, 32 p/ estilo)")
    ap.add_argument("--alpha", type=int, default=16, help="Alpha da LoRA (geralmente metade do rank)")
    ap.add_argument("--epochs", type=int, default=12, help="Épocas (12 para ~25-35 imagens)")
    ap.add_argument("--lr", type=float, default=1e-4, help="Learning rate")
    ap.add_argument("--grad-accum", type=int, default=2, help="Acumulação de gradiente")
    ap.add_argument("--save-every", type=int, default=4, help="Salva checkpoint intermediário a cada N épocas")
    ap.add_argument("--allow-cpu", action="store_true", help=argparse.SUPPRESS)  # testes com modelos minúsculos
    return ap


def main():
    train(build_parser().parse_args())


if __name__ == "__main__":
    main()
