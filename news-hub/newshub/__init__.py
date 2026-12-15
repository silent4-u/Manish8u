"""News Bell: collects world and Nepal news, sorts it, posts bulletins, news
cards and emergency alerts, makes news-channel style videos, and builds a website."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE = ROOT / "site"
PAGES = ROOT / "pages"          # what GitHub Pages serves: the website (when on) and videos for Instagram


def load_config():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    cfg["feeds"] = yaml.safe_load((ROOT / "feeds.yaml").read_text(encoding="utf-8"))["feeds"]
    return cfg


def show_sources(cfg):
    """Whether posts name the outlets and link to them (posts.show_sources)."""
    return cfg.get("posts", {}).get("show_sources", True)


def outlet_summaries(cfg):
    """Whether an outlet's own short teaser may be a story's detail when Claude hasn't
    written one. Claude's summary (ANTHROPIC_API_KEY), in News Bell's own words, always
    comes first; the page owner chose the teaser as the stand-in until that is set up."""
    return bool(cfg.get("posts", {}).get("outlet_summaries", True))


def website(cfg):
    """The website's address as shown to viewers ("silent4-u.github.io/Manish8u"), or
    None while there is no website (site.website: false): then videos and posts
    point people to the post's own text instead."""
    s = cfg["site"]
    return s["base_url"].split("//")[-1].rstrip("/") if s.get("website") else None
