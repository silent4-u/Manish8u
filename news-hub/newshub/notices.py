"""Notices from government offices' and political parties' own websites (feeds.yaml,
issuer: gov or party), posted as labelled cards that name who issued them.

- A government notice is an official source: it also counts as one of the sources
  that confirm a news story (classify.verified).
- A party's news is that party's own statement: it is posted only as a "पार्टी
  विज्ञप्ति" naming the party, with a line saying it is the party's view, never as
  confirmed news, and every party gets the same daily limit.
"""

import re
from zoneinfo import ZoneInfo

from . import DATA
from .classify import has_word, norm, today

LABEL = {"gov": "सरकारी सूचना", "party": "पार्टी विज्ञप्ति"}
DATES = re.compile(r"[0-9०-९]+|\b(?:" + "|".join(
    "बैशाख वैशाख जेठ असार आषाढ साउन श्रावण भदौ भाद्र असोज आश्विन कात्तिक कार्तिक मंसिर मङ्सिर पुस पौष माघ "
    "फागुन फाल्गुन चैत चैत्र मिति साल गते".split()) + r")\b")


def screen(stories, cfg):
    """Drop notices that aren't news (tenders, job and transfer notices, greetings), and
    give a notice whose title only names its kind ("प्रेस विज्ञप्ति") its issuer's name;
    without any text of its own such a notice says nothing, so it is dropped."""
    n = cfg.get("notices", {})
    skip = n.get("skip_words", [])
    generic = {norm(t) for t in n.get("generic_titles", [])}
    out = []
    for s in stories:
        if not s.get("issuer"):
            out.append(s)
            continue
        title = norm(s["title"])
        if any(has_word(title, w) for w in skip):
            continue
        if norm(DATES.sub(" ", s["title"])) in generic:
            if not s["summary"]:
                continue
            s["title"] = f"{s['source']}को {s['title']}"
        out.append(s)
    return out


def readable(s, lang):
    return s.get("lang") == lang or bool((s.get("ai") or {}).get("title_ne" if lang == "ne" else "title_en"))


def post(s, cfg, lang):
    """The caption: who issued it, the notice's title and text."""
    ai = s.get("ai") or {}
    ne = lang == "ne"
    title = (ai.get("title_ne") if ne else ai.get("title_en")) or s["title"]
    text = (ai.get("summary_ne") if ne else ai.get("summary_en")) or (s["summary"] if s.get("lang") == lang else "")
    party = s["issuer"] == "party"
    lines = [f"📢 {LABEL[s['issuer']]} | {s['source']}", "", title]
    if text:
        lines += ["", text]
    if party:
        lines += ["", f"ℹ️ यो {s['source']}को आफ्नै विज्ञप्ति/समाचार हो; न्युज बेलको धारणा होइन।"]
    else:
        lines += ["", f"✓ {s['source']}को आधिकारिक वेबसाइटबाट"]
    if cfg["posts"].get("show_sources") and s.get("link"):
        lines.append(s["link"])
    if s.get("photo") == "symbolic":
        lines += ["", "📷 प्रतीकात्मक तस्बिर"]
    lines += ["", "#NewsBell #Nepal " + ("#राजनीति #NepalPolitics" if party else "#सरकारीसूचना #NepalGovernment")]
    return {"title": f"{LABEL[s['issuer']]}: {title}"[:95], "caption": "\n".join(lines), "link": s.get("link", ""),
            "tags": ["NewsBell", "Nepal"]}


def step(items, cfg, state, now, dry_run, publish_card):
    """Post today's new notices: government first, then parties, oldest first, at most
    per_source_per_day from any one office or party."""
    n = cfg.get("notices", {})
    if not n.get("enabled"):
        return
    c = cfg.get("cards", {})
    q0, q1 = c.get("quiet_hours", ["23:00", "06:00"])
    hhmm = now.strftime("%H:%M")
    if (hhmm >= q0 or hhmm < q1) if q0 > q1 else (q0 <= hhmm < q1):
        print("  quiet hours: notices wait for the morning")
        return
    tz = ZoneInfo(cfg["site"]["timezone"])
    day = now.strftime("%Y-%m-%d")
    log = [e.split("|", 1)[1] for e in state["notice_log"] if e.startswith(day + "|")]
    lang = c.get("language", cfg["video"]["language"])
    pool = [s for s in items.values()
            if s.get("issuer") and today(s, tz) and s["id"] not in state["carded"] and readable(s, lang)
            and (s["issuer"] == "gov" or n.get("parties", True))]
    pool.sort(key=lambda s: (s["issuer"] != "gov", s["published"]))
    posted = 0
    from . import cards
    for s in pool:
        if posted >= n.get("per_run", 2) or len(log) >= n.get("max_per_day", 12):
            break
        if log.count(s["source"]) >= n.get("per_source_per_day", 2):
            continue
        img = cards.card(s, cfg, DATA / "cards" / f"notice-{s['id'][:16]}.png", lang)
        print(f"  {LABEL[s['issuer']]} ({s['source']}): {s['title'][:80]}")
        res = publish_card(post(s, cfg, lang), img, cfg, state, dry_run=dry_run)
        if res and all(str(r).startswith("failed") for _, r in res):
            print("  not posted anywhere: tried again next run")
            break
        state["carded"].append(s["id"])
        state["notice_log"].append(f"{day}|{s['source']}")
        log.append(s["source"])
        posted += 1
    if not posted:
        print("  no new notice this run")
