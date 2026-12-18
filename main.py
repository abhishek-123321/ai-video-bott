import asyncio
import json
import os
import re
import subprocess
import edge_tts
import requests
from PIL import Image, ImageDraw

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
HF_TOKEN = os.environ.get("HF_TOKEN", "").strip()
HF_MODEL = os.environ.get("HF_MODEL", "black-forest-labs/FLUX.1-schnell").strip()
VOICE = os.environ.get("TTS_VOICE", "hi-IN-SwaraNeural").strip()

WIDTH = int(os.environ.get("VIDEO_WIDTH", "1080"))
HEIGHT = int(os.environ.get("VIDEO_HEIGHT", "1920"))
TARGET_SECONDS = int(os.environ.get("TARGET_SECONDS", "60"))

os.makedirs("assets", exist_ok=True)


def extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("JSON not found in model response")
    return json.loads(match.group(0))


def generate_script() -> dict:
    if not OPENROUTER_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY secret missing")

    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    prompt = (
        "Ek 5 scenes ka Hindi facts Shorts/Reels script JSON mein banao. "
        "Har scene ka voiceover lagbhag 10-12 second bole taaki total ~60s ho. "
        "Sirf valid JSON return karo: "
        '{"title":"...","scenes":[{"text":"...","image_prompt":"flat 2D cartoon style, vertical 9:16, ..."}]}'
    )

    models = [
        "openrouter/free",
        "~recursive/flint-latest:free",
    ]
    last_err = None

    for model in models:
        try:
            res = requests.post(
                url,
                headers=headers,
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=90,
            )
            res.raise_for_status()
            content = res.json()["choices"][0]["message"]["content"]
            return extract_json(content)
        except Exception as e:
            last_err = e
            print(f"Script model failed ({model}): {e}")

    raise RuntimeError(f"All script models failed: {last_err}")


def make_local_2d_card(prompt: str, out_path: str, idx_hint: str = "") -> None:
    img = Image.new("RGB", (WIDTH, HEIGHT), (20, 26, 48))
    draw = ImageDraw.Draw(img)
    ground_y = int(HEIGHT * 0.65)
    draw.rectangle([0, ground_y, WIDTH, HEIGHT], fill=(34, 58, 74))
    draw.ellipse([WIDTH - 280, 140, WIDTH - 80, 340], fill=(245, 196, 81))
    draw.ellipse([90, 220, 250, 380], fill=(92, 168, 255))
    draw.text((70, ground_y + 70), f"2D Scene {idx_hint}".strip(), fill=(255, 255, 255))
    draw.text((70, ground_y + 130), prompt[:70], fill=(215, 225, 240))
    img.save(out_path)


def generate_image(prompt: str, out_path: str) -> None:
    if HF_TOKEN:
        try:
            url = f"https://router.huggingface.co/hf-inference/models/{HF_MODEL}"
            headers = {"Authorization": f"Bearer {HF_TOKEN}"}
            res = requests.post(url, headers=headers, json={"inputs": prompt}, timeout=120)
            if res.status_code == 200 and res.content:
                with open(out_path, "wb") as f:
                    f.write(res.content)
                Image.open(out_path).convert("RGB").resize((WIDTH, HEIGHT)).save(out_path)
                return
            print(f"HF image fallback ({res.status_code}): {res.text[:160]}")
        except Exception as e:
            print(f"HF error: {e}")

    try:
        safe_prompt = requests.utils.quote(f"{prompt}, 2d animation background, vertical 9:16, clean")
        url = f"https://image.pollinations.ai/prompt/{safe_prompt}?width={WIDTH}&height={HEIGHT}&nologo=true"
        res = requests.get(url, timeout=60)
        if res.status_code == 200 and res.content:
            with open(out_path, "wb") as f:
                f.write(res.content)
            Image.open(out_path).convert("RGB").resize((WIDTH, HEIGHT)).save(out_path)
            return
        print(f"Pollinations skipped ({res.status_code})")
    except Exception as e:
        print(f"Pollinations error: {e}")

    make_local_2d_card(prompt, out_path, os.path.basename(out_path))


async def generate_voice(text: str, out_mp3: str) -> None:
    communicate = edge_tts.Communicate(text, VOICE)
    await communicate.save(out_mp3)


def get_duration(file_path: str) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        file_path,
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return max(2.0, float(out))


def make_scene_clip(img_path: str, audio_path: str, out_clip: str, idx: int) -> None:
    dur = get_duration(audio_path) + 0.4
    frames = int(dur * 25)
    zoom_expr = "min(zoom+0.0012,1.15)" if idx % 2 == 1 else "if(eq(on,1),1.15,max(zoom-0.0012,1.0))"

    vf = (
        f"zoompan=z='{zoom_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={frames}:s={WIDTH}x{HEIGHT}:fps=25,format=yuv420p"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-i",
            img_path,
            "-i",
            audio_path,
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            out_clip,
        ],
        check=True,
    )


def main() -> None:
    data = generate_script()
    scenes = data.get("scenes", [])
    if not scenes:
        raise RuntimeError("No scenes returned")

    clips = []
    total_dur = 0.0
    for i, scene in enumerate(scenes, start=1):
        text = scene.get("text", "").strip()
        img_prompt = scene.get("image_prompt", "flat 2D cartoon scene").strip()

        img_path = f"assets/scene_{i}.png"
        audio_path = f"assets/voice_{i}.mp3"
        clip_path = f"assets/clip_{i}.mp4"

        print(f"Generating scene {i}: {text}")
        generate_image(img_prompt, img_path)
        asyncio.run(generate_voice(text, audio_path))
        make_scene_clip(img_path, audio_path, clip_path, i)
        clips.append(clip_path)
        total_dur += get_duration(clip_path)

    concat_file = "assets/clips.txt"
    with open(concat_file, "w") as f:
        for c in clips:
            f.write(f"file '{os.path.basename(c)}'\n")

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            concat_file,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            "output.mp4",
        ],
        check=True,
    )
    print(f"DONE: output.mp4 created (~{total_dur:.1f}s, {WIDTH}x{HEIGHT})")


if __name__ == "__main__":
    main()
            
