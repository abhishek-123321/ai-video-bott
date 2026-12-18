import json, os, time, urllib.parse, requests

raw = open("script.json", encoding="utf-8").read()
data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])

os.makedirs("images", exist_ok=True)

for i, scene in enumerate(data["scenes"]):
    p = urllib.parse.quote(scene["image_prompt"] + ", flat 2D cartoon style, colorful")
    url = f"https://image.pollinations.ai/prompt/{p}?width=1280&height=720&nologo=true"
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=120)
            r.raise_for_status()
            open(f"images/{i}.jpg", "wb").write(r.content)
            print("बन गई:", i)
            break
        except Exception as e:
            print("दोबारा कोशिश:", i, e)
            time.sleep(10)
