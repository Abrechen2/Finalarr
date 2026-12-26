from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from finalarr.db.models import EVENT_TYPES
from finalarr.notify.digest import SECTIONS, DigestItem, build_digest, next_digest

BERLIN = ZoneInfo("Europe/Berlin")


def item(n, kind="season_complete", season_id=None, link=None, **payload):
    base = {"title": f"Show {n}", "season": 1, "have": 12, "expected": 12}
    return DigestItem((n,), kind, {**base, **payload}, season_id, link)


@pytest.mark.parametrize(
    ("digest", "after", "expected"),
    [
        ("18:00", (2026, 12, 26, 16, 59, 59), (2026, 12, 26, 17)),  # 17:59:59 in Berlin
        ("18:00", (2026, 12, 26, 17, 0, 0), (2026, 12, 27, 17)),  # at the slot: next day
        ("18:00", (2026, 3, 28, 18, 0, 0), (2026, 3, 29, 16)),  # clocks go forward overnight
        ("hourly", (2026, 12, 26, 16, 5, 0), (2026, 12, 26, 17)),
        ("hourly", (2026, 12, 26, 16, 0, 0), (2026, 12, 26, 17)),
    ],
)
def test_next_digest(digest, after, expected):
    assert next_digest(digest, datetime(*after, tzinfo=UTC), BERLIN) == datetime(
        *expected, tzinfo=UTC
    )


def test_next_digest_refuses_nonsense():
    with pytest.raises(ValueError, match="HH:MM"):
        next_digest("24:00", datetime(2026, 1, 1, tzinfo=UTC), UTC)


def test_every_event_type_has_exactly_one_section():
    listed = [kind for _, kinds in SECTIONS for kind in kinds]
    assert sorted(listed) == sorted(EVENT_TYPES)


def test_groups_with_the_complete_series_first():
    items = [
        item(1, "episodes_available", episodes=[4], have=4),
        item(2),
        item(3, link="https://f/series/3", sonarr_url="http://sonarr/x"),
        item(4, "news_mention", headline="Neu", link="https://f/4", evidence="Zitat"),
    ]
    [message] = build_digest(items, "de", 3500)
    assert message.body == (
        "✅ <b>Komplett (2)</b>\n"
        "• <b>Show 2</b> Staffel 1 komplett (12/12)\n"
        '• <b>Show 3</b> Staffel 1 komplett (12/12) · <a href="https://f/series/3">Finalarr</a>\n'
        "\n"
        "📺 <b>Neue Folgen (1)</b>\n"
        "• <b>Show 1</b> S01 E04 verfügbar (4/12)\n"
        "\n"
        "📰 <b>News (1)</b>\n"
        '• <b>Show 4</b> in den News: Neu · <a href="https://f/4">Finalarr</a>'
    )
    assert sorted(message.delivery_ids) == [1, 2, 3, 4]
    assert "Complete (2)" in build_digest(items, "en", 3500)[0].body


def test_episodes_of_one_season_share_a_line():
    items = [
        item(1, "episodes_available", season_id=7, episodes=[4], have=4),
        item(2, "episodes_available", season_id=8, episodes=[1], have=1),
        item(3, "episodes_available", season_id=7, episodes=[5], have=5),
    ]
    [message] = build_digest(items, "de", 3500)
    assert "E04–E05 verfügbar (5/12)" in message.body
    assert "Neue Folgen (2)" in message.body
    assert sorted(message.delivery_ids) == [1, 2, 3]


def test_a_complete_season_covers_its_episodes_and_finale():
    items = [
        item(1, "episodes_available", season_id=7, episodes=[11]),
        item(2, "finale_available", season_id=7, finale_number=12),
        item(3, season_id=7),
        item(4, "finale_available", season_id=8, finale_number=12),
    ]
    [message] = build_digest(items, "de", 3500)
    assert "Neue Folgen" not in message.body
    assert "Finale (1)" in message.body
    assert sorted(message.delivery_ids) == [1, 2, 3, 4]  # covered ones are settled too


def test_long_digests_are_split_between_lines():
    messages = build_digest([item(n) for n in range(100)], "de", 800)
    assert len(messages) > 1
    assert all(len(m.body) <= 800 for m in messages)
    assert all(m.body.startswith("✅ <b>Komplett (100)</b>\n• ") for m in messages)
    assert [i for m in messages for i in m.delivery_ids] == list(range(100))
