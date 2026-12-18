import os, json, requests

API_KEY = os.environ["OPENROUTER_API_KEY"]
TOPIC = "अंतरिक्ष के 5 अजीब तथ्य"

prompt = f"""'{TOPIC}' पर 1 मिनट की हिंदी वीडियो की स्क्रिप्ट बनाओ।
सिर्फ़ JSON लौटाओ, इस फ़ॉर्मैट में:
{{"title": "...", "scenes": [{{"text": "नैरेशन", "image_prompt": "flat 2D cartoon style, ..."}}]}}
कुल 6 सीन रखो।"""

r = requests.post(
    "https://openrouter.ai/api/v1/chat/completions",
    headers={"Authorization": f"Bearer {API_KEY}"},
    json={
        "model": "meta-llama/llama-3.3-70b-instruct:free",
        "messages": [{"role": "user", "content": prompt}],
    },
    timeout=120,
)
r.raise_for_status()
text = r.json()["choices"][0]["message"]["content"]
print(text)

with open("script.json", "w", encoding="utf-8") as f:
    f.write(text)
