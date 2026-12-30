"""Collected reports: when a channel's next digest is due and what it says."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, time, timedelta, tzinfo
from typing import Any

from finalarr.notify.messages import digest_heading, digest_line

HOURLY = "hourly"
DIGEST_PATTERN = r"^(hourly|([01]\d|2[0-3]):[0-5]\d)$"

# Most important first; every event type belongs to exactly one section.
SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("complete", ("season_complete", "part_complete", "batch_complete", "collection_complete")),
    ("finale", ("finale_available",)),
    ("available", ("episodes_available",)),
    ("delayed", ("episode_delayed",)),
    ("announced", ("season_announced", "sequel_announced")),
    ("news", ("news_mention",)),
    ("sonarr", ("sonarr_monitored",)),
    ("library", ("library_findings",)),
)

# Measured on the HTML source, below each service's own limit (Pushover 1024, Discord
# 2000, Telegram 4096) to leave room for the title and converted line breaks. A raw
# Apprise URL can point anywhere, so it gets the Discord limit.
_LIMITS = {"pushover": 800, "discord": 1800, "apprise": 1800}
_DEFAULT_LIMIT = 3500


@dataclass(frozen=True)
class DigestItem:
    """One report and the deliveries it settles."""

    delivery_ids: tuple[int, ...]
    type: str
    payload: dict[str, Any]
    season_id: int | None = None
    link: str | None = None


@dataclass(frozen=True)
class DigestMessage:
    body: str
    delivery_ids: tuple[int, ...]


def next_digest(digest: str, after: datetime, zone: tzinfo) -> datetime:
    """The first digest later than ``after`` (aware), in UTC like every stored datetime."""
    if not re.match(DIGEST_PATTERN, digest):
        raise ValueError("digest must be 'hourly' or HH:MM")
    if digest == HOURLY:
        hour = after.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        return hour + timedelta(hours=1)
    local = after.astimezone(zone)
    at = time.fromisoformat(digest)
    today = datetime.combine(local.date(), at, tzinfo=zone).astimezone(UTC)
    if today > after:
        return today
    return datetime.combine(local.date() + timedelta(days=1), at, tzinfo=zone).astimezone(UTC)


def message_limit(kind: str) -> int:
    return _LIMITS.get(kind, _DEFAULT_LIMIT)


def condense(items: Iterable[DigestItem]) -> list[DigestItem]:
    """One line per season: new episodes are merged, and a complete season covers them."""
    merged: list[DigestItem] = []
    position: dict[tuple[str, int], int] = {}
    for item in items:
        key = (item.type, item.season_id) if item.season_id is not None else None
        if key is None or item.type != "episodes_available" or key not in position:
            if key is not None:
                position[key] = len(merged)
            merged.append(item)
            continue
        earlier = merged[position[key]]
        episodes = [*earlier.payload.get("episodes", []), *item.payload.get("episodes", [])]
        merged[position[key]] = replace(
            item,
            delivery_ids=earlier.delivery_ids + item.delivery_ids,
            payload={**item.payload, "episodes": episodes},
        )
    covered: dict[int, tuple[int, ...]] = {}
    kept: list[DigestItem] = []
    for item in merged:
        if (
            item.season_id is not None
            and item.type in ("episodes_available", "finale_available")
            and ("season_complete", item.season_id) in position
        ):
            covered[item.season_id] = covered.get(item.season_id, ()) + item.delivery_ids
        else:
            kept.append(item)
    return [
        replace(item, delivery_ids=item.delivery_ids + covered.pop(item.season_id, ()))
        if item.type == "season_complete" and item.season_id is not None
        else item
        for item in kept
    ]


def build_digest(items: Sequence[DigestItem], language: str, limit: int) -> list[DigestMessage]:
    """Sections in fixed order; a new message starts when the next line would not fit."""
    condensed = condense(items)
    messages: list[DigestMessage] = []
    body, ids = "", ()  # type: tuple[str, tuple[int, ...]]
    for section, types in SECTIONS:
        members = [item for item in condensed if item.type in types]
        heading = digest_heading(section, len(members), language)
        started = False
        for item in members:
            line = "\n• " + digest_line(item.type, item.payload, language, item.link)
            addition = line if started else ("\n\n" if body else "") + heading + line
            if body and len(body) + len(addition) > limit:
                messages.append(DigestMessage(body, ids))
                body, ids = "", ()
                addition = heading + line
            body, ids, started = body + addition, ids + item.delivery_ids, True
    if body:
        messages.append(DigestMessage(body, ids))
    return messages
