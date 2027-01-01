"""Posting videos and text to YouTube, TikTok, Facebook, Instagram (and, optionally, Telegram and X).

A platform posts only when it is enabled in config.yaml and its secrets are
set as environment variables (README.md says where each one comes from).
With dry_run, nothing is sent: each post is printed instead.
"""

import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from . import DATA

REELS = DATA / "reels"           # videos waiting to be fetched by Instagram from the site

T = 60  # seconds, for ordinary API calls


def env(*names):
    vals = [os.environ.get(n, "").strip() for n in names]
    return vals if all(vals) else None


def raise_for(r, what):
    if r.status_code >= 400:
        raise RuntimeError(f"{what}: HTTP {r.status_code} {r.text[:300]}")
    return r


def meta(method, url, what, retry_wait=20, **kw):
    """A Graph API call (no file in it) tried once more after a short wait when Meta
    answers with a server error (5xx), which it says to retry; the reply, checked."""
    r = requests.request(method, url, timeout=T, **kw)
    if r.status_code >= 500:
        time.sleep(retry_wait)
        r = requests.request(method, url, timeout=T, **kw)
    return raise_for(r, what)


# ---- YouTube (Shorts) -------------------------------------------------------------

def youtube(post, video, cfg, state):
    creds = env("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
    if not creds or not video:
        return None
    cid, secret, refresh = creds
    tok = raise_for(requests.post("https://oauth2.googleapis.com/token", timeout=T, data={
        "client_id": cid, "client_secret": secret, "refresh_token": refresh, "grant_type": "refresh_token"}),
        "YouTube token").json()["access_token"]
    size = Path(video).stat().st_size
    meta = {"snippet": {"title": (post["title"] + " #Shorts")[:100], "description": post["caption"][:4900],
                        "tags": post["tags"][:15], "categoryId": "25"},
            "status": {"privacyStatus": cfg["publish"]["youtube"]["privacy"], "selfDeclaredMadeForKids": False}}
    r = raise_for(requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", timeout=T,
        headers={"Authorization": f"Bearer {tok}", "X-Upload-Content-Type": "video/mp4",
                 "X-Upload-Content-Length": str(size)}, json=meta), "YouTube start")
    with open(video, "rb") as fh:
        r = raise_for(requests.put(r.headers["Location"], data=fh, timeout=600,
                                   headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"}), "YouTube upload")
    return f"https://youtube.com/shorts/{r.json()['id']}"


# ---- TikTok -------------------------------------------------------------------------

def tiktok(post, video, cfg, state):
    from . import tiktok_token
    creds = env("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET")
    refresh = tiktok_token.load() or os.environ.get("TIKTOK_REFRESH_TOKEN", "").strip()
    if not creds or not refresh or not video:
        return None
    key, secret = creds
    tok = raise_for(requests.post("https://open.tiktokapis.com/v2/oauth/token/", timeout=T, data={
        "client_key": key, "client_secret": secret, "grant_type": "refresh_token", "refresh_token": refresh}),
        "TikTok token").json()
    if "access_token" not in tok:
        raise RuntimeError(f"TikTok token: {tok}")
    tiktok_token.save(tok.get("refresh_token") or refresh)       # TikTok may hand out a new one; kept encrypted
    if tok.get("refresh_expires_in", 10 ** 9) < 30 * 86400:
        print("  tiktok: the login expires within 30 days; run the 'TikTok login' workflow again")
    h = {"Authorization": f"Bearer {tok['access_token']}", "Content-Type": "application/json; charset=UTF-8"}
    size = Path(video).stat().st_size
    source = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}
    if cfg["publish"]["tiktok"].get("mode") == "draft":            # to the TikTok app's inbox, to post by hand
        init = raise_for(requests.post("https://open.tiktokapis.com/v2/post/publish/inbox/video/init/", headers=h,
                                       timeout=T, json={"source_info": source}), "TikTok init").json()["data"]
        upload_tiktok(init["upload_url"], video, size)
        return f"TikTok draft sent to the app's inbox ({init['publish_id']})"
    info = raise_for(requests.post("https://open.tiktokapis.com/v2/post/publish/creator_info/query/", headers=h,
                                   timeout=T), "TikTok creator info").json().get("data", {})
    allowed = info.get("privacy_level_options") or ["SELF_ONLY"]
    privacy = cfg["publish"]["tiktok"]["privacy"]
    if privacy not in allowed:                                      # e.g. before TikTok's app review
        privacy = allowed[0]
    init = raise_for(requests.post("https://open.tiktokapis.com/v2/post/publish/video/init/", headers=h, timeout=T, json={
        "post_info": {"title": post.get("short_caption", post["caption"])[:2100], "privacy_level": privacy,
                      "disable_duet": False,
                      "disable_comment": False, "disable_stitch": False},
        "source_info": source}), "TikTok init").json()["data"]
    upload_tiktok(init["upload_url"], video, size)
    return f"TikTok publish id {init['publish_id']} ({privacy})"


def upload_tiktok(url, video, size):
    with open(video, "rb") as fh:
        raise_for(requests.put(url, data=fh, timeout=600, headers={
            "Content-Type": "video/mp4", "Content-Length": str(size), "Content-Range": f"bytes 0-{size - 1}/{size}"}),
            "TikTok upload")


# ---- Facebook Page: a Reel, or a link post --------------------------------------------

REEL_MAX_SECONDS = 90            # Facebook Reels made through the API are at most this long


def video_seconds(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True).stdout
    try:
        return float(json.loads(out)["format"]["duration"])
    except (ValueError, KeyError, TypeError):
        return 0.0


FB_TITLE_BYTES = 180     # Facebook takes a video's title as its file name: at most 255 bytes, and
                         # a Nepali letter is 3 bytes (95 letters failed with "filename is too long")


def fb_title(title, limit=FB_TITLE_BYTES):
    """The title cut to fit Facebook's limit in bytes, at a word when one is near."""
    if len(title.encode("utf-8")) <= limit:
        return title
    cut = title.encode("utf-8")[:limit].decode("utf-8", "ignore")
    word = cut.rsplit(" ", 1)[0]
    return (word if len(word) >= len(cut) * 0.6 else cut).rstrip(" ,:;|-–") + "…"


def fb_cover(video_id, video, tok, cfg):
    """Best effort: the video's cover (its first frame, saved beside it as <name>-cover.jpg)
    as its Facebook thumbnail; Facebook otherwise picks a frame from the middle. Returns a
    note for the log. A cover that cannot be set never fails the post."""
    cover = Path(video).with_name(Path(video).stem + "-cover.jpg")
    if not cover.exists():
        return ""
    url = f"https://graph.facebook.com/{cfg['publish']['facebook']['graph_version']}/{video_id}/thumbnails"
    why = ""
    for attempt in (1, 2):                          # a video still being processed may refuse it at first
        try:
            with open(cover, "rb") as fh:
                r = requests.post(url, timeout=T, data={"is_preferred": "true", "access_token": tok},
                                  files={"source": ("cover.jpg", fh, "image/jpeg")})
            if r.ok:
                return ", cover set"
            try:
                why = f"HTTP {r.status_code}: {r.json().get('error', {}).get('message', '')[:120]}"
            except ValueError:
                why = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            why = type(e).__name__
        if attempt == 1:
            time.sleep(20)
    return f", cover not set ({why})"


def facebook_day(now):
    """When Facebook's present day began: it shows only the first few videos of a day, and
    its day seems to start at midnight in California (13:45 in Nepal, 12:45 in summer)."""
    return now.astimezone(ZoneInfo("America/Los_Angeles")).replace(hour=0, minute=0, second=0, microsecond=0)


def facebook_turn(cfg, state, now, hhmm=None):
    """Whether the video due at hhmm (Nepal time) goes to Facebook too. At most
    publish.facebook.videos_per_day do: those of video_times, and another one only when
    there is room left beside the video_times still to come."""
    f = cfg["publish"]["facebook"]
    limit, times = f.get("videos_per_day"), f.get("video_times") or []
    if not limit:
        return True
    start = facebook_day(now)
    left = limit - sum(datetime.fromisoformat(t) >= start for t in state["fb_videos"])
    coming = 0
    for t in times:
        h, m = map(int, t.split(":"))
        at = now.replace(hour=h, minute=m, second=0, microsecond=0)
        at += timedelta(days=at <= now)
        coming += at < start + timedelta(days=1)
    return left > 0 and (hhmm in times or left > coming)


def facebook_video(post, video, cfg, state):
    """A video on the Facebook Page as an ordinary video post: for videos longer than a
    Reel. Sent in pieces (Facebook's chunked upload): a long video is too big for one
    request (Facebook answers HTTP 413)."""
    creds = env("FB_PAGE_ID", "FB_PAGE_TOKEN")
    if not creds:
        return None
    page, tok = creds
    url = f"https://graph-video.facebook.com/{cfg['publish']['facebook']['graph_version']}/{page}/videos"
    size = Path(video).stat().st_size
    s = meta("POST", url, "Facebook video start", data={"upload_phase": "start", "file_size": str(size),
                                                         "access_token": tok}).json()
    session, start, end = s["upload_session_id"], int(s["start_offset"]), int(s["end_offset"])
    with open(video, "rb") as fh:
        while start < end:
            fh.seek(start)
            chunk = fh.read(end - start)
            for attempt in (1, 2, 3):                      # a piece that fails is sent again
                r = requests.post(url, timeout=600, data={"upload_phase": "transfer", "upload_session_id": session,
                                                          "start_offset": str(start), "access_token": tok},
                                  files={"video_file_chunk": ("chunk", chunk, "application/octet-stream")})
                if r.ok or attempt == 3:
                    break
                time.sleep(10)
            t = raise_for(r, f"Facebook video piece at {start}").json()
            start, end = int(t["start_offset"]), int(t["end_offset"])
    meta("POST", url, "Facebook video finish", data={
        "upload_phase": "finish", "upload_session_id": session, "title": fb_title(post["title"]),
        "description": post["caption"], "access_token": tok})
    post["_fb_video_id"] = s["video_id"]            # its address is reused for Instagram
    state["fb_videos"].append(datetime.now(timezone.utc).isoformat())      # counts toward the day's first few
    return f"Facebook video {s['video_id']}" + fb_cover(s["video_id"], video, tok, cfg)


def facebook(post, video, cfg, state):
    creds = env("FB_PAGE_ID", "FB_PAGE_TOKEN")
    if not creds:
        return None
    page, tok = creds
    ver = cfg["publish"]["facebook"]["graph_version"]
    if video and video_seconds(video) > REEL_MAX_SECONDS:
        return facebook_video(post, video, cfg, state)     # a long video: not a Reel
    if not video:
        r = raise_for(requests.post(f"https://graph.facebook.com/{ver}/{page}/feed", timeout=T, data={
            "message": post["caption"], "link": post["link"], "access_token": tok}), "Facebook post")
        return f"Facebook post {r.json().get('id')}"
    base = f"https://graph.facebook.com/{ver}/{page}/video_reels"
    start = raise_for(requests.post(base, timeout=T, data={"upload_phase": "start", "access_token": tok}),
                      "Facebook reel start").json()
    size = Path(video).stat().st_size
    with open(video, "rb") as fh:
        raise_for(requests.post(start["upload_url"], data=fh, timeout=600, headers={
            "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)}), "Facebook reel upload")
    raise_for(requests.post(base, timeout=T, data={
        "upload_phase": "finish", "video_id": start["video_id"], "video_state": "PUBLISHED",
        "description": post["caption"], "access_token": tok}), "Facebook reel publish")
    post["_fb_video_id"] = start["video_id"]        # its address is reused for Instagram
    state["fb_videos"].append(datetime.now(timezone.utc).isoformat())      # counts toward the day's first few
    return f"Facebook reel {start['video_id']}" + fb_cover(start["video_id"], video, tok, cfg)


# ---- Instagram: Reels and photo posts --------------------------------------------------

IG_MAX = 2200                 # characters in an Instagram caption


def ig_account(cfg, state):
    """(Instagram account id, token), or (None, None). The account is the Instagram
    professional account linked to the Facebook Page, found once and remembered;
    IG_USER_ID and IG_TOKEN, when set, are used instead."""
    tok = os.environ.get("IG_TOKEN", "").strip() or os.environ.get("FB_PAGE_TOKEN", "").strip()
    ig = os.environ.get("IG_USER_ID", "").strip() or state.get("ig_user_id")
    page = os.environ.get("FB_PAGE_ID", "").strip()
    if not ig and tok and page:
        ver = cfg["publish"]["instagram"]["graph_version"]
        r = requests.get(f"https://graph.facebook.com/{ver}/{page}", timeout=T,
                         params={"fields": "instagram_business_account", "access_token": tok})
        ig = (r.json().get("instagram_business_account") or {}).get("id") if r.ok else None
        if ig:
            state["ig_user_id"] = ig
    return (ig, tok) if ig and tok else (None, None)


def ig_caption(text, cfg):
    """The caption within Instagram's limit: whole stories only, then where the rest is."""
    if len(text) <= IG_MAX:
        return text
    page = cfg["site"].get("facebook", cfg["site"]["name"])
    note = f"\n\n… पूरा विवरण फेसबुक पेज '{page}' मा 🔔\n#NewsBell #NepalNews #Nepal"
    cut = text[:IG_MAX - len(note)]
    if "\n\n" in cut:
        cut = cut[:cut.rfind("\n\n")]
    return cut.rstrip() + note


class IGProcessingError(RuntimeError):
    pass


def ig_wait_and_publish(g, ig, cid, tok, what):
    for _ in range(90):                                   # Instagram processes the media first
        status = requests.get(f"{g}/{cid}", timeout=T,
                              params={"fields": "status_code,status", "access_token": tok}).json()
        if status.get("status_code") == "FINISHED":
            break
        if status.get("status_code") == "ERROR":           # "status" says why (an error code and words)
            raise IGProcessingError(f"Instagram {what} processing failed: {status.get('status') or status}")
        time.sleep(5)
    r = meta("POST", f"{g}/{ig}/media_publish", f"Instagram {what} publish", data={
        "creation_id": cid, "access_token": tok})
    return r.json().get("id")


def fb_video_source(post, cfg, tries=30, wait=6):
    """The public address of the video just posted on the Facebook Page, once Facebook
    has processed it (it gives the address only then), or None."""
    creds, vid = env("FB_PAGE_ID", "FB_PAGE_TOKEN"), post.get("_fb_video_id")
    if not creds or not vid:
        return None
    g = f"https://graph.facebook.com/{cfg['publish']['facebook']['graph_version']}"
    for _ in range(tries):
        r = requests.get(f"{g}/{vid}", timeout=T, params={"fields": "source", "access_token": creds[1]})
        if r.ok and r.json().get("source"):
            return r.json()["source"]
        time.sleep(wait)
    return None


def queue_reel(post, video, cfg, state):
    """Keep the video for Instagram: it is put on the site (GitHub Pages) at the end of
    this run, and the next run gives Instagram its address there (ig_flush)."""
    REELS.mkdir(parents=True, exist_ok=True)
    name = time.strftime("%Y%m%d-%H%M%S") + "-" + Path(video).name
    shutil.copy2(video, REELS / name)
    state.setdefault("ig_queue", []).append({"file": name, "caption": ig_caption(post["caption"], cfg),
                                             "queued": time.time(), "tries": 0})
    return f"Instagram reel queued ({name}): posted from the site on the next run"


def ig_flush(cfg, state, log=print):
    """Post the Reels waiting in the queue to Instagram, from their address on the site.
    Instagram refuses Reels fetched from Facebook's own copy (error 2207076) and its
    direct upload; a file on a site it can fetch is what its documentation asks for."""
    queue = state.get("ig_queue") or []
    if not queue:
        return
    ig, tok = ig_account(cfg, state)
    base = cfg["site"]["base_url"].rstrip("/") + "/reels/"
    g = f"https://graph.facebook.com/{cfg['publish']['instagram']['graph_version']}"
    keep = []
    for item in queue:
        url, age_h = base + item["file"], (time.time() - item["queued"]) / 3600
        try:
            served = requests.head(url, timeout=30, allow_redirects=True).status_code == 200
        except requests.RequestException:
            served = False
        if not served:
            if age_h > 6:
                log(f"  instagram: dropped {item['file']}: the site never served it (is GitHub Pages on?)")
            else:
                log(f"  instagram: {item['file']} waits for the site to serve it")
                keep.append(item)
            continue
        if not ig:
            log(f"  instagram: dropped {item['file']}: no Instagram account linked to the Page")
            continue
        try:
            c = meta("POST", f"{g}/{ig}/media", "Instagram container", data={
                "media_type": "REELS", "video_url": url, "caption": item["caption"], "access_token": tok}).json()
            log(f"  instagram: Instagram reel {ig_wait_and_publish(g, ig, c['id'], tok, 'reel')} ({item['file']})")
        except Exception as e:                       # tried again next run, three times in all
            item["tries"] = item.get("tries", 0) + 1
            log(f"  instagram: FAILED {item['file']} ({item['tries']}/3): {str(e)[:300]}")
            if item["tries"] < 3:
                keep.append(item)
    state["ig_queue"] = keep
    names = {i["file"] for i in keep}
    for f in REELS.glob("*.mp4"):                      # posted or dropped: no longer needed
        if f.name not in names:
            f.unlink()


def instagram(post, video, cfg, state):
    """The video as an Instagram Reel. With publish.instagram.video_host "pages" it is
    queued and fetched from the site on the next run (queue_reel, ig_flush); otherwise
    Instagram fetches the Facebook video's address, or the direct upload is tried."""
    ig, tok = ig_account(cfg, state)
    if not ig or not video:
        return None
    if cfg["publish"]["instagram"].get("video_host") == "pages":
        return queue_reel(post, video, cfg, state)
    ver = cfg["publish"]["instagram"]["graph_version"]
    g = f"https://graph.facebook.com/{ver}"
    src = fb_video_source(post, cfg)
    if src:
        for attempt in (1, 2):                            # Instagram sometimes fails to fetch it: once more
            c = meta("POST", f"{g}/{ig}/media", "Instagram container", data={
                "media_type": "REELS", "video_url": src, "caption": ig_caption(post["caption"], cfg),
                "access_token": tok}).json()
            try:
                return f"Instagram reel {ig_wait_and_publish(g, ig, c['id'], tok, 'reel')}"
            except IGProcessingError as e:
                if attempt == 2:
                    raise
                print(f"  {e}; trying once more")
                time.sleep(30)
                src = fb_video_source(post, cfg) or src
    c = raise_for(requests.post(f"{g}/{ig}/media", timeout=T, data={
        "media_type": "REELS", "upload_type": "resumable", "caption": ig_caption(post["caption"], cfg),
        "access_token": tok}), "Instagram container").json()
    size = Path(video).stat().st_size
    with open(video, "rb") as fh:
        raise_for(requests.post(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{ver}/{c['id']}", data=fh,
                                timeout=600, headers={"Authorization": f"OAuth {tok}", "offset": "0",
                                                      "file_size": str(size)}), "Instagram upload")
    return f"Instagram reel {ig_wait_and_publish(g, ig, c['id'], tok, 'reel')}"


def hosted_image(post, image, cfg):
    """A public address of a card's image, as Instagram fetches photos by address: the
    photo just posted on the Facebook Page, else the image uploaded there unpublished."""
    creds = env("FB_PAGE_ID", "FB_PAGE_TOKEN")
    if not creds:
        return None
    page, tok = creds
    g = f"https://graph.facebook.com/{cfg['publish']['facebook']['graph_version']}"
    pid = post.get("_fb_photo_id")
    if not pid:
        with open(image, "rb") as fh:
            pid = raise_for(requests.post(f"{g}/{page}/photos", timeout=120,
                                          data={"published": "false", "access_token": tok},
                                          files={"source": ("card.png", fh, "image/png")}),
                            "Facebook image for Instagram").json()["id"]
    images = raise_for(requests.get(f"{g}/{pid}", timeout=T, params={"fields": "images", "access_token": tok}),
                       "Facebook image address").json().get("images") or []
    best = max(images, key=lambda i: i.get("width", 0), default=None)
    return best["source"] if best else None


def instagram_photo(post, image, cfg, state):
    """A card as an Instagram photo post (1080x1350, the 4:5 Instagram allows)."""
    ig, tok = ig_account(cfg, state)
    if not ig or not image:
        return None
    url = hosted_image(post, image, cfg)
    if not url:
        raise RuntimeError("no public address for the image (Facebook Page secrets needed)")
    g = f"https://graph.facebook.com/{cfg['publish']['instagram']['graph_version']}"
    c = meta("POST", f"{g}/{ig}/media", "Instagram photo container", data={
        "image_url": url, "caption": ig_caption(post["caption"], cfg), "access_token": tok}).json()
    return f"Instagram photo {ig_wait_and_publish(g, ig, c['id'], tok, 'photo')}"


# ---- optional: Telegram and X ---------------------------------------------------------------

def telegram(post, video, cfg, state, chat_var="TELEGRAM_CHAT_ID"):
    creds = env("TELEGRAM_BOT_TOKEN", chat_var)
    if not creds:
        return None
    bot, chat = creds
    api = f"https://api.telegram.org/bot{bot}"
    if video:
        with open(video, "rb") as fh:
            r = requests.post(f"{api}/sendVideo", timeout=600, files={"video": fh}, data={
                "chat_id": chat, "caption": post["caption"][:1000], "supports_streaming": "true"})
    else:
        r = requests.post(f"{api}/sendMessage", timeout=T, data={"chat_id": chat, "text": post["caption"]})
    raise_for(r, "Telegram")
    return "Telegram sent"


def x_post(post, video, cfg, state):
    creds = env("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")
    if not creds:
        return None
    from requests_oauthlib import OAuth1
    auth = OAuth1(*creds)
    text = f"{post['title']}\n{post['link']}"[:280]
    r = raise_for(requests.post("https://api.x.com/2/tweets", auth=auth, json={"text": text}, timeout=T), "X")
    return f"X post {r.json().get('data', {}).get('id')}"


PLATFORMS = {"youtube": youtube, "tiktok": tiktok, "facebook": facebook, "instagram": instagram,
             "telegram": telegram, "x": x_post}


# ---- news cards: photo posts --------------------------------------------------------------

def facebook_photo(post, image, cfg, state):
    creds = env("FB_PAGE_ID", "FB_PAGE_TOKEN")
    if not creds:
        return None
    page, tok = creds
    ver = cfg["publish"]["facebook"]["graph_version"]
    with open(image, "rb") as fh:
        r = raise_for(requests.post(f"https://graph.facebook.com/{ver}/{page}/photos", timeout=120,
                                    data={"message": post["caption"], "access_token": tok},
                                    files={"source": ("card.png", fh, "image/png")}), "Facebook photo")
    post["_fb_photo_id"] = r.json().get("id")       # its address is reused for Instagram
    return f"Facebook photo {r.json().get('post_id') or r.json().get('id')}"


def telegram_photo(post, image, cfg, state):
    creds = env("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
    if not creds:
        return None
    bot, chat = creds
    with open(image, "rb") as fh:
        raise_for(requests.post(f"https://api.telegram.org/bot{bot}/sendPhoto", timeout=120, files={"photo": fh},
                                data={"chat_id": chat, "caption": post["caption"][:1000]}), "Telegram photo")
    return "Telegram photo sent"


# Instagram and TikTok take photos only from a public web address, which a card
# doesn't have at posting time, so cards go to Facebook (and Telegram).
CARD_PLATFORMS = {"facebook": facebook_photo, "instagram": instagram_photo, "telegram": telegram_photo}


def failed(results):
    """Whether a post failed everywhere it was tried (then it is tried again next run).
    Skipped platforms (no secrets) aren't counted; nothing tried is not a failure."""
    return bool(results) and all(str(r).startswith("failed") for _, r in results)


def publish(post, videos, cfg, state, dry_run=True, log=print):
    """Send one post everywhere it's enabled. videos: {format: path}."""
    vertical = videos.get("vertical") or next(iter(videos.values()), None)
    return send(PLATFORMS, post, vertical, "video", cfg, state, dry_run, log)


def publish_card(post, image, cfg, state, dry_run=True, log=print):
    """Post one news card (an image) everywhere that takes photos."""
    return send(CARD_PLATFORMS, post, image, "card", cfg, state, dry_run, log)


def send(platforms, post, media, kind, cfg, state, dry_run, log):
    results = []
    for name, fn in platforms.items():
        if not cfg["publish"].get(name, {}).get("enabled"):
            continue
        if name in post.get("_not_on", ()):
            log(f"  {name}: not this one (it shows only the day's first few videos)")
            continue
        if dry_run:
            log(f"  [dry run] {name}: {post['title'][:70]} | {kind}: {Path(media).name if media else 'none'}")
            results.append((name, "dry run"))
            continue
        try:
            got = fn(post, media, cfg, state)
            if got is None:
                log(f"  {name}: skipped (secrets not set)")
                continue
            log(f"  {name}: {got}")
            results.append((name, got))
        except Exception as e:                       # one platform failing must not stop the others
            log(f"  {name}: FAILED {str(e)[:300]}")
            results.append((name, f"failed: {str(e)[:200]}"))
    state["posts"].append({"time": time.strftime("%Y-%m-%d %H:%M"), "title": post["title"], "results": results})
    return results


def review(post, videos, cfg, state, dry_run=True, log=print):
    """Review mode: send an alert to the admin Telegram chat only, for a person to check and post."""
    vertical = videos.get("vertical") or next(iter(videos.values()), None)
    held = dict(post, caption="REVIEW BEFORE POSTING\n\n" + post["caption"])
    if dry_run:
        log(f"  [dry run] review: {post['title'][:70]}")
        return
    try:
        got = telegram(held, vertical, cfg, state, chat_var="TELEGRAM_ADMIN_CHAT_ID")
        log(f"  review: {got or 'no admin chat set (TELEGRAM_ADMIN_CHAT_ID); the alert is only in the log'}")
    except Exception as e:
        log(f"  review: FAILED {str(e)[:200]}")
