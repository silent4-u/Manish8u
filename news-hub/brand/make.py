"""Profile picture, YouTube banner and Facebook cover in the videos' style.

    python brand/make.py

Reads the channel's name from config.yaml (site.name and site.name_ne), so
after renaming the channel, run this again.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from newshub import load_config                                   # noqa: E402
from newshub.video import RED, WHITE, globe_frames, gradient, put, width   # noqa: E402

TAGLINE = "Nepal & world news  ·  नेपाल र विश्वका ताजा समाचार"


def background(W, H, globe_r, gx, gy):
    img = gradient(W, H).convert("RGBA")
    frames, glow = globe_frames(globe_r, 1)
    off = (int(gx - glow.width / 2), int(gy - glow.height / 2))
    img.alpha_composite(glow, off)
    img.alpha_composite(frames[0], off)
    return img


def bell(d, cx, cy, h, fill=WHITE):
    """A simple bell, h pixels tall, centred on (cx, cy)."""
    w = h * 0.9
    top = cy - h / 2
    d.ellipse([cx - h * 0.08, top, cx + h * 0.08, top + h * 0.16], fill=fill)                  # the loop
    d.chord([cx - w * 0.36, top + h * 0.1, cx + w * 0.36, top + h * 0.75], 180, 360, fill=fill)  # the dome
    d.polygon([(cx - w * 0.36, top + h * 0.42), (cx + w * 0.36, top + h * 0.42),
               (cx + w * 0.5, top + h * 0.8), (cx - w * 0.5, top + h * 0.8)], fill=fill)          # the skirt
    d.rounded_rectangle([cx - w * 0.54, top + h * 0.76, cx + w * 0.54, top + h * 0.86], h * 0.04, fill=fill)
    d.ellipse([cx - h * 0.1, top + h * 0.84, cx + h * 0.1, top + h * 1.0], fill=fill)          # the clapper


def logo(img, cx, mid, s, name, name_ne, tagline=None):
    """The red name box (bell + Nepali name), the English name under it and an
    optional tagline, the whole block centred on (cx, mid). s = Nepali text size."""
    d = ImageDraw.Draw(img)
    rows = s * (2.6 if tagline else 2.05)
    top = mid - rows / 2
    tw = width(d, name_ne, s, True)
    bh = s * 0.95                                  # bell height
    gap = s * 0.28
    inner = bh + gap + tw
    pad = s * 0.38
    box = [cx - inner / 2 - pad, top, cx + inner / 2 + pad, top + s * 1.5]
    d.rounded_rectangle(box, int(s * 0.18), fill=RED)
    bell(d, box[0] + pad + bh / 2, top + s * 0.75, bh)
    put(d, (box[0] + pad + bh + gap, top + s * 0.75), name_ne, s, True, anchor="lm")
    put(d, (cx, box[3] + s * 0.42), name.upper(), int(s * 0.42), True, fill=WHITE, anchor="mm")
    if tagline:
        put(d, (cx, box[3] + s * 0.95), tagline, int(s * 0.24), fill=(200, 212, 232), anchor="mm")


def main():
    site = load_config()["site"]
    name, name_ne = site["name"], site["name_ne"]

    W = 1080                                       # profile picture: inside the centre circle
    img = background(W, W, 430, W / 2, W / 2)
    logo(img, W / 2, W / 2, 150, name, name_ne)
    img.convert("RGB").save(HERE / "profile-picture.png")

    W, H = 2560, 1440                              # YouTube: text inside the centre 1546x423
    img = background(W, H, 520, W / 2 + 640, H / 2)
    logo(img, W / 2 - 330, H / 2, 140, name, name_ne, TAGLINE)
    img.convert("RGB").save(HERE / "youtube-banner.png", optimize=True)

    W, H = 1640, 924                               # Facebook cover: clear of the globe
    img = background(W, H, 380, W / 2 + 520, H / 2)
    logo(img, W / 2 - 270, H / 2, 104, name, name_ne, TAGLINE)
    img.convert("RGB").save(HERE / "facebook-cover.png", optimize=True)

    launch_post(name, name_ne, site["base_url"].split("//")[-1].rstrip("/"),
                load_config()["video"]["handles"], load_config()["bulletins"]["times"])
    print("brand: profile-picture.png, youtube-banner.png, facebook-cover.png, launch-post.png")


def launch_post(name, name_ne, url, handle, times):
    """A 1080x1350 (4:5) first post to pin: what the channel is and when it posts."""
    W, H = 1080, 1350
    img = background(W, H, 470, W / 2, 560).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")                # an RGB image drawn in RGBA mode: see-through boxes blend
    pill = "NOW LIVE  ·  अब सुरु भयो"
    pw = width(d, pill, 34, True) + 60
    d.rounded_rectangle([W / 2 - pw / 2, 70, W / 2 + pw / 2, 132], 31, fill=(255, 196, 0))
    put(d, (W / 2, 101), pill, 34, True, fill=(20, 24, 32), anchor="mm")
    logo(img, W / 2, 300, 120, name, name_ne)
    put(d, (W / 2, 500), "Nepal & world news, every day", 58, True, anchor="mm")
    put(d, (W / 2, 575), "नेपाल र विश्वका ताजा समाचार, हरेक दिन", 46, True, fill=(220, 228, 240), anchor="mm")

    def fmt(hhmm):
        h, m = map(int, hhmm.split(":"))
        return f"{h % 12 or 12}{':%02d' % m if m else ''} {'AM' if h < 12 else 'PM'}"

    x0, x1 = 90, W - 90
    for i, (title, line1, line2) in enumerate([
        ("DAILY BULLETINS  ·  दैनिक बुलेटिन", "  ·  ".join(fmt(t) for t in times), "Nepal time  ·  नेपाली समय"),
        ("BREAKING ALERTS  ·  ताजा खबर", "Posted as soon as 2+ sources confirm",
         "दुई वा बढी स्रोतले पुष्टि गरेपछि मात्र"),
    ]):
        y = 680 + i * 250
        d.rounded_rectangle([x0, y, x1, y + 210], 22, fill=(8, 16, 38, 185), outline=(255, 255, 255, 70), width=2)
        tw = width(d, title, 30, True) + 40
        d.rounded_rectangle([x0 + 30, y + 26, x0 + 30 + tw, y + 76], 10, fill=RED)
        put(d, (x0 + 50, y + 51), title, 30, True, anchor="lm")
        put(d, (x0 + 32, y + 100), line1, 44, True, fill=(255, 255, 255))
        put(d, (x0 + 32, y + 158), line2, 32, fill=(200, 212, 232))
    put(d, (W / 2, 1215), "Every story links to the outlet that reported it", 32, fill=(200, 212, 232), anchor="mm")
    put(d, (W / 2, 1275), f"{handle}   ·   {url}", 34, True, fill=(255, 196, 0), anchor="mm")
    img.convert("RGB").save(HERE / "launch-post.png", optimize=True)


if __name__ == "__main__":
    main()
