"""News cards: one 1080x1350 image per story, for quick photo posts between
the video bulletins (the short, frequent format Nepali social news pages use).

Each card shows the News Bell bar, the section, the headline, a short
summary, the source and the time, and a "verified" badge when two or more
independent sources carry the story. The words are the channel's own
summary; nothing is copied from the source but its name.

A notice from a government office's or party's own website (notices.py) gets a
"सरकारी सूचना" or "पार्टी विज्ञप्ति" label and always names who issued it, with
the notice's own text: it is their statement, quoted as theirs.
"""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import ImageDraw

from . import outlet_summaries, show_sources
from .store import parse_time
from .video import GOLD, RED, WHITE, clean_text, fit, globe_frames, gradient, put, width, wrap

W, H = 1080, 1350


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


def texts(s, lang, cfg):
    ai = s.get("ai") or {}
    own = s["summary"] if (outlet_summaries(cfg) or s.get("issuer")) and s.get("lang") == lang else ""
    if lang == "ne":
        return (ai.get("title_ne") or s["title"]), (ai.get("summary_ne") or own)
    return (ai.get("title_en") or s["title"]), (ai.get("summary_en") or own)


def card(s, cfg, out, lang="en", verified_by=None, breaking=False):
    """Draw one story's card to out (PNG). verified_by: names of the sources that carry it."""
    site, tz = cfg["site"], ZoneInfo(cfg["site"]["timezone"])
    img = gradient(W, H).convert("RGBA")
    frames, glow = globe_frames(400, 1)                # the videos' globe, faint, low on the right
    off = (int(W * 0.78 - glow.width / 2), int(H * 0.74 - glow.height / 2))
    img.alpha_composite(glow, off)
    img.alpha_composite(frames[0], off)
    img = img.convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    ne = lang == "ne"

    # the channel bar
    d.rectangle([0, 0, W, 130], fill=(5, 10, 24))
    bw = width(d, site["name_ne"], 46, True) + 110
    d.rounded_rectangle([36, 28, 36 + bw, 102], 12, fill=RED)
    bell(d, 36 + 44, 65, 44)
    put(d, (36 + 80, 65), site["name_ne"], 46, True, anchor="lm")
    put(d, (36 + bw + 22, 65), site["name"].upper(), 40, True, anchor="lm")
    when = parse_time(s["published"]).astimezone(tz)
    top = when.strftime("%I:%M %p").lstrip("0") if s.get("time_known", True) else when.strftime("%A")
    put(d, (W - 40, 50), top, 34, True, anchor="rm")
    put(d, (W - 40, 92), when.strftime("%d %b %Y"), 26, fill=(190, 200, 220), anchor="rm")
    d.rectangle([0, 130, W, 138], fill=RED)

    y = 190
    notice = NOTICE.get(s.get("issuer"))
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
    d.rounded_rectangle([60, y, 60 + cw, y + 56], 10, fill=color)
    put(d, (80, y + 28), chip, 32, True, anchor="lm")
    y += 96

    title, summary = (clean_text(t) for t in texts(s, lang, cfg))
    size, lines = fit(d, title, W - 120, (84, 54), 6)
    for line in lines:
        put(d, (62, y + 3), line, size, True, fill=(0, 0, 0, 150))
        put(d, (60, y), line, size, True)
        y += int(size * 1.3)
    d.rectangle([60, y + 14, 380, y + 22], fill=notice[1] if notice else RED)
    y += 60
    if notice:                                          # who issued it, always
        put(d, (60, y), "— " + s["source"], 38, True, fill=GOLD)
        y += 70
    if summary:
        for line in wrap(d, summary, 40, False, W - 120)[:6]:
            put(d, (60, y), line, 40, fill=(215, 225, 240))
            y += 56
    if show_sources(cfg) and not notice:
        names = verified_by[:3] if verified_by else [s["source"]]
        src = ("स्रोत: " if ne else ("Sources: " if len(names) > 1 else "Source: ")) + ", ".join(names)
        put(d, (60, y + 20), src, 32, True, fill=GOLD)

    # the bottom bar: the verified badge and the handle
    d.rectangle([0, H - 130, W, H], fill=(5, 10, 24))
    if notice:
        lab = notice[2]
        lw = width(d, lab, 30, True) + (80 if s["issuer"] == "gov" else 56)
        d.rounded_rectangle([40, H - 96, 40 + lw, H - 36], 30, fill=(22, 130, 70) if s["issuer"] == "gov" else notice[1])
        if s["issuer"] == "gov":
            d.line([(64, H - 66), (76, H - 54), (98, H - 80)], fill=WHITE, width=6)
        put(d, (110 if s["issuer"] == "gov" else 68, H - 66), lab, 30, True, anchor="lm")
    elif verified_by and len(verified_by) > 1:
        if show_sources(cfg):
            lab = f"{len(verified_by)} स्रोतबाट पुष्टि" if ne else f"Confirmed by {len(verified_by)} sources"
        else:
            lab = "पुष्टि भएको समाचार" if ne else "Verified news"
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
