"""Confirm new Sonarr imports against the selected users' Emby libraries."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from finalarr.core.codec import load_memory
from finalarr.crypto import SecretBox, SecretDecryptError
from finalarr.db import models as m
from finalarr.sources.media import MediaError
from finalarr.sources.media.emby import EmbyClient
from finalarr.sources.sonarr import SonarrEpisode

log = logging.getLogger(__name__)


def pending_imports(
    session: Session,
    box: SecretBox,
    series: m.Series,
    episodes: list[SonarrEpisode],
    specials: bool,
) -> set[int]:
    """Only ask Emby about new files. A failed read leaves them pending for the next sync."""
    known = {s.number: load_memory(s.memory_json).announced_ids for s in series.seasons}
    pending = {
        e.id: (e.season_number, e.episode_number)
        for e in episodes
        if e.has_file
        and (e.monitored or not series.respect_monitoring)
        and (e.season_number or (specials and series.include_specials))
        and e.id not in known.get(e.season_number, ())
    }
    if not pending or not series.tvdb_id:
        return set(pending)

    users = session.execute(
        select(m.MediaUser.remote_id, m.MediaServer)
        .join(m.MediaServer, m.MediaUser.server_id == m.MediaServer.id)
        .where(m.MediaServer.kind == "emby", m.MediaServer.enabled, m.MediaUser.selected)
        .order_by(m.MediaUser.id)
    ).all()
    for user_id, server in users:
        try:
            client = EmbyClient(server.url, box.decrypt(server.token_enc))
            available = client.available_episodes(user_id, series.tvdb_id)
        except (MediaError, SecretDecryptError) as error:
            log.warning("Emby availability check failed for server %s: %s", server.id, error)
            continue
        pending = {key: pair for key, pair in pending.items() if pair not in available}
        if not pending:
            break
    return set(pending)
