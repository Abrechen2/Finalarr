"""Pure rule for ``collection_complete``: every monitored movie of a Radarr collection is
released and on disk. Like seasons, the first look is a silent baseline, and the answer
must hold for ``STABLE_RUNS`` syncs in a row (Radarr may add a movie after the files)."""

from __future__ import annotations

from dataclasses import dataclass

STABLE_RUNS = 2
MIN_MOVIES = 2
RELEASED = "released"


@dataclass(frozen=True)
class CollectionMovie:
    monitored: bool
    has_file: bool
    status: str


@dataclass(frozen=True)
class CollectionMemory:
    initialized: bool = False
    # (movie count, files) of the last sync and how many syncs in a row it held.
    last_seen: tuple[int, int] | None = None
    stable_runs: int = 0
    # Movie count already reported (or present at the baseline); a larger one is news.
    completed_count: int | None = None


@dataclass(frozen=True)
class CollectionResult:
    memory: CollectionMemory
    fire: bool
    count: int
    have: int
    complete: bool


def evaluate_collection(
    movies: list[CollectionMovie], memory: CollectionMemory
) -> CollectionResult:
    counted = [movie for movie in movies if movie.monitored]
    have = sum(movie.has_file for movie in counted)
    seen = (len(counted), have)
    stable_runs = memory.stable_runs + 1 if seen == memory.last_seen else 1
    complete = (
        len(counted) >= MIN_MOVIES
        and have == len(counted)
        and all(movie.status == RELEASED for movie in counted)
    )
    due = memory.completed_count is None or len(counted) > memory.completed_count
    fire = memory.initialized and complete and stable_runs >= STABLE_RUNS and due
    completed = memory.completed_count
    if complete and (fire or not memory.initialized):
        completed = len(counted)
    return CollectionResult(
        CollectionMemory(True, seen, stable_runs, completed), fire, len(counted), have, complete
    )
