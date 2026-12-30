"""Pure season evaluator: ``evaluate(season, memory, now, policy) -> Evaluation``.

No I/O and no clock: everything comes in as arguments. Rules:

- The first evaluation of a season is a silent baseline, so an existing library
  never floods the channel. Specials (season 0) stay silent unless included.
- One run emits at most one library event, the most significant one:
  ``season_complete`` > ``finale_available`` > ``part_complete`` >
  ``episodes_available``. The lower
  milestones are still recorded, so they never fire later for the same files.
- ``batch_complete`` is the fallback for a season that never becomes "complete" (the
  count is disputed or unsettled): every listed episode aired and on disk, no new file
  for ``BATCH_QUIET``. It only follows growth seen after the baseline.
- ``season_complete`` needs an expected count that did not change for
  ``policy.stable_runs`` evaluations and no open dispute with AniList.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any

from finalarr.core.fingerprint import fingerprint
from finalarr.core.model import (
    SEASON_FINALE_TYPES,
    Episode,
    Evaluation,
    Event,
    EventType,
    Policy,
    SeasonInput,
    SeasonMemory,
    State,
)

SPECIALS_SEASON = 0
ANILIST_NEWS_WINDOW = timedelta(days=30)
# A season whose episodes are all on disk but not "complete" is reported as a delivered
# batch once no file has arrived for this long.
BATCH_QUIET = timedelta(days=7)


@dataclass(frozen=True)
class _Snapshot:
    """What the current library says about one season, derived from the input."""

    counted: tuple[Episode, ...]
    expected: int | None
    disputed: bool
    with_file: frozenset[int]
    stable_runs: int
    state: State
    today: date


def evaluate(
    season: SeasonInput, memory: SeasonMemory, now: datetime, policy: Policy
) -> Evaluation:
    snap = _snapshot(season, memory, now, policy)
    new_ids = snap.with_file - memory.announced_ids
    new_finales = (_finale_ids(season, snap) & new_ids) - memory.finale_ids
    new_parts = _completed_parts(season, snap, new_ids) - memory.parts_done
    fires_complete = snap.state == "complete" and _complete_is_due(memory, snap, policy)
    silent = not memory.initialized or (
        season.season_number == SPECIALS_SEASON and not season.include_specials
    )

    events: tuple[Event, ...] = ()
    if not silent:
        events = _library_event(
            season, snap, new_ids, new_finales, new_parts, fires_complete, memory
        )
        if _announce_is_due(memory, snap, season):
            events = (_announcement(season, snap), *events)

    last_growth = now if memory.initialized and new_ids else memory.last_growth
    batch_have = memory.batch_have
    if not silent and not events and _batch_is_due(memory, snap, last_growth, now):
        events = (
            _event("batch_complete", season, str(len(snap.with_file)), _payload(snap, frozenset())),
        )
        batch_have = len(snap.with_file)

    next_memory = replace(
        _remember(memory, snap, season, new_finales, policy),
        parts_done=memory.parts_done | new_parts,
        last_growth=last_growth,
        batch_have=batch_have,
    )
    return Evaluation(next_memory, events, snap.expected, snap.disputed)


def _snapshot(
    season: SeasonInput, memory: SeasonMemory, now: datetime, policy: Policy
) -> _Snapshot:
    counted = tuple(e for e in season.episodes if e.monitored or not season.respect_monitoring)
    expected, disputed = _expected_count(season, len(counted))
    with_file = frozenset(e.sonarr_id for e in counted if e.has_file) - season.pending_ids
    unchanged = memory.last_expected == expected
    stable_runs = memory.stable_runs + 1 if unchanged else 1
    stable = not memory.initialized or stable_runs >= policy.stable_runs
    state = _state(counted, expected, with_file, now, stable and not disputed)
    return _Snapshot(counted, expected, disputed, with_file, stable_runs, state, now.date())


def _second_count(season: SeasonInput) -> int | None:
    """AniList for anime; otherwise TVmaze/TMDB/Trakt (live action, Forgejo #22)."""
    return season.anilist_count if season.anilist_count is not None else season.external_count


def _expected_count(season: SeasonInput, counted: int) -> tuple[int | None, bool]:
    """Override wins; a second source counting more than Sonarr lists is a dispute
    (split cours, or TVDB listing only part of a season).

    The second count is compared with every listed episode; episodes left out of the
    expected set (unmonitored) are subtracted from it again.
    """
    if season.expected_override is not None:
        return season.expected_override, False
    listed = len(season.episodes)
    second = _second_count(season)
    if second is not None and second > listed:
        return second - (listed - counted), listed > 0
    return (counted or None), False


def _state(
    counted: Sequence[Episode],
    expected: int | None,
    with_file: frozenset[int],
    now: datetime,
    may_complete: bool,
) -> State:
    if not counted or expected is None:
        return "unknown"
    aired = [e for e in counted if e.air_date is not None and e.air_date <= now]
    if not aired:
        return "scheduled"
    if len(aired) < len(counted) or len(counted) < expected:
        return "airing"
    if len(with_file) < len(counted) or not may_complete:
        return "aired"
    return "complete"


def _finale_ids(season: SeasonInput, snap: _Snapshot) -> frozenset[int]:
    """Explicit Sonarr finale, else the last episode when the count is corroborated."""
    explicit = frozenset(e.sonarr_id for e in snap.counted if e.finale_type in SEASON_FINALE_TYPES)
    if explicit:
        return explicit
    dated = [(e.air_date, e.number, e) for e in season.episodes if e.air_date is not None]
    if not snap.counted or len(dated) < len(season.episodes):
        return frozenset()
    last = max(dated, key=lambda d: (d[0], d[1]))[2]
    listed = len(season.episodes)
    corroborated = season.expected_override is not None or _second_count(season) == listed
    if (
        corroborated
        and last.finale_type is None
        and last in snap.counted
        and len(snap.counted) == snap.expected
    ):
        return frozenset({last.sonarr_id})
    return frozenset()


def _batch_is_due(
    memory: SeasonMemory, snap: _Snapshot, last_growth: datetime | None, now: datetime
) -> bool:
    have = len(snap.with_file)
    return (
        last_growth is not None
        and now - last_growth >= BATCH_QUIET
        and snap.state != "complete"
        and len(snap.counted) >= 2
        and have == len(snap.counted)
        and all(e.air_date is not None and e.air_date <= now for e in snap.counted)
        and have != memory.batch_have
    )


def _complete_is_due(memory: SeasonMemory, snap: _Snapshot, policy: Policy) -> bool:
    if memory.completed_count is None:
        return True
    grown = snap.expected is not None and snap.expected > memory.completed_count
    return policy.renotify_on_growth and grown


def _anilist_news(season: SeasonInput, today: date) -> bool:
    """An AniList-only season is news only if it has not started long ago; an old
    season Sonarr simply numbers differently must not be "announced"."""
    start = season.anilist_start
    return start is None or start >= today - ANILIST_NEWS_WINDOW


def _announce_is_due(memory: SeasonMemory, snap: _Snapshot, season: SeasonInput) -> bool:
    """Sonarr lists a season for the first time, or AniList knows one Sonarr does not."""
    known = snap.state != "unknown" or (
        not snap.counted and bool(season.anilist_count) and _anilist_news(season, snap.today)
    )
    return (
        not memory.season_announced
        and memory.state == "unknown"
        and known
        and not any(e.has_file for e in snap.counted)
    )


def _library_event(
    season: SeasonInput,
    snap: _Snapshot,
    new_ids: frozenset[int],
    new_finales: frozenset[int],
    new_parts: frozenset[int],
    fires_complete: bool,
    memory: SeasonMemory,
) -> tuple[Event, ...]:
    # A policy-approved repeat after a file loss needs a fingerprint of its own.
    occurrence = f"#{memory.file_losses}" if memory.file_losses else ""
    payload = _payload(snap, new_ids)
    if new_finales:
        payload["finale"] = min(new_finales)
        payload["finale_number"] = next(
            e.number for e in snap.counted if e.sonarr_id == payload["finale"]
        )
    if fires_complete:
        return (_event("season_complete", season, str(snap.expected), payload),)
    if new_finales:
        return (_event("finale_available", season, f"{payload['finale']}{occurrence}", payload),)
    if new_parts:
        part = min((p for p in season.parts if p.anilist_id in new_parts), key=lambda p: p.index)
        payload["part"] = part.index
        key = f"{part.anilist_id}{occurrence}"
        return (_event("part_complete", season, key, payload),)
    if new_ids:
        key = ",".join(str(i) for i in sorted(new_ids)) + occurrence
        return (_event("episodes_available", season, key, payload),)
    return ()


def _completed_parts(
    season: SeasonInput, snap: _Snapshot, new_ids: frozenset[int]
) -> frozenset[int]:
    """Split-cour parts completed by a file that arrived in this run: every episode
    listed and on disk, one of them new. Parts learned later (AniList) that were
    already complete are history, not news. The last part is left out: its
    completion is the season's own ``season_complete``."""
    done = set()
    for part in season.parts[:-1]:
        wanted = set(range(part.first, part.last + 1))
        in_part = [e for e in snap.counted if e.number in wanted]
        on_disk = {e.number for e in in_part if e.sonarr_id in snap.with_file}
        arrived = any(e.sonarr_id in new_ids for e in in_part)
        if on_disk == wanted and arrived:
            done.add(part.anilist_id)
    return frozenset(done)


def _announcement(season: SeasonInput, snap: _Snapshot) -> Event:
    dates = [e.air_date for e in snap.counted if e.air_date is not None]
    payload: dict[str, Any] = {
        "season": season.season_number,
        "expected": snap.expected,
        "first_air": _first_air(dates, season.anilist_start),
    }
    return _event("season_announced", season, "", payload)


def _first_air(dates: list[datetime], anilist_start: date | None) -> str | None:
    if dates:
        return min(dates).date().isoformat()
    return anilist_start.isoformat() if anilist_start else None


def _payload(snap: _Snapshot, new_ids: frozenset[int]) -> dict[str, Any]:
    numbers = {e.sonarr_id: e.number for e in snap.counted}
    ids = sorted(new_ids, key=lambda i: numbers[i])
    return {
        "episode_ids": ids,
        "episodes": [numbers[i] for i in ids],
        "have": len(snap.with_file),
        "expected": snap.expected,
    }


def _event(event_type: EventType, season: SeasonInput, key: str, payload: dict[str, Any]) -> Event:
    fp = fingerprint(event_type, season.instance_id, season.series_id, season.season_number, key)
    return Event(event_type, fp, {"season": season.season_number, **payload})


def _remember(
    memory: SeasonMemory,
    snap: _Snapshot,
    season: SeasonInput,
    new_finales: frozenset[int],
    policy: Policy,
) -> SeasonMemory:
    announced = memory.announced_ids | snap.with_file
    finales = memory.finale_ids | new_finales
    losses = memory.file_losses
    if policy.renotify_after_file_loss:
        losses += bool(memory.announced_ids - snap.with_file)
        announced = snap.with_file
        finales = finales & snap.with_file
    completed = memory.completed_count
    if snap.state == "complete" and _complete_is_due(memory, snap, policy):
        completed = snap.expected
    return SeasonMemory(
        state=snap.state,
        initialized=True,
        announced_ids=announced,
        finale_ids=finales,
        completed_count=completed,
        last_expected=snap.expected,
        stable_runs=snap.stable_runs,
        season_announced=memory.season_announced or _announce_is_due(memory, snap, season),
        file_losses=losses,
    )
