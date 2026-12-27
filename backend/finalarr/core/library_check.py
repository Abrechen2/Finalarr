"""Where one series in Sonarr, its files and its entry disagree. Pure: facts in, findings
out. A finding is a reason to look, never proof: re-cuts, other numbering and deliberately
unmonitored episodes are legitimate."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from statistics import median
from typing import Any, Literal

FindingType = Literal[
    "unknown_episode", "duplicate", "untracked", "unknown_folder", "suspect_series", "gap"
]
# Often intended, so shown apart and never reported to a channel.
HINT_TYPES: tuple[FindingType, ...] = ("gap",)

MIN_FILES_FOR_RUNTIME = 3
RUNTIME_LOW, RUNTIME_HIGH = 0.6, 1.5
# Folder names media servers treat as extras; Sonarr does not track what is inside.
EXTRAS = frozenset(
    {
        "behind the scenes",
        "deleted scenes",
        "extras",
        "featurettes",
        "interviews",
        "other",
        "sample",
        "samples",
        "scenes",
        "shorts",
        "trailers",
    }
)
_STOPWORDS = frozenset(
    {"the", "a", "an", "of", "and", "der", "die", "das", "und", "no", "to", "in"}
)
_CODE = re.compile(r"(?<![a-z0-9])s(\d{1,4})((?:[ ._-]*e\d{1,4})+)(?!\d)", re.IGNORECASE)
_NUMBER = re.compile(r"e(\d{1,4})", re.IGNORECASE)


@dataclass(frozen=True)
class TrackedFile:
    path: str
    season: int
    minutes: float | None = None


@dataclass(frozen=True)
class EpisodeFact:
    season: int
    number: int
    has_file: bool
    monitored: bool
    air_date: datetime | None


@dataclass(frozen=True)
class SeriesFacts:
    sonarr_id: int
    path: str
    titles: tuple[str, ...]
    monitored: bool
    monitored_seasons: frozenset[int]
    runtime: int | None
    disk: tuple[str, ...]
    tracked: tuple[TrackedFile, ...]
    episodes: tuple[EpisodeFact, ...]


@dataclass(frozen=True)
class Finding:
    """``items`` names what was found; an ignored finding returns when one is added."""

    type: FindingType
    key: str
    items: tuple[str, ...]
    season: int | None = None
    details: dict[str, Any] = field(default_factory=dict)


def check_series(facts: SeriesFacts, now: datetime) -> list[Finding]:
    return [*_untracked(facts), *_suspect(facts), *_gaps(facts, now)]


def episode_codes(name: str) -> list[tuple[int, int]]:
    """``Show - S01E02-E03 - x.mkv`` → [(1, 2), (1, 3)]"""
    match = _CODE.search(name)
    if match is None:
        return []
    return [(int(match[1]), int(n)) for n in _NUMBER.findall(match[2])]


def _relative(path: str, root: str) -> str:
    return path.removeprefix(root.rstrip("/\\")).lstrip("/\\")


def _name(path: str) -> str:
    return re.split(r"[/\\]", path)[-1]


def _untracked(facts: SeriesFacts) -> list[Finding]:
    known = {(e.season, e.number) for e in facts.episodes}
    filled = {(e.season, e.number) for e in facts.episodes if e.has_file}
    groups: dict[tuple[FindingType, int | None], list[str]] = {}
    for path in set(facts.disk) - {f.path for f in facts.tracked}:
        relative = _relative(path, facts.path)
        if any(part.lower() in EXTRAS for part in re.split(r"[/\\]", relative)[:-1]):
            continue
        codes = episode_codes(_name(path))
        kind: FindingType = "untracked"
        if codes and not known.issuperset(codes):
            kind = "unknown_episode"
        elif codes and filled.issuperset(codes):
            kind = "duplicate"
        groups.setdefault((kind, codes[0][0] if codes else None), []).append(relative)
    return [
        Finding(
            type=kind,
            key=f"{facts.sonarr_id}:{'' if season is None else season}",
            items=tuple(sorted(files)),
            season=season,
        )
        for (kind, season), files in sorted(groups.items(), key=lambda g: (g[0][0], g[0][1] or -1))
    ]


def _suspect(facts: SeriesFacts) -> list[Finding]:
    found = []
    minutes = [f.minutes for f in facts.tracked if f.season > 0 and f.minutes]
    if facts.runtime and len(minutes) >= MIN_FILES_FOR_RUNTIME:
        typical = median(minutes)
        if not RUNTIME_LOW <= typical / facts.runtime <= RUNTIME_HIGH:
            found.append(
                Finding(
                    "suspect_series",
                    f"{facts.sonarr_id}:runtime",
                    ("runtime",),
                    details={"minutes": round(typical), "expected": facts.runtime},
                )
            )
    names = (*facts.titles, _name(facts.path.rstrip("/\\")))
    foreign = [
        _relative(f.path, facts.path)
        for f in facts.tracked
        if (title := _file_title(_name(f.path))) and not _same_series(title, names)
    ]
    if foreign:
        found.append(Finding("suspect_series", f"{facts.sonarr_id}:title", tuple(sorted(foreign))))
    return found


def _file_title(name: str) -> str:
    match = _CODE.search(name)
    return name[: match.start()] if match else ""


def _words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", plain)


def _same_series(file_title: str, names: Iterable[str]) -> bool:
    """One shared word is enough; "InSpectre" also equals "In/Spectre"."""
    words = _words(file_title)
    wanted = set(words) - _STOPWORDS
    if not wanted:
        return True  # nothing comparable, e.g. a title in Japanese
    joined = "".join(words)
    for name in names:
        other = _words(name)
        compact = "".join(other)
        if wanted & set(other) or (compact and (compact in joined or joined in compact)):
            return True
    return False


def _gaps(facts: SeriesFacts, now: datetime) -> list[Finding]:
    if not facts.monitored:
        return []
    missing = sorted(
        (e.season, e.number)
        for e in facts.episodes
        if e.season > 0
        and e.season in facts.monitored_seasons
        and not e.monitored
        and not e.has_file
        and e.air_date is not None
        and e.air_date < now
    )
    if not missing:
        return []
    items = tuple(f"S{season:02d}E{number:02d}" for season, number in missing)
    return [Finding("gap", f"{facts.sonarr_id}:", items)]
