"""News Bell: collects world and Nepal news, sorts it, posts bulletins, news
cards and emergency alerts, makes news-channel style videos, and builds a website."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE = ROOT / "site"


def load_config():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    cfg["feeds"] = yaml.safe_load((ROOT / "feeds.yaml").read_text(encoding="utf-8"))["feeds"]
    return cfg


def show_sources(cfg):
    """Whether posts name the outlets and link to them (posts.show_sources)."""
    return cfg.get("posts", {}).get("show_sources", True)


def outlet_summaries(cfg):
    """Whether an outlet's own teaser may be used as a story's summary. With sources
    hidden it is not: an outlet's sentences without credit would be copying, so a
    story then shows only News Bell's own summary (written by Claude) or none."""
    return cfg.get("posts", {}).get("outlet_summaries", True) and show_sources(cfg)


def website(cfg):
    """The website's address as shown to viewers ("silent4-u.github.io/Manish8u"), or
    None while there is no website (site.website: false): then videos and posts
    point people to the post's own text instead."""
    s = cfg["site"]
    return s["base_url"].split("//")[-1].rstrip("/") if s.get("website") else None
