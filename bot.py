import os, re, sys, json, time, calendar
from datetime import datetime, timedelta, timezone
import requests, feedparser
from bs4 import BeautifulSoup

IST = timezone(timedelta(hours=5, minutes=30))
UA = {"User-Agent": "Mozilla/5.0 (PunjabExamBot)"}
JOBS_URL = "https://www.freejobalert.com/punjab-government-jobs/"
FEEDS = [
    "https://news.google.com/rss/search?q=Punjab+government+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=India+scheme+OR+appointment+OR+award+OR+report+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
    "https://www.thehindu.com/news/national/feeder/default.rss",
]
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
LANGUAGE = os.getenv("BOT_LANGUAGE", "English")
SEEN = "seen.json"

def archive_image(src, kind):
    os.makedirs("archive", exist_ok=True)
    dest = f"archive/{datetime.now(IST):%Y-%m-%d-%H%M%S}-{kind}.jpg"
    with open(src, "rb") as a, open(dest, "wb") as f:
        f.write(a.read())
    return dest

def archive(kind, text):
    """Keep every day's posts, so the weekly PDF can be built from them."""
    os.makedirs("archive", exist_ok=True)
    with open(f"archive/{datetime.now(IST):%Y-%m-%d}-{kind}.txt", "w", encoding="utf-8") as f:
        f.write(text)
# Only jobs from these recruiters are posted. Add more names separated by |
BOARDS = re.compile(r"PPSC|SSSB|Punjab Public Service|Punjab Police|PSPCL|PSTCL|District.*Court|"
                    r"Sessions Judge|High Court|School Edu|Punjab.*(Revenue|Cooperative|Mandi)", re.I)

def send(text):
    url = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/sendMessage"
    while text:
        cut = len(text) if len(text) <= 4000 else (text.rfind("\n", 0, 4000) + 1 or 4000)
        r = requests.post(url, timeout=30, json={"chat_id": os.environ["CHAT_ID"],
                          "text": text[:cut], "disable_web_page_preview": True})
        if not r.ok:
            raise RuntimeError(f"Telegram error: {r.text}")
        text = text[cut:]
        time.sleep(2)

def parse_jobs(html, today):
    jobs = {}
    for tr in BeautifulSoup(html, "html.parser").find_all("tr"):
        td = tr.find_all("td")
        if len(td) < 9 or not td[8].find("a"):
            continue
        t = [c.get_text(" ", strip=True) for c in td]
        try:
            last = datetime.strptime(t[7], "%d-%m-%Y").date()
        except ValueError:
            last = None
        if last and last < today:
            continue
        link = td[8].find("a")["href"]
        jobs[link] = dict(board=t[1], post=t[3], vac=t[4], qual=t[5], last=t[7], link=link)
    return list(jobs.values())

def post_jobs():
    r = requests.get(JOBS_URL, headers=UA, timeout=30)
    r.raise_for_status()
    jobs = parse_jobs(r.text, datetime.now(IST).date())
    if not jobs:
        raise RuntimeError("No jobs parsed: site layout changed or request blocked")
    seen = json.load(open(SEEN)) if os.path.exists(SEEN) else []
    new = [j for j in jobs if j["link"] not in seen and BOARDS.search(j["board"])]
    if not new:
        return
    send(f"PUNJAB GOVT JOBS - {datetime.now(IST):%d %b %Y}\nNew: {len(new)}")
    for i in range(0, len(new), 8):
        send("\n\n".join(
            f"{j['board']}\nPost: {j['post']}\nVacancies: {j['vac']}\nQualification: {j['qual']}\n"
            f"Last date: {j['last']}\n{j['link']}" for j in new[i:i+8])
            + "\n\nCheck the official notification before applying.")
        seen += [j["link"] for j in new[i:i+8]]
        json.dump(seen[-1000:], open(SEEN, "w"))

def fetch_news():
    items, since = [], time.time() - 36 * 3600
    for feed in FEEDS:
        try:
            r = requests.get(feed, headers=UA, timeout=30)
            r.raise_for_status()
        except requests.RequestException as e:
            print("Feed failed:", feed, e)
            continue
        fresh = [e for e in feedparser.parse(r.content).entries
                 if e.get("published_parsed") and calendar.timegm(e.published_parsed) > since]
        for e in fresh[:25]:
            summary = BeautifulSoup(e.get("summary", ""), "html.parser").get_text(" ")[:400]
            source = e.get("source", {}).get("title", "The Hindu")
            items.append(f"- {e.title}: {summary} (source: {source})")
    return items

# If one model is busy (503) or missing (404), the next one is tried straight away.
MODELS = [MODEL, "gemini-3.5-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite"]

def ask_gemini(prompt, config=None):
    error = None
    for round_ in range(2):
        for model in dict.fromkeys(MODELS):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                r = requests.post(url, timeout=90, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                                  json={"contents": [{"parts": [{"text": prompt}]}],
                                        "generationConfig": config or {}})
                if r.ok:
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    return "".join(p.get("text", "") for p in parts)
                error = f"{model}: {r.status_code} {r.text[:200]}"
            except (requests.RequestException, KeyError, IndexError) as e:
                error = f"{model}: {e}"
            print("Gemini attempt failed:", error)
        time.sleep(10)
    raise RuntimeError(f"Gemini is busy, please try again in a minute. ({error[:80]})")

def post_current_affairs():
    news = fetch_news()
    if not news:
        raise RuntimeError("No news fetched")
    prompt = f"""You prepare current affairs for Punjab exams (PPSC, PSSSB, Punjab Police).
From the NEWS below pick at most 5 items that are very likely to be asked in an exam. Punjab first, then national/international.
Include schemes, appointments, awards, sports, reports, economy. Skip crime, gossip, party politics and routine announcements.
If fewer than 5 matter, send fewer. No introduction or closing lines.
Use ONLY facts in NEWS. Never add names, dates or numbers from memory.
Format, plain text without markdown, in {LANGUAGE}:
1. Headline
   2 short exam points
   Source: publisher name
After that, 3 MCQs with options A-D based on those points, then an Answer Key.

NEWS:
""" + "\n".join(news)
    text = ask_gemini(prompt)
    with open("quiz.txt", "w", encoding="utf-8") as f:
        f.write(text)
    archive("ca", text)
    send(f"CURRENT AFFAIRS - {datetime.now(IST):%d %b %Y}\n\n" + text)

if __name__ == "__main__":
    failed = False
    for job in (post_jobs, post_current_affairs):
        try:
            job()
        except Exception as e:
            print(job.__name__, "failed:", e)
            failed = True
    sys.exit(1 if failed else 0)
