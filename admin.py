import os, sys, json, time, subprocess
from datetime import datetime
import requests
from PIL import Image, ImageDraw
from bot import ask_gemini, send, fetch_news, IST, LANGUAGE
from insta import api, account, font, wrap

STATE = "state.json"
JSON = {"responseMimeType": "application/json"}

def tg(method, files=None, **data):
    url = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/{method}"
    r = requests.post(url, data=data, files=files, timeout=70)
    if not r.ok:
        raise RuntimeError(f"Telegram error: {r.text}")
    return r.json()["result"]

def tell(text):
    tg("sendMessage", chat_id=os.environ["ADMIN_ID"].strip(), text=text[:4096])

def morning_mcq():
    text = ask_gemini(
        f"Today is {datetime.now(IST):%d %B %Y}. Pick one topic useful for Punjab exams (PPSC, PSSSB, Punjab Police), "
        "rotating daily between Punjab history, geography, polity, culture, Punjabi grammar and reasoning. "
        f"Write 5 MCQs on it with options A-D, then an Answer Key. Use only well established facts. "
        f"Plain text without markdown, in {LANGUAGE}, under 2500 characters. Start with the topic name.")
    send(f"MORNING MCQ - {datetime.now(IST):%d %b %Y}\n\n{text.strip()}")

def todays_updates():
    reply = ask_gemini(
        "From the NEWS below pick 5 different updates most useful for students preparing for Punjab exams. "
        f"Use only facts in NEWS. Write in {LANGUAGE}. Return a JSON list of objects with keys "
        '"title" (under 80 characters) and "details" (all facts given about it).\nNEWS:\n'
        + "\n".join(fetch_news()), JSON)
    return json.loads(reply)[:5]

def make_post(update, change=""):
    post = json.loads(ask_gemini(
        "Make an Instagram post about this exam update. Use only the facts given. "
        f'Write in {LANGUAGE}. Return JSON: {{"title": "under 80 characters", '
        '"points": ["3 points, each under 110 characters"], "caption": "2 short lines and 5 hashtags"}\n'
        f"UPDATE: {json.dumps(update)}" + (f"\nChange requested: {change}" if change else ""), JSON))
    draw_image(post)
    return post

def draw_image(post, path="update.jpg"):
    for size in range(52, 23, -4):
        img = Image.new("RGB", (1080, 1350), "#171142")
        d = ImageDraw.Draw(img)
        d.text((540, 100), "PUNJAB EXAMS DAILY", font=font(52), fill="#ffb53a", anchor="mm")
        d.text((540, 180), "TODAY'S UPDATE", font=font(32), fill="#ffffff", anchor="mm")
        y, big = 270, size + 8
        for line in wrap(d, post["title"], font(big), 920):
            d.text((80, y), line, font=font(big), fill="#ffb53a")
            y += big * 1.35
        y += 40
        for point in post["points"]:
            lines = wrap(d, point, font(size), 840)
            h = len(lines) * size * 1.35 + 48
            d.rounded_rectangle((70, y, 1010, y + h), radius=28, fill="#2e2474")
            for i, line in enumerate(lines):
                d.text((110, y + 24 + i * size * 1.35), line, font=font(size), fill="#ffffff")
            y += h + 28
        if y <= 1220:
            break
    else:
        raise RuntimeError("Text too long for the image")
    d.text((540, 1290), "Daily updates: link in bio", font=font(34), fill="#ffffff", anchor="mm")
    img.save(path, quality=92)

def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()

def publish(caption):
    git("config", "user.name", "bot")
    git("config", "user.email", "bot@users.noreply.github.com")
    git("add", "update.jpg")
    git("commit", "--allow-empty", "-m", "update image")
    git("pull", "--rebase", "--autostash")
    git("push")
    image = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{git('rev-parse', 'HEAD')}/update.jpg"
    base, user = account()
    box = api("post", f"{base}/{user}/media", image_url=image, caption=caption)["id"]
    for _ in range(20):
        status = api("get", f"{base}/{box}", fields="status_code")["status_code"]
        if status == "FINISHED":
            break
        if status == "ERROR":
            raise RuntimeError("Instagram could not process the image")
        time.sleep(6)
    api("post", f"{base}/{user}/media_publish", creation_id=box)

def admin_id():
    return os.environ["ADMIN_ID"].strip()

def load():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {"stage": "none"}

def save(state):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)

def send_list():
    updates = todays_updates()
    tell("Today's updates:\n\n" + "\n".join(f"{i}. {u['title']}" for i, u in enumerate(updates, 1))
         + "\n\nReply with a number whenever you are ready. I will make the Instagram post.")
    save({"stage": "list", "updates": updates})

def draft(state, chosen, change):
    tell("Making the post...")
    post = make_post(chosen, change)
    with open("update.jpg", "rb") as photo:
        tg("sendPhoto", files={"photo": photo}, chat_id=admin_id(), caption=post["caption"][:1000])
    tell("Reply 'ok' to post on Instagram, tell me what to change, or send another number.")
    return {**state, "stage": "draft", "chosen": chosen, "post": post}

def handle(state, text):
    stage = state.get("stage")
    if stage == "draft" and text.lower() in ("ok", "okay", "yes", "post", "haan"):
        draw_image(state["post"])
        publish(state["post"]["caption"])
        tell("Posted to Instagram successfully \u2705")
        return {"stage": "none"}
    if stage in ("list", "draft") and text.isdigit():
        updates = state["updates"]
        if not 1 <= int(text) <= len(updates):
            tell(f"Please reply with a number from 1 to {len(updates)}.")
            return state
        return draft(state, updates[int(text) - 1], "")
    if stage == "draft":
        return draft(state, state["chosen"], text)
    if stage == "list":
        tell("Please reply with the number of the update you want to post.")
    else:
        tell("No update is waiting. The new list arrives every evening.")
    return state

def poll():
    """Handle every message the admin sent since the last check. There is no time limit."""
    state = load()
    for update in tg("getUpdates", timeout=0):
        message = update.get("message", {})
        text = message.get("text", "").strip()
        # Only the admin's private chat can control the bot
        mine = str(message.get("chat", {}).get("id")) == admin_id()
        # Mark it as read first, so one message can never post twice
        tg("getUpdates", offset=update["update_id"] + 1, timeout=0)
        if not (mine and text) or text.startswith("/"):
            continue
        try:
            state = handle(state, text)
            save(state)
        except Exception as e:
            print("Failed:", e)
            reason = f" ({e})" if isinstance(e, RuntimeError) else ""
            tell(f"That did not work{reason}. Your draft is kept. Please send your message again.")

def notify_failure(job):
    try:
        job()
    except Exception as e:
        print("Failed:", e)
        tell("Today's job failed. Please run it again from GitHub Actions.")
        raise

if __name__ == "__main__":
    slot = sys.argv[1] if sys.argv[1:] else ("morning" if datetime.now(IST).hour < 12 else "evening")
    if slot == "poll":
        poll()
    else:
        notify_failure(morning_mcq if slot == "morning" else send_list)
