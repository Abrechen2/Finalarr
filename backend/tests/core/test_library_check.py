from datetime import UTC, datetime

import pytest

from finalarr.core.library_check import (
    EpisodeFact,
    SeriesFacts,
    TrackedFile,
    check_series,
    episode_codes,
)

NOW = datetime(2026, 12, 27, tzinfo=UTC)
AIRED = datetime(2026, 1, 1, tzinfo=UTC)


def facts(**changes):
    base = {
        "sonarr_id": 7,
        "path": "/tv/Slime (2018)",
        "titles": ("Slime",),
        "monitored": True,
        "monitored_seasons": frozenset({1}),
        "runtime": 24,
        "disk": (),
        "tracked": (),
        "episodes": (
            EpisodeFact(1, 1, True, True, AIRED),
            EpisodeFact(1, 2, False, True, AIRED),
        ),
    }
    return SeriesFacts(**{**base, **changes})


def found(**changes):
    return [(f.type, f.season, f.items) for f in check_series(facts(**changes), NOW)]


@pytest.mark.parametrize(
    ("name", "codes"),
    [
        ("Show - S01E02 - Title.mkv", [(1, 2)]),
        ("show.s01e02e03.mkv", [(1, 2), (1, 3)]),
        ("Show - S01E02-E03.mkv", [(1, 2), (1, 3)]),
        ("Show - 012.mkv", []),
        ("Dates01e02.mkv", []),
    ],
)
def test_episode_codes(name, codes):
    assert episode_codes(name) == codes


def test_untracked_files_are_sorted_by_what_is_wrong_and_grouped_by_season():
    root = "/tv/Slime (2018)/"
    disk = [
        "Slime - S01E01.mkv",
        "Slime - S01E01 [720p].mkv",
        "Slime - S01E02.mkv",
        "S27/Slime - S27E02.mkv",
        "S27/Slime - S27E01.mkv",
        "bonus.mkv",
        "Featurettes/Slime - S09E01.mkv",
    ]
    assert found(disk=tuple(root + d for d in disk), tracked=(TrackedFile(root + disk[0], 1),)) == [
        ("duplicate", 1, ("Slime - S01E01 [720p].mkv",)),
        ("unknown_episode", 27, ("S27/Slime - S27E01.mkv", "S27/Slime - S27E02.mkv")),
        ("untracked", None, ("bonus.mkv",)),
        ("untracked", 1, ("Slime - S01E02.mkv",)),
    ]


def tracked(*minutes, season=1, title="Slime"):
    return tuple(
        TrackedFile(f"/tv/Slime (2018)/{title} - S01E{n:02d}.mkv", season, m)
        for n, m in enumerate(minutes, 1)
    )


def test_runtime_far_from_the_series():
    [finding] = check_series(facts(runtime=65, tracked=tracked(24, 24, 25)), NOW)
    assert (finding.type, finding.details) == ("suspect_series", {"minutes": 24, "expected": 65})
    assert found(runtime=65, tracked=tracked(24, 24)) == []  # too few files
    assert found(runtime=65, tracked=tracked(24, 24, 24, season=0)) == []  # specials
    assert found(runtime=None, tracked=tracked(24, 24, 24)) == []
    assert found(runtime=24, tracked=tracked(24, 48, 25)) == []  # one double episode


@pytest.mark.parametrize(
    ("title", "titles", "suspect"),
    [
        ("Rurouni Kenshin", ("Tearmoon Empire",), True),
        ("InSpectre", ("In/Spectre",), False),
        ("Kyokou Suiri", ("In/Spectre", "Kyokou Suiri"), False),
        ("転スラ", ("Tearmoon Empire",), False),
    ],
)
def test_file_title_of_another_series(title, titles, suspect):
    changes = {"path": "/tv/x9", "titles": titles, "runtime": None}
    file = TrackedFile(f"/tv/x9/{title} - S01E01.mkv", 1)
    result = found(**changes, tracked=(file,))
    assert [r[0] for r in result] == (["suspect_series"] if suspect else [])


def test_gap_needs_an_aired_unmonitored_episode_in_a_monitored_season():
    episodes = (
        EpisodeFact(1, 3, False, False, AIRED),
        EpisodeFact(1, 4, True, False, AIRED),
        EpisodeFact(1, 5, False, False, datetime(2027, 1, 1, tzinfo=UTC)),
        EpisodeFact(1, 6, False, False, None),
        EpisodeFact(2, 1, False, False, AIRED),
        EpisodeFact(0, 1, False, False, AIRED),
    )
    assert found(episodes=episodes) == [("gap", None, ("S01E03",))]
    assert found(episodes=episodes, monitored=False) == []
