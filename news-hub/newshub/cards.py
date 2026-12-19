"""News cards: one 1080x1350 image per story, for quick photo posts between
the video bulletins (the short, frequent format Nepali social news pages use).

Each card shows the News Bell bar, the section, the headline, a short detail in
small letters under it, and the time. Stories are posted only once two
independent sources carry them; with posts.show_sources on, the card also names
them. The words are the channel's own summary; nothing is copied from a news
outlet but its name.

A notice from a government office's or party's own website (notices.py) gets a
"सरकारी सूचना" or "पार्टी विज्ञप्ति" label and always names who issued it, with
the notice's own text and, when its website has one, its own photo (credited):
it is their statement, quoted as theirs. A story without a photo of its own gets a
stock photo marked "प्रतीकात्मक तस्बिर" (symbolic photo), when photos.symbolic is on,
but never a story about a person: a stranger's photo would look like them, so such a
story has its own photo or none. News outlets' photos are never used.
"""

import io
import json
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import nepali_datetime
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from . import DATA, outlet_summaries, show_sources
from .collect import UA
from .store import parse_time
from .video import GOLD, RED, WHITE, clean_text, fit, globe_frames, gradient, put, width, wrap

W, H = 1080, 1350
PHOTO_H = 470                 # the photo band under the channel bar, when the story has a photo
MAX_PHOTO = 8_000_000         # bytes
DETAIL = 34                   # the detail under the headline: small letters
SYMBOLIC = "प्रतीकात्मक तस्बिर"   # "symbolic photo": a stock picture, not of the event itself


def bell(d, cx, cy, h, fill=WHITE):
    """A simple bell, h pixels tall, centred on (cx, cy)."""
    w = h * 0.9
    top = cy - h / 2
    d.ellipse([cx - h * 0.08, top, cx + h * 0.08, top + h * 0.16], fill=fill)
    d.chord([cx - w * 0.36, top + h * 0.1, cx + w * 0.36, top + h * 0.75], 180, 360, fill=fill)
    d.polygon([(cx - w * 0.36, top + h * 0.42), (cx + w * 0.36, top + h * 0.42),
               (cx + w * 0.5, top + h * 0.8), (cx - w * 0.5, top + h * 0.8)], fill=fill)
    d.rounded_rectangle([cx - w * 0.54, top + h * 0.76, cx + w * 0.54, top + h * 0.86], h * 0.04, fill=fill)
    d.ellipse([cx - h * 0.1, top + h * 0.84, cx + h * 0.1, top + h * 1.0], fill=fill)


NOTICE = {"gov": ("सरकारी सूचना", (28, 92, 170), "आधिकारिक सूचना"),
          "party": ("पार्टी विज्ञप्ति", (112, 62, 150), "पार्टीको आफ्नै विज्ञप्ति")}


def channel_bar(d, site, top, date):
    """The News Bell bar across the top: the bell and name, and a time and date."""
    d.rectangle([0, 0, W, 130], fill=(5, 10, 24))
    bw = width(d, site["name_ne"], 46, True) + 110
    d.rounded_rectangle([36, 28, 36 + bw, 102], 12, fill=RED)
    bell(d, 36 + 44, 65, 44)
    put(d, (36 + 80, 65), site["name_ne"], 46, True, anchor="lm")
    put(d, (36 + bw + 22, 65), site["name"].upper(), 40, True, anchor="lm")
    put(d, (W - 40, 50), top, 34, True, anchor="rm")
    put(d, (W - 40, 92), date, 26, fill=(190, 200, 220), anchor="rm")
    d.rectangle([0, 130, W, 138], fill=RED)


def background():
    img = gradient(W, H).convert("RGBA")
    frames, glow = globe_frames(400, 1)                # the videos' globe, faint, low on the right
    off = (int(W * 0.78 - glow.width / 2), int(H * 0.74 - glow.height / 2))
    img.alpha_composite(glow, off)
    img.alpha_composite(frames[0], off)
    return img.convert("RGB")


def digest(stories, cfg, out, lang, now):
    """Several stories in one photo: a numbered list of headlines, each with a short
    detail in small letters. The post's text carries each story's full detail."""
    site, ne = cfg["site"], lang == "ne"
    img = background()
    d = ImageDraw.Draw(img, "RGBA")
    channel_bar(d, site, now.strftime("%I:%M %p").lstrip("0"), now.strftime("%d %b %Y"))
    digits = str.maketrans("0123456789", "०१२३४५६७८९") if ne else None
    h = now.hour
    if ne:
        from .site import bs_label
        part = "बिहान" if h < 11 else "दिउँसो" if h < 16 else "साँझ" if h < 20 else "राति"
        put(d, (60, 168), f"{part}का मुख्य समाचार", 58, True)
        put(d, (60, 250), bs_label(nepali_datetime.date.from_datetime_date(now.date())), 32, True, fill=GOLD)
    else:
        put(d, (60, 168), "TOP STORIES", 58, True)
        put(d, (60, 250), now.strftime("%A, %d %B %Y"), 32, True, fill=GOLD)
    d.rectangle([60, 306, 380, 314], fill=RED)

    top, bottom = 338, H - 150
    n = len(stories)
    item_h = (bottom - top) / max(n, 1)
    # the fewer the stories, the bigger the type and the longer the detail
    hs, h_lines, ds, d_lines, r = next(t[1:] for t in (
        (240, 50, 2, 32, 3, 28), (200, 44, 2, 30, 2, 26), (170, 44, 2, 30, 1, 26), (138, 38, 2, 28, 1, 24),
        (110, 36, 1, 28, 1, 24), (84, 33, 1, 26, 1, 22), (0, 33, 1, 26, 0, 22)) if item_h >= t[0])

    def cut(text, size, bold, w, most):
        lines = wrap(d, text, size, bold, w)
        if len(lines) > most:
            lines = lines[:most]
            lines[-1] = lines[-1].rstrip(".,।") + "…"
        return lines

    for i, s in enumerate(stories):
        y0 = int(top + i * item_h)
        num = str(i + 1).translate(digits) if digits else str(i + 1)
        d.ellipse([60, y0 + 2, 60 + 2 * r, y0 + 2 + 2 * r], fill=RED)
        put(d, (60 + r, y0 + 2 + r), num, int(r * 1.1), True, anchor="mm")
        x = 60 + 2 * r + 22
        w = W - 60 - x
        title, detail = (clean_text(t) for t in texts(s, lang, cfg))
        y = y0
        for line in cut(title, hs, True, w, h_lines):
            put(d, (x, y), line, hs, True)
            y += int(hs * 1.25)
        if detail and d_lines:
            for line in cut(detail, ds, False, w, d_lines):
                put(d, (x, y + 2), line, ds, fill=(200, 212, 232))
                y += int(ds * 1.35)
        if i < n - 1:
            d.line([(x, int(top + (i + 1) * item_h) - 10), (W - 60, int(top + (i + 1) * item_h) - 10)],
                   fill=(255, 255, 255, 45), width=2)

    d.rectangle([0, H - 130, W, H], fill=(5, 10, 24))
    lab = "विस्तृत विवरण पोस्टमा पढ्नुहोस्" if ne else "Full details in the post"
    lw = width(d, lab, 30, True) + 56
    d.rounded_rectangle([40, H - 96, 40 + lw, H - 36], 30, fill=RED)
    put(d, (68, H - 66), lab, 30, True, anchor="lm")
    put(d, (W - 40, H - 66), cfg["video"]["handles"], 34, True, fill=(200, 210, 230), anchor="rm")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out, optimize=True)
    return Path(out)


def photo(url, w, h):
    """The story's own photo, cut to w x h, or None. A tall picture (a scanned letter, a
    portrait) is shown whole on a blurred copy of itself; logos and icons are skipped."""
    if not url or not url.startswith(("https://", "http://")):
        return None
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=20, stream=True)
        r.raise_for_status()
        data = r.raw.read(MAX_PHOTO + 1, decode_content=True)
        if len(data) > MAX_PHOTO:
            return None
        src = Image.open(io.BytesIO(data))
        src.load()
        src = src.convert("RGB")
    except Exception:                            # no photo is fine; a broken one must not stop the post
        return None
    if src.width < 320 or src.height < 200:
        return None
    if src.width / src.height < 1.2:
        bg = ImageOps.fit(src, (w, h)).filter(ImageFilter.GaussianBlur(28))
        bg = Image.blend(bg, Image.new("RGB", (w, h), (5, 10, 24)), 0.45)
        fg = ImageOps.contain(src, (w, h))
        bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
        return bg
    return ImageOps.fit(src, (w, h), centering=(0.5, 0.4))


# Words in a headline that say it is about a person: a death, an office-holder, a statement.
# Matched loosely on purpose: a story wrongly taken for one only goes without a stock photo.
PERSON_WORDS_NE = ("निधन", "श्रद्धाञ्जलि", "अन्त्येष्टि", "दाहसंस्कार", "अन्तिम बिदाइ", "शोक बिदा", "मन्त्री",
                   "राष्ट्रपति", "अध्यक्ष", "सभापति", "नेता", "सांसद", "मेयर", "सभामुख", "न्यायाधीश", "राजदूत", "गभर्नर",
                   "सचिव", "प्रवक्ता", "कप्तान", "खेलाडी", "अभिनेता", "अभिनेत्री", "गायक", "गायिका", "कलाकार",
                   "ले भने", "को भनाइ", "को आरोप", "पक्राउ", "भेटवार्ता")
PERSON_WORDS_EN = re.compile(r"\b(dies|died|passes away|passed away|funeral|tribute|minister|president|"
                             r"prime minister|pm|leader|chairman|chairperson|chair|mayor|mp|lawmaker|speaker|"
                             r"justice|judge|ambassador|governor|secretary|spokesperson|captain|coach|actor|"
                             r"actress|singer|says|said|arrested|meets)\b", re.I)


def about_person(s):
    """True when the story is about a person (Claude says so, or its headline does)."""
    ai = s.get("ai") or {}
    if ai.get("about_person"):
        return True
    ne = " ".join(t for t in (s.get("title"), ai.get("title_ne")) if t)
    en = " ".join(t for t in (s.get("title"), ai.get("title_en")) if t)
    return any(w in ne for w in PERSON_WORDS_NE) or bool(PERSON_WORDS_EN.search(en))


def symbolic(s, cfg, w=W, h=PHOTO_H):
    """A stock photo of the story's subject from Pexels (free; needs PEXELS_API_KEY) and its
    credit, or (None, None). The keywords are Claude's (photo_en), else the section's.
    Never for a party's statement or a story about a person (a stranger's photo would look
    like them), and never a photo used on a recent card."""
    p, key = cfg.get("photos", {}), os.environ.get("PEXELS_API_KEY")
    if not p.get("symbolic") or not key or s.get("issuer") == "party" or about_person(s):
        return None, None
    queries = p.get("queries", {})
    query = ((s.get("ai") or {}).get("photo_en") or "").strip() or queries.get(
        "gov" if s.get("issuer") == "gov" else s.get("category"), queries.get("general", "news"))
    used_file = DATA / "photos_used.json"
    try:
        used = json.loads(used_file.read_text())
    except (OSError, ValueError):
        used = []
    try:
        r = requests.get("https://api.pexels.com/v1/search", timeout=20,
                         params={"query": query, "per_page": 15, "orientation": "landscape"},
                         headers={"Authorization": key, "User-Agent": UA})
        r.raise_for_status()
        found = r.json().get("photos") or []
    except Exception:                            # no symbolic photo is fine
        return None, None
    for ph in found:
        if ph.get("id") in used:
            continue
        pic = photo((ph.get("src") or {}).get("large2x") or (ph.get("src") or {}).get("large"), w, h)
        if pic:
            used_file.parent.mkdir(parents=True, exist_ok=True)
            used_file.write_text(json.dumps(([ph.get("id")] + used)[:300]))
            return pic, f"{SYMBOLIC} · Pexels / {ph.get('photographer', '')}".rstrip(" /")
    return None, None


def texts(s, lang, cfg):
    ai = s.get("ai") or {}
    own = s["summary"] if (outlet_summaries(cfg) or s.get("issuer")) and s.get("lang") == lang else ""
    if lang == "ne":
        return (ai.get("title_ne") or s["title"]), (ai.get("summary_ne") or own)
    return (ai.get("title_en") or s["title"]), (ai.get("summary_en") or own)


def card(s, cfg, out, lang="en", verified_by=None, breaking=False):
    """Draw one story's card to out (PNG). verified_by: names of the sources that carry it."""
    site, tz = cfg["site"], ZoneInfo(cfg["site"]["timezone"])
    img = background()
    d = ImageDraw.Draw(img, "RGBA")
    ne = lang == "ne"

    when = parse_time(s["published"]).astimezone(tz)
    channel_bar(d, site, when.strftime("%I:%M %p").lstrip("0") if s.get("time_known", True) else when.strftime("%A"),
                when.strftime("%d %b %Y"))

    notice = NOTICE.get(s.get("issuer"))
    pic = photo(s.get("image"), W, PHOTO_H)              # its own photo (an office's or party's notice)
    credit = (("तस्बिर: " if ne else "Photo: ") + s["source"]) if pic else None
    if not pic:
        pic, credit = symbolic(s, cfg)                   # else a stock photo, marked as symbolic
    s["photo"] = ("symbolic" if credit.startswith(SYMBOLIC) else "own") if pic else None
    y = 190
    if pic:                                              # the photo, with the labels on it
        img.paste(pic, (0, 138))
        d.rectangle([0, 138 + PHOTO_H - 120, W, 138 + PHOTO_H], fill=(0, 0, 0, 90))
        cw = width(d, credit, 24, True) + 28
        d.rectangle([W - 24 - cw, 138 + PHOTO_H - 46, W - 24, 138 + PHOTO_H - 12], fill=(0, 0, 0, 160))
        put(d, (W - 38, 138 + PHOTO_H - 29), credit, 24, True, fill=(230, 235, 245), anchor="rm")
        y = 160
    if breaking or notice:
        lab, fill = (notice[0], notice[1]) if notice else ("ताजा खबर" if ne else "BREAKING", RED)
        lw = width(d, lab, 40, True) + 56
        d.rectangle([60, y, 60 + lw, y + 66], fill=fill)
        put(d, (88, y + 33), lab, 40, True, anchor="lm")
        y += 96
    cat = next((c for c in cfg["categories"] if c["slug"] == s.get("category")), None)
    where = ("नेपाल" if s.get("region") == "nepal" else "विश्व") if ne else ("NEPAL" if s.get("region") == "nepal" else "WORLD")
    chip = f'{where}  |  {(cat["name_ne"] if ne else cat["name"].upper()) if cat else ("समाचार" if ne else "NEWS")}'
    color = tuple(int(cat["color"][i:i + 2], 16) for i in (1, 3, 5)) if cat else (90, 90, 90)
    cw = width(d, chip, 32, True) + 40
    if pic:
        y = 138 + PHOTO_H - 80
    d.rounded_rectangle([60, y, 60 + cw, y + 56], 10, fill=color)
    put(d, (80, y + 28), chip, 32, True, anchor="lm")
    y = 138 + PHOTO_H + 36 if pic else y + 96

    title, summary = (clean_text(t) for t in texts(s, lang, cfg))
    size, lines = fit(d, title, W - 120, (70, 50) if pic else (84, 54), 3 if pic else 6)
    for line in lines:
        put(d, (62, y + 3), line, size, True, fill=(0, 0, 0, 150))
        put(d, (60, y), line, size, True)
        y += int(size * 1.3)
    d.rectangle([60, y + 14, 380, y + 22], fill=notice[1] if notice else RED)
    y += 60
    if notice:                                          # who issued it, always
        put(d, (60, y), "— " + s["source"], 38, True, fill=GOLD)
        y += 70
    if summary:                                         # the detail, in small letters
        room = max(0, (H - 150 - y) // 48)
        lines = wrap(d, summary, DETAIL, False, W - 120)
        if len(lines) > room:
            lines = lines[:room]
            if lines:
                lines[-1] = lines[-1].rstrip(".,।") + "…"
        for line in lines:
            put(d, (60, y), line, DETAIL, fill=(215, 225, 240))
            y += 48
    if show_sources(cfg) and not notice:
        names = verified_by[:3] if verified_by else [s["source"]]
        src = ("स्रोत: " if ne else ("Sources: " if len(names) > 1 else "Source: ")) + ", ".join(names)
        put(d, (60, y + 20), src, 32, True, fill=GOLD)

    # the bottom bar: the notice's badge (or, with sources shown, how many confirm it) and the handle
    d.rectangle([0, H - 130, W, H], fill=(5, 10, 24))
    if notice:
        lab = notice[2]
        lw = width(d, lab, 30, True) + (80 if s["issuer"] == "gov" else 56)
        d.rounded_rectangle([40, H - 96, 40 + lw, H - 36], 30, fill=(22, 130, 70) if s["issuer"] == "gov" else notice[1])
        if s["issuer"] == "gov":
            d.line([(64, H - 66), (76, H - 54), (98, H - 80)], fill=WHITE, width=6)
        put(d, (110 if s["issuer"] == "gov" else 68, H - 66), lab, 30, True, anchor="lm")
    elif verified_by and len(verified_by) > 1 and show_sources(cfg):
        lab = f"{len(verified_by)} स्रोतबाट पुष्टि" if ne else f"Confirmed by {len(verified_by)} sources"
        lw = width(d, lab, 30, True) + 80
        d.rounded_rectangle([40, H - 96, 40 + lw, H - 36], 30, fill=(22, 130, 70))
        d.line([(64, H - 66), (76, H - 54), (98, H - 80)], fill=WHITE, width=6)
        put(d, (110, H - 66), lab, 30, True, anchor="lm")
    put(d, (W - 40, H - 66), cfg["video"]["handles"], 34, True, fill=(200, 210, 230), anchor="rm")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out, optimize=True)
    return Path(out)


def now_label(cfg):
    return datetime.now(ZoneInfo(cfg["site"]["timezone"])).strftime("%Y-%m-%d %H:%M")
