import os, sys, json, time, subprocess
import requests
from PIL import Image, ImageDraw, ImageFont
from bot import ask_gemini

CAPTION = """Comment your answer below! 👇

Don't know it? Join our Telegram channel for daily updates. Link in bio.

#PunjabExams #PPSC #PSSSB #PunjabPolice #CurrentAffairs #DailyQuiz #PunjabGovtJobs"""

def get_question():
    quiz = open("quiz.txt", encoding="utf-8").read()
    reply = ask_gemini(
        "Copy ONE MCQ from the text below, word for word. Choose the one most useful for Punjab exams. "
        'Return JSON: {"question": "...", "options": ["...", "...", "...", "..."]} '
        "without the A-D letters and without the answer.\n\n" + quiz,
        {"responseMimeType": "application/json"})
    data = json.loads(reply)
    if not data.get("question") or len(data.get("options", [])) != 4:
        raise RuntimeError(f"Bad question: {reply[:200]}")
    return data

def font(size):
    return ImageFont.truetype("DejaVuSans-Bold.ttf", size)

def wrap(draw, text, f, width):
    lines, line = [], ""
    for word in str(text).split():
        test = f"{line} {word}".strip()
        if line and draw.textlength(test, font=f) > width:
            lines.append(line)
            line = word
        else:
            line = test
    return lines + [line]

def make_image(data, path="post.jpg"):
    for size in range(56, 23, -4):
        img = Image.new("RGB", (1080, 1350), "#171142")
        d = ImageDraw.Draw(img)
        d.text((540, 100), "PUNJAB EXAMS DAILY", font=font(52), fill="#ffb53a", anchor="mm")
        d.text((540, 180), "TODAY'S QUESTION", font=font(32), fill="#ffffff", anchor="mm")
        f, y = font(size), 270
        for line in wrap(d, data["question"], f, 920):
            d.text((80, y), line, font=f, fill="#ffffff")
            y += size * 1.35
        y += 40
        for letter, option in zip("ABCD", data["options"]):
            lines = wrap(d, option, f, 780)
            h = len(lines) * size * 1.35 + 40
            d.rounded_rectangle((70, y, 1010, y + h), radius=28, fill="#2e2474")
            d.text((105, y + 20), letter, font=f, fill="#ffb53a")
            for i, line in enumerate(lines):
                d.text((190, y + 20 + i * size * 1.35), line, font=f, fill="#ffffff")
            y += h + 24
        if y <= 1170:
            break
    else:
        raise RuntimeError("Question too long for the image")
    d.text((540, 1230), "Comment your answer!", font=font(40), fill="#ffb53a", anchor="mm")
    d.text((540, 1295), "Daily updates: link in bio", font=font(32), fill="#ffffff", anchor="mm")
    img.save(path, quality=92)

def api(method, url, **params):
    params["access_token"] = os.environ["IG_TOKEN"].strip()
    key = "params" if method == "get" else "data"
    r = requests.request(method, url, timeout=60, **{key: params})
    if not r.ok:
        raise RuntimeError(f"Instagram error: {r.text[:300]}")
    return r.json()

def account():
    if os.environ["IG_TOKEN"].strip().startswith("IG"):
        base = "https://graph.instagram.com/v26.0"
        return base, api("get", f"{base}/me", fields="user_id")["user_id"]
    base = "https://graph.facebook.com/v26.0"
    found = api("get", f"{base}/me/assigned_instagram_accounts", fields="id,username")["data"]
    if not found:
        raise RuntimeError("No Instagram account is linked to this token")
    return base, found[0]["id"]

def publish():
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    image = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{sha}/post.jpg"
    base, user = account()
    box = api("post", f"{base}/{user}/media", image_url=image, caption=CAPTION)["id"]
    for _ in range(20):
        status = api("get", f"{base}/{box}", fields="status_code")["status_code"]
        if status == "FINISHED":
            break
        if status == "ERROR":
            raise RuntimeError("Instagram could not process the image (is the repo public?)")
        time.sleep(6)
    api("post", f"{base}/{user}/media_publish", creation_id=box)
    print("Posted to Instagram")

if __name__ == "__main__":
    if sys.argv[1:] == ["post"]:
        publish()
    else:
        make_image(get_question())
        from bot import archive_image
        archive_image("post.jpg", "quiz")
