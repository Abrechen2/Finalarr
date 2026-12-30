"""Global rules stored in the ``settings`` table, with defaults."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from finalarr.core.model import Policy
from finalarr.db.models import Setting

DEFAULTS: dict[str, Any] = {
    "renotify_on_growth": False,
    "renotify_after_file_loss": False,
    "stable_runs": 2,
    "include_specials_default": False,
    # Believe Sonarr's episode count: AniList/TVmaze/TMDB/Trakt counts no longer dispute it.
    "trust_sonarr_count": False,
    "require_emby_availability": False,
    # Specials (season 0) anywhere in Finalarr: lists, calendar, messages. Off hides them all.
    "specials_enabled": True,
    "respect_monitoring_default": True,
    "reconcile_interval_minutes": 30,
    "news_feeds": True,
    # Sends the series title to Google News for the news box; opt-in since 1.0.
    "series_news_web": False,
    "calendar_scope": "milestones",
    "calendar_hide_downloaded": True,
    "calendar_announcements": True,
    "calendar_days_back": 14,
    "calendar_days_ahead": 120,
    # Ids from services.source_catalog the user switched off.
    "sources_disabled": [],
    # Follow every series new to Finalarr; the silent baseline keeps what is already on
    # disk quiet, so even a first sync of a large library sends nothing.
    "follow_new_series": True,
    # Write to Sonarr: monitor a new season of a followed series Sonarr does not monitor
    # (and search it if episodes already aired). Off by default: Finalarr otherwise only reads.
    "sonarr_monitor_new_seasons": False,
    # Send watched corrections and "watched it all" to Emby/Jellyfin (services.media_write).
    "media_write_back": False,
    # Follow series that a selected media server user watches (services.watch_sync).
    "auto_follow": True,
    "auto_follow_min_episodes": 2,
    "auto_follow_days": 30,
}


def load_settings(session: Session) -> dict[str, Any]:
    stored = {row.key: json.loads(row.value_json) for row in session.scalars(select(Setting))}
    return {**DEFAULTS, **{k: v for k, v in stored.items() if k in DEFAULTS}}


def save_settings(session: Session, values: dict[str, Any]) -> None:
    unknown = set(values) - set(DEFAULTS)
    if unknown:
        raise KeyError(f"Unknown settings: {sorted(unknown)}")
    for key, value in values.items():
        session.merge(Setting(key=key, value_json=json.dumps(value)))


def policy_from(values: dict[str, Any]) -> Policy:
    return Policy(
        renotify_on_growth=bool(values["renotify_on_growth"]),
        renotify_after_file_loss=bool(values["renotify_after_file_loss"]),
        stable_runs=int(values["stable_runs"]),
    )
