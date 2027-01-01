"""Sorting stories into sections, and spotting emergencies.

Keyword rules work with no API key. When Claude is on (ai.py), its category
and emergency judgement are used instead, and it writes each summary.
"""

import re
from collections import defaultdict
from datetime import timedelta

from .store import now_utc, parse_time

STOP = set("""a an the of in on at to for from by with and or as is are was were be been it its this that
after over into about amid says said new more than up out off will has have had not no near us uk""".split())


def norm(text):
    return re.sub(r"\s+", " ", re.sub(r"[^\wऀ-ॿ]+", " ", text.lower())).strip()


def has_word(text, word):
    """Whole-word match for English; plain containment for Devanagari (suffixes attach).
    "a+b" needs both, anywhere in the text."""
    if "+" in word:
        return all(has_word(text, w) for w in word.split("+"))
    if re.search(r"[ऀ-ॿ]", word):
        return word in text
    return re.search(r"(?<![a-z])" + re.escape(word.lower()), text) is not None


def categorize(it, cfg):
    text = norm(it["title"] + " " + it["summary"])
    title = norm(it["title"])
    best, best_score = it.get("feed_category") or "general", 0
    for cat in cfg["categories"]:
        score = sum(2 if has_word(title, w) else 1 for w in cat["words"] if has_word(text, w))
        if score > best_score:
            best, best_score = cat["slug"], score
    return best


def famous(it, cfg):
    """Whether the story names a well-known person from config's famous list."""
    ai = it.get("ai") or {}
    text = norm(" ".join(t for t in (it.get("title"), ai.get("title_ne"), ai.get("title_en")) if t))
    return any(has_word(text, w) for w in cfg.get("famous", []))


HIMALAYA = ("himalaya", "हिमाल")      # India's and Pakistan's too: with a country named, they don't make it Nepal


def region(it, cfg):
    """Nepal or world. A story naming a Nepali place is Nepal news, wherever it was
    published. A story from a Nepali outlet is too, unless it names another country
    and no Nepali place: Nepali outlets publish world news as well."""
    feed = it.setdefault("feed_region", it["region"])
    if it.get("issuer"):                    # a Nepali office's or party's own notice
        return feed
    text = norm(it["title"] + " " + it["summary"])
    abroad = any(has_word(text, w) for w in cfg.get("foreign_words", []) + cfg.get("famous", []))
    if any(has_word(text, w) for w in cfg["nepal_words"] if not (abroad and w in HIMALAYA)):
        return "nepal"
    if feed == "nepal" and not abroad:
        return "nepal"
    return "world"


def emergency_signal(it, cfg):
    """Why this story might be an emergency, or None."""
    e = cfg["emergency"]
    if it.get("magnitude") is not None:
        mag = it["magnitude"]
        if (it.get("near_nepal") and mag >= e["usgs_nepal_magnitude"]) or mag >= e["usgs_world_magnitude"]:
            return f"USGS: magnitude {mag:.1f}"
        return None
    if it.get("alert_level") in e["gdacs_levels"]:
        return f"GDACS {it['alert_level']} alert"
    if it.get("ai", {}).get("emergency") is False:
        return None
    title = norm(it["title"])
    if any(has_word(title, w) for w in e.get("old_events", [])) and not any(has_word(title, w) for w in ("फेरि", "again")):
        return None                                     # still in the news, but not new
    hits = [w for w in e["words"] if has_word(title, w)]
    if hits and not any(has_word(title, w) for w in e.get("not_words", [])):   # not an aftermath story
        return "words: " + ", ".join(hits[:3])
    if it.get("ai", {}).get("emergency"):
        return "Claude judged it an emergency"
    return None


def sort_story(it, cfg):
    ai = it.get("ai") or {}
    party = it.get("issuer") == "party" and it.get("feed_category")      # a party's news is politics
    it["category"] = party or ai.get("category") or categorize(it, cfg)
    it["region"] = ai.get("region") or region(it, cfg)
    it["signal"] = emergency_signal(it, cfg)
    return it


def content_words(text):
    return {w for w in norm(text).split() if len(w) > 2 and w not in STOP}


# Words that name an earthquake in either language. Two quake reports from the same
# region within the window are one event, even when their headlines share no words
# (an English and a Nepali report, or a USGS line and a news story).
QUAKE = ["earthquake", "quake", "tremor", "magnitude", "भूकम्प", "भुइँचालो", "भूकम्पको"]


def is_quake(it):
    return it.get("magnitude") is not None or any(has_word(norm(it["title"]), w) for w in QUAKE)


def same_event(a, b, window, overlap=0.34):
    """Whether two stories (or a story and a group's first story) report the same event."""
    if abs(parse_time(a["published"]) - parse_time(b["published"])) > window:
        return False
    if is_quake(a) and is_quake(b) and a["region"] == b["region"]:
        return True
    wa, wb = content_words(a["title"]), content_words(b["title"])
    return len(wa & wb) / max(1, min(len(wa), len(wb))) >= overlap


# Words any disaster headline may have: sharing them doesn't make two headlines one event.
EVENT_COMMON = {"जनाको", "मृत्यु", "भीषण", "कम्तीमा", "घाइते", "बेपत्ता", "हुँदा", "हुने", "भएको", "भएका", "संख्या",
                "सङ्ख्या", "पुग्यो", "अहिलेसम्म", "परेर", "नेपाल", "killed", "dead", "dies", "died", "injured", "least",
                "people", "missing", "death", "toll", "nepal", "after"}


def same_disaster(a, b, cfg):
    """Whether two headlines are about one disaster, a later report included (a new death
    toll, another outlet's wording): the same kind of event, and a place or another telling
    word in common. Word endings are ignored (ज्ञानेश्वर, ज्ञानेश्वरमा)."""
    kinds = cfg["emergency"]["words"]
    na, nb = norm(a), norm(b)
    if na == nb:
        return True
    if not any(has_word(na, k) and has_word(nb, k) for k in kinds):
        return False

    def telling(text):
        return {w[:5] for w in content_words(text) if len(w) >= 4 and w not in EVENT_COMMON
                and not w.startswith("नेपाल") and not any(has_word(w, k) for part in kinds for k in re.split(r"[ +]", part))
                and not re.fullmatch(r"[\d०-९]+", w)}
    return bool(telling(a) & telling(b))


def find_emergencies(items, cfg, lang="en"):
    """Group fresh emergency candidates that report the same event.

    Two stories are the same event when their headlines share enough content
    words, or both report an earthquake in the same region (same_event). A group
    is confirmed when enough different sources carry it, or when an official
    feed (USGS, GDACS) does. Returns confirmed and unconfirmed groups.
    """
    e = cfg["emergency"]
    now = now_utc()
    fresh = [it for it in items.values()
             if it.get("signal") and not it.get("undated") and it.get("issuer") != "party"
             and now - parse_time(it["published"]) <= timedelta(hours=e["max_age_hours"])]
    window = timedelta(hours=e["window_hours"])
    groups = []
    for it in sorted(fresh, key=lambda x: x["published"]):
        for g in groups:
            if any(same_event(it, other, window) for other in g["stories"]):
                g["stories"].append(it)
                break
        else:
            groups.append({"stories": [it]})
    confirmed, pending = [], []
    for g in groups:
        sources = {s["source"] for s in g["stories"]}
        official = any(s["official"] for s in g["stories"])
        # the lead is what the video and post show: a news report beats a bare USGS/GDACS
        # line, then a Nepal story, then one in the video's language, then the fullest
        lead = max(g["stories"], key=lambda s: (not s["official"], s["region"] == "nepal", s.get("lang") == lang,
                                                len(s["summary"])))
        out = {"key": g["stories"][0]["id"], "lead": lead, "stories": g["stories"], "sources": sorted(sources),
               "official": official}
        (confirmed if official or len(sources) >= e["min_sources"] else pending).append(out)
    return confirmed, pending


def today(it, tz, now=None):
    """Whether a story was published today, Nepal time, with a real date from its feed."""
    if it.get("undated"):
        return False
    now = now or now_utc()
    return parse_time(it["published"]).astimezone(tz).date() == now.astimezone(tz).date()


def verified(items, hours, min_sources, tz=None):
    """Fresh news (not USGS/GDACS lines) that at least min_sources different sources
    carry, grouped by event, newest first: [{"key", "stories", "sources"}]. A government
    office's own notice counts as a source; a party's own news never does."""
    now = now_utc()
    fresh = sorted((it for it in items.values() if not it.get("official") and not it.get("undated")
                    and it.get("issuer") != "party"
                    and now - parse_time(it["published"]) <= timedelta(hours=hours)
                    and (tz is None or today(it, tz, now))), key=lambda x: x["published"])
    groups = []
    for it in fresh:
        for g in groups:
            # stricter than for emergencies (0.5): a wrong match here would "confirm" a story
            if any(same_event(it, o, timedelta(hours=24), overlap=0.5) for o in g):
                g.append(it)
                break
        else:
            groups.append([it])
    out = [{"key": g[0]["id"], "stories": g, "sources": sorted({s["source"] for s in g})} for g in groups]
    out = [c for c in out if len(c["sources"]) >= min_sources]
    out.sort(key=lambda c: max(s["published"] for s in c["stories"]), reverse=True)
    return out


def rank(items, region_name=None, category=None, limit=None):
    """Newest first, with stories carried by several sources lifted a little."""
    pool = [it for it in items.values()
            if (region_name is None or it["region"] == region_name) and (category is None or it["category"] == category)]
    echo = defaultdict(int)
    for it in items.values():
        for w in content_words(it["title"]):
            echo[w] += 1
    now = now_utc()

    def score(it):
        age_h = (now - parse_time(it["published"])).total_seconds() / 3600
        shared = sum(1 for w in content_words(it["title"]) if echo[w] >= 3)
        return -age_h + 1.5 * min(shared, 4) + (3 if it.get("signal") else 0)

    pool.sort(key=score, reverse=True)
    return pool[:limit] if limit else pool
