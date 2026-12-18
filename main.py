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
VIDEO_TOPIC = os.environ.get("VIDEO_TOPIC", "Indian mythology and dramatic battles").strip()

WIDTH = int(os.environ.get("VIDEO_WIDTH", "1080"))
HEIGHT = int(os.environ.get("VIDEO_HEIGHT", "1920"))
TARGET_SECONDS = int(os.environ.get("TARGET_SECONDS", "60"))

os.makedirs("assets", exist_ok=True)

PALETTES = [
    ((18, 24, 56), (255, 179, 71), (72, 202, 228)),
    ((48, 16, 28), (255, 89, 94), (255, 202, 58)),
    ((14, 42, 46), (129, 236, 236), (255, 159, 243)),
    ((32, 24, 64), (162, 155, 254), (255, 234, 167)),
    ((58, 36, 18), (250, 177, 94), (225, 112, 85)),
]


def extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("JSON not found in model response")
    return json.loads(match.group(0))


def fallback_scenes(topic: str) -> list:
    return [
        {
            "text": f"Aaj ki kahani hai {topic} ke sabse romanchak pal ki.",
            "image_prompt": "mythological golden sky, dramatic vertical 9:16 scene",
        },
        {
            "text": "Shuruwat shant thi, lekin aasman mein achanak badal garajne lage.",
            "image_prompt": "storm clouds, divine lightning, 9:16 composition",
        },
        {
            "text": "Dono paksh aamne-saamne aaye, aur yuddh ki aag bhadak uthi.",
            "image_prompt": "intense battle sparks, crimson aura, vertical 9:16",
        },
        {
            "text": "Ek aisa daav chala gaya jisne poora khel hi palat diya.",
            "image_prompt": "cosmic energy shockwave, dramatic lighting, 9:16",
        },
        {
            "text": "Ant mein satya aur dharm ki jeet ne itihas likh diya.",
            "image_prompt": "sunrise temple glow, triumphant atmosphere, 9:16",
        },
    ]


def generate_script() -> dict:
    if not OPENROUTER_API_KEY:
        return {"title": VIDEO_TOPIC, "scenes": fallback_scenes(VIDEO_TOPIC)}

    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    prompt = (
        f"Topic: {VIDEO_TOPIC}. Ek 5 scenes ka Hindi Shorts/Reels script JSON mein banao. "
        "Har scene ka voiceover 10-12 second bole taaki total ~60s ho. "
        "Sirf valid JSON return karo: "
        '{"title":"...","scenes":[{"text":"...","image_prompt":"stylized mythological scene, vertical 9:16, ..."}]}'
    )

    models = [
        "openrouter/free",
        "~recursive/flint-latest:free",
    ]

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
            data = extract_json(content)
            scenes = data.get("scenes", [])
            if len(scenes) >= 3:
                return data
        except Exception as e:
            print(f"Script model failed ({model}): {e}")

    return {"title": VIDEO_TOPIC, "scenes": fallback_scenes(VIDEO_TOPIC)}


def make_local_2d_card(prompt: str, out_path: str, idx: int = 1) -> None:
    bg, accent1, accent2 = PALETTES[(idx - 1) % len(PALETTES)]
    img = Image.new("RGB", (WIDTH, HEIGHT), bg)
    draw = ImageDraw.Draw(img)

    draw.rectangle([60, 120, WIDTH - 60, 132], fill=accent1)
    draw.text((80, 160), f"SCENE 0{idx}", fill=accent1)

    if idx % 3 == 1:
        draw.ellipse([WIDTH // 2 - 260, 420, WIDTH // 2 + 260, 940], outline=accent1, width=14)
        draw.ellipse([WIDTH // 2 - 140, 540, WIDTH // 2 + 140, 820], fill=accent2)
    elif idx % 3 == 2:
        draw.polygon([(WIDTH // 2, 360), (160, 980), (WIDTH - 160, 980)], outline=accent1, width=14)
        draw.rectangle([260, 740, WIDTH - 260, 940], fill=accent2)
    else:
        for k in range(4):
            y0 = 420 + k * 140
            outline = accent1 if k % 2 == 0 else accent2
            draw.rounded_rectangle([120, y0, WIDTH - 120, y0 + 90], radius=30, outline=outline, width=8)

    draw.rounded_rectangle([60, HEIGHT - 560, WIDTH - 60, HEIGHT - 160], radius=28, fill=(12, 16, 28))
    clean_prompt = prompt.replace("\n", " ").strip()
    wrapped = "\n".join(clean_prompt[i : i + 34] for i in range(0, min(len(clean_prompt), 170), 34))
    draw.text((100, HEIGHT - 500), wrapped, fill=(245, 248, 255))
    img.save(out_path)


def generate_image(prompt: str, out_path: str, idx: int = 1) -> None:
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
        safe_prompt = requests.utils.quote(
            f"{prompt}, scene {idx}, dramatic lighting, vertical 9:16, clean"
        )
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

    make_local_2d_card(prompt, out_path, idx)


async def generate_voice(text: str, out_mp3: str, idx: int = 1) -> None:
    moods = [
        ("+0%", "+0Hz"),
        ("+6%", "+18Hz"),
        ("+14%", "+35Hz"),
        ("-4%", "-15Hz"),
        ("+4%", "+10Hz"),
    ]
    rate, pitch = moods[(idx - 1) % len(moods)]
    communicate = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch)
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
    frames = max(25, int(dur * 25))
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
            "-crf",
            "20",
            "-preset",
            "medium",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            out_clip,
        ],
        check=True,
    )


def main() -> None:
    data = generate_script()
    scenes = list(data.get("scenes", []))
    if not scenes:
        scenes = fallback_scenes(VIDEO_TOPIC)

    fb = fallback_scenes(VIDEO_TOPIC)
    while len(scenes) < 4:
        scenes.append(fb[len(scenes) % len(fb)])

    clips = []
    total_dur = 0.0
    for i, scene in enumerate(scenes, start=1):
        text = scene.get("text", "").strip() or fb[(i - 1) % len(fb)]["text"]
        img_prompt = scene.get("image_prompt", "").strip() or fb[(i - 1) % len(fb)]["image_prompt"]

        img_path = f"assets/scene_{i}.png"
        audio_path = f"assets/voice_{i}.mp3"
        clip_path = f"assets/clip_{i}.mp4"

        print(f"Generating scene {i}: {text}")
        generate_image(img_prompt, img_path, i)
        asyncio.run(generate_voice(text, audio_path, i))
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
            "-crf",
            "20",
            "-preset",
            "medium",
            "-b:v",
            "4000k",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            "output.mp4",
        ],
        check=True,
    )
    print(f"DONE: output.mp4 created (~{total_dur:.1f}s, {WIDTH}x{HEIGHT}, {len(clips)} scenes)")


if __name__ == "__main__":
    main()
            
