from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
THEMES = {
    "update": dict(top=(58, 31, 184), bottom=(13, 10, 46), accent=(255, 181, 58), tag="NEW UPDATE"),
    "cutoff": dict(top=(11, 93, 107), bottom=(6, 26, 36), accent=(126, 240, 212), tag="EXPECTED CUT-OFF"),
    "tips": dict(top=(122, 31, 110), bottom=(26, 10, 38), accent=(255, 209, 102), tag="STUDY TIP"),
}
WHITE = (255, 255, 255)

def font(size):
    return ImageFont.truetype("DejaVuSans-Bold.ttf", size)

def regular(size):
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        return font(size)

def wrap(d, text, f, width):
    lines, line = [], ""
    for word in str(text).split():
        test = f"{line} {word}".strip()
        if line and d.textlength(test, font=f) > width:
            lines.append(line)
            line = word
        else:
            line = test
    return lines + [line] if line else lines

def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def background(theme):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=mix(theme["top"], theme["bottom"], y / H))
    glow = Image.new("RGB", (W, H), theme["accent"])
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse((W - 420, -300, W + 300, 420), fill=38)
    img.paste(glow, (0, 0), mask)
    return img

def header(img, d, theme):
    try:
        logo = Image.open("logo-mark.png").convert("RGB").resize((120, 120))
        m = Image.new("L", (120, 120), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, 119, 119), radius=34, fill=255)
        img.paste(logo, (60, 52), m)
    except OSError:
        pass
    d.text((205, 84), "PUNJAB EXAMS DAILY", font=font(42), fill=WHITE, anchor="lm")
    d.text((205, 134), "PPSC  |  PSSSB  |  PUNJAB POLICE", font=regular(25), fill=theme["accent"], anchor="lm")
    d.line([(60, 202), (W - 60, 202)], fill=mix(theme["accent"], theme["bottom"], 0.6), width=3)

def footer(d, theme, extra=""):
    d.rounded_rectangle((60, 1238, W - 60, 1300), radius=31, fill=theme["accent"])
    d.text((W // 2, 1269), "Join our Telegram for daily updates  |  Link in bio", font=font(27),
           fill=theme["bottom"], anchor="mm")
    if extra:
        d.text((W // 2, 1216), extra, font=regular(24), fill=mix(WHITE, theme["bottom"], 0.25), anchor="mm")

def tag_and_title(d, theme, tag, title, size):
    f = font(30)
    w = d.textlength(tag, font=f) + 56
    d.rounded_rectangle((60, 236, 60 + w, 292), radius=28, fill=theme["accent"])
    d.text((60 + w / 2, 264), tag, font=f, fill=theme["bottom"], anchor="mm")
    tf = font(size)
    y = 328
    for line in wrap(d, title, tf, 960):
        d.text((60, y), line, font=tf, fill=WHITE)
        y += size * 1.22
    return y + 26

def body_update(d, theme, post, size, y):
    facts = post.get("facts", [])[:4]
    if facts:
        cw, gap = 465, 30
        row_h = []
        cells = []
        for fact in facts:
            lines = wrap(d, fact["value"], font(size), cw - 44)
            cells.append((fact["label"].upper(), lines))
        rows = [cells[i:i + 2] for i in range(0, len(cells), 2)]
        for row in rows:
            h = 26 + 18 + max(len(c[1]) for c in row) * size * 1.25 + 30
            for i, (label, lines) in enumerate(row):
                x = 60 + i * (cw + gap)
                d.rounded_rectangle((x, y, x + cw, y + h), radius=26, fill=mix(theme["accent"], theme["bottom"], 0.82))
                d.text((x + 24, y + 22), label, font=regular(23), fill=theme["accent"])
                for j, line in enumerate(lines):
                    d.text((x + 24, y + 56 + j * size * 1.25), line, font=font(size), fill=WHITE)
            y += h + 24
        y += 10
    for point in post.get("points", [])[:5]:
        lines = wrap(d, point, regular(size), 900)
        d.ellipse((64, y + size * 0.42, 82, y + size * 0.42 + 18), fill=theme["accent"])
        for j, line in enumerate(lines):
            d.text((110, y + j * size * 1.3), line, font=regular(size), fill=WHITE)
        y += len(lines) * size * 1.3 + 22
    return y

def body_cutoff(d, theme, post, size, y):
    rows = post.get("rows", [])[:8]
    x1, x2 = 60, W - 60
    split = 640
    row_h = size * 1.2 + 34
    d.rounded_rectangle((x1, y, x2, y + row_h), radius=20, fill=theme["accent"])
    d.text((x1 + 30, y + row_h / 2), "CATEGORY", font=font(size - 6), fill=theme["bottom"], anchor="lm")
    d.text((split + 30, y + row_h / 2), "EXPECTED", font=font(size - 6), fill=theme["bottom"], anchor="lm")
    y += row_h + 10
    for i, row in enumerate(rows):
        fill = mix(theme["accent"], theme["bottom"], 0.86 if i % 2 == 0 else 0.92)
        d.rounded_rectangle((x1, y, x2, y + row_h), radius=20, fill=fill)
        d.text((x1 + 30, y + row_h / 2), row["category"], font=font(size), fill=WHITE, anchor="lm")
        d.text((split + 30, y + row_h / 2), row["marks"], font=font(size), fill=theme["accent"], anchor="lm")
        y += row_h + 10
    return y + 10

def body_tips(d, theme, post, size, y):
    for i, point in enumerate(post.get("points", [])[:5], 1):
        lines = wrap(d, point, regular(size), 840)
        h = len(lines) * size * 1.3
        d.ellipse((60, y, 120, y + 60), fill=theme["accent"])
        d.text((90, y + 30), str(i), font=font(34), fill=theme["bottom"], anchor="mm")
        for j, line in enumerate(lines):
            d.text((150, y + 4 + j * size * 1.3), line, font=regular(size), fill=WHITE)
        y += max(h, 60) + 30
    return y

BODIES = {"update": body_update, "cutoff": body_cutoff, "tips": body_tips}

def render(post, path="update.jpg"):
    kind = post["type"] if post.get("type") in THEMES else "update"
    theme = THEMES[kind]
    tag = post.get("tag") or theme["tag"]
    note = post.get("note", "")
    limit = 1190 if note else 1215
    for title_size in (68, 60, 54, 48):
        for size in (40, 36, 32, 28, 25):
            img = background(theme)
            d = ImageDraw.Draw(img)
            header(img, d, theme)
            y = tag_and_title(d, theme, tag.upper()[:28], post["title"], title_size)
            y = BODIES[kind](d, theme, post, size, y)
            if y <= limit:
                footer(d, theme, note)
                img.save(path, quality=93)
                return path
    raise RuntimeError("Text is too long for the poster. Please send fewer details.")
