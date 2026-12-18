
        from PIL import Image, ImageDraw, ImageFont


def make_local_2d_card(prompt: str, out_path: str, idx_hint: str = "") -> None:
    img = Image.new("RGB", (1280, 720), (20, 26, 48))
    draw = ImageDraw.Draw(img)

    # Simple 2D background shapes (sky/horizon + sun/planet)
    draw.rectangle([0, 440, 1280, 720], fill=(34, 58, 74))
    draw.ellipse([960, 90, 1160, 290], fill=(245, 196, 81))
    draw.ellipse([140, 140, 260, 260], fill=(92, 168, 255))

    label = f"2D Scene {idx_hint}".strip()
    snippet = prompt[:110]
    draw.text((80, 500), label, fill=(255, 255, 255))
    draw.text((80, 550), snippet, fill=(215, 225, 240))
    img.save(out_path)


def generate_image(prompt: str, out_path: str) -> None:
    # 1) Try Hugging Face if token is configured
    if HF_TOKEN:
        try:
            url = f"https://router.huggingface.co/hf-inference/models/{HF_MODEL}"
            headers = {"Authorization": f"Bearer {HF_TOKEN}"}
            res = requests.post(url, headers=headers, json={"inputs": prompt}, timeout=120)
            if res.status_code == 200 and res.content:
                with open(out_path, "wb") as f:
                    f.write(res.content)
                img = Image.open(out_path).convert("RGB").resize((1280, 720))
                img.save(out_path)
                return
            print(f"HF image fallback ({res.status_code}): {res.text[:160]}")
        except Exception as e:
            print(f"HF image error: {e}")

    # 2) Try Pollinations (no crash on 402/rate-limit)
    try:
        safe_prompt = requests.utils.quote(f"{prompt}, 2d animation background, clean")
        url = f"https://image.pollinations.ai/prompt/{safe_prompt}?width=1280&height=720&nologo=true"
        res = requests.get(url, timeout=60)
        if res.status_code == 200 and res.content:
            with open(out_path, "wb") as f:
                f.write(res.content)
            img = Image.open(out_path).convert("RGB").resize((1280, 720))
            img.save(out_path)
            return
        print(f"Pollinations skipped ({res.status_code})")
    except Exception as e:
        print(f"Pollinations error: {e}")

    # 3) Local 2D fallback so workflow still finishes & produces output.mp4
    make_local_2d_card(prompt, out_path, os.path.basename(out_path))
