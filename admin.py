import os, re, sys, json, time, subprocess
from datetime import datetime
import requests
from PIL import Image, ImageDraw
from bot import ask_gemini, send, fetch_news, archive, archive_image, IST, LANGUAGE
from insta import api, account
import poster

STATE = "state.json"
JSON = {"responseMimeType": "application/json"}

def tg(method, files=None, **data):
    url = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/{method}"
    for attempt in range(3):
        try:
            if files:
                for f in files.values():
                    f.seek(0)
            r = requests.post(url, data=data, files=files, timeout=70)
            break
        except requests.RequestException as e:
            # Telegram sometimes drops a connection. Try again instead of failing the whole run.
            print("Telegram connection problem:", type(e).__name__)
            if attempt == 2:
                raise
            time.sleep(3)
    if not r.ok:
        raise RuntimeError(f"Telegram error: {r.text}")
    return r.json()["result"]

MENU = [["Today's updates", "Custom post"]]

def tell(text, keys=MENU):
    markup = json.dumps({"keyboard": [[{"text": k} for k in row] for row in keys], "resize_keyboard": True})
    tg("sendMessage", chat_id=os.environ["ADMIN_ID"].strip(), text=text[:4096], reply_markup=markup)

def morning_mcq():
    text = ask_gemini(
        f"Today is {datetime.now(IST):%d %B %Y}. Pick one topic useful for Punjab exams (PPSC, PSSSB, Punjab Police), "
        "rotating daily between Punjab history, geography, polity, culture, Punjabi grammar and reasoning. "
        f"Write 5 MCQs on it with options A-D, then an Answer Key. Use only well established facts. "
        f"Plain text without markdown, in {LANGUAGE}, under 2500 characters. Start with the topic name.")
    archive("mcq", text.strip())
    send(f"MORNING MCQ - {datetime.now(IST):%d %b %Y}\n\n{text.strip()}")

def todays_updates():
    reply = ask_gemini(
        "From the NEWS below pick 5 different updates most useful for students preparing for Punjab exams. "
        f"Use only facts in NEWS. Write in {LANGUAGE}. Return a JSON list of objects with keys "
        '"title" (under 80 characters) and "details" (all facts given about it).\nNEWS:\n'
        + "\n".join(fetch_news()), JSON)
    return json.loads(reply)[:5]

POSTER_RULES = f"""You design Instagram posters for students preparing for Punjab exams (PPSC, PSSSB, Punjab Police).
Write in {LANGUAGE}. Use ONLY facts given in the request. Never invent numbers, dates, vacancies, fees or cut-offs.
If the request, or a change asked for, needs facts you were not given (a date, cut-off figures, number of posts),
return only {{"need": "one short question asking the admin for exactly those facts"}}. Never leave a change undone silently.
Otherwise return JSON with these keys:
"type": "update" for exam notices and news, "cutoff" for expected cut-off tables, "tips" for study tips and guides.
"tag": short label of at most 3 words, for example "New vacancy" or "Admit card".
"title": at most 70 characters.
type update: "facts": up to 4 objects {{"label": "...", "value": "..."}} such as Posts, Last date, Qualification (only given facts),
  and "points": 2 to 4 short sentences.
type cutoff: "rows": up to 8 objects {{"category": "...", "marks": "..."}} using only the figures given, and "note": "Expected figures only. Not official."
type tips: "points": 3 to 5 short sentences.
For every type: "caption": two short lines and 5 hashtags, and "suggestions": 3 short ideas (under 30 characters each)
for improving the poster, written as instructions, for example "Add last date" or "Make it shorter"."""

def make_post(request, current=None, change=""):
    prompt = POSTER_RULES + f"\nREQUEST: {request}"
    if current:
        prompt += f"\nCURRENT POSTER: {json.dumps(current, ensure_ascii=False)}\nChange it as asked: {change}"
    post = json.loads(ask_gemini(prompt, JSON))
    if post.get("need"):
        return post
    post["suggestions"] = [str(x)[:40] for x in post.get("suggestions", [])][:3]
    poster.render(post)
    return post

def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()

def publish(caption):
    git("config", "user.name", "bot")
    git("config", "user.email", "bot@users.noreply.github.com")
    git("add", "update.jpg", archive_image("update.jpg", "poster"))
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
    keys = [[str(i) for i in range(1, len(updates) + 1)], ["Cancel"]]
    tell("Today's updates:\n\n" + "\n".join(f"{i}. {u['title']}" for i, u in enumerate(updates, 1))
         + "\n\nTap a number and I will make a poster.", keys)
    return {"stage": "list", "updates": updates}

def show_draft(state, post, request):
    with open("update.jpg", "rb") as photo:
        tg("sendPhoto", files={"photo": photo}, chat_id=admin_id(), caption=post["caption"][:1000])
    keys = [["\u2705 OK"]] + [[x] for x in post["suggestions"]] + [["Cancel"]]
    tell("Tap OK to post on Instagram. Tap a suggestion or type any change you want.", keys)
    return {**state, "stage": "draft", "request": request, "post": post}

def same(a, b):
    drop = ("caption", "suggestions")
    return {k: v for k, v in a.items() if k not in drop} == {k: v for k, v in b.items() if k not in drop}

def draft(state, request, current=None, change=""):
    tell("Making the poster...", [["Cancel"]])
    post = make_post(request, current, change)
    if post.get("need"):
        tell(post["need"], [["Cancel"]])
        return {**state, "stage": "more", "request": request, "post": current}
    if current and same(post, current):
        tell("The poster did not change. Please say exactly what to change, for example the new title or the extra points.",
             [["\u2705 OK"], ["Cancel"]])
        return {**state, "stage": "draft", "request": request, "post": current}
    return show_draft(state, post, request)

def handle(state, text):
    stage = state.get("stage")
    word = re.sub(r"[^a-z0-9]", "", text.lower())
    if word in ("start", "menu", "hi", "hello"):
        tell("What would you like to do?")
        return {"stage": "none"} if stage not in ("list", "draft") else state
    if word == "cancel":
        tell("Cancelled.")
        return {"stage": "none"}
    if word in ("todaysupdates", "updates"):
        return send_list()
    if word in ("custompost", "custom"):
        tell("Send the topic and every detail you want on the poster. For example: PSSSB Clerk exam, "
             "6000 posts, last date 15 January. For a cut-off poster, send the figures too.", [["Cancel"]])
        return {"stage": "topic"}
    if stage == "draft" and word in ("ok", "okay", "okk", "yes", "post", "haan", "ha"):
        poster.render(state["post"])
        publish(state["post"]["caption"])
        tell("Posted to Instagram successfully \u2705")
        return {"stage": "none"}
    if stage == "list" and text.isdigit() and 1 <= int(text) <= len(state["updates"]):
        item = state["updates"][int(text) - 1]
        return draft(state, f"{item['title']}. {item['details']}")
    if stage == "topic":
        return draft(state, text)
    if stage == "more":
        request = state["request"] + "\nExtra details from the admin: " + text
        return draft(state, request, state.get("post"), "Add the extra details given in the request")
    if stage == "draft":
        return draft(state, state["request"], state["post"], text)
    tell("Please choose an option.")
    return state

POLL_SECONDS = 240

def poll():
    """Answer the admin's messages. Stay online for a few minutes, so replies come within seconds."""
    state = load()
    deadline = time.time() + POLL_SECONDS
    while True:
        wait = max(0, min(25, int(deadline - time.time())))
        try:
            updates = tg("getUpdates", timeout=wait)
        except requests.RequestException:
            if time.time() >= deadline:
                break
            continue
        for update in updates:
            message = update.get("message", {})
            text = message.get("text", "").strip()
            # Only the admin's private chat can control the bot
            mine = str(message.get("chat", {}).get("id")) == admin_id()
            # Mark it as read first, so one message can never post twice
            tg("getUpdates", offset=update["update_id"] + 1, timeout=0)
            if not (mine and text):
                continue
            try:
                state = handle(state, text.lstrip("/"))
                save(state)
            except Exception as e:
                print("Failed:", e)
                reason = f" ({e})" if isinstance(e, RuntimeError) else ""
                tell(f"That did not work{reason}. Your draft is kept. Please send your message again.")
        if time.time() >= deadline:
            break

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
        notify_failure(morning_mcq if slot == "morning" else lambda: save(send_list()))
