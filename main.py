import asyncio
import json
import os
import re
import subprocess
import time
import edge_tts
import requests
from PIL import Image, ImageDraw

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
HF_TOKEN = os.environ.get("HF_TOKEN", "").strip()
HF_MODEL = os.environ.get("HF_MODEL", "black-forest-labs/FLUX.1-schnell").strip()
VOICE = os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural").strip()
VIDEO_TOPIC = os.environ.get("VIDEO_TOPIC", "Mahabharat - har mukhya patra ki alag kahani").strip()

WIDTH = int(os.environ.get("VIDEO_WIDTH", "1080"))
HEIGHT = int(os.environ.get("VIDEO_HEIGHT", "1920"))
TARGET_SECONDS = int(os.environ.get("TARGET_SECONDS", "330"))
SCENES_PER_CHAR = int(os.environ.get("SCENES_PER_CHAR", "3"))

os.makedirs("assets", exist_ok=True)

CHARACTERS = [
    ("Karna", "tyag, danveerata aur abhiman ka dwand"),
    ("Arjuna", "dharma, krodh aur Kurukshetra ka sankat"),
    ("Draupadi", "sabha ka apmaan aur agni pratigya"),
    ("Bhishma", "pratigya, kartavya aur vivashata"),
    ("Krishna", "neeti, Geeta gyan aur leela"),
    ("Shakuni", "chal, chhal aur Hastinapur ka vinash"),
]

CHAR_VOICES = {
    "Karna": "hi-IN-MadhurNeural",
    "Arjuna": "hi-IN-MadhurNeural",
    "Draupadi": "hi-IN-SwaraNeural",
    "Bhishma": "hi-IN-MadhurNeural",
    "Krishna": "hi-IN-MadhurNeural",
    "Shakuni": "hi-IN-MadhurNeural",
}

EMOTION_VOICE = {
    "anger": ("+14%", "+35Hz", "+10%"),
    "heroic": ("+8%", "+20Hz", "+8%"),
    "cunning": ("-4%", "+12Hz", "+0%"),
    "sorrow": ("-12%", "-22Hz", "-6%"),
    "calm": ("-5%", "-8Hz", "-4%"),
}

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


def fallback_character_scenes(character: str, arc: str, count: int) -> list:
    base = [
        {
            "character": character,
            "emotion": "heroic",
            "text": f"{character} ki kahani {arc} se shuru hoti hai, jahan har faisla itihas badalta hai.",
            "image_prompt": f"{character} standing in royal Kurukshetra armor, dramatic golden rays",
        },
        {
            "character": character,
            "emotion": "anger",
            "text": f"Jab apmaan aur sankat samne aaya, to {character} ke bheetar ka krodh jag utha.",
            "image_prompt": f"{character} intense battle expression, crimson lightning, sparks",
        },
        {
            "character": character,
            "emotion": "sorrow",
            "text": f"Ant mein jeet ho ya haar, {character} ke dil ka dard hamesha amar raha.",
            "image_prompt": f"{character} alone under twilight sky, emotional shadow, temple ruins",
        },
    ]
    return [dict(base[i % len(base)]) for i in range(count)]


def generate_character_scenes(character: str, arc: str, count: int) -> list:
    if not OPENROUTER_API_KEY:
        return fallback_character_scenes(character, arc, count)

    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    prompt = (
        f"Mahabharat kahani series ke liye {character} ({arc}) par {count} scenes ka Hindi script JSON mein banao. "
        "Har scene ka voiceover 16-20 second bole (3-4 bhavnatmak vakya). "
        "emotion sirf inme se ek ho: anger, heroic, cunning, sorrow, calm. "
        "Sirf valid JSON return karo: "
        '{"scenes":[{"emotion":"heroic","text":"...","image_prompt":"..."}]}'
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
            if scenes:
                cleaned = []
                for s in scenes[:count]:
                    cleaned.append(
                        {
                            "character": character,
                            "emotion": (s.get("emotion") or "calm").strip().lower(),
                            "text": (s.get("text") or "").strip(),
                            "image_prompt": (s.get("image_prompt") or f"{character} mythological scene").strip(),
                        }
                    )
                return cleaned
        except Exception as e:
            print(f"Script model failed for {character} ({model}): {e}")

    return fallback_character_scenes(character, arc, count)


def wrap_lines(text: str, width: int = 34, max_lines: int = 6) -> str:
    words = re.sub(r"\s+", " ", text).strip().split(" ")
    lines = []
    cur = ""
    for w in words:
        test = f"{cur} {w}".strip()
        if len(test) <= width:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return "\n".join(lines)


def make_local_2d_card(character: str, emotion: str, text: str, out_path: str, idx: int) -> None:
    bg, accent1, accent2 = PALETTES[(idx - 1) % len(PALETTES)]
    img = Image.new("RGB", (WIDTH, HEIGHT), bg)
    draw = ImageDraw.Draw(img)

    draw.rectangle([60, 110, WIDTH - 60, 124], fill=accent1)
    draw.text((80, 155), f"SCENE {idx:02d}  |  {character.upper()}  |  {emotion.upper()}", fill=accent1)

    if idx % 3 == 1:
        draw.ellipse([WIDTH // 2 - 270, 410, WIDTH // 2 + 270, 950], outline=accent1, width=14)
        draw.ellipse([WIDTH // 2 - 140, 540, WIDTH // 2 + 140, 820], fill=accent2)
    elif idx % 3 == 2:
        draw.polygon([(WIDTH // 2, 350), (150, 980), (WIDTH - 150, 980)], outline=accent1, width=14)
        draw.rectangle([260, 740, WIDTH - 260, 940], fill=accent2)
    else:
        for k in range(4):
            y0 = 420 + k * 140
            outline = accent1 if k % 2 == 0 else accent2
            draw.rounded_rectangle([120, y0, WIDTH - 120, y0 + 90], radius=30, outline=outline, width=8)

    draw.rounded_rectangle([60, HEIGHT - 620, WIDTH - 60, HEIGHT - 140], radius=28, fill=(12, 16, 28))
    draw.text((100, HEIGHT - 565), f"{character} — {emotion}", fill=accent2)
    wrapped = wrap_lines(text, width=36, max_lines=7)
    draw.text((100, HEIGHT - 505), wrapped, fill=(245, 248, 255))
    img.save(out_path)


def _is_valid_image_bytes(data: bytes) -> bool:
    if not data or len(data) < 2000:
        return False
    head = data[:64].lstrip().lower()
    if head.startswith(b"<!doctype") or head.startswith(b"<html") or head.startswith(b"{"):
        return False
    return True


def generate_image(character: str, emotion: str, prompt: str, text: str, out_path: str, idx: int) -> None:
    full_prompt = (
        f"{character}, Mahabharat mythology, {emotion} expression, {prompt}, "
        f"scene {idx}, dramatic lighting, vertical 9:16, no text, no watermark"
    )

    if HF_TOKEN:
        url = f"https://router.huggingface.co/hf-inference/models/{HF_MODEL}"
        headers = {"Authorization": f"Bearer {HF_TOKEN}"}
        for attempt in range(2):
            try:
                res = requests.post(url, headers=headers, json={"inputs": full_prompt}, timeout=120)
                ctype = (res.headers.get("content-type") or "").lower()
                if res.status_code == 200 and "image" in ctype and _is_valid_image_bytes(res.content):
                    with open(out_path, "wb") as f:
                        f.write(res.content)
                    Image.open(out_path).convert("RGB").resize((WIDTH, HEIGHT)).save(out_path)
                    print(f"[IMG OK][HF] scene {idx}")
                    return
                print(f"[IMG FAIL][HF] scene {idx} status={res.status_code} ctype={ctype} body={res.text[:140]}")
            except Exception as e:
                print(f"[IMG ERR][HF] scene {idx} attempt={attempt+1}: {e}")
            time.sleep(2)

    safe_prompt = requests.utils.quote(full_prompt)
    url = f"https://image.pollinations.ai/prompt/{safe_prompt}?width={WIDTH}&height={HEIGHT}&nologo=true"
    for attempt in range(2):
        try:
            res = requests.get(url, timeout=75)
            ctype = (res.headers.get("content-type") or "").lower()
            if res.status_code == 200 and "image" in ctype and _is_valid_image_bytes(res.content):
                with open(out_path, "wb") as f:
                    f.write(res.content)
                Image.open(out_path).convert("RGB").resize((WIDTH, HEIGHT)).save(out_path)
                print(f"[IMG OK][POLLINATIONS] scene {idx}")
                return
            print(f"[IMG FAIL][POLLINATIONS] scene {idx} status={res.status_code} ctype={ctype}")
        except Exception as e:
            print(f"[IMG ERR][POLLINATIONS] scene {idx} attempt={attempt+1}: {e}")
        time.sleep(2)

    print(f"[IMG FALLBACK][CARD] scene {idx} -> using local card")
    make_local_2d_card(character, emotion, text, out_path, idx)
    time.sleep(1)


async def generate_voice(text: str, out_mp3: str, emotion: str = "calm", character: str = "") -> None:
    rate, pitch, vol = EMOTION_VOICE.get(emotion.lower(), ("+0%", "+0Hz", "+0%"))
    voice = CHAR_VOICES.get(character, VOICE)
    paced_text = text.replace("।", "। ... ").replace(",", ", .. ")
    communicate = edge_tts.Communicate(paced_text, voice, rate=rate, pitch=pitch, volume=vol)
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
    dur = get_duration(audio_path) + 0.5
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
            "21",
            "-preset",
            "fast",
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
    all_scenes = []
    for character, arc in CHARACTERS:
        char_scenes = generate_character_scenes(character, arc, SCENES_PER_CHAR)
        all_scenes.extend(char_scenes)

    clips = []
    total_dur = 0.0
    idx = 0

    for scene in all_scenes:
        idx += 1
        character = scene.get("character", "Mahabharat").strip()
        emotion = scene.get("emotion", "calm").strip().lower()
        text = scene.get("text", "").strip()
        img_prompt = scene.get("image_prompt", "").strip()

        if not text:
            fb = fallback_character_scenes(character, "Kurukshetra", 1)[0]
            text = fb["text"]
            emotion = fb["emotion"]
            img_prompt = fb["image_prompt"]

        img_path = f"assets/scene_{idx}.png"
        audio_path = f"assets/voice_{idx}.mp3"
        clip_path = f"assets/clip_{idx}.mp4"

        print(f"Generating scene {idx} [{character} | {emotion}]: {text}")
        generate_image(character, emotion, img_prompt, text, img_path, idx)
        asyncio.run(generate_voice(text, audio_path, emotion, character))
        make_scene_clip(img_path, audio_path, clip_path, idx)

        clips.append(clip_path)
        total_dur += get_duration(clip_path)

        if total_dur >= TARGET_SECONDS and idx >= 12:
            break

    concat_file = "assets/clips.txt"
    with open(concat_file, "w") as f:
        for c in clips:
            f.write(f"file '{os.path.abspath(c)}'\n")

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
            "21",
            "-preset",
            "fast",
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
            
