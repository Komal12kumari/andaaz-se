"""The Andaaz Engine: finding vague moments, framing them, and what is allowed out the other end."""

import pytest

from app.ai.andaaz import MomentEvidence, build_interpretations, shared_text, window_for
from app.ai.phrases import Moment, detect
from app.ai.schemas import VisualReading, WordsReading
from app.media.alignment import Transcript, Utterance, Word
from app.models.recipe import Confidence, Cook, Ingredient, MomentKind, Recipe, Spoken, Step


def heard(*sentences: str, gap: float = 3.0) -> tuple[Transcript, list[Utterance]]:
    """Each sentence's words are half a second long; sentences start `gap` seconds apart from the previous end."""
    words, utterances, t = [], [], 1.0
    for n, sentence in enumerate(sentences, start=1):
        start = t
        for token in sentence.split():
            words.append(Word(text=token, start_s=t, end_s=t + 0.4))
            t += 0.5
        utterances.append(Utterance(id=f"u{n:03d}", text=sentence, start_s=start, end_s=t - 0.1,
                                    window_start_s=start, window_end_s=t, anchors=[], frame_times=[]))
        t += gap
    return Transcript(words=words), utterances


def found(*sentences: str):
    return [(m.phrase, m.kind.value) for m in detect(*heard(*sentences))]


@pytest.mark.parametrize("sentence,phrase,kind", [
    ("Ab thoda sa ghee daal do", "thoda sa", "quantity"),
    ("अब थोड़ा सा घी डाल दो।", "थोड़ा सा", "quantity"),
    ("अब थोडा सा घी डाल दो", "थोडा सा", "quantity"),  # no nukta, as ASR often writes it
    ("Cheeni bas itni hi", "itni", "quantity"),
    ("चीनी बस इतनी ही।", "इतनी", "quantity"),
    ("Andaaz se doodh daalo", "Andaaz se", "quantity"),
    ("अंदाज से दूध डालो", "अंदाज से", "quantity"),
    ("Ek mutthi kaju daal do", "Ek mutthi", "quantity"),
    ("एक मुट्ठी काजू", "एक मुट्ठी", "quantity"),
    ("namak swad anusar", "swad anusar", "quantity"),
    ("add a little water", "a little", "quantity"),
    ("Jab gajar ka rang aisa ho jaye tab doodh daalna", "aisa ho jaye", "cue"),
    ("जब रंग ऐसा हो जाए तब दूध डालना", "ऐसा हो जाए", "cue"),
    ("जब ऐसा हो जाएँ", "जब ऐसा", "cue"),
    ("cook until it looks like this", "looks like this", "cue"),
])
def test_phrases_are_found_in_both_scripts(sentence, phrase, kind):
    assert found(sentence) == [(phrase, kind)]


@pytest.mark.parametrize("sentence", [
    "दो चम्मच घी डालो।", "add 12 cups of water", "gas band kar do", "stir it well", "", "itnaa_random aisaa",
])
def test_ordinary_speech_has_no_moments(sentence):
    assert found(sentence) == []


def test_several_moments_keep_their_order_and_their_own_times():
    moments = detect(*heard("thoda sa ghee daalo", "phir ek mutthi kaju", "jab aisa ho jaye tab band karo"))
    assert [m.id for m in moments] == ["m01", "m02", "m03"]
    assert [m.utterance_id for m in moments] == ["u001", "u002", "u003"]
    assert moments[0].start_s == 1.0
    assert moments[0].start_s < moments[1].start_s < moments[2].start_s


def test_two_phrases_in_one_sentence_are_two_moments():
    assert found("thoda sa namak aur ek chutki haldi") == [("thoda sa", "quantity"), ("ek chutki", "quantity")]


def test_a_phrase_does_not_straddle_two_sentences():
    assert found("bas ek", "mutthi mein pakdo") == []


def test_a_long_video_is_capped_and_sampled_across_its_length():
    moments = detect(*heard(*["itna daalo"] * 40), limit=12)
    assert len(moments) == 12
    assert moments[0].utterance_id < "u005" and moments[-1].utterance_id > "u036"


# Frames


def moment(start=10.0, end=10.8, kind=MomentKind.QUANTITY, id="m01"):
    return Moment(id=id, utterance_id="u001", kind=kind, phrase="thoda sa", start_s=start, end_s=end)


def test_frames_bracket_the_phrase():
    window = window_for(moment(), [0.0], 60.0)
    before, said, after = window.frame_times
    assert before == pytest.approx(8.0)
    assert 10.0 <= said <= 10.8
    assert after == pytest.approx(13.3)


def test_frames_do_not_cross_a_scene_cut():
    window = window_for(moment(), [0.0, 9.2, 11.5], 60.0)
    assert all(9.2 <= t < 11.5 for t in window.frame_times)


@pytest.mark.parametrize("start,end,duration", [(0.0, 0.5, 60.0), (59.8, 60.0, 60.0), (0.0, 0.05, 0.3)])
def test_frames_stay_inside_the_video(start, end, duration):
    window = window_for(moment(start, end), [0.0], duration)
    assert window.start_s < window.end_s
    assert all(0 <= t <= duration for t in window.frame_times)


def test_the_shared_text_is_only_words():
    _, utterances = heard("pehle pan garam karo", "thoda sa ghee daalo", "phir chalao")
    m = moment().model_copy(update={"utterance_id": "u002"})
    text = shared_text([m], utterances, ["Ghee"])
    assert "pehle pan garam karo" in text and "thoda sa ghee daalo" in text and "phir chalao" in text
    assert "frame" not in text.lower() and "seen" not in text.lower()


# What reaches the recipe


SAID = "अब थोड़ा सा घी डाल दो।"
UTTERANCES = [Utterance(id="u001", text=SAID, start_s=10, end_s=13, window_start_s=9, window_end_s=15, anchors=[], frame_times=[])]
RECIPE = Recipe(
    id="abc", title="Halwa", is_demo=False, cook=Cook(name="Savitri", relation="Dadi"), cuisine="", language="", art="draft",
    summary="", ingredients=[Ingredient(name="Ghee", quantity=None, source="unknown", requires_confirmation=True)],
    steps=[Step(order=1, instruction="Add ghee.", start_s=10, end_s=13, spoken=Spoken(hinglish="", hindi=SAID, english=""))],
    interpretations=[],
)


def interpret(kind=MomentKind.QUANTITY, frames=("a00080", "a00104", "a00133"), words=None, start=10.0, **visual):
    m = moment(start, start + 0.8, kind)
    evidence = [MomentEvidence(moment=m, window=window_for(m, [0.0], 60.0), frame_ids=list(frames))]
    reading = {"moment_id": "m01", "ingredient": "Ghee", "seen": ["A small steel spoon holds ghee."], "frames_used": [1, 2],
               "answer": "One heaped scoop from a small steel spoon", "understanding": "The phrase refers to the scoop.",
               "question": "Is that the usual spoon?", "confidence": "high", **visual}
    words = words or WordsReading(moment_id="m01", ingredient="Ghee", translation_en="Now add a little ghee.",
                                  understanding="Some ghee is added. The amount isn’t given.")
    [result] = build_interpretations(evidence, [words], [VisualReading(**reading)], RECIPE, UTTERANCES)
    return result


def test_both_readings_reach_the_recipe():
    result = interpret()
    assert result.transcript_only.understanding == "Some ghee is added. The amount isn’t given."
    assert result.estimated_quantity == "One heaped scoop from a small steel spoon"
    assert result.evidence == ["A small steel spoon holds ghee."]
    assert result.original_instruction == SAID
    assert result.ingredient_names == ["Ghee"]
    assert (result.step_order, result.confidence, result.measurement_withheld) == (1, Confidence.HIGH, False)


@pytest.mark.parametrize("answer", ["about 2 teaspoons", "30 ml", "roughly half a cup", "50 grams", "1-2 tbsp", "do minute"])
def test_an_answer_with_an_invented_measurement_is_not_shown(answer):
    result = interpret(answer=answer)
    assert result.estimated_quantity is None
    assert result.confidence is Confidence.LOW
    assert result.measurement_withheld


def test_invented_amounts_in_the_explanation_are_redacted():
    result = interpret(understanding="It looks like about 2 teaspoons.")
    assert result.reasoning_summary == "It looks like about [amount not stated]."
    assert result.measurement_withheld


def test_invented_amounts_in_what_was_seen_are_redacted():
    assert interpret(seen=["Roughly 15 ml of ghee goes in."]).evidence == ["Roughly [amount not stated] of ghee goes in."]


def test_a_question_that_would_plant_a_number_is_replaced():
    result = interpret(question="Is it about 2 tablespoons?")
    assert result.question == "How much does your family use here?"
    assert result.measurement_withheld


def test_invented_amounts_in_the_words_only_reading_are_redacted():
    words = WordsReading(moment_id="m01", translation_en="Add 1 tsp ghee.", understanding="Usually this means 3 spoons.")
    result = interpret(words=words)
    assert result.translation_en == "Add [amount not stated] ghee."
    assert result.transcript_only.understanding == "Usually this means [amount not stated]."


def test_counting_ladles_on_screen_is_allowed():
    assert interpret(answer="Three ladles", seen=["Three ladles go in."]).estimated_quantity == "Three ladles"


@pytest.mark.parametrize("change", [{"frames_used": []}, {"frames_used": [7]}, {"seen": []}])
def test_an_answer_that_points_at_nothing_is_dropped(change):
    result = interpret(**change)
    assert (result.estimated_quantity, result.confidence) == (None, Confidence.LOW)


def test_one_frame_is_not_enough_for_high_confidence():
    assert interpret(frames_used=[2]).confidence is Confidence.MEDIUM


def test_no_frames_means_nothing_is_read_from_the_video_whatever_the_model_says():
    result = interpret(frames=())
    assert result.estimated_quantity is None and result.evidence == []
    assert result.reasoning_summary.startswith("No frames could be taken")


def test_a_cue_is_never_linked_to_an_ingredient_quantity():
    result = interpret(kind=MomentKind.CUE, answer="Until the ghee turns clear")
    assert result.ingredient_names == []
    assert result.ingredient == "thoda sa"


def test_an_ingredient_that_isnt_in_the_recipe_is_not_linked():
    words = WordsReading(moment_id="m01", ingredient="Gold leaf", translation_en="", understanding="x")
    assert interpret(words=words, ingredient="Saffron").ingredient_names == []


def test_a_moment_no_step_covers_has_no_step():
    assert interpret(start=40.0).step_order is None


def test_a_reading_for_a_moment_that_does_not_exist_is_ignored():
    result = interpret(moment_id="m99")
    assert result.estimated_quantity is None
    assert result.reasoning_summary == "The video didn’t give a usable reading of this moment."


def test_confirmation_is_always_required():
    assert interpret().requires_confirmation
