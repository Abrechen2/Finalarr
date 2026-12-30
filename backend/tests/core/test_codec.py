from finalarr.core.codec import dump_memory, load_memory
from finalarr.core.model import SeasonMemory


def test_round_trip():
    memory = SeasonMemory("aired", True, frozenset({3, 1}), frozenset({3}), 12, 12, 4, True, 2)
    assert load_memory(dump_memory(memory)) == memory


def test_empty_is_initial():
    assert load_memory(None) == SeasonMemory.initial()


def test_round_trip_with_batch_state():
    from datetime import UTC, datetime

    memory = SeasonMemory(
        "airing", True, frozenset({1}), frozenset(), None, 6, 2, True,
        last_growth=datetime(2026, 2, 2, tzinfo=UTC), batch_have=3,
    )  # fmt: skip
    assert load_memory(dump_memory(memory)) == memory
    assert (
        load_memory(
            '{"state":"aired","initialized":true,"announced_ids":[],"finale_ids":[],'
            '"completed_count":null,"last_expected":null,"stable_runs":1,'
            '"season_announced":false}'
        ).last_growth
        is None
    )
