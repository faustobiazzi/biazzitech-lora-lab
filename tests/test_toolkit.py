import json
import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from meggido_lora.presets_90s import build_prompt
from meggido_lora.studio_bridge import (
    build_caption,
    detect_characters_in_text,
    load_studio_characters,
    register_lora_in_studio,
)
import prep_dataset


class ToolkitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.chars_file = self.root / "personagens.json"
        self.chars_file.write_text(
            json.dumps(
                {
                    "characters": [
                        {
                            "id": "Alex",
                            "name": "Alex Silva",
                            "aliases": ["Dan"],
                            "look": "young man, glasses, spiky light hair, anime, smirk",
                            "trigger": "Alex_my_style",
                        },
                        {
                            "id": "sam",
                            "name": "Sam",
                            "aliases": ["Sam"],
                            "look": "muscular young man, spiky red hair, neck scar",
                            "trigger": "sam_char",
                        },
                    ]
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_presets_90s_prompt_builder(self):
        out = build_prompt(
            "1boy standing in rain",
            preset="style_anime_90s", presets_override={"style_anime_90s": {"positive_prefix": "masterpiece, 1990s (style)", "artist_blend": ""}},
            trigger="my_style",
            extra_refs=["blade_of_the_immortal"],
        )
        self.assertTrue(out["prompt"].startswith("my_style, masterpiece"))
        self.assertIn("hirano kouta", out["prompt"])
        self.assertIn("samura hiroaki", out["prompt"])
        self.assertIn("plastic skin", out["negative"])

        pb = build_prompt("ronin alley", preset="style_manga_pb", presets_override={"style_manga_pb": {"positive_prefix": "monochrome, manga", "artist_blend": ""}})
        self.assertIn("samura hiroaki", pb["prompt"])

    def test_studio_bridge_detect_and_captions(self):
        chars = load_studio_characters(str(self.chars_file))
        found = detect_characters_in_text("Lutas/Sam vs Dan_01", chars)
        self.assertEqual({c["id"] for c in found}, {"Alex", "sam"})

        # Modo estilo remove a palavra 'anime' mas mantém a aparência física dos dois personagens
        cap_style = build_caption("style", "my_style", "Sam vs Dan", "rain, street", chars)
        self.assertIn("my_style", cap_style)
        self.assertIn("glasses", cap_style)
        self.assertIn("neck scar", cap_style)
        self.assertNotIn("anime", cap_style)

        # Modo personagem usa apenas a trigger + cena variável
        cap_char = build_caption("character", "", "qualquer", "smiling, sitting", chars, character_id="Alex")
        self.assertEqual(cap_char, "Alex_my_style, smiling, sitting")

        ok = register_lora_in_studio("Alex", "Alex_my_style.safetensors", "Alex_my_style", 0.85, str(self.chars_file))
        self.assertTrue(ok)
        reloaded = load_studio_characters(str(self.chars_file))
        dan = next(c for c in reloaded if c["id"] == "Alex")
        self.assertEqual((dan["lora"], dan["lora_weight"]), ("Alex_my_style.safetensors", 0.85))

    def test_prep_dataset_generates_png_txt_and_zip(self):
        raw_dir = self.root / "raw"
        out_dir = self.root / "out"
        raw_dir.mkdir()
        im = Image.new("RGB", (600, 800), (235, 235, 235))
        im.save(raw_dir / "Alex_estudo.jpg", quality=90)

        res = prep_dataset.process_folder(
            input_dir=str(raw_dir),
            output_dir=str(out_dir),
            trigger="my_style",
            mode="style",
            clean_lineart=True,
            studio_json=str(self.chars_file),
            make_zip=True,
        )
        self.assertEqual(res["saved"], 1)
        self.assertTrue(os.path.isfile(res["zip_path"]))
        txt = (Path(res["output_dir"]) / "my_style_001.txt").read_text(encoding="utf-8")
        self.assertIn("my_style", txt)
        self.assertIn("glasses", txt)  # 'Alex_estudo' acha a ficha 'Alex Silva' pelo primeiro nome

    def test_prep_skips_unusable_pieces_and_keeps_aspect(self):
        raw_dir = self.root / "raw2"
        raw_dir.mkdir()
        Image.new("RGB", (1200, 600), (255, 255, 255)).save(raw_dir / "largo.png")
        Image.new("RGB", (1200, 150), (255, 255, 255)).save(raw_dir / "tira.png")      # 8:1
        Image.new("RGB", (300, 300), (255, 255, 255)).save(raw_dir / "miniatura.png")  # ampliaria 3,4x
        res = prep_dataset.process_folder(str(raw_dir), str(self.root / "out2"), "my_style", make_zip=False)
        self.assertEqual(res["saved"], 1)
        self.assertEqual(len(res["skipped"]), 2)
        with Image.open(Path(res["output_dir"]) / "my_style_001.png") as im:
            self.assertEqual(im.size, (1472, 704))  # 2:1 mantido (múltiplos de 64, área ~1024²)
        res512 = prep_dataset.process_folder(str(raw_dir), str(self.root / "out3"), "my_style", make_zip=False,
                                             resolution=512)
        self.assertEqual(res512["saved"], 2)  # em 512 a miniatura serve


class ImagingTest(unittest.TestCase):
    def test_fit_size(self):
        from meggido_lora.imaging import fit_size
        self.assertEqual(fit_size(1024, 1024), (1024, 1024))
        self.assertEqual(fit_size(3000, 4000), (896, 1152))
        self.assertEqual(fit_size(800, 600, 512), (576, 448))
        self.assertIsNone(fit_size(1024, 200))   # comprida demais
        self.assertIsNone(fit_size(300, 300))    # pequena demais para 1024


class TrainingHelpersTest(unittest.TestCase):
    def test_family_detection(self):
        import train_lora
        import colab_sd_bridge
        self.assertEqual(train_lora.detect_family("cagliostrolab/animagine-xl-3.1"), "sdxl")
        self.assertEqual(train_lora.detect_family("Meina/MeinaMix_V11"), "sd15")
        self.assertEqual(train_lora.detect_family("qualquer", "sdxl"), "sdxl")
        self.assertEqual(colab_sd_bridge.detect_family("cagliostrolab/animagine-xl-3.1"), "sdxl")
        self.assertEqual(colab_sd_bridge.detect_family("Meina/MeinaMix_V11"), "sd15")

    def test_panel_frame_trim_and_512_denoise(self):
        from PIL import ImageDraw
        # Página sintética com 2 quadros de moldura grossa (16 px) + sujeira cinza leve
        page = Image.new("RGB", (1000, 1400), (238, 236, 230))
        d = ImageDraw.Draw(page)
        for y0, y1 in ((40, 660), (720, 1340)):
            d.rectangle([40, y0, 960, y1], outline=(10, 10, 10), width=16)
            d.ellipse([380, y0 + 180, 620, y0 + 420], outline=(15, 15, 15), width=6)
        panels = prep_dataset.extract_comic_panels(page)
        if prep_dataset.HAS_CV2:
            self.assertEqual(len(panels), 2)
            # Os 4 cantos do quadro recortado devem ser fundo claro (sem a moldura preta de 16 px)
            p0 = panels[0]
            for cx, cy in ((2, 2), (p0.width - 3, 2), (2, p0.height - 3), (p0.width - 3, p0.height - 3)):
                self.assertGreater(p0.getpixel((cx, cy))[0], 200)
        cleaned512 = prep_dataset.clean_scanned_lineart(Image.new("RGB", (512, 512), (235, 235, 235)))
        self.assertEqual(cleaned512.getpixel((10, 10)), (255, 255, 255))

    def test_kohya_export_bakes_alpha(self):
        try:
            import torch
            import diffusers  # noqa: F401
        except ImportError:
            self.skipTest("torch/diffusers não instalados (só no Colab ou com requirements-train.txt)")
        import train_lora
        peft_sd = {
            "down_blocks.0.attentions.0.transformer_blocks.0.attn1.to_q.lora_A.weight": torch.ones(4, 8),
            "down_blocks.0.attentions.0.transformer_blocks.0.attn1.to_q.lora_B.weight": torch.ones(8, 4),
        }
        sd = train_lora.kohya_state_dict(peft_sd, rank=4, alpha=2)
        base = "lora_unet_down_blocks_0_attentions_0_transformer_blocks_0_attn1_to_q"
        self.assertEqual(float(sd[base + ".lora_up.weight"][0, 0]), 0.5)   # alpha/rank aplicado
        self.assertEqual(float(sd[base + ".lora_down.weight"][0, 0]), 1.0)
        self.assertEqual(int(sd[base + ".alpha"]), 4)                        # alpha = rank -> escala 1


if __name__ == "__main__":
    unittest.main()
