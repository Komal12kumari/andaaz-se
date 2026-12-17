import pytest

from app.media.alignment import MAX_FRAMES_PER_UTTERANCE, Transcript, Word, align


def say(*words: tuple[str, float, float]) -> Transcript:
    return Transcript(words=[Word(text=t, start_s=a, end_s=b) for t, a, b in words])


def test_a_pause_separates_utterances():
    result = align(say(("ghee", 2, 2.4), ("daalo", 2.5, 3), ("gajar", 6, 6.5), ("daalo", 6.6, 7)), [], 20)
    assert [u.text for u in result] == ["ghee daalo", "gajar daalo"]
    assert [u.id for u in result] == ["u001", "u002"]


@pytest.mark.parametrize("mark", [".", "?", "।"])
def test_sentence_punctuation_separates_utterances(mark):
    result = align(say((f"daalo{mark}", 2, 3), ("phir", 3.1, 3.5)), [], 20)
    assert len(result) == 2


def test_nonstop_talking_is_broken_up():
    words = [(f"w{i}", i * 0.5, i * 0.5 + 0.4) for i in range(80)]
    result = align(say(*words), [], 60)
    assert len(result) >= 3
    assert all(u.end_s - u.start_s <= 12 for u in result)


def test_window_reaches_further_after_speech_than_before_it():
    [u] = align(say(("ghee", 10, 10.5), ("daalo", 10.6, 11)), [], 60)
    assert (u.window_start_s, u.window_end_s) == (9, 13.5)


def test_window_stays_inside_the_video():
    [u] = align(say(("bas", 0.2, 0.6)), [], 1.5)
    assert u.window_start_s == 0
    assert u.window_end_s == 1.5


def test_window_does_not_swallow_the_next_utterance():
    first, second = align(say(("ghee.", 10, 11), ("gajar", 11.2, 12)), [], 60)
    assert first.window_end_s == pytest.approx(11.7)
    assert second.window_start_s == 11


def test_a_cut_after_speech_ends_the_evidence():
    [u] = align(say(("ghee", 10, 11)), [12.0], 60)
    assert u.window_end_s == pytest.approx(11.9)
    assert all(t < 12 for t in u.frame_times)


def test_a_cut_before_speech_starts_the_evidence():
    [u] = align(say(("ghee", 10, 11)), [9.6], 60)
    assert u.window_start_s == 9.6
    assert all(t >= 9.6 for t in u.frame_times)


def test_a_cut_during_speech_does_not_truncate_the_words():
    [u] = align(say(("ghee", 10, 11), ("daalo", 11.2, 12.5)), [11.1], 60)
    assert u.window_start_s <= 10 and u.window_end_s >= 12.5


@pytest.mark.parametrize("word", ["itna", "इतना", "aisa", "ऐसे", "This", "dekho,"])
def test_pointing_words_become_anchors(word):
    [u] = align(say(("ghee", 10, 10.5), (word, 10.6, 11.0), ("daalo", 11.1, 11.5)), [], 60)
    assert u.anchors == [10.8]


def test_a_frame_is_taken_at_the_instant_of_a_pointing_word():
    [u] = align(say(("bas", 20.0, 20.4), ("thoda", 20.5, 21), ("sa", 21.1, 21.3), ("ghee", 21.4, 26)), [], 60)
    assert 20.2 in u.frame_times  # the word itself
    assert 20.8 in u.frame_times  # and just after it


def test_ordinary_words_are_not_anchors():
    [u] = align(say(("pyaaz", 10, 10.5), ("kaato", 10.6, 11)), [], 60)
    assert u.anchors == []


def test_frames_are_capped_spaced_and_sorted():
    words = [("aise", 10 + i, 10.4 + i) for i in range(10)]
    [u] = align(say(*words), [], 60)
    assert len(u.frame_times) <= MAX_FRAMES_PER_UTTERANCE
    assert u.frame_times == sorted(u.frame_times)
    assert all(b - a >= 0.29 for a, b in zip(u.frame_times, u.frame_times[1:]))


def test_every_frame_lies_inside_its_window():
    words = [("itna", i * 3.0, i * 3.0 + 1.2) for i in range(12)]
    for u in align(say(*words), [5, 17.3, 22], 36):
        assert all(u.window_start_s - 0.05 <= t <= u.window_end_s + 0.05 for t in u.frame_times)


def test_words_out_of_order_are_sorted():
    [u] = align(say(("daalo", 2.5, 3), ("ghee", 2, 2.4)), [], 20)
    assert u.text == "ghee daalo"


def test_words_beyond_the_video_are_dropped():
    assert align(say(("ghost", 40, 41)), [], 10) == []


def test_silence():
    assert align(say(), [3, 6], 10) == []
