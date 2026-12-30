from finalarr.core.collections import CollectionMemory, CollectionMovie, evaluate_collection


def movie(has_file=True, monitored=True, status="released"):
    return CollectionMovie(monitored, has_file, status)


def run(movies, memory):
    return evaluate_collection(movies, memory)


def test_first_look_is_a_silent_baseline_even_when_complete():
    result = run([movie(), movie()], CollectionMemory())
    assert not result.fire and result.complete
    assert result.memory.completed_count == 2


def test_fires_once_after_two_stable_syncs_when_it_completes_later():
    memory = run([movie(), movie(has_file=False)], CollectionMemory()).memory
    first = run([movie(), movie()], memory)
    assert not first.fire
    second = run([movie(), movie()], first.memory)
    assert second.fire and (second.count, second.have) == (2, 2)
    assert not run([movie(), movie()], second.memory).fire


def test_unreleased_or_single_movie_is_not_complete():
    assert not run([movie(), movie(status="inCinemas")], CollectionMemory()).complete
    assert not run([movie()], CollectionMemory()).complete


def test_unmonitored_movies_are_left_out():
    result = run([movie(), movie(), movie(has_file=False, monitored=False)], CollectionMemory())
    assert result.complete and result.count == 2


def test_a_new_movie_makes_the_collection_news_again():
    done = run([movie(), movie()], CollectionMemory()).memory
    grown = run([movie(), movie(), movie(has_file=False)], done)
    assert not grown.complete
    memory = grown.memory
    for _ in range(2):
        result = run([movie(), movie(), movie()], memory)
        memory = result.memory
    assert result.fire and result.count == 3
