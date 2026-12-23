import os, re, sys, html
from datetime import datetime, timedelta
import requests
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, NextPageTemplate, PageBreak,
                                PageTemplate, Paragraph, Spacer, KeepTogether)
from bot import IST

TELEGRAM = os.getenv("TG_LINK", "https://t.me/+VKmmSXdLnkU4NTI1")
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

def instagram_link():
    try:
        from insta import api, account
        base, user = account()
        return "https://instagram.com/" + api("get", f"{base}/{user}", fields="username")["username"]
    except Exception as e:
        print("Instagram username not found:", e)
        return ""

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
    story = [Spacer(1, 28 * mm), Image("logo-badge.png", 85 * mm, 85 * mm), Spacer(1, 10 * mm),
             Paragraph("Weekly Current Affairs", TITLE),
             Paragraph(f"{days[0]:%d %B} to {days[-1]:%d %B %Y}", CENTER),
             Paragraph("Study Smart. Prepare Better.", CENTER), Spacer(1, 8 * mm)]
    for label, url in links:
        story.append(Paragraph(f'<link href="{url}" color="#b86a00">{html.escape(label)}</link>', CENTER))
    story += [Spacer(1, 6 * mm), Paragraph("Free for all students. For PPSC, PSSSB and Punjab Police exams.", CENTER),
              NextPageTemplate("body"), PageBreak()]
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
    story += [PageBreak(), Paragraph("Answer Key", TITLE),
              Paragraph("Try all the questions first, then check your answers.", CENTER), Spacer(1, 6 * mm)]
    for day, ca_key, mcq_key in keys:
        block = [Paragraph(f"{day:%A, %d %B}", SECTION)]
        if ca_key:
            block += paragraphs("Current affairs: " + ca_key)
        if mcq_key:
            block += paragraphs("MCQs: " + mcq_key)
        story.append(KeepTogether(block))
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
    links = [("Telegram: join our channel", TELEGRAM)]
    insta = instagram_link()
    if insta:
        links.append(("Instagram: " + insta.split("/")[-1], insta))
    path = build(days, f"Weekly-Current-Affairs-{today:%d-%b-%Y}.pdf", links)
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
