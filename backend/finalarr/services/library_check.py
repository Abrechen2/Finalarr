"""Library check: every night and on request, read-only.

Sonarr lists the files, so Finalarr needs no access to the media. Series are checked and
stored one by one. A series that could not be read keeps its earlier findings and is
counted as failed: "not checked" must never look like "nothing found".
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, time, timedelta, tzinfo
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from finalarr.core.fingerprint import fingerprint
from finalarr.core.library_check import (
    HINT_TYPES,
    EpisodeFact,
    Finding,
    SeriesFacts,
    TrackedFile,
    check_series,
)
from finalarr.crypto import SecretBox, SecretDecryptError
from finalarr.db import models as m
from finalarr.db.session import Database
from finalarr.services.reconciler import EventHook, default_client_factory
from finalarr.sources.sonarr import (
    LibrarySeries,
    SonarrError,
    SonarrResponseError,
    SonarrUnreachable,
)

log = logging.getLogger(__name__)

NIGHTLY_AT = time(3, 12)
# One slow series must not end the run, a Sonarr that is down should.
MAX_UNREACHABLE_IN_A_ROW = 3
TITLES_IN_EVENT = 5
# One title per successfully checked series (local ID) or unmapped folder (path).
CheckedTitles = dict[int | str, str]


class LibraryChecker:
    def __init__(
        self,
        db: Database,
        box: SecretBox,
        on_events: EventHook | None = None,
        client_factory: Callable[[m.SonarrInstance], Any] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        zone: tzinfo = UTC,
    ) -> None:
        self._db = db
        self._client_factory = client_factory or default_client_factory(box)
        self._on_events = on_events
        self._clock = clock
        self._zone = zone

    def run(self) -> None:
        """Check each instance that is due; the scheduler calls this every few minutes."""
        with self._db.session() as s:
            instances = s.scalars(select(m.SonarrInstance).where(m.SonarrInstance.enabled)).all()
            due = [i.id for i in instances if self._due(s.get(m.LibraryCheck, i.id))]
        for instance_id in due:
            self._check(instance_id)

    def _due(self, state: m.LibraryCheck | None) -> bool:
        if state is None or state.finished_at is None or state.requested_at is not None:
            return True
        if state.started_at is not None and state.started_at > state.finished_at:
            return True  # interrupted by a restart
        local = self._clock().astimezone(self._zone)
        slot = datetime.combine(local.date(), NIGHTLY_AT, tzinfo=self._zone)
        if slot > local:
            slot = datetime.combine(local.date() - timedelta(days=1), NIGHTLY_AT, tzinfo=self._zone)
        return state.finished_at.replace(tzinfo=UTC) < slot

    def _check(self, instance_id: int) -> None:
        with self._db.session() as s:
            instance = s.get_one(m.SonarrInstance, instance_id)
            state = s.get(m.LibraryCheck, instance_id) or m.LibraryCheck(instance_id=instance_id)
            s.add(state)
            state.started_at, state.requested_at = self._clock(), None
            first = state.checked is None
            s.commit()
        checked = failed = 0
        error: str | None = None
        confirmed: CheckedTitles = {}
        try:
            checked, failed, confirmed = self._all_series(
                instance_id, self._client_factory(instance)
            )
        except (SonarrError, SecretDecryptError) as problem:
            error = str(problem)
            log.warning("Library check of instance %s stopped: %s", instance_id, error)
        with self._db.session() as s:
            done = s.get(m.LibraryCheck, instance_id)
            if done is None:  # the instance was deleted meanwhile
                return
            done.finished_at, done.error = self._clock(), error
            if error is None:
                done.checked, done.failed = checked, failed
                titles = _take_pending(s, instance_id, confirmed, first)
                if titles:
                    self._report(s, instance_id, titles)
            s.commit()

    def _all_series(self, instance_id: int, client: Any) -> tuple[int, int, CheckedTitles]:
        listed: list[LibrarySeries] = client.library_series()
        with self._db.session() as s:
            rows = s.execute(
                select(m.Series.sonarr_id, m.Series.id).where(m.Series.instance_id == instance_id)
            )
            ids = {sonarr_id: series_id for sonarr_id, series_id in rows}
        checked = failed = unreachable = 0
        confirmed: CheckedTitles = {}
        for series in listed:
            series_id = ids.get(series.id)
            if series_id is None:
                continue  # new in Sonarr; the next sync adds it
            try:
                findings = check_series(_facts(client, series), self._clock())
            except (SonarrUnreachable, SonarrResponseError) as problem:
                unreachable = unreachable + 1 if isinstance(problem, SonarrUnreachable) else 0
                if unreachable >= MAX_UNREACHABLE_IN_A_ROW:
                    raise
                log.warning("Library check of %s failed: %s", series.title, problem)
                failed += 1
                continue
            unreachable = 0
            checked += 1
            self._store(instance_id, series_id, findings)
            confirmed[series_id] = series.title
        confirmed.update(self._folders(instance_id, client))
        return checked, failed, confirmed

    def _folders(self, instance_id: int, client: Any) -> CheckedTitles:
        """Folders Sonarr has no series for; an unreadable root keeps its findings."""
        roots = client.root_folders()
        with self._db.session() as s:
            known = s.scalars(_scope(instance_id, None)).all()
            unreadable = tuple(r.path for r in roots if not r.accessible)
            kept = [f for f in known if unreadable and f.key.startswith(unreadable)]
            findings = [
                Finding("unknown_folder", folder.path, (folder.name,))
                for root in roots
                if root.accessible
                for folder in root.unmapped_folders
            ]
            self._merge(s, instance_id, None, [f for f in known if f not in kept], findings)
            s.commit()
        return {f.key: f.items[0] for f in findings}

    def _store(self, instance_id: int, series_id: int, findings: list[Finding]) -> None:
        with self._db.session() as s:
            if s.get(m.Series, series_id) is None:
                return
            known = s.scalars(_scope(instance_id, series_id)).all()
            self._merge(s, instance_id, series_id, known, findings)
            s.commit()

    def _merge(
        self,
        s: Session,
        instance_id: int,
        series_id: int | None,
        known: Sequence[m.LibraryFinding],
        findings: list[Finding],
    ) -> None:
        """Keep new or enlarged findings pending across interrupted runs."""
        rows = {(row.type, row.key): row for row in known}
        for finding in findings:
            row = rows.pop((finding.type, finding.key), None)
            if row is None:
                row = m.LibraryFinding(
                    instance_id=instance_id,
                    series_id=series_id,
                    type=finding.type,
                    key=finding.key,
                    season=finding.season,
                    first_seen=self._clock(),
                    report_pending=finding.type not in HINT_TYPES,
                )
                s.add(row)
            elif not set(finding.items) <= set(json.loads(row.items_json)):
                row.ignored_at = None  # ignoring covered what was there then
                row.report_pending = finding.type not in HINT_TYPES
            elif row.ignored_at is not None:
                continue  # keep the ignored items, so one that comes back stays ignored
            row.items_json = json.dumps(finding.items)
            row.details_json = json.dumps(finding.details)
        for row in rows.values():
            s.delete(row)

    def _report(self, s: Session, instance_id: int, titles: list[str]) -> None:
        stamp = self._clock().isoformat()
        payload = {
            "title": ", ".join(titles[:TITLES_IN_EVENT]),
            "count": len(titles),
            "more": max(0, len(titles) - TITLES_IN_EVENT),
        }
        event = m.Event(
            type="library_findings",
            instance_id=instance_id,
            fingerprint=fingerprint("library_findings", instance_id, 0, 0, stamp),
            payload_json=json.dumps(payload),
        )
        s.add(event)
        s.flush()
        if self._on_events:
            self._on_events(s, [event])


def _take_pending(s: Session, instance_id: int, confirmed: CheckedTitles, first: bool) -> list[str]:
    """Clear flags in the event transaction. Recheck ignores made during the scan."""
    query = (
        select(m.LibraryFinding)
        .where(m.LibraryFinding.instance_id == instance_id, m.LibraryFinding.report_pending)
        .order_by(m.LibraryFinding.id)
    )
    titles: CheckedTitles = {}
    for row in s.scalars(query):
        if not first and row.ignored_at is None:
            key = row.series_id if row.series_id is not None else row.key
            if key not in confirmed:
                continue  # unreadable this time, wait for a successful check
            titles[key] = confirmed[key]
        row.report_pending = False
    return list(titles.values())


def _scope(instance_id: int, series_id: int | None) -> Any:
    column = m.LibraryFinding.series_id
    return select(m.LibraryFinding).where(
        m.LibraryFinding.instance_id == instance_id,
        column.is_(None) if series_id is None else column == series_id,
    )


def _facts(client: Any, series: LibrarySeries) -> SeriesFacts:
    disk = client.disk_files(series.path)
    tracked = client.episode_files(series.id)
    if tracked and not disk:
        # An unmounted disk looks like an empty folder; do not drop findings for it.
        raise SonarrResponseError("Sonarr sees no files in the series folder")
    return SeriesFacts(
        sonarr_id=series.id,
        path=series.path,
        titles=(series.title, *(t.title for t in series.alternate_titles)),
        monitored=series.monitored,
        monitored_seasons=frozenset(x.season_number for x in series.seasons if x.monitored),
        runtime=series.runtime,
        disk=tuple(f.path for f in disk),
        tracked=tuple(
            TrackedFile(f.path, f.season_number, _minutes(f.media_info.run_time))
            if f.media_info
            else TrackedFile(f.path, f.season_number)
            for f in tracked
        ),
        episodes=tuple(
            EpisodeFact(e.season_number, e.episode_number, e.has_file, e.monitored, e.air_date_utc)
            for e in client.episodes(series.id)
        ),
    )


def _minutes(run_time: str | None) -> float | None:
    """Sonarr's ``mm:ss`` or ``h:mm:ss``"""
    if not run_time or not re.fullmatch(r"\d+(:\d+){1,2}(\.\d+)?", run_time):
        return None
    seconds = 0.0
    for part in run_time.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds / 60
