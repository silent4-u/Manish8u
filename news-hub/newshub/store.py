"""Stories and run state, kept as JSON in data/ (cached between GitHub runs)."""

import json
from datetime import datetime, timedelta, timezone

from . import DATA


def _read(name, default):
    p = DATA / name
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return default
    return default


def _write(name, value):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = DATA / (name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(DATA / name)


def load_items():
    return _read("items.json", {})


def save_items(items, keep_days):
    cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days)
    kept = {k: v for k, v in items.items() if parse_time(v["published"]) >= cutoff}
    _write("items.json", kept)
    return kept


def load_state():
    state = _read("state.json", {})
    state.setdefault("bulletins", [])      # "YYYY-MM-DD HH:MM" Nepal time, already made
    state.setdefault("alerted", [])        # emergency cluster keys already posted
    state.setdefault("posts", [])          # a log of what went where
    state.setdefault("carded", [])         # story ids already posted as news cards
    state.setdefault("bulletined", [])     # story ids already in a bulletin video
    state.setdefault("card_times", [])     # when cards were posted (ISO, Nepal time)
    state.setdefault("notice_log", [])     # "YYYY-MM-DD|office or party" for each notice posted
    state.setdefault("digest_times", [])   # when digests were posted (ISO, Nepal time)
    state.setdefault("breaking_log", [])   # breaking news found by words: [ISO Nepal time, nepal/world, headline]
    state.setdefault("stats", [])          # follower counts, one row a day (stats.py)
    state.setdefault("views_seen", {})     # Facebook video id -> views at the last check
    state.setdefault("views_by_day", {})   # views gained by all videos, by Nepal day
    state.setdefault("fb_videos", [])      # when videos went to Facebook (ISO)
    state.setdefault("not_on_fb", [])      # ids of stories in digests that went to Instagram only
    state.setdefault("ig_queue", [])       # Reels waiting for Instagram: served from the site first
    return state


def save_state(state):
    state["posts"] = state["posts"][-300:]
    state["alerted"] = state["alerted"][-500:]
    state["stats"] = state["stats"][-400:]
    state["fb_videos"], state["not_on_fb"] = state["fb_videos"][-60:], state["not_on_fb"][-400:]
    state["breaking_log"] = state["breaking_log"][-100:]
    state["bulletins"] = state["bulletins"][-100:]
    state["carded"] = state["carded"][-1000:]
    state["bulletined"] = state["bulletined"][-500:]
    state["card_times"] = state["card_times"][-200:]
    state["notice_log"] = state["notice_log"][-300:]
    state["digest_times"] = state["digest_times"][-100:]
    _write("state.json", state)


def parse_time(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0)
