"""The channel's own results, every few hours: how many followers the Facebook Page and the
Instagram account have, and how the latest posts did, so that changes are judged by
numbers and not by feel. Read with the Page's own token through Meta's Graph API;
totals only, never who followed, liked or commented. Printed in the run's log, and the
follower counts kept in the state. Nothing here can stop a run."""
import os
from datetime import datetime, timedelta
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
    reels, after, why = [], None, None
    for _ in range(3):                               # about 10 a day: two pages hold the last week
        more = {"after": after} if after else {}
        data, why = get(f"{g}/{page}/video_reels", tok, fields=f"created_time,description,views,{LIKES}", limit=50, **more)
        reels += (data or {}).get("data", [])
        after = (((data or {}).get("paging") or {}).get("cursors") or {}).get("after")
        if not after or not data.get("data"):
            break
    if reels:
        return [{"id": p["id"], "when": p["created_time"], "text": first_line(p.get("description")), "views": p.get("views"),
                 "likes": total(p, "likes"), "comments": total(p, "comments")} for p in reels], why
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


def published(p, tz):
    return datetime.strptime(p["when"], "%Y-%m-%dT%H:%M:%S%z").astimezone(tz)


def by_day(posts, tz, now, days=8):
    """One line a day, today first: the videos that went out that day and the views they
    have by now, each with its Nepal time ("06:33=244"), to see which ones get stuck. Today's are still collecting, so they always look low beside older ones."""
    lines = []
    for back in range(days):
        day = (now - timedelta(days=back)).date()
        out = sorted((published(p, tz), p["views"]) for p in posts
                     if p["views"] is not None and published(p, tz).date() == day)
        v = [views for _, views in out]
        if v:
            lines.append(f"{day:%d %b}: {len(v)} videos, {sum(v)} views so far, usual {median(v):.0f}"
                         + (" (still collecting)" if back < 2 else "")
                         + ": " + " ".join(f"{when:%H:%M}={views}" for when, views in out))
    return lines


def gained(posts, state, tz, now, days=8):
    """Adds the views all videos got since the last check to today's count, and returns the
    counts by day: this is what to compare a day with, as old videos count too. A video
    not seen before counts only if it went out since then: an older one may only have
    been missing from the last answer."""
    old, counts, last = state["views_seen"], state["views_by_day"], state.get("stats_at")
    seen = {p["id"]: p for p in posts if p.get("id") and p["views"] is not None}
    if seen and old and last:
        day = now.strftime("%Y-%m-%d")
        counts[day] = counts.get(day, 0) + sum(
            max(0, p["views"] - old.get(i, 0)) for i, p in seen.items()
            if i in old or published(p, tz) >= datetime.fromisoformat(last))
    old = {i: v for i, v in old.items() if i not in seen}
    state["views_seen"] = dict(list({**old, **{i: seen[i]["views"] for i in reversed(seen)}}.items())[-300:])
    state["views_by_day"] = dict(sorted(counts.items())[-60:])
    return dict(sorted(counts.items())[-days:])


def by_time(posts, tz, now):
    """The usual (median) views by the Nepal time a video went out; not the ones under a
    day old, which are still collecting views."""
    seen = {name: [] for name, _, _ in PARTS}
    for p in posts:
        when = published(p, tz)
        if p["views"] is not None and (now - when).total_seconds() >= 86400:
            seen[next(name for name, a, b in PARTS if a <= when.hour < b)].append(p["views"])
    return ", ".join(f"{name}: {median(v):.0f} ({len(v)} videos)" for name, v in seen.items() if v)


def daily(cfg, state, now, log=print):
    """Every stats.every_hours (and at once the first time)."""
    c = cfg.get("stats") or {}
    page, tok = os.environ.get("FB_PAGE_ID", "").strip(), os.environ.get("FB_PAGE_TOKEN", "").strip()
    day, past = now.strftime("%Y-%m-%d"), state["stats"]
    last = state.get("stats_at")
    if not c.get("enabled") or not page or not tok or \
            (last and now - datetime.fromisoformat(last) < timedelta(hours=c.get("every_hours", 3), minutes=-5)):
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
        before = next((p for p in reversed(past) if p["day"] != day and p.get(key) is not None), None)
        change = f" ({row[key] - before[key]:+d} since {before['day']})" if before and row[key] is not None else ""
        log(f"  {name} ({who}): {row[key]} followers{change}")
        if why:
            log(f"    some numbers not given: {why}")
        tz = ZoneInfo(cfg["site"]["timezone"])
        for line in by_day(posts, tz, now):
            log(f"    out on {line}")
        if key == "facebook":
            days = gained(posts, state, tz, now)
            if days:
                log("    views gained in the day, all videos: " + ", ".join(f"{d[5:]}: {n}" for d, n in days.items()))
        times = by_time(posts, tz, now)
        if times:
            log(f"    usual views by Nepal time: {times}")
        for p in best(posts):
            views = f"{p['views']} views, " if p["views"] is not None else ""
            shares = f", {p['shares']} shares" if p.get("shares") else ""
            log(f"    {p['when'][:16]}  {views}{p['likes']} likes, {p['comments']} comments{shares}: {p['text']}")
    if len(row) > 1:                                 # no numbers at all: tried again next run
        if past and past[-1]["day"] == day:
            past[-1].update(row)
        else:
            past.append(row)
        state["stats_at"] = now.isoformat()
