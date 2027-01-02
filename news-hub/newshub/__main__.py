"""python -m newshub run [--samples] [--publish] [--bulletin] [--no-video] [--no-ai] [--no-cards]
   python -m newshub post-video --file F --headline H [--details D] [--credit C] [--publish]
   python -m newshub auth youtube|tiktok|facebook      (one-time logins, on your own computer)

One run: collect -> sort (and summarise, with Claude) -> emergency alerts ->
a news card, if a newly confirmed story is due -> new government and party
notices -> the bulletin, if one is due -> rebuild the website. GitHub Actions runs it
every 15 minutes. Without --publish nothing is posted: posts are printed.
"""

import argparse
import tempfile
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import nepali_datetime

from . import DATA, PAGES, SITE, load_config, outlet_summaries, show_sources, website
from . import ai, notices, publish, samples, site, stats, store
from .site import bs_label
from .classify import famous, find_emergencies, rank, same_disaster, same_event, sort_story, today, verified
from .collect import collect, merge

HASHTAGS = ["#Nepal", "#NepalNews", "#News", "#WorldNews", "#NewsBell"]
# Each story's detail in a bulletin caption: most news summaries whole, while seven of
# them keep the Reel's caption near the length that has posted fine (about 3,000 characters)
BULLETIN_DETAIL = 350


def headline(s, cfg):
    ai_ = s.get("ai") or {}
    return ai_.get("title_ne" if cfg["video"]["language"] == "ne" else "title_en") or s["title"]


def summary(s, cfg):
    ai_ = s.get("ai") or {}
    return ai_.get("summary_ne" if cfg["video"]["language"] == "ne" else "summary_en") or ""


def more_on_facebook(cfg):
    ne = cfg["video"]["language"] == "ne"
    page = cfg["site"].get("facebook", cfg["site"]["name"])
    return f"विस्तृत विवरण: फेसबुकमा '{page}' पेज हेर्नुहोस् 🔔" if ne else f"Full details: see the '{page}' page on Facebook 🔔"


def follow_line(cfg, ne=True):
    ig = cfg["site"].get("instagram")
    line = "थप समाचारका लागि न्युज बेल फलो गर्नुहोस्।" if ne else "Follow News Bell for more news."
    return line + (f" Instagram: {ig}" if ig else "") + " 🔔"


def short_caption(title_line, headlines, cfg, tags):
    """For TikTok (and others whose captions are short and links unclickable): the
    headlines, and where to read the details."""
    lines = [title_line, ""] + [f"{i}. {h}" for i, h in enumerate(headlines, 1)]
    lines += ["", more_on_facebook(cfg), " ".join(tags)]
    return "\n".join(lines)


def details(s, cfg, limit=600):
    """A story's detail in the video's language: Claude's summary, or the outlet's own
    summary when the story is in that language; cut at limit characters."""
    own = s["summary"] if outlet_summaries(cfg) and s.get("lang") == cfg["video"]["language"] else ""
    text = summary(s, cfg) or own
    text = text.replace(" (Sample story, made up for testing.)", "").strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def bulletin_post(stories, cfg, now):
    """The bulletin's caption carries every story in full (headline, summary, source and
    link), so the post itself is the place to read the details."""
    site_cfg = cfg["site"]
    ne = cfg["video"]["language"] == "ne"
    if ne:
        part = "बिहान" if now.hour < 11 else "दिउँसो" if now.hour < 16 else "साँझ"
        date = bs_label(nepali_datetime.date.from_datetime_date(now.date()))
        kind = "विस्तृत" if cfg["bulletins"].get("narrate") == "full" else "मुख्य"
        lines = [f"🔔 {site_cfg['name_ne']} | {part}का {kind} समाचार, {date}", ""]
    else:
        part = "Morning" if now.hour < 11 else "Afternoon" if now.hour < 16 else "Evening"
        lines = [f"🔔 {site_cfg['name']} | {part} news, {now:%d %b %Y}", ""]
    for i, s in enumerate(stories, 1):
        lines.append(f"{i}. {headline(s, cfg).replace('[SAMPLE] ', '')}")
        if details(s, cfg, BULLETIN_DETAIL):
            lines.append(details(s, cfg, BULLETIN_DETAIL))
        if show_sources(cfg):
            lines.append(("स्रोत: " if ne else "Source: ") + s["source"] + (f" · {s['link']}" if s.get("link") else ""))
        lines.append("")
    if website(cfg):
        lines.append(("थप समाचार: " if ne else "More news: ") + site_cfg["base_url"])
    lines.append(follow_line(cfg, ne))
    lines.append(" ".join(HASHTAGS))
    title = (f"{part}का {kind} समाचार: " if ne else f"{part} news: ") + headline(stories[0], cfg).replace("[SAMPLE] ", "")
    heads = [headline(s, cfg).replace("[SAMPLE] ", "") for s in stories]
    return {"title": title[:95], "caption": "\n".join(lines),
            "short_caption": short_caption(lines[0], heads, cfg, HASHTAGS + ["#fyp"]),
            "link": website(cfg) and site_cfg["base_url"] or stories[0].get("link", ""),
            "tags": [t.lstrip("#") for t in HASHTAGS]}


def alert_post(group, cfg):
    s = group["lead"]
    ne = cfg["video"]["language"] == "ne"
    tag = "ताजा खबर" if ne else "BREAKING"
    text = [f"🚨 {tag}: {headline(s, cfg)}"]
    if details(s, cfg):
        text += ["", details(s, cfg)]
    if show_sources(cfg):
        text += ["", ("स्रोत: " if ne else "Sources: ") + ", ".join(group["sources"])]
        text += [st["link"] for st in group["stories"] if st.get("link") and not st.get("official")][:3]
    text += photo_note(s, ne)
    text += ["", "#BreakingNews #Nepal #NewsBell"]
    short = [f"🚨 {tag}: {headline(s, cfg)}", "", details(s, cfg, 220)]
    if show_sources(cfg):
        short += ["", ("स्रोत: " if ne else "Sources: ") + ", ".join(group["sources"])]
    short = "\n".join(short + ["", more_on_facebook(cfg), "#BreakingNews #Nepal #NewsBell #fyp"])
    return {"title": f"{tag}: {headline(s, cfg)}"[:95], "caption": "\n".join(text), "short_caption": short,
            "link": s["link"],
            "tags": ["BreakingNews", "Nepal", "News"]}


def bulletin_due(cfg, state, now):
    b = cfg["bulletins"]
    for hhmm in b["times"]:
        h, m = map(int, hhmm.split(":"))
        slot = now.replace(hour=h, minute=m, second=0, microsecond=0)
        key = slot.strftime("%Y-%m-%d %H:%M")
        if timedelta(0) <= now - slot <= timedelta(minutes=b["window_minutes"]) and key not in state["bulletins"]:
            return key
    return None


def readable(s, cfg):
    """Whether a story can be shown in the video's language: written in it, or translated by Claude."""
    lang = cfg["video"]["language"]
    return s.get("lang") == lang or bool((s.get("ai") or {}).get("title_ne" if lang == "ne" else "title_en"))


def photo_note(s, ne=True):
    """A caption line when the card's photo is a stock picture, not of the event."""
    return ["", "📷 प्रतीकात्मक तस्बिर" if ne else "📷 Symbolic photo"] if s.get("photo") == "symbolic" else []


def card_post(s, cluster, cfg, lang):
    """The caption for a news card: headline, summary, the outlets and their links."""
    ai = s.get("ai") or {}
    ne = lang == "ne"
    title = (ai.get("title_ne") if ne else ai.get("title_en")) or s["title"]
    summ = (ai.get("summary_ne") if ne else ai.get("summary_en")) or (
        s["summary"] if outlet_summaries(cfg) and s.get("lang") == lang else "")
    links = []
    for st in cluster["stories"]:
        if st.get("link") and st["link"] not in links and len(links) < 3:
            links.append(st["link"])
    text = [title]
    if summ:
        text += ["", summ]
    if show_sources(cfg):
        text += ["", ("स्रोत: " if ne else "Sources: ") + ", ".join(cluster["sources"])] + links
    text += photo_note(s, ne)
    text += ["", "#NewsBell #NepalNews #Nepal" + ("" if s["region"] == "nepal" else " #WorldNews")]
    return {"title": title[:95], "caption": "\n".join(text), "link": links[0] if links else "",
            "tags": ["NewsBell", "NepalNews", "Nepal"]}


def breaking_region(stories):
    return "nepal" if sum(s["region"] == "nepal" for s in stories) * 2 > len(stories) else "world"


def breaking_no(stories, cfg, state, now=None):
    """Why these stories may not go out as breaking news now, or None when they may: the
    event was posted as breaking in the last 48 hours, or today's limit is reached (world
    news has a smaller one, so that it can't use up Nepal's). Both ways of posting breaking
    news, the emergency check and the news cards, ask here and log with breaking_done()."""
    e = cfg["emergency"]
    if e.get("needs_claude") and not any((s.get("ai") or {}).get("emergency") for s in stories):
        return "not judged an emergency"                # its words alone say so, and they are often wrong
    now = now or datetime.now(ZoneInfo(cfg["site"]["timezone"]))
    for when, _, title in state["breaking_log"]:
        if now - datetime.fromisoformat(when) < timedelta(hours=48) and \
                any(same_disaster(s["title"], title, cfg) for s in stories):
            return "already posted"
    today = [r for t, r, _ in state["breaking_log"] if t.startswith(now.strftime("%Y-%m-%d"))]
    if len(today) >= e.get("max_per_day", 3):
        return "today's limit reached"
    if breaking_region(stories) == "world" and today.count("world") >= e.get("max_world_per_day", 1):
        return "today's world limit reached"
    return None


def breaking_done(lead, stories, cfg, state, now=None):
    now = now or datetime.now(ZoneInfo(cfg["site"]["timezone"]))
    state["breaking_log"].append([now.isoformat(), breaking_region(stories), lead["title"]])


def breaking_post(g, cfg, state, dry_run, auto):
    """Breaking news as an immediate post with a news card (no video). Returns False
    (try again next run) when there is no report in the card language yet and cards are
    language-only, or when the post failed everywhere."""
    why = None if g["official"] else breaking_no(g["stories"], cfg, state)
    if why:
        print(f"  breaking: {why}, left for the digest: {g['lead']['title'][:80]}")
        return True                                     # not posted as breaking; the digest can take it
    lang = cfg.get("cards", {}).get("language", cfg["video"]["language"])
    lcfg = dict(cfg, video=dict(cfg["video"], language=lang))
    ones = [s for s in g["stories"] if not s.get("official") and readable(s, lcfg)]
    if not ones and cfg.get("cards", {}).get("language_only"):
        print(f"  breaking, waiting for a {lang} report: {g['lead']['title'][:80]}")
        return False
    lead = max(ones, key=lambda s: (s["region"] == "nepal", len(s["summary"]))) if ones else g["lead"]
    from . import cards
    img = cards.card(lead, lcfg, DATA / "cards" / f"alert-{lead['id'][:16]}.png", lang if ones else "en",
                     g["sources"], breaking=True)
    post = alert_post(dict(g, lead=lead), lcfg)
    print(f"  BREAKING ({len(g['sources'])} sources{', official' if g['official'] else ''}): {lead['title'][:80]}")
    if auto:
        if publish.failed(publish.publish_card(post, img, cfg, state, dry_run=dry_run)):
            print("  not posted anywhere: tried again next run")
            return False
        if not g["official"]:
            breaking_done(lead, g["stories"], cfg, state)
    else:
        publish.review(post, {}, cfg, state, dry_run=dry_run)
    state["carded"] += [s["id"] for s in g["stories"]]
    return True


def quiet_now(now, c):
    q0, q1 = c.get("quiet_hours", ["23:00", "06:00"])
    hhmm = now.strftime("%H:%M")
    return (hhmm >= q0 or hhmm < q1) if q0 > q1 else (q0 <= hhmm < q1)


def card_lead(cl, cfg, lang, language_only):
    """The story that represents a confirmed group, and the language it is shown in, or
    (None, lang) when no report is in that language and posts are language-only. A news
    report leads; an office's notice in the group is one of its sources."""
    readable_ones = [s for s in cl["stories"] if readable(s, dict(cfg, video={"language": lang}))]
    if not readable_ones:
        if language_only:
            return None, lang                           # e.g. Nepali only: wait for a Nepali report
        lang, readable_ones = "en", cl["stories"]
    return max(readable_ones, key=lambda s: (not s.get("issuer"), s["region"] == "nepal", len(s["summary"]))), lang


def short_detail(text, limit):
    """A detail of at most limit characters, ending at a full sentence when one fits."""
    text = text.replace(" (Sample story, made up for testing.)", "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(p) for p in ("।", ". ", "? ", "! "))
    if end >= limit // 3:
        return cut[:end + 1].strip()
    return cut.rsplit(" ", 1)[0].rstrip(",;:-") + "…"


def day_part(now, ne=True):
    h = now.hour
    if ne:
        return "बिहान" if h < 11 else "दिउँसो" if h < 16 else "साँझ" if h < 20 else "राति"
    return "Morning" if h < 11 else "Afternoon" if h < 16 else "Evening" if h < 20 else "Night"


def digest_post(leads, cfg, lang, now):
    """The text of a digest: each story's headline and its detail, short and clear."""
    ne, g = lang == "ne", cfg["digest"]
    lead = leads[0]["ai"].get("title_ne" if ne else "title_en") if leads and leads[0].get("ai") else None
    lead = (lead or (leads[0]["title"] if leads else "")).replace("[SAMPLE] ", "")
    if ne:
        date = bs_label(nepali_datetime.date.from_datetime_date(now.date()))
        head = f"🔔 {cfg['site']['name_ne']} | {day_part(now)}का मुख्य समाचार, {date}"
        more = f"र अरू {len(leads) - 1} मुख्य समाचार 👇".translate(str.maketrans("0123456789", "०१२३४५६७८९"))
    else:
        head = f"🔔 {cfg['site']['name']} | {day_part(now, False)} news, {now:%d %b %Y}"
        more = f"and {len(leads) - 1} more top stories 👇"
    lines = [f"🔴 {lead}", more, "", head, ""] if len(leads) > 1 else [f"🔴 {lead}", "", head, ""]
    for i, s in enumerate(leads, 1):
        ai_ = s.get("ai") or {}
        title = ((ai_.get("title_ne") if ne else ai_.get("title_en")) or s["title"]).replace("[SAMPLE] ", "")
        own = s["summary"] if (outlet_summaries(cfg) or s.get("issuer")) and s.get("lang") == lang else ""
        detail = short_detail((ai_.get("summary_ne" if ne else "summary_en") or own), g.get("detail_chars", 350))
        lines.append(f"{i}. {title}")
        if detail:
            lines.append(detail)
        lines.append("")
    lines.append(follow_line(cfg, ne))
    lines.append(" ".join(HASHTAGS))
    title = (f"{day_part(now)}का मुख्य समाचार" if ne else f"{day_part(now, False)} news") + f" ({len(leads)})"
    return {"title": title, "caption": "\n".join(lines), "link": "", "tags": [t.lstrip("#") for t in HASHTAGS]}


def mix(items, cfg, key=lambda x: x):
    """A post's order: up to two stories about well-known people first, then Nepal news
    with a world story after every two, so world news makes it into the short videos too
    (they hold only the first few)."""
    fam = [x for x in items if famous(key(x), cfg)][:2]
    rest = [x for x in items if not any(x is f for f in fam)]
    nepal = [x for x in rest if key(x)["region"] == "nepal"]
    world = [x for x in rest if key(x)["region"] != "nepal"]
    out = list(fam)
    while nepal or world:
        out += nepal[:2] + world[:1]
        nepal, world = nepal[2:], world[1:]
    return out


def digest_wait(g, state, now):
    """None when a digest may go out now, else when the next one may ("16:00"). With
    digest.times, one at each time (the first run up to window_minutes after it);
    without, one every every_minutes."""
    last = datetime.fromisoformat(state["digest_times"][-1]) if state["digest_times"] else None
    if not g.get("times"):
        nxt = last + timedelta(minutes=g["every_minutes"]) if last else now
        return None if now >= nxt else f"{nxt:%H:%M}"
    for hhmm in g["times"]:
        h, m = map(int, hhmm.split(":"))
        slot = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if now < slot:
            return hhmm
        if now - slot <= timedelta(minutes=g.get("window_minutes", 90)) and (last is None or last < slot):
            return None
    return f"{g['times'][0]} tomorrow"


def slot_now(times, now):
    """The time of the list that was last reached today ("14:45"), or None."""
    return max((t for t in times or [] if t <= now.strftime("%H:%M")), default=None)


def digest_step(clusters, cfg, state, now, dry_run, quiet, on_facebook=True):
    """Several newly confirmed stories in one post, at the times of digest.times:
    from min_stories to max_stories stories, Nepal first, the newest first. With
    digest.format "video", a short video reading the headlines (a Reel: at most 90 s);
    otherwise, or when the video fails, one photo listing them."""
    g, c = cfg["digest"], cfg["cards"]
    if quiet:
        print("  digest: quiet hours")
        return
    times = state["digest_times"]
    if sum(1 for t in times if t.startswith(now.strftime("%Y-%m-%d"))) >= g["max_per_day"]:
        print("  digest: today's limit reached")
        return
    wait = digest_wait(g, state, now)
    if wait:
        print(f"  digest: {len(clusters)} new stories waiting; the next digest from {wait}")
        return
    lang = c["language"]
    picks = [(lead, cl) for cl in clusters for lead in [card_lead(cl, cfg, lang, True)[0]] if lead]
    picks.sort(key=lambda p: len(p[1]["sources"]), reverse=True)   # the story most outlets carry first: the talk of the day
    picks = mix(picks, cfg, key=lambda p: p[0])
    if len(picks) < g["min_stories"]:
        print(f"  digest: {len(picks)} new stories so far, waiting for {g['min_stories']}")
        return
    picks = picks[:g["max_stories"]]
    videos = {}
    if g.get("format") == "video":                      # a short video: the headlines read aloud
        from . import video
        while len(picks) > g["min_stories"] and \
                video.estimate_seconds(cfg, [p[0] for p in picks], "titles") > g.get("video_max_seconds", 85):
            picks = picks[:-1]                          # a Reel is at most 90 seconds
        videos = make_video(cfg, "digest", [p[0] for p in picks], narrate="titles")
    leads = [p[0] for p in picks]
    print(f"  digest of {len(leads)} stories{' (video)' if videos else ''}: "
          + " | ".join(s["title"][:40] for s in leads[:3]))
    post = digest_post(leads, cfg, lang, now)
    if not on_facebook:
        post["_not_on"] = ("facebook",)
    if videos:
        res = publish.publish(post, videos, cfg, state, dry_run=dry_run)
    else:                                               # a photo: digests as photos, or the video failed
        from . import cards
        img = cards.digest(leads, cfg, DATA / "cards" / f"digest-{now:%Y%m%d-%H%M}.png", lang, now)
        res = publish.publish_card(post, img, cfg, state, dry_run=dry_run)
    if publish.failed(res):
        print("  digest not posted anywhere: tried again next run")
        return
    for _, cl in picks:
        ids = [s["id"] for s in cl["stories"]]
        state["carded"] += ids
        if on_facebook:                                 # a story Instagram alone had may still go to Facebook
            state["not_on_fb"] = [i for i in state["not_on_fb"] if i not in ids]
        else:
            state["not_on_fb"] += ids
    state["digest_times"].append(now.isoformat())


def cards_step(items, cfg, state, now, dry_run):
    """Post newly confirmed stories. Breaking news goes out at once as its own card. With
    digests on, the rest are gathered into a digest (several stories in one photo);
    with digests off, each is its own card, spaced through the day."""
    c = cfg.get("cards", {})
    if not c.get("enabled"):
        return
    digest_on = cfg.get("digest", {}).get("enabled")
    today = now.strftime("%Y-%m-%d")
    done_today = [t for t in state["card_times"] if t.startswith(today)]
    quiet = quiet_now(now, c)
    last = datetime.fromisoformat(state["card_times"][-1]) if state["card_times"] else None
    gap_ok = last is None or now - last >= timedelta(minutes=c["min_gap_minutes"])
    posted, pending = 0, []
    clusters = verified(items, c["max_age_hours"], c["min_sources"], ZoneInfo(cfg["site"]["timezone"]))
    clusters.sort(key=lambda cl: any(s["region"] == "nepal" for s in cl["stories"]), reverse=True)  # Nepal first
    fb_turn = publish.facebook_turn(cfg, state, now, slot_now(cfg.get("digest", {}).get("times"), now))
    for cl in clusters:
        if any(s["id"] in state["carded"] for s in cl["stories"]):
            if digest_on and fb_turn and all(s["id"] in state["not_on_fb"] for s in cl["stories"] if s["id"] in state["carded"]):
                pending.append(cl)                      # Facebook's few videos choose from all of the day's stories
            continue
        breaking = any(s.get("signal") for s in cl["stories"]) and not breaking_no(cl["stories"], cfg, state, now)
        if digest_on and not breaking:
            pending.append(cl)                          # for the next digest
            continue
        if not breaking and (quiet or not gap_ok or len(done_today) >= c["max_per_day"]):
            break                                   # wait for a later run
        lead, lang = card_lead(cl, cfg, c["language"], c.get("language_only"))
        if lead is None:
            continue
        from . import cards
        img = cards.card(lead, cfg, DATA / "cards" / f"{lead['id'][:16]}.png", lang, cl["sources"], breaking)
        print(f"  card ({len(cl['sources'])} sources{', breaking' if breaking else ''}): {lead['title'][:80]}")
        if publish.failed(publish.publish_card(card_post(lead, cl, cfg, lang), img, cfg, state, dry_run=dry_run)):
            print("  not posted anywhere: this card is tried again next run")
            return                                  # the platform is down or refusing: no more posts this run
        state["carded"] += [s["id"] for s in cl["stories"]]
        state["card_times"].append(now.isoformat())
        if breaking:
            breaking_done(lead, cl["stories"], cfg, state, now)
        done_today.append(now.isoformat())
        posted += 1
        if posted >= c["per_run"]:
            break
    if digest_on:
        digest_step(pending, cfg, state, now, dry_run, quiet, fb_turn)
    elif not posted:
        print("  no new card this run")


def fit_to_length(stories, cfg, b):
    """The stories, in order, that make a video of about target_minutes and never more
    than max_minutes, each story's detail read in full."""
    from . import video
    target, most = b.get("target_minutes", 6.5) * 60, b.get("max_minutes", 8) * 60
    out = []
    for s in stories:
        est = video.estimate_seconds(cfg, out + [s], "full", b.get("detail_chars", 450))
        if est > most:
            continue                                    # too long with this one: try a shorter story
        out.append(s)
        if est >= target:
            break
    print(f"  about {video.estimate_seconds(cfg, out, 'full', b.get('detail_chars', 450)) / 60:.1f} minutes "
          f"with {len(out)} stories")
    return out


def pick_bulletin(items, cfg, used=()):
    """The bulletin's stories: Nepal first, then world, one story per event, no bare
    USGS/GDACS lines or office and party notices (they are posted as their own cards),
    and stories in the video's language when there are enough."""
    b = cfg["bulletins"]
    tz = ZoneInfo(cfg["site"]["timezone"])
    pool = {k: s for k, s in items.items()               # today's news, not already in an earlier bulletin
            if not s.get("official") and not s.get("issuer") and today(s, tz) and k not in used}
    nice = {k: s for k, s in pool.items() if readable(s, cfg)}
    if b.get("language_only") or len(nice) >= b.get("min_stories", 3):   # only stories in the video's language
        pool = nice
    picked = []

    def take(stories, n):
        for s in stories:
            if len(picked) >= n:
                return
            if not any(same_event(s, p, timedelta(hours=24), overlap=0.5) for p in picked):
                picked.append(s)

    take(rank(pool, "nepal"), b["nepal_stories"])
    take([s for s in rank(pool, "world") if famous(s, cfg)][:2], b["stories"])   # well-known people first
    take(rank(pool, "world"), b["stories"])
    take(rank(pool), b["stories"])                  # too few world stories: more from Nepal
    return picked


def run(args):
    cfg = load_config()
    if args.no_video:
        cfg["video"]["enabled"] = False
    if args.no_ai:
        cfg["ai"]["enabled"] = False
    tz = ZoneInfo(cfg["site"]["timezone"])
    now = datetime.now(tz)
    print(f"News Bell run, {now:%Y-%m-%d %H:%M} Nepal time{' (samples)' if args.samples else ''}")
    items, state = store.load_items(), store.load_state()
    feeds = samples.write(tempfile.mkdtemp()) if args.samples else cfg["feeds"]
    print("Collecting:")
    new, _ = collect(feeds)
    added = merge(items, notices.screen(new, cfg))
    print(f"  {len(added)} new stories, {len(items)} in total")
    # Claude summarises today's stories that can be posted, newest first; never a party's own
    # statement, which is posted in its own words
    todo = sorted((s for s in items.values() if "ai" not in s and not s.get("official")
                   and s.get("issuer") != "party" and today(s, tz)), key=lambda s: s["published"], reverse=True)
    ai.enrich(todo, cfg)
    for s in items.values():
        sort_story(s, cfg)

    if state.get("ig_queue"):
        print("Instagram (videos queued in the last runs):")
        if args.publish:
            publish.ig_flush(cfg, state)
        else:
            print(f"  [dry run] {len(state['ig_queue'])} waiting")

    print("Emergencies:")
    confirmed, pending = find_emergencies(items, cfg, cfg["video"]["language"])
    mode = cfg["emergency"]["mode"]
    for g in confirmed + [p for p in pending if mode == "review"]:
        if any(s["id"] in state["alerted"] for s in g["stories"]):    # this event was already alerted
            continue
        if not cfg["emergency"].get("video", True):
            if not breaking_post(g, cfg, state, dry_run=not args.publish, auto=mode == "auto" and g in confirmed):
                continue                                # no Nepali report yet: try again next run
            state["alerted"] += [s["id"] for s in g["stories"]]
            continue
        post = alert_post(g, cfg)
        print(f"  ALERT ({len(g['sources'])} sources{', official' if g['official'] else ''}): {g['lead']['title']}")
        lead = g["lead"]
        vcfg = cfg if readable(lead, cfg) else dict(cfg, video=dict(cfg["video"], language=lead.get("lang", "en")))
        videos = make_video(vcfg, "alert", [lead], g["sources"])
        if mode == "auto" and g in confirmed:
            publish.publish(post, videos, cfg, state, dry_run=not args.publish)
        else:
            publish.review(post, videos, cfg, state, dry_run=not args.publish)
        state["alerted"] += [s["id"] for s in g["stories"]]
    for p in pending:
        if mode == "auto":
            print(f"  waiting for a second source: {p['lead']['title']}")
    if not confirmed and not pending:
        print("  none")

    if not args.no_cards:
        print("News cards:")
        cards_step(items, cfg, state, now, dry_run=not args.publish)
        print("Government and party notices:")
        notices.step(items, cfg, state, now, not args.publish, publish.publish_card)

    slot = bulletin_due(cfg, state, now) or (now.strftime("%Y-%m-%d %H:%M") if args.bulletin else None)
    if slot:
        stories = pick_bulletin(items, cfg, set(state["bulletined"]))
        if len(stories) < cfg["bulletins"].get("min_stories", 3):
            # not marked done: a later run in the window tries again, as today's news comes in
            print(f"Bulletin {slot}: only {len(stories)} stories from today so far; trying again next run")
            stories = []
        b = cfg["bulletins"]
        if stories and b.get("narrate") == "full":
            stories = fit_to_length(stories, cfg, b)
        if stories:
            print(f"Bulletin {slot}: {len(stories)} stories")
            videos = make_video(cfg, "bulletin", stories, narrate=b.get("narrate", "ai"),
                                detail_chars=b.get("detail_chars", 450), crf=b.get("crf"))
            post = bulletin_post(stories, cfg, now)
            if videos and not publish.facebook_turn(cfg, state, now, slot[-5:]):
                post["_not_on"] = ("facebook",)
            res = publish.publish(post, videos, cfg, state, dry_run=not args.publish)
            if publish.failed(res):                     # retried by the next run inside the bulletin's window
                print("  bulletin not posted anywhere: tried again next run")
            else:
                state["bulletins"].append(slot)
                if "_not_on" not in post:               # one Facebook didn't get: its stories may be in the next
                    state["bulletined"] += [s["id"] for s in stories]

    print("Website:")
    site.build(items, cfg, site.copy_videos(DATA / "videos"))
    build_pages(cfg, state)
    if args.publish:
        try:
            stats.daily(cfg, state, now)
        except Exception as e:                          # only numbers: never worth a failed run (and an error's
            print(f"  results: {type(e).__name__}")     # text may hold the address with the token)
    store.save_items(items, cfg["site"]["keep_days"])
    store.save_state(state)
    print("Done.")


def build_pages(cfg, state):
    """What GitHub Pages serves: the website when it is on (site.website), else only a
    plain page and the TikTok login page; and the videos waiting for Instagram."""
    import shutil
    if PAGES.exists():
        shutil.rmtree(PAGES)
    if website(cfg):
        shutil.copytree(SITE, PAGES)
    else:
        PAGES.mkdir(parents=True)
        (PAGES / "index.html").write_text(
            f"<!doctype html><meta charset=utf-8><title>{cfg['site']['name']}</title>"
            f"<p>{cfg['site']['name_ne']} · {cfg['site']['name']}: Facebook {cfg['site'].get('facebook', '')}",
            encoding="utf-8")
        if (SITE / "auth.html").exists():
            shutil.copy2(SITE / "auth.html", PAGES / "auth.html")
    queued = [i["file"] for i in state.get("ig_queue", []) if (publish.REELS / i["file"]).exists()]
    if queued:
        (PAGES / "reels").mkdir(exist_ok=True)
        for name in queued:
            shutil.copy2(publish.REELS / name, PAGES / "reels" / name)
        print(f"  site: {len(queued)} video(s) for Instagram")


def make_video(cfg, kind, stories, sources=None, narrate="ai", detail_chars=450, crf=None):
    if not cfg["video"]["enabled"]:
        return {}
    from . import video
    try:
        return video.make(cfg, kind, stories, DATA / "videos", sources=sources, narrate=narrate,
                          detail_chars=detail_chars, crf=crf)
    except Exception as e:                         # a failed video must not stop the posts or the site
        print(f"  video FAILED: {e}")
        return {}


def main():
    p = argparse.ArgumentParser(prog="newshub")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="collect, sort, alert, bulletin, build the site")
    r.add_argument("--samples", action="store_true", help="use made-up sample feeds (no internet needed)")
    r.add_argument("--publish", action="store_true", help="really post (otherwise posts are only printed)")
    r.add_argument("--bulletin", action="store_true", help="make a bulletin now, whatever the time")
    r.add_argument("--no-video", action="store_true")
    r.add_argument("--no-ai", action="store_true")
    r.add_argument("--no-cards", action="store_true", help="don't post news cards this run")
    a = sub.add_parser("auth", help="log in to a platform once and print the tokens to save as secrets")
    a.add_argument("platform", choices=["youtube", "tiktok", "facebook"])
    v = sub.add_parser("post-video", help="frame a video with our headline and post it (the 'Post a video' workflow)")
    v.add_argument("--file", required=True, help="the video file")
    v.add_argument("--headline", required=True, help="our headline (shown on the video and in the caption)")
    v.add_argument("--details", default="", help="a short detail, under the video and in the caption")
    v.add_argument("--credit", default="", help="who made the video, e.g. 'भिडियो: प्रधानमन्त्री कार्यालय'")
    v.add_argument("--publish", action="store_true", help="really post (otherwise the video is only made)")
    t = sub.add_parser("tiktok-login", help="store the TikTok login (the 'TikTok login' workflow runs this)")
    t.add_argument("--code", default="", help="the code from the address bar after logging in")
    args = p.parse_args()
    if args.cmd == "run":
        run(args)
    elif args.cmd == "post-video":
        from . import manual
        manual.post_video(load_config(), args.file, args.headline.strip(), args.details.strip(), args.credit.strip(),
                          dry_run=not args.publish)
    elif args.cmd == "tiktok-login":
        from . import tiktok_token
        cfg = load_config()
        if args.code.strip():
            tiktok_token.login(cfg, args.code)
        else:
            print("Open this link, log in to TikTok and allow access, then copy the whole address of the page")
            print("you land on (it may say 404; that's fine) and run the workflow again with it:")
            print(tiktok_token.login_link(cfg))
    elif args.cmd == "auth":
        from . import auth
        auth.main(args.platform, load_config())


if __name__ == "__main__":
    main()
