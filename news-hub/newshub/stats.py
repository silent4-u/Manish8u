"""The channel's own results, once a day: how many followers the Facebook Page and the
Instagram account have, and how the latest posts did, so that changes are judged by
numbers and not by feel. Read with the Page's own token through Meta's Graph API;
totals only, never who followed, liked or commented. Printed in the run's log, and the
follower counts kept in the state. Nothing here can stop a run."""
import os
from datetime import datetime
from statistics import median
from zoneinfo import ZoneInfo

import requests

from .publish import T, ig_account

LIKES = "likes.summary(true).limit(0),comments.summary(true).limit(0)"


def get(url, tok, **params):
    """(the reply, None) or (None, why not). Never the address: it holds the token."""
    try:
        r = requests.get(url, params=dict(params, access_token=tok), timeout=T)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        return None, type(e).__name__
    if r.status_code >= 400:
        return None, f"HTTP {r.status_code} {(data.get('error') or {}).get('message', '')[:140]}"
    return data, None


def first_line(text):
    return next((ln.strip("🔴🔔 ") for ln in (text or "").splitlines() if ln.strip()), "")[:70]


def total(post, key):
    return ((post.get(key) or {}).get("summary") or {}).get("total_count", 0)


def facebook_posts(g, page, tok):
    """The Page's latest Reels with their views when Facebook gives them to this token
    (they may need the read_insights permission), else its latest posts with reactions."""
    data, why = get(f"{g}/{page}/video_reels", tok, fields=f"created_time,description,views,{LIKES}", limit=40)
    if data and data.get("data"):
        return [{"when": p["created_time"], "text": first_line(p.get("description")), "views": p.get("views"),
                 "likes": total(p, "likes"), "comments": total(p, "comments")} for p in data["data"]], None
    posts, why2 = get(f"{g}/{page}/published_posts", tok, fields=f"created_time,message,shares,{LIKES}", limit=40)
    if posts is None:
        return [], why or why2
    return [{"when": p["created_time"], "text": first_line(p.get("message")), "views": None,
             "likes": total(p, "likes"), "comments": total(p, "comments"),
             "shares": (p.get("shares") or {}).get("count", 0)} for p in posts.get("data", [])], why


def instagram_posts(g, ig, tok):
    data, why = get(f"{g}/{ig}/media", tok, fields="timestamp,caption,like_count,comments_count", limit=40)
    return [{"when": p["timestamp"], "text": first_line(p.get("caption")), "views": None,
             "likes": p.get("like_count", 0), "comments": p.get("comments_count", 0)}
            for p in (data or {}).get("data", [])], why


def best(posts, n=5):
    key = (lambda p: p["views"] or 0) if any(p["views"] for p in posts) else \
        (lambda p: p["likes"] + 2 * p["comments"] + 3 * p.get("shares", 0))
    return sorted(posts, key=key, reverse=True)[:n]


PARTS = (("before 9", 0, 9), ("9 to 12", 9, 12), ("12 to 17", 12, 17), ("after 17", 17, 24))


def by_time(posts, tz, now):
    """The usual (median) views by the Nepal time a video went out; not the ones under a
    day old, which are still collecting views."""
    seen = {name: [] for name, _, _ in PARTS}
    for p in posts:
        when = datetime.strptime(p["when"], "%Y-%m-%dT%H:%M:%S%z").astimezone(tz)
        if p["views"] is not None and (now - when).total_seconds() >= 86400:
            seen[next(name for name, a, b in PARTS if a <= when.hour < b)].append(p["views"])
    return ", ".join(f"{name}: {median(v):.0f} ({len(v)} videos)" for name, v in seen.items() if v)


def daily(cfg, state, now, log=print):
    """Once a day, from stats.hour (and at once the first time)."""
    c = cfg.get("stats") or {}
    page, tok = os.environ.get("FB_PAGE_ID", "").strip(), os.environ.get("FB_PAGE_TOKEN", "").strip()
    day, past = now.strftime("%Y-%m-%d"), state["stats"]
    if not c.get("enabled") or not page or not tok or (past and (past[-1]["day"] == day or now.hour < c.get("hour", 20))):
        return
    log("Results:")
    g = f"https://graph.facebook.com/{cfg['publish']['facebook']['graph_version']}"
    row, sides = {"day": day}, []
    data, why = get(f"{g}/{page}", tok, fields="name,username,followers_count")
    if data:
        row["facebook"] = data.get("followers_count")
        sides.append(("Facebook", data.get("username") or data.get("name"), "facebook", facebook_posts(g, page, tok)))
    else:
        log(f"  facebook: no numbers ({why})")
    ig, ig_tok = ig_account(cfg, state)
    if ig:
        data, why = get(f"{g}/{ig}", ig_tok, fields="username,followers_count")
        if data:
            row["instagram"] = data.get("followers_count")
            sides.append(("Instagram", data.get("username"), "instagram", instagram_posts(g, ig, ig_tok)))
        else:
            log(f"  instagram: no numbers ({why})")
    for name, who, key, (posts, why) in sides:
        before = next((p for p in reversed(past) if p.get(key) is not None), None)
        change = f" ({row[key] - before[key]:+d} since {before['day']})" if before and row[key] is not None else ""
        log(f"  {name} ({who}): {row[key]} followers{change}")
        if why:
            log(f"    some numbers not given: {why}")
        times = by_time(posts, ZoneInfo(cfg["site"]["timezone"]), now)
        if times:
            log(f"    usual views by Nepal time: {times}")
        for p in best(posts):
            views = f"{p['views']} views, " if p["views"] is not None else ""
            shares = f", {p['shares']} shares" if p.get("shares") else ""
            log(f"    {p['when'][:16]}  {views}{p['likes']} likes, {p['comments']} comments{shares}: {p['text']}")
    if len(row) > 1:                                 # no numbers at all: tried again next run
        past.append(row)
