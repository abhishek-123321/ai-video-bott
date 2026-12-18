import asyncio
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

os.makedirs("assets", exist_ok=True)


        url = f"https://image.pollinations.ai/prompt/{safe_prompt}?width=1280&height=720&nologo=true"
        res = requests.get(url, timeout=60)
        if res.status_code == 200 and res.content:
            with open(out_path, "wb") as f:
                f.write(res.content)
            Image.open(out_path).convert("RGB").resize((1280, 720)).save(out_path)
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
        f"d={frames}:s=1280x720:fps=25,format=yuv420p"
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
       
    
