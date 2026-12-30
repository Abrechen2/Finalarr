"""Reconciler: Sonarr → database → evaluator → events.

Sonarr is read outside any transaction; each series is then written in one
short transaction together with its season state and new events (outbox).
Only followed series have their episodes fetched and evaluated.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, object_session

from finalarr.core.codec import dump_memory, load_memory
from finalarr.core.evaluator import evaluate
from finalarr.core.fingerprint import fingerprint
from finalarr.core.model import Episode as CoreEpisode
from finalarr.core.model import Evaluation, Part, SeasonInput, SeasonMemory
from finalarr.crypto import SecretBox, SecretDecryptError
from finalarr.db import models as m
from finalarr.db.session import Database
from finalarr.services.emby_availability import pending_imports
from finalarr.services.reconcile_queue import FULL_SYNC
from finalarr.services.settings_store import load_settings, policy_from
from finalarr.sources.sonarr import SonarrClient, SonarrEpisode, SonarrError, SonarrSeries

log = logging.getLogger(__name__)

ClientFactory = Callable[[m.SonarrInstance], Any]
EventHook = Callable[[Session, list[m.Event]], None]

# Sonarr nudges air times by an hour or two; a postponement moves a date by days.
DELAY_THRESHOLD = timedelta(hours=20)


def default_client_factory(box: SecretBox) -> ClientFactory:
    def build(instance: m.SonarrInstance) -> SonarrClient:
        return SonarrClient(instance.url, box.decrypt(instance.api_key_enc))

    return build


def _utc(value: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; everything in Finalarr is UTC."""
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class Reconciler:
    def __init__(
        self,
        db: Database,
        box: SecretBox,
        client_factory: ClientFactory | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        on_events: EventHook | None = None,
    ) -> None:
        self._db = db
        self._box = box
        self._client_factory = client_factory or default_client_factory(box)
        self._clock = clock
        self._on_events = on_events
        # Per instance: series the last full sync did not list. Removed only when the
        # next one misses them too, so one short answer from Sonarr costs nothing.
        self._missing: dict[int, set[int]] = {}

    def reconcile(self, instance_id: int, sonarr_series_id: int = FULL_SYNC) -> None:
        with self._db.session() as s:
            instance = s.get(m.SonarrInstance, instance_id)
            if instance is None or not instance.enabled:
                return
        try:
            client = self._client_factory(instance)
            if sonarr_series_id == FULL_SYNC:
                self._full(instance_id, client)
            else:
                self._one(instance_id, client, sonarr_series_id)
        except (SonarrError, SecretDecryptError) as error:
            log.warning("Reconcile of instance %s failed: %s", instance_id, error)
            self._mark(instance_id, str(error))
            return
        self._mark(instance_id, None)

    def _mark(self, instance_id: int, error: str | None) -> None:
        with self._db.session() as s:
            instance = s.get(m.SonarrInstance, instance_id)
            if instance is None:
                return
            instance.last_error = error
            if error is None:
                instance.last_sync_at = self._clock()
            s.commit()

    def _gone(self, instance_id: int, known: set[int], listed: set[int]) -> set[int]:
        """Series to delete: missing from this full sync and the one before."""
        if not listed and known:
            log.warning("Sonarr %s listed no series; keeping all %d", instance_id, len(known))
            return set()
        missing = known - listed
        gone = missing & self._missing.get(instance_id, set())
        self._missing[instance_id] = missing - gone
        return gone

    def _full(self, instance_id: int, client: Any) -> None:
        labels = client.tags()
        remote = client.series_list()
        with self._db.session() as s:
            known = {
                row.sonarr_id: row
                for row in s.scalars(select(m.Series).where(m.Series.instance_id == instance_id))
            }
            for gone in self._gone(instance_id, set(known), {r.id for r in remote}):
                s.delete(known[gone])
            followed = []
            new_seasons: list[tuple[int, int]] = []
            for series in remote:
                row = self._upsert_series(
                    s, instance_id, known.get(series.id), series, labels, new_seasons
                )
                if row.followed:
                    followed.append(series.id)
            s.commit()
        self._monitor_new_seasons(instance_id, client, new_seasons)
        for sonarr_id in followed:
            self._episodes(instance_id, sonarr_id, client.episodes(sonarr_id))

    def _one(self, instance_id: int, client: Any, sonarr_series_id: int) -> None:
        labels = client.tags()
        series = client.series(sonarr_series_id)
        with self._db.session() as s:
            row = s.scalar(
                select(m.Series).where(
                    m.Series.instance_id == instance_id, m.Series.sonarr_id == sonarr_series_id
                )
            )
            new_seasons: list[tuple[int, int]] = []
            row = self._upsert_series(s, instance_id, row, series, labels, new_seasons)
            followed = row.followed
            s.commit()
        self._monitor_new_seasons(instance_id, client, new_seasons)
        if followed:
            self._episodes(instance_id, sonarr_series_id, client.episodes(sonarr_series_id))

    def _upsert_series(
        self,
        s: Session,
        instance_id: int,
        row: m.Series | None,
        series: SonarrSeries,
        labels: dict[int, str],
        new_seasons: list[tuple[int, int]],
    ) -> m.Series:
        """Store Sonarr's series record. A regular season Sonarr lists for the first time
        on a followed series, unmonitored there, goes to ``new_seasons`` when the user
        lets Finalarr monitor such seasons."""
        defaults = load_settings(s)
        known = row is not None
        if row is None:
            row = m.Series(
                instance_id=instance_id,
                sonarr_id=series.id,
                include_specials=defaults["include_specials_default"],
                respect_monitoring=defaults["respect_monitoring_default"],
                followed=bool(defaults["follow_new_series"]),
                follow_mode="always" if defaults["follow_new_series"] else "auto",
            )
            s.add(row)
        row.title = series.title
        row.sort_title = series.sort_title or series.title.lower()
        row.title_slug = series.title_slug
        row.year = series.year
        row.tvdb_id = series.tvdb_id
        row.series_type = series.series_type if series.series_type in m.SERIES_TYPES else "standard"
        row.status = series.status
        row.monitored = series.monitored
        row.poster_url = series.poster_url
        row.fanart_url = series.fanart_url
        row.overview = series.overview
        row.network = series.network
        row.runtime = series.runtime or None
        row.genres_json = json.dumps(list(series.genres))
        row.tags_json = json.dumps(sorted(labels[t] for t in series.tags if t in labels))
        seasons = {season.number: season for season in row.seasons}
        for remote in series.seasons:
            season = seasons.get(remote.season_number)
            if season is None:
                season = m.Season(number=remote.season_number)
                row.seasons.append(season)
                if (
                    known
                    and row.followed
                    and remote.season_number > 0
                    and not remote.monitored
                    and defaults["sonarr_monitor_new_seasons"]
                ):
                    new_seasons.append((series.id, remote.season_number))
            season.monitored = remote.monitored
        return row

    def _monitor_new_seasons(
        self, instance_id: int, client: Any, new_seasons: list[tuple[int, int]]
    ) -> None:
        """Monitor each new season in Sonarr, search it if episodes already aired, and
        report it either way; a refusal is reported once, not retried."""
        for sonarr_id, number in new_seasons:
            searched, error = False, None
            try:
                client.monitor_season(sonarr_id, number)
                now = self._clock()
                if any(
                    e.season_number == number and e.air_date_utc and e.air_date_utc <= now
                    for e in client.episodes(sonarr_id)
                ):
                    client.search_season(sonarr_id, number)
                    searched = True
            except SonarrError as failure:
                error = str(failure)
                log.warning(
                    "Could not monitor season %s of %s in Sonarr: %s", number, sonarr_id, error
                )
            with self._db.session() as s:
                series = s.scalar(
                    select(m.Series).where(
                        m.Series.instance_id == instance_id, m.Series.sonarr_id == sonarr_id
                    )
                )
                season = (
                    next((x for x in series.seasons if x.number == number), None)
                    if series
                    else None
                )
                if series is None or season is None:
                    continue
                if not error:
                    season.monitored = True
                    series.monitored = True
                payload = {
                    "season": number,
                    "searched": searched,
                    "error": error,
                    "title": series.title,
                    "series_type": series.series_type,
                    "sonarr_url": f"{series.instance.url}/series/{series.title_slug}",
                }
                key = fingerprint("sonarr_monitored", instance_id, sonarr_id, number, "")
                event = _insert_event(s, series, season, "sonarr_monitored", key, payload)
                if event is not None and self._on_events:
                    self._on_events(s, [event])
                s.commit()

    def _episodes(self, instance_id: int, sonarr_id: int, episodes: list[SonarrEpisode]) -> None:
        now = self._clock()
        with self._db.session() as s:
            series = s.scalar(
                select(m.Series).where(
                    m.Series.instance_id == instance_id, m.Series.sonarr_id == sonarr_id
                )
            )
            if series is None:
                return
            values = load_settings(s)
            policy = policy_from(values)
            specials = bool(values["specials_enabled"])
            trust_sonarr = bool(values["trust_sonarr_count"])
            initialized = series_initialized(series)
            pending = set[int]()
            if initialized and values["require_emby_availability"]:
                # Finish the network reads before the first SQLite write.
                pending = pending_imports(s, self._box, series, episodes, specials)
            by_season: dict[int, list[SonarrEpisode]] = {}
            for episode in episodes:
                by_season.setdefault(episode.season_number, []).append(episode)
            seasons = {season.number: season for season in series.seasons}
            for number in by_season.keys() - seasons.keys():
                seasons[number] = m.Season(number=number)
                series.seasons.append(seasons[number])
            created: list[m.Event] = []
            for number, season in seasons.items():
                delays = _sync_episodes(season, by_season.get(number, []), now)
                s.flush()
                if initialized:
                    recorded = (record_delay(s, series, season, *delay) for delay in delays)
                    created += [event for event in recorded if event is not None]
                memory = season_memory(season, initialized)
                snapshot = season_input(series, season, specials, trust_sonarr, pending)
                result = evaluate(snapshot, memory, now, policy)
                _store_result(season, result, now)
                created += record_events(s, series, season, result)
            if created and self._on_events:
                self._on_events(s, created)
            s.commit()


def series_initialized(series: m.Series) -> bool:
    """True once any season of the series has been evaluated before this run."""
    return any(
        season.memory_json and load_memory(season.memory_json).initialized
        for season in series.seasons
    )


def season_memory(season: m.Season, initialized: bool) -> SeasonMemory:
    """Stored memory; a season new to an already evaluated series skips the silent
    baseline, so its announcement is not swallowed (the baseline is per series)."""
    if season.memory_json:
        return load_memory(season.memory_json)
    return replace(SeasonMemory.initial(), initialized=initialized)


def season_input(
    series: m.Series,
    season: m.Season,
    specials: bool = True,
    trust_sonarr: bool = False,
    pending: set[int] | frozenset[int] = frozenset(),
) -> SeasonInput:
    return SeasonInput(
        instance_id=series.instance_id,
        series_id=series.sonarr_id,
        season_number=season.number,
        episodes=tuple(
            CoreEpisode(
                sonarr_id=e.sonarr_episode_id,
                number=e.number,
                air_date=_utc(e.air_date_utc),
                monitored=e.monitored,
                has_file=e.has_file,
                finale_type=e.finale_type,
            )
            for e in season.episodes
        ),
        pending_ids=frozenset(pending),
        expected_override=season.expected_override,
        # Trusting Sonarr: the other sources' counts are left out, so nothing disputes it.
        anilist_count=None if trust_sonarr else season.anilist_count,
        external_count=None if trust_sonarr else season.external_count,
        include_specials=series.include_specials and specials,
        respect_monitoring=series.respect_monitoring,
        anilist_start=season.anilist_start,
        parts=tuple(
            Part(p.part_index, p.anilist_id, p.episode_from, p.episode_to) for p in season.parts
        ),
    )


Delay = tuple[m.Episode, datetime, datetime | None]


def _postponed_from(row: m.Episode, new: datetime | None, now: datetime) -> datetime | None:
    """Old date of an upcoming episode without a file whose date moved back by days or
    vanished; None when it was not postponed."""
    old = _utc(row.air_date_utc)
    if old is None or old <= now or row.has_file:
        return None
    return old if new is None or new - old >= DELAY_THRESHOLD else None


def _sync_episodes(season: m.Season, remote: Iterable[SonarrEpisode], now: datetime) -> list[Delay]:
    """Mirror Sonarr's episodes; returns the postponed ones (episode, old, new)."""
    delays: list[Delay] = []
    current = {e.sonarr_episode_id: e for e in season.episodes}
    incoming = {e.id: e for e in remote}
    gone_ids = current.keys() - incoming.keys()
    for gone in gone_ids:
        season.episodes.remove(current[gone])
    if gone_ids:
        # Sonarr may re-create an episode under a new id with the same number:
        # delete first, or the insert hits UNIQUE(season_id, number).
        object_session(season).flush()  # type: ignore[union-attr]
    for sonarr_id, episode in incoming.items():
        row = current.get(sonarr_id)
        if row is None:
            row = m.Episode(sonarr_episode_id=sonarr_id, number=episode.episode_number)
            season.episodes.append(row)
        elif (old := _postponed_from(row, episode.air_date_utc, now)) is not None:
            delays.append((row, old, episode.air_date_utc))
            row.delayed_from = row.delayed_from or old
        if episode.air_date_utc is not None and episode.air_date_utc <= now:
            row.delayed_from = None
        row.number = episode.episode_number
        row.absolute_number = episode.absolute_episode_number
        row.title = episode.title
        row.air_date_utc = episode.air_date_utc
        row.monitored = episode.monitored
        row.has_file = episode.has_file
        row.imported_at = (
            episode.episode_file.date_added if episode.has_file and episode.episode_file else None
        )
        row.finale_type = episode.finale_type
    return delays


def _store_result(season: m.Season, result: Evaluation, now: datetime) -> None:
    if result.memory.state != season.state:
        season.state = result.memory.state
        season.state_since = now
    season.memory_json = dump_memory(result.memory)
    season.expected_count = result.expected_count
    season.disputed = result.disputed
    second = "anilist" if season.anilist_count is not None else season.external_source
    season.expected_source = (
        "override"
        if season.expected_override is not None
        else second
        if result.disputed or (result.expected_count and not season.episodes)
        else "sonarr"
        if result.expected_count
        else None
    )
    season.last_evaluated_at = now


def record_events(
    s: Session, series: m.Series, season: m.Season, result: Evaluation
) -> list[m.Event]:
    """Insert new events; an existing fingerprint is a no-op."""
    created = []
    for event in result.events:
        payload = {
            **event.payload,
            "title": series.title,
            "series_type": series.series_type,
            "sonarr_url": f"{series.instance.url}/series/{series.title_slug}",
        }
        if event.type == "part_complete":
            part = next(p for p in season.parts if p.part_index == event.payload["part"])
            payload |= {"part_title": part.title, "parts_mode": season.parts_mode}
        row = _insert_event(s, series, season, event.type, event.fingerprint, payload)
        if row is not None:
            created.append(row)
    return created


def record_delay(
    s: Session,
    series: m.Series,
    season: m.Season,
    episode: m.Episode,
    old: datetime,
    new: datetime | None,
) -> m.Event | None:
    """``episode_delayed`` once per episode and new date."""
    key = f"{episode.number}|{new.isoformat() if new else 'open'}"
    payload = {
        "season": season.number,
        "episode": episode.number,
        "episode_title": episode.title,
        "old": old.isoformat(),
        "new": new.isoformat() if new else None,
        "title": series.title,
        "series_type": series.series_type,
        "sonarr_url": f"{series.instance.url}/series/{series.title_slug}",
    }
    return _insert_event(
        s,
        series,
        season,
        "episode_delayed",
        fingerprint("episode_delayed", series.instance_id, series.sonarr_id, season.number, key),
        payload,
    )


def _insert_event(
    s: Session,
    series: m.Series,
    season: m.Season,
    event_type: str,
    key: str,
    payload: dict[str, Any],
) -> m.Event | None:
    """Insert one event; an existing fingerprint is a no-op."""
    inserted = s.execute(
        insert(m.Event)
        .values(
            type=event_type,
            instance_id=series.instance_id,
            series_id=series.id,
            season_id=season.id,
            fingerprint=key,
            payload_json=json.dumps(payload),
            created_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing(index_elements=["fingerprint"])
        .returning(m.Event.id)
    ).scalar()
    return s.get_one(m.Event, inserted) if inserted is not None else None
