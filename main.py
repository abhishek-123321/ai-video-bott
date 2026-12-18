import os, requests

API_KEY = os.environ["OPENROUTER_API_KEY"]
TOPIC = "अंतरिक्ष के 5 अजीब तथ्य"
H = {"Authorization": f"Bearer {API_KEY}"}

prompt = f"""'{TOPIC}' पर 1 मिनट की हिंदी वीडियो की स्क्रिप्ट बनाओ।
सिर्फ़ JSON लौटाओ, इस फ़ॉर्मैट में:
{{"title": "...", "scenes": [{{"text": "नैरेशन", "image_prompt": "flat 2D cartoon style, ..."}}]}}
कुल 6 सीन रखो। image_prompt अंग्रेज़ी में लिखो।"""

models = requests.get("https://openrouter.ai/api/v1/models", timeout=60).json()["data"]
free = [m["id"] for m in models if m["id"].endswith(":free")]
print("फ्री मॉडल मिले:", len(free))

text = None
for m in free[:10]:
    try:
        r = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers=H,
            json={"model": m, "messages": [{"role": "user", "content": prompt}]},
            timeout=120,
        )
        r.raise_for_status()
        t = r.json()["choices"][0]["message"]["content"]
        if t and "{" in t:
            text = t
            print("चला हुआ मॉडल:", m)
            break
    except Exception as e:
        print("फ़ेल:", m, e)

if not text:
    raise SystemExit("कोई फ्री मॉडल नहीं चला")

print(text)
with open("script.json", "w", encoding="utf-8") as f:
    f.write(text)
