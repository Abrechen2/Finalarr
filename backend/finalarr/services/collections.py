"""Radarr collections: poll each enabled Radarr, evaluate its collections, record events.

Read-only. A collection is the TMDB collection Radarr stores on a movie; only movies the
user added to Radarr count, so "complete" means "everything you asked Radarr for".
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from finalarr.core.collections import CollectionMemory, CollectionMovie, evaluate_collection
from finalarr.core.fingerprint import fingerprint
from finalarr.crypto import SecretBox, SecretDecryptError
from finalarr.db import models as m
from finalarr.db.session import Database
from finalarr.services.reconciler import EventHook
from finalarr.sources.radarr import RadarrClient, RadarrMovie
from finalarr.sources.sonarr import SonarrError

log = logging.getLogger(__name__)


def load_memory(raw: str | None) -> CollectionMemory:
    if not raw:
        return CollectionMemory()
    data = json.loads(raw)
    seen = data.get("last_seen")
    return CollectionMemory(
        initialized=bool(data["initialized"]),
        last_seen=(seen[0], seen[1]) if seen else None,
        stable_runs=int(data["stable_runs"]),
        completed_count=data.get("completed_count"),
    )


def group_collections(movies: list[RadarrMovie]) -> dict[int, tuple[str, list[RadarrMovie]]]:
    groups: dict[int, tuple[str, list[RadarrMovie]]] = {}
    for movie in movies:
        ref = movie.collection
        if ref is not None and ref.tmdb_id is not None:
            groups.setdefault(ref.tmdb_id, (ref.title or movie.title, []))[1].append(movie)
    return groups


class CollectionWatcher:
    def __init__(
        self,
        db: Database,
        box: SecretBox,
        on_events: EventHook | None = None,
        client_factory: Callable[[m.RadarrInstance], Any] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._db = db
        self._client_factory = client_factory or (
            lambda instance: RadarrClient(instance.url, box.decrypt(instance.api_key_enc))
        )
        self._on_events = on_events
        self._clock = clock

    def run(self) -> None:
        with self._db.session() as s:
            ids = list(
                s.scalars(select(m.RadarrInstance.id).where(m.RadarrInstance.enabled.is_(True)))
            )
        for instance_id in ids:
            self.sync(instance_id)

    def sync(self, instance_id: int) -> None:
        with self._db.session() as s:
            instance = s.get(m.RadarrInstance, instance_id)
            if instance is None:
                return
        try:
            movies = self._client_factory(instance).movies()
        except (SonarrError, SecretDecryptError) as error:
            log.warning("Radarr %s sync failed: %s", instance_id, error)
            self._mark(instance_id, str(error))
            return
        self._record(instance_id, movies)
        self._mark(instance_id, None)

    def _mark(self, instance_id: int, error: str | None) -> None:
        with self._db.session() as s:
            instance = s.get(m.RadarrInstance, instance_id)
            if instance is not None:
                instance.last_error = error
                if error is None:
                    instance.last_sync_at = self._clock()
                s.commit()

    def _record(self, instance_id: int, movies: list[RadarrMovie]) -> None:
        groups = group_collections(movies)
        with self._db.session() as s:
            instance = s.get_one(m.RadarrInstance, instance_id)
            known = {row.tmdb_id: row for row in instance.collections}
            created: list[m.Event] = []
            for tmdb_id, (title, members) in groups.items():
                row = known.get(tmdb_id)
                if row is None:
                    row = m.MovieCollection(tmdb_id=tmdb_id, title=title)
                    instance.collections.append(row)
                result = evaluate_collection(
                    [CollectionMovie(x.monitored, x.has_file, x.status) for x in members],
                    load_memory(row.memory_json),
                )
                row.title = title
                row.movie_count, row.have_count = result.count, result.have
                row.complete = result.complete
                row.memory_json = json.dumps(asdict(result.memory))
                if result.fire:
                    event = self._insert(s, instance, row)
                    if event is not None:
                        created.append(event)
            # An empty answer is more likely a hiccup than a deleted library.
            if groups:
                for tmdb_id in known.keys() - groups.keys():
                    s.delete(known[tmdb_id])
            s.flush()
            if created and self._on_events:
                self._on_events(s, created)
            s.commit()

    @staticmethod
    def _insert(s: Any, instance: m.RadarrInstance, row: m.MovieCollection) -> m.Event | None:
        payload = {
            "title": row.title,
            "have": row.have_count,
            "expected": row.movie_count,
            "radarr_url": f"{instance.url}/collections",
        }
        key = fingerprint("collection_complete", instance.id, row.tmdb_id, 0, str(row.movie_count))
        inserted = s.execute(
            insert(m.Event)
            .values(
                type="collection_complete",
                fingerprint=key,
                payload_json=json.dumps(payload),
                created_at=datetime.now(UTC),
            )
            .on_conflict_do_nothing(index_elements=["fingerprint"])
            .returning(m.Event.id)
        ).scalar()
        return s.get_one(m.Event, inserted) if inserted is not None else None
