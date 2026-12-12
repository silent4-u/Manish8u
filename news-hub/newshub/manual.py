"""Posting a video someone hands in (the "Post a video" workflow).

The video is framed in News Bell's style: a vertical 1080x1920 picture with the
News Bell bar and our headline above it, a short detail and the credit below it,
and the handle at the foot. It is posted to the Facebook Page as a video and to
Instagram as a Reel, with the headline, detail and credit in the caption.

Only post a video News Bell may use: its own, or one its maker shares for others
to use (an official office's public video, with the credit given). Another news
outlet's video brings copyright claims that can get the Page restricted.
"""

import json
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from PIL import ImageDraw

from . import DATA, publish
from .cards import channel_bar
from .video import GOLD, RED, gradient, put, width, wrap

W, H = 1080, 1920
MAX_VIDEO_H = 1000                 # a tall (portrait) video is scaled down to this


def probe(path):
    """(width, height, seconds) of a video."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    info = json.loads(out)
    st = info["streams"][0]
    return int(st["width"]), int(st["height"]), float(info["format"].get("duration") or 0)


def lines_that_fit(d, text, max_w, sizes, max_h, bold, spacing):
    """The largest size (stepping down) whose wrapped lines fit max_h: (size, lines)."""
    big, small = sizes
    for size in range(big, small - 1, -2):
        lines = wrap(d, text, size, bold, max_w)
        if len(lines) * int(size * spacing) <= max_h:
            return size, lines
    size = small
    lines = wrap(d, text, size, bold, max_w)
    keep = max(1, max_h // int(size * spacing))
    if len(lines) > keep:
        lines = lines[:keep]
        lines[-1] = lines[-1].rstrip(".,।") + "…"
    return size, lines


def frame(cfg, headline, details, credit, vw, vh, out_png):
    """The picture around the video; returns (x, y, w, h) of the video's place in it.
    The label, headline, video, credit and detail are centred between the bars."""
    img = gradient(W, H).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    now = datetime.now(ZoneInfo(cfg["site"]["timezone"]))
    channel_bar(d, cfg["site"], now.strftime("%d %b %Y"), "")
    size, lines = lines_that_fit(d, headline, W - 120, (78, 50), 330, True, 1.28)
    scale = min(W / vw, MAX_VIDEO_H / vh)          # full width; a tall video scaled to MAX_VIDEO_H
    w, h = int(vw * scale) // 2 * 2, int(vh * scale) // 2 * 2
    head_h = 80 + len(lines) * int(size * 1.28)     # the label and the headline
    credit_h = 52 if credit else 0
    room = H - 170 - (172 + head_h + 28 + h + 24 + credit_h)
    dsize, dlines = lines_that_fit(d, details, W - 120, (40, 30), max(0, room), False, 1.4) if details else (0, [])
    total = head_h + 28 + h + 24 + credit_h + len(dlines) * int(dsize * 1.4)
    y = 138 + max(34, (H - 138 - 138 - total) // 2)

    lab = "समाचार"
    lw = width(d, lab, 34, True) + 44
    d.rectangle([60, y, 60 + lw, y + 56], fill=RED)
    put(d, (82, y + 28), lab, 34, True, anchor="lm")
    y += 80
    for line in lines:
        put(d, (62, y + 3), line, size, True, fill=(0, 0, 0, 150))
        put(d, (60, y), line, size, True)
        y += int(size * 1.28)
    top, left = y + 28, (W - w) // 2
    d.rectangle([0, top - 6, W, top + h + 6], fill=(0, 0, 0))
    y = top + h + 24
    if credit:
        put(d, (60, y), credit, 28, True, fill=GOLD)
        y += 52
    for line in dlines:
        put(d, (60, y), line, dsize, fill=(215, 225, 240))
        y += int(dsize * 1.4)
    # the foot: where to follow
    d.rectangle([0, H - 130, W, H], fill=(5, 10, 24))
    d.rectangle([0, H - 138, W, H - 130], fill=RED)
    ig = cfg["site"].get("instagram")
    put(d, (60, H - 66), "फेसबुक: " + cfg["site"].get("facebook", cfg["site"]["name"]), 32, True, anchor="lm")
    if ig:
        put(d, (W - 60, H - 66), "इन्स्टाग्राम: " + ig, 32, True, fill=(200, 210, 230), anchor="rm")
    Path(out_png).parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return left, top, w, h


def make(cfg, src, headline, details="", credit="", out_dir=None):
    """Frame the video src; returns the path of the framed MP4."""
    out_dir = Path(out_dir or DATA / "manual")
    vw, vh, secs = probe(src)
    png = out_dir / "frame.png"
    x, y, w, h = frame(cfg, headline, details, credit, vw, vh, png)
    out = out_dir / f"framed-{Path(src).stem[:40]}.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(png), "-i", str(src),
        "-filter_complex", f"[1:v]scale={w}:{h}[v];[0:v][v]overlay={x}:{y}:shortest=1,format=yuv420p[o]",
        "-map", "[o]", "-map", "1:a?", "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)], check=True)
    print(f"  framed: {out.name} ({secs:.0f} s, from {vw}x{vh})")
    return out


def caption(cfg, headline, details, credit):
    from .__main__ import HASHTAGS, follow_line
    parts = [f"🔔 {headline}"]
    if details:
        parts += ["", details]
    if credit:
        parts += ["", credit]
    parts += ["", follow_line(cfg), " ".join(HASHTAGS)]
    return "\n".join(parts)


def facebook_video(post, video, cfg, state):
    """The video on the Facebook Page, as an ordinary video post (Reels are 90 s at most)."""
    creds = publish.env("FB_PAGE_ID", "FB_PAGE_TOKEN")
    if not creds:
        return None
    page, tok = creds
    ver = cfg["publish"]["facebook"]["graph_version"]
    with open(video, "rb") as fh:
        r = publish.raise_for(requests.post(
            f"https://graph-video.facebook.com/{ver}/{page}/videos", timeout=1200,
            data={"title": post["title"][:250], "description": post["caption"], "access_token": tok},
            files={"source": (Path(video).name, fh, "video/mp4")}), "Facebook video")
    post["_fb_video_id"] = r.json().get("id")       # its address is reused for Instagram
    return f"Facebook video {r.json().get('id')}"


def post_video(cfg, src, headline, details="", credit="", dry_run=True):
    """Frame the video and post it to Facebook (video) and Instagram (Reel)."""
    framed = make(cfg, src, headline, details, credit)
    post = {"title": headline, "caption": caption(cfg, headline, details, credit), "link": "", "tags": []}
    print("  caption:\n    " + post["caption"].replace("\n", "\n    "))
    state = {"posts": []}
    results = publish.send({"facebook": facebook_video, "instagram": publish.instagram}, post, framed, "video",
                           cfg, state, dry_run, print)
    if publish.failed(results):
        raise SystemExit("not posted anywhere")
    return framed, results
