"""Fetching stories from RSS feeds, the official alert feeds (USGS, GDACS), and the
notice lists on government offices' and political parties' own websites."""

import hashlib
import html
import json
import re
from datetime import datetime, time, timezone
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import feedparser
import nepali_datetime
import requests

from .store import now_utc

UA = "NewsBellBot/1.0 (news aggregator; links back to every source)"
SNIPPET = 600            # characters of a publisher's summary kept: its whole summary, never the article
NEPAL_BOX = (25.8, 31.0, 79.8, 88.6)   # lat min, lat max, lon min, lon max, with a margin
NPT = ZoneInfo("Asia/Kathmandu")       # the time zone of dates written on Nepali websites
INJECTED = re.compile(r"<\s*(iframe|object|script|embed|layer|applet)\b", re.I)  # markup a hacked page carries


def fetch(url, timeout=25):
    if url.startswith("file://") or Path(url).exists():
        return Path(url.removeprefix("file://")).read_bytes()
    for attempt in (1, 2):                      # some government sites drop the odd connection
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout)
            break
        except requests.ConnectionError:
            if attempt == 2:
                raise
    r.raise_for_status()
    return r.content


def clean(text, limit=None):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"<[^>]+>", " ", text)          # markup that was escaped once (&lt;...&gt;)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r" ?\u200d ?", "\u200d", text)  # a joiner split off by markup (पुर्‍याएको)
    if limit and len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",;:-") + "…"
    return text


def make_id(link, title):
    return hashlib.sha1((link or title).strip().lower().encode()).hexdigest()[:16]


def iso(t):
    return t.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def item(feed, title, link, summary, published, **extra):
    return {
        "id": make_id(link, title),
        "title": clean(title),
        "link": link,
        "summary": clean(summary, SNIPPET),
        "source": feed["name"],
        "region": feed["region"],
        "lang": feed.get("lang", "en"),
        "feed_category": feed.get("category"),
        "published": iso(published),
        "fetched": iso(now_utc()),
        "official": feed.get("kind") in ("usgs", "gdacs"),
        **({"issuer": feed["issuer"]} if feed.get("issuer") else {}),   # gov or party: its own website
        **extra,
    }


def entry_time(e):
    for key in ("published_parsed", "updated_parsed"):
        t = e.get(key)
        if t:                                   # feedparser gives UTC struct_time
            return datetime(*t[:6], tzinfo=timezone.utc)
    return now_utc()


def parse_rss(content, feed):
    parsed = feedparser.parse(content)
    out = []
    for e in parsed.entries[:60]:
        title, link = e.get("title"), e.get("link")
        if not title or not link:
            continue
        extra = {}
        if feed.get("kind") == "gdacs":
            level = e.get("gdacs_alertlevel") or ""
            extra = {"alert_level": level.strip().title()}
        dated = bool(e.get("published_parsed") or e.get("updated_parsed"))
        if not dated:
            extra["undated"] = True               # its time is only when we saw it: never posted as today's news
        out.append(item(feed, title, link, e.get("summary", ""), entry_time(e), **extra))
    return out


def parse_usgs(content, feed):
    data = json.loads(content)
    out = []
    for f in data.get("features", []):
        p, (lon, lat, depth) = f["properties"], f["geometry"]["coordinates"][:3]
        mag = p.get("mag") or 0
        lat_ok = NEPAL_BOX[0] <= lat <= NEPAL_BOX[1] and NEPAL_BOX[2] <= lon <= NEPAL_BOX[3]
        title = f"Magnitude {mag:.1f} earthquake: {p.get('place', 'unknown location')}"
        summary = (f"USGS reports a magnitude {mag:.1f} earthquake at a depth of {depth:.0f} km, "
                   f"{p.get('place', '')}.")
        t = datetime.fromtimestamp(p["time"] / 1000, tz=timezone.utc)
        it = item(feed, title, p.get("url") or f.get("id", ""), summary, t, magnitude=mag, near_nepal=lat_ok)
        if lat_ok:
            it["region"] = "nepal"
        out.append(it)
    return out


# Dates as Nepali websites write them. Years from 2070 on are Bikram Sambat (BS 2070
# is AD 2013), earlier ones AD; times are Nepal time.
BS_MONTHS = {
    1: "बैशाख वैशाख बैसाख", 2: "जेठ जेष्ठ ज्येष्ठ", 3: "असार असाढ आषाढ आषाढ़", 4: "साउन श्रावण श्रावन",
    5: "भदौ भाद्र भाद्रपद", 6: "असोज असौज आश्विन", 7: "कात्तिक कार्तिक कार्तीक",
    8: "मंसिर मङ्सिर मङसिर मार्ग मार्गशीर्ष", 9: "पुस पौष पुष", 10: "माघ", 11: "फागुन फाल्गुन फाल्गुण",
    12: "चैत चैत्र"}
BS_MONTH = {name: n for n, names in BS_MONTHS.items() for name in names.split()}
EN_MONTH = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                         "nov", "dec"], 1)}
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
CLOCK = r"(?:,?\s+(\d{1,2}):(\d{2})(?::\d{2})?\s*([AaPp][Mm])?)?"


def find_date(text):
    """The first date in text, as (datetime in UTC, whether the time of day is known),
    or (None, False). A BS date is converted to AD."""
    t = clean(text).translate(DIGITS)

    def day(y, m, d, hh=None, mm=None, ampm=None):
        y, m, d = int(y), int(m), int(d)
        date = nepali_datetime.date(y, m, d).to_datetime_date() if y >= 2070 else datetime(y, m, d).date()
        if hh is None:
            return datetime.combine(date, time(12, 0), NPT).astimezone(timezone.utc), False
        hour = int(hh) % 12 + (12 if ampm.lower() == "pm" else 0) if ampm else int(hh)
        return datetime.combine(date, time(hour, int(mm)), NPT).astimezone(timezone.utc), True

    pats = [
        (r"\b(\d{4})[-/।.](\d{1,2})[-/।.](\d{1,2})" + CLOCK, lambda g: day(*g)),                     # 2083-07-27
        (r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})" + CLOCK,                                 # November 23, 2026
         lambda g: day(g[2], EN_MONTH[g[0][:3].lower()], g[1], *g[3:])),
        (r"\b(\d{1,2})\s+([ऀ-ॿ]+),?\s+(\d{4})" + CLOCK, lambda g: day(g[2], BS_MONTH[g[1]], g[0], *g[3:])),  # २२ असोज २०८३
        (r"\b(\d{4}),?\s+([ऀ-ॿ]+)\s+(\d{1,2})\b", lambda g: day(g[0], BS_MONTH[g[1]], g[2])),      # २०८३ कार्तिक १५
    ]
    found = []
    for pat, make in pats:
        for m in re.finditer(pat, t):
            try:
                found.append((m.start(), make(m.groups())))
            except (KeyError, ValueError):          # not a month name, or not a real day
                continue
    return min(found)[1] if found else (None, False)


def notice_item(feed, title, link, summary, when, time_known):
    """A notice from an office's or party's own website. A notice dated today with no
    time of day is timed when first seen (it is new to us now); other dates keep noon."""
    if feed.get("lang") == "ne" and not re.search(r"[ऀ-ॿ]", title):
        feed = dict(feed, lang="en")                 # offices post some notices in English only
    if when is None:
        return item(feed, title, link, summary, now_utc(), undated=True)
    if not time_known and when.astimezone(NPT).date() == now_utc().astimezone(NPT).date():
        when = now_utc()
    return item(feed, title, link, summary, min(when, now_utc()), time_known=time_known)


def parse_page(content, feed):
    """A notice list on a web page. feed["item"] is a regular expression with named groups
    link and title, and optionally date, summary and image; one match is one notice."""
    page = content.decode("utf-8", errors="replace")
    out, seen = [], set()
    for m in re.finditer(feed["item"], page, re.S):
        g = m.groupdict()
        link = urljoin(feed["url"], html.unescape(g["link"].strip()))
        title = clean(g["title"])
        if not title or link in seen or INJECTED.search(m.group(0)):
            continue
        seen.add(link)
        when, known = find_date(g.get("date") or "")
        it = notice_item(feed, title, link, g.get("summary") or "", when, known)
        if g.get("image"):
            it["image"] = urljoin(feed["url"], html.unescape(g["image"].strip()))
        out.append(it)
    return out[:30]


def parse_json(content, feed):
    """A notice list from a website's JSON API. feed: items (the list's key), title, date
    (an ISO time), summary and image (optional), link (an address with {field} placeholders)."""
    data = json.loads(content)
    rows = data.get(feed.get("items", "results"), []) if isinstance(data, dict) else data
    out = []
    for r in rows[:30]:
        title, summary = r.get(feed["title"]) or "", r.get(feed.get("summary", ""), "") or ""
        if not title or INJECTED.search(f"{title} {summary}"):
            continue
        try:
            when = datetime.fromisoformat(str(r.get(feed["date"])).replace("Z", "+00:00"))
        except ValueError:
            when = None
        try:
            link = feed["link"].format(**{k: v for k, v in r.items() if isinstance(v, (str, int))})
        except KeyError:                            # a row without the fields its address needs
            continue
        it = notice_item(feed, title, link, summary, when, True)
        if feed.get("image") and isinstance(r.get(feed["image"]), str) and r[feed["image"]].strip():
            it["image"] = urljoin(feed["url"], r[feed["image"]].strip())
        out.append(it)
    return out


PARSERS = {"usgs": parse_usgs, "page": parse_page, "json": parse_json}


def collect(feeds, log=print):
    """Fetch every feed; return (stories, a per-feed report)."""
    stories, report = [], []
    for feed in feeds:
        try:
            content = fetch(feed["url"])
            got = PARSERS.get(feed.get("kind"), parse_rss)(content, feed)
            stories += got
            report.append((feed["name"], len(got), ""))
        except Exception as e:                       # a broken feed must not stop the run
            report.append((feed["name"], 0, f"{type(e).__name__}: {e}"[:160]))
    for name, n, err in report:
        log(f"  {'ok ' if not err else 'ERR'} {name}: {n} stories {err}")
    return stories, report


def merge(items, new):
    """Add new stories; drop a story already present under the same headline."""
    seen_titles = {re.sub(r"\W+", " ", v["title"].lower()).strip() for v in items.values()}
    added = []
    for it in new:
        key = re.sub(r"\W+", " ", it["title"].lower()).strip()
        if it["id"] in items or key in seen_titles:
            continue
        items[it["id"]] = it
        seen_titles.add(key)
        added.append(it)
    return added
