"""Write watched marks back to Emby and Jellyfin (opt-in, setting ``media_write_back``).

Finalarr otherwise only reads what the media servers report. With the setting on, a
watched/unwatched correction for one person is sent to that person's server, and
"watched it all" marks every episode the server has up to the mark for every selected
user. Taking a mark or correction back writes nothing: the person may well have
watched those episodes. Plex is not written to.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from finalarr.crypto import SecretDecryptError
from finalarr.db import models as m
from finalarr.services.settings_store import load_settings
from finalarr.sources.media import MediaError

log = logging.getLogger(__name__)

WRITABLE_KINDS = ("emby", "jellyfin")
ClientFactory = Callable[[m.MediaServer], Any]


def _tvdb(s: Session, series: m.Series) -> int | None:
    """The series' TVDB id if write-back is on (servers match series by it)."""
    return series.tvdb_id if load_settings(s)["media_write_back"] else None


def _writable(user: m.MediaUser) -> bool:
    return user.selected and user.server.enabled and user.server.kind in WRITABLE_KINDS


def write_corrections(
    s: Session,
    series: m.Series,
    user_id: int,
    episodes: list[tuple[int, int]],
    watched: bool | None,
    client_for: ClientFactory,
) -> list[str]:
    """Send one person's correction to their server; returns problems to show."""
    user = s.get(m.MediaUser, user_id)
    tvdb = _tvdb(s, series)
    if watched is None or user is None or not _writable(user) or tvdb is None:
        return []
    marks = [(season, episode, watched) for season, episode in episodes]
    try:
        missing = client_for(user.server).set_played(user.remote_id, tvdb, marks)
    except (MediaError, SecretDecryptError) as error:
        log.warning("Writing watched state to %s failed: %s", user.server.name, error)
        return [f"{user.server.name}: {error}"]
    if not watched:
        return []  # nothing to take back on the server for an episode it does not have
    return [
        f"{user.server.name}: S{season:02d}E{episode:02d} not in its library"
        for season, episode in missing
    ]


def write_complete(s: Session, series: m.Series, client_for: ClientFactory) -> list[str]:
    """Mark everything up to ``series.watched_through`` for every selected user."""
    tvdb = _tvdb(s, series)
    through = series.watched_through
    if through is None or tvdb is None:
        return []
    problems: list[str] = []
    for user in s.scalars(select(m.MediaUser).join(m.MediaServer).order_by(m.MediaUser.id)):
        if not _writable(user):
            continue
        problem: str | None = None
        try:
            found = client_for(user.server).set_played_through(user.remote_id, tvdb, through)
        except (MediaError, SecretDecryptError) as error:
            log.warning("Writing watched state to %s failed: %s", user.server.name, error)
            problem = f"{user.server.name}: {error}"
        else:
            problem = None if found else f"{user.server.name}: {series.title} not in its library"
        if problem and problem not in problems:
            problems.append(problem)
    return problems
