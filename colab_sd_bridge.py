#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ponte Remota compatível com /sdapi/v1 para ligar a GPU gratuita do Google Colab / Kaggle
direto no painel local do BiazziTech AI Studio (http://localhost:9090 -> Provedores -> + Provedor personalizado -> Imagens).

Expõe exatamente as rotas esperadas pelo `sd_local.py` do BiazziTech AI Studio:
- GET  /sdcpp/v1/capabilities
- GET  /sdapi/v1/sd-models
- GET  /sdapi/v1/loras
- GET  /sdapi/v1/options
- GET  /sdapi/v1/samplers
- POST /sdapi/v1/txt2img
- POST /sdapi/v1/img2img
"""

import argparse
import base64
import io
import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image


def detect_family(base_model: str, family: str = "auto") -> str:
    if family in ("sdxl", "sd15"):
        return family
    return "sdxl" if "xl" in (base_model or "").lower() else "sd15"


def build_server(base_model: str, vae_model: str, lora_dir: str, port: int, api_key: str = "", family: str = "auto"):
    import torch
    from diffusers import (
        AutoencoderKL,
        StableDiffusionImg2ImgPipeline,
        StableDiffusionPipeline,
        StableDiffusionXLImg2ImgPipeline,
        StableDiffusionXLPipeline,
    )

    fam = detect_family(base_model, family)
    default_dim = 1024 if fam == "sdxl" else 512
    dtype = torch.float16 if torch.cuda.is_available() else torch.float32
    device = "cuda" if torch.cuda.is_available() else "cpu"

    print(f"[Bridge] Carregando {base_model} ({fam.upper()}) em {device}...")
    if fam == "sdxl":
        extra = {"vae": AutoencoderKL.from_pretrained(vae_model, torch_dtype=dtype)} if vae_model else {}
        txt2img = StableDiffusionXLPipeline.from_pretrained(base_model, torch_dtype=dtype, **extra).to(device)
        img2img = StableDiffusionXLImg2ImgPipeline(**txt2img.components)
    else:
        txt2img = StableDiffusionPipeline.from_pretrained(
            base_model, torch_dtype=dtype, safety_checker=None, requires_safety_checker=False
        ).to(device)
        img2img = StableDiffusionImg2ImgPipeline(**txt2img.components)
    lora_root = Path(lora_dir).resolve()
    lora_root.mkdir(parents=True, exist_ok=True)
    gpu_lock = threading.Lock()  # uma geração por vez na GPU (o servidor atende em threads)

    def available_loras():
        return [{"name": p.stem, "path": p.relative_to(lora_root).as_posix()}
                for p in sorted(lora_root.rglob("*.safetensors"))]

    def lora_file(rel_path: str):
        """Arquivo da LoRA dentro de lora_dir (aceita subpastas; recusa caminhos que saem da pasta)."""
        candidate = (lora_root / (rel_path or "")).resolve()
        if candidate.suffix != ".safetensors" or lora_root not in candidate.parents or not candidate.is_file():
            return None
        return candidate

    class Handler(BaseHTTPRequestHandler):
        def _authorized(self) -> bool:
            given = self.headers.get("Authorization") or ""
            return hmac.compare_digest(given.encode(), f"Bearer {api_key}".encode())

        def _send(self, code: int, obj):
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if not self._authorized():
                return self._send(401, {"error": "unauthorized"})
            if self.path == "/sdcpp/v1/capabilities":
                return self._send(200, {"features": ["lora"]})
            if self.path == "/sdapi/v1/sd-models":
                return self._send(200, [{"title": base_model, "model_name": base_model}])
            if self.path == "/sdapi/v1/options":
                return self._send(200, {"sd_model_checkpoint": base_model})
            if self.path == "/sdapi/v1/loras":
                return self._send(200, available_loras())
            if self.path == "/sdapi/v1/samplers":
                return self._send(200, [{"name": "Euler a"}, {"name": "DPM++ 2M"}])
            return self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._authorized():
                return self._send(401, {"error": "unauthorized"})
            if self.path not in ("/sdapi/v1/txt2img", "/sdapi/v1/img2img"):
                return self._send(404, {"error": "not found"})

            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            with gpu_lock:
                image = self._generate(body)
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return self._send(200, {"images": [b64], "parameters": body, "info": ""})

        def _generate(self, body):
            txt2img.unload_lora_weights()
            loras = body.get("lora") or []
            adapter_names, weights = [], []
            for idx, item in enumerate(loras):
                f = lora_file(item.get("path") or "")
                if f:
                    aname = f"lora_{idx}"
                    txt2img.load_lora_weights(str(f.parent), weight_name=f.name, adapter_name=aname)
                    adapter_names.append(aname)
                    weights.append(float(item.get("multiplier", 0.8)))
            if adapter_names:
                txt2img.set_adapters(adapter_names, adapter_weights=weights)

            prompt = body.get("prompt") or ""
            neg = body.get("negative_prompt") or ""
            w = int(body.get("width") or default_dim)
            h = int(body.get("height") or default_dim)
            steps = max(12, int(body.get("steps") or 24))
            cfg = float(body.get("cfg_scale") or 6.5)
            if cfg <= 1.5 and not any("lcm" in (x.get("path") or "").lower() for x in loras):
                cfg, steps = 6.5, 24  # Ajusta caso o painel tenha mandado defaults do modo rápido sem LCM

            if self.path.endswith("/img2img") and body.get("init_images"):
                raw_ref = base64.b64decode(body["init_images"][0].split(",", 1)[-1])
                init_im = Image.open(io.BytesIO(raw_ref)).convert("RGB").resize((w, h))
                strength = float(body.get("denoising_strength") or 0.6)
                return img2img(prompt=prompt, negative_prompt=neg, image=init_im, strength=strength,
                               num_inference_steps=steps, guidance_scale=cfg).images[0]
            return txt2img(prompt=prompt, negative_prompt=neg, width=w, height=h,
                           num_inference_steps=steps, guidance_scale=cfg).images[0]

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def main():
    ap = argparse.ArgumentParser(description="Servidor SDXL / SD 1.5 + LoRA remoto compatível com BiazziTech AI Studio")
    ap.add_argument("--base-model", default="cagliostrolab/animagine-xl-3.1")
    ap.add_argument("--family", choices=["auto", "sdxl", "sd15"], default="auto")
    ap.add_argument("--vae-model", default="madebyollin/sdxl-vae-fp16-fix")
    ap.add_argument("--lora-dir", default="output")
    ap.add_argument("--port", type=int, default=7860)
    ap.add_argument("--api-key", default="", help="Chave exigida pelo servidor (vazio = gera uma aleatória)")
    args = ap.parse_args()
    if not args.api_key:
        # o túnel é público: sem chave, qualquer um que achar a URL usaria a sua GPU
        args.api_key = secrets.token_urlsafe(18)
    print(f"[Bridge] Chave para cadastrar no Studio: {args.api_key}")
    srv = build_server(args.base_model, args.vae_model, args.lora_dir, args.port, args.api_key, args.family)
    print(f"[Bridge] Escutando em http://0.0.0.0:{args.port} (conecte um túnel cloudflared/ngrok no Colab)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
