import os, re, sys, json, glob, html
from datetime import datetime, timedelta
import requests
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, NextPageTemplate, PageBreak,
                                PageTemplate, Paragraph, Spacer, KeepTogether, Table, TableStyle)
from bot import IST, ask_gemini
from gk import FACTS, GLANCE
import poster
from PIL import Image as PILImage, ImageDraw

TELEGRAM = "https://t.me/punjabexamsdaily"
INSTAGRAM = "https://instagram.com/punjab.exams.daily"
LINKS = [("Telegram: @punjabexamsdaily", TELEGRAM), ("Instagram: @punjab.exams.daily", INSTAGRAM)]
PURPLE, ORANGE, INK = colors.HexColor("#2a1250"), colors.HexColor("#ffa81c"), colors.HexColor("#1d1630")
for name, file in (("Body", "DejaVuSans.ttf"), ("Bold", "DejaVuSans-Bold.ttf")):
    for folder in ("/usr/share/fonts/truetype/dejavu/", ""):
        try:
            pdfmetrics.registerFont(TTFont(name, folder + file))
            break
        except Exception:
            pass

def style(name, **kw):
    base = dict(fontName="Body", fontSize=10.5, leading=15.5, textColor=INK, spaceAfter=5)
    return ParagraphStyle(name, **{**base, **kw})

BODY = style("body")
DAY = style("day", fontName="Bold", fontSize=14, leading=18, textColor=colors.white, backColor=PURPLE,
            borderPadding=(6, 8, 6, 8), spaceBefore=14, spaceAfter=12, keepWithNext=1)
SECTION = style("section", fontName="Bold", fontSize=11.5, textColor=colors.HexColor("#b86a00"), spaceBefore=6, keepWithNext=1)
TITLE = style("title", fontName="Bold", fontSize=30, leading=36, alignment=1, textColor=PURPLE, spaceAfter=8)
CENTER = style("center", alignment=1, fontSize=12, leading=18)

def clean(text):
    return re.sub(r"[*_#`]+", "", text).strip()

def split_key(text):
    """Return (questions part, answer key part) of a daily post."""
    parts = re.split(r"(?im)^\W*answer\s*key\W*$", clean(text), maxsplit=1)
    return parts[0].strip(), (parts[1].strip() if len(parts) > 1 else "")

def paragraphs(text, key=False):
    out = []
    for block in re.split(r"\n\s*\n", text):
        if block.strip():
            out.append(Paragraph(html.escape(block.strip()).replace("\n", "<br/>"), BODY))
    return out

def read(day, kind):
    try:
        return open(f"archive/{day:%Y-%m-%d}-{kind}.txt", encoding="utf-8").read()
    except OSError:
        return ""


BOX = style("box", fontSize=10, leading=14.5, backColor=colors.HexColor("#fff4de"), borderPadding=(7, 9, 7, 9),
            borderColor=ORANGE, borderWidth=0.8, spaceAfter=12)
BOXTITLE = style("boxtitle", fontName="Bold", fontSize=11, textColor=PURPLE, spaceAfter=2)
SMALL = style("small", fontSize=9, leading=13, textColor=colors.HexColor("#5b5370"))
JSON = {"responseMimeType": "application/json"}

def week_text(days):
    text = ""
    for day in days:
        for kind in ("ca", "mcq"):
            body = split_key(read(day, kind))[0]
            if body:
                text += f"\n[{day:%d %b}] {body}\n"
    return text[:14000]

def ai_list(prompt, text):
    """Ask Gemini for a JSON list built only from the week's posts. An empty list if it fails."""
    if not text.strip() or not os.getenv("GEMINI_API_KEY"):
        return []
    try:
        data = json.loads(ask_gemini(prompt + "\nUse ONLY facts in TEXT. Never add facts from memory.\nTEXT:\n" + text, JSON))
        return data if isinstance(data, list) else []
    except Exception as e:
        print("Gemini section failed:", e)
        return []

def important_items(text):
    return ai_list("From the TEXT pick up to 8 items most likely to be asked in PSSSB and Punjab government exams "
                   "(PPSC, Punjab Police). Prefer Punjab related items. Return a JSON list of objects with keys "
                   '"title" (under 80 characters), "points" (1 or 2 short sentences) and '
                   '"angle" (one short line on the kind of exam question that can come from it).', text)[:8]

def week_oneliners(text):
    items = ai_list("From the TEXT write 10 one-line exam questions, each with a very short answer. "
                    'Return a JSON list of objects with keys "q" and "a".', text)
    return [(str(i["q"]), str(i["a"])) for i in items if isinstance(i, dict) and i.get("q") and i.get("a")][:10]

def punjab_oneliners(today, count=20):
    start = (today.isocalendar()[1] * count) % len(FACTS)
    return [FACTS[(start + i) % len(FACTS)] for i in range(count)]

def glance_image(path="glance.jpg"):
    theme = poster.THEMES["update"]
    img = poster.background(theme)
    d = ImageDraw.Draw(img)
    poster.header(img, d, theme)
    y = poster.tag_and_title(d, theme, "QUICK FACTS", "Punjab at a glance", 68)
    for i, (label, value) in enumerate(GLANCE):
        x, row = 60 + (i % 2) * 495, y + (i // 2) * 175
        d.rounded_rectangle((x, row, x + 465, row + 150), radius=26, fill=poster.mix(theme["accent"], theme["bottom"], 0.82))
        d.text((x + 28, row + 30), label.upper(), font=poster.regular(26), fill=theme["accent"])
        f = poster.font(40)
        while d.textlength(value, font=f) > 410:
            f = poster.font(f.size - 2)
        d.text((x + 28, row + 70), value, font=f, fill=poster.WHITE)
    poster.footer(d, theme, "Know these by heart. They come up again and again.")
    img.save(path, quality=92)
    return path

def picture(path, width):
    w, h = PILImage.open(path).size
    return Image(path, width, width * h / w)

def picture_grid(paths):
    cells = [picture(p, 82 * mm) for p in paths]
    rows = [cells[i:i + 2] + [""] * (2 - len(cells[i:i + 2])) for i in range(0, len(cells), 2)]
    table = Table(rows, colWidths=[90 * mm, 90 * mm])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return table

def week_pictures(days):
    names = sorted(p for d in days for p in glob.glob(f"archive/{d:%Y-%m-%d}-*.jpg"))
    return names[-6:]

def decorate(links, header_text):
    def page(c, doc):
        w, h = A4
        c.saveState()
        c.setFillAlpha(0.07)
        c.drawImage("logo-badge.png", w / 2 - 80 * mm, h / 2 - 80 * mm, 160 * mm, 160 * mm, mask="auto")
        c.setFillAlpha(1)
        c.setFillColor(PURPLE)
        c.rect(0, h - 20 * mm, w, 20 * mm, fill=1, stroke=0)
        c.drawImage("logo-badge.png", 12 * mm, h - 18 * mm, 16 * mm, 16 * mm, mask="auto")
        c.setFillColor(colors.white)
        c.setFont("Bold", 12)
        c.drawString(32 * mm, h - 11.5 * mm, "PUNJAB EXAMS DAILY")
        c.setFillColor(ORANGE)
        c.setFont("Body", 8.5)
        c.drawString(32 * mm, h - 16 * mm, header_text)
        c.setStrokeColor(ORANGE)
        c.setLineWidth(1.2)
        c.line(15 * mm, 17 * mm, w - 15 * mm, 17 * mm)
        c.setFillColor(INK)
        c.setFont("Body", 8.5)
        x = 15 * mm
        for label, url in links:
            c.drawString(x, 11 * mm, label)
            c.linkURL(url, (x, 9 * mm, x + c.stringWidth(label, "Body", 8.5), 14 * mm))
            x += c.stringWidth(label, "Body", 8.5) + 10 * mm
        c.drawRightString(w - 15 * mm, 11 * mm, f"Page {doc.page}")
        c.restoreState()
    return page

def build(days, path, links):
    text = week_text(days)
    important, weekly_q = important_items(text), week_oneliners(text)
    bank_q = punjab_oneliners(days[-1], 28 - len(weekly_q))
    story = [Spacer(1, 28 * mm), Image("logo-badge.png", 85 * mm, 85 * mm), Spacer(1, 10 * mm),
             Paragraph("Weekly Current Affairs", TITLE),
             Paragraph(f"{days[0]:%d %B} to {days[-1]:%d %B %Y}", CENTER),
             Paragraph("Study Smart. Prepare Better.", CENTER), Spacer(1, 8 * mm)]
    for label, url in links:
        story.append(Paragraph(f'<link href="{url}" color="#b86a00">{html.escape(label)}</link>', CENTER))
    story += [Spacer(1, 6 * mm), Paragraph("Free for all students. For PSSSB, PPSC and Punjab Police exams.", CENTER),
              Spacer(1, 6 * mm),
              Paragraph("Inside: most important topics for PSSSB and Punjab exams, daily current affairs, "
                        "Punjab at a glance, one-liner practice, posters of the week and the answer key.", CENTER),
              NextPageTemplate("body"), PageBreak()]
    if important:
        story.append(Paragraph("Most Important This Week", DAY))
        story.append(Paragraph("Target: PSSSB and Punjab government exams. Read these first.", SMALL))
        for n, item in enumerate(important, 1):
            story.append(KeepTogether([
                Paragraph(f"{n}. {html.escape(str(item.get('title', '')))}", BOXTITLE),
                Paragraph(html.escape(str(item.get("points", ""))) +
                          f"<br/><b>Exam angle:</b> {html.escape(str(item.get('angle', '')))}", BOX)]))
        story.append(PageBreak())
    keys = []
    for day in days:
        ca, ca_key = split_key(read(day, "ca"))
        mcq, mcq_key = split_key(read(day, "mcq"))
        if not (ca or mcq):
            continue
        story.append(Paragraph(f"{day:%A, %d %B %Y}", DAY))
        if ca:
            story += [Paragraph("Current Affairs", SECTION)] + paragraphs(ca)
        if mcq:
            story += [Paragraph("Practice MCQs", SECTION)] + paragraphs(mcq)
        keys.append((day, ca_key, mcq_key))
    story += [PageBreak(), Paragraph("Punjab at a Glance", DAY), picture(glance_image(), 120 * mm), PageBreak()]
    number = 0
    one_liners = []
    story.append(Paragraph("One-Liner Practice", DAY))
    story.append(Paragraph("Answer in one line. Check the Answer Key on the last page.", SMALL))
    for title, rows in (("From this week's news", weekly_q), ("Punjab GK", bank_q)):
        if not rows:
            continue
        story.append(Paragraph(title, SECTION))
        for q, a in rows:
            number += 1
            one_liners.append(f"{number}. {a}")
            story.append(Paragraph(f"{number}. {html.escape(q)}", BODY))
    pictures = week_pictures(days)
    if pictures:
        story += [PageBreak(), Paragraph("Posters and Quizzes of the Week", DAY), picture_grid(pictures)]
    story += [PageBreak(), Paragraph("Answer Key", TITLE),
              Paragraph("Try all the questions first, then check your answers.", CENTER), Spacer(1, 6 * mm)]
    for day, ca_key, mcq_key in keys:
        block = [Paragraph(f"{day:%A, %d %B}", SECTION)]
        if ca_key:
            block += paragraphs("Current affairs: " + ca_key)
        if mcq_key:
            block += paragraphs("MCQs: " + mcq_key)
        story.append(KeepTogether(block))
    story += [Paragraph("One-liners", SECTION), Paragraph("  |  ".join(html.escape(x) for x in one_liners), BODY)]
    doc = BaseDocTemplate(path, pagesize=A4, title="Punjab Exams Daily - Weekly Current Affairs",
                          author="Punjab Exams Daily")
    w, h = A4
    cover = PageTemplate("cover", [Frame(20 * mm, 20 * mm, w - 40 * mm, h - 40 * mm)])
    body = PageTemplate("body", [Frame(15 * mm, 22 * mm, w - 30 * mm, h - 46 * mm)],
                        onPage=decorate(links, "Weekly Current Affairs"))
    doc.addPageTemplates([cover, body])
    doc.build(story)
    return path

def main():
    today = datetime.now(IST).date()
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    if not any(read(d, "ca") or read(d, "mcq") for d in days):
        raise RuntimeError("No posts saved for this week yet")
    path = build(days, f"Weekly-Current-Affairs-{today:%d-%b-%Y}.pdf", LINKS)
    with open(path, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/sendDocument",
                          data={"chat_id": os.environ["CHAT_ID"],
                                "caption": f"WEEKLY CURRENT AFFAIRS PDF\n{days[0]:%d %b} to {days[-1]:%d %b %Y}\n\n"
                                           "Free for all. Share it with your friends."},
                          files={"document": f}, timeout=120)
    if not r.ok:
        raise RuntimeError(f"Telegram error: {r.text}")
    print("Sent", path)

if __name__ == "__main__":
    main()
