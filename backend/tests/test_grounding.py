"""What survives between the model's draft and the saved recipe."""

from datetime import UTC, datetime

import pytest

from app.ai.errors import AiError
from app.ai.grounding import build_recipe, contains
from app.ai.schemas import DraftIngredient, DraftRecipe, DraftStep, Observation
from app.media.alignment import Utterance
from app.models.api import RecipeOut
from app.models.recipe import Cook, QuantitySource


def utterance(n: int, text: str, start: float, end: float) -> Utterance:
    return Utterance(id=f"u{n:03d}", text=text, start_s=start, end_s=end,
                     window_start_s=max(0, start - 1), window_end_s=end + 2, anchors=[], frame_times=[])


SPEECH = [
    utterance(1, "दो चम्मच घी डालो।", 2.0, 4.5),
    utterance(2, "अब थोड़ी सी चीनी डालो", 8.0, 10.0),
    utterance(3, "दस मिनट पकाओ", 14.0, 16.0),
    utterance(4, "add 12 cups of water", 20.0, 22.0),
]
SEEN = [
    Observation(utterance_id="u001", visible="A steel spoon tips ghee into a kadhai."),
    Observation(utterance_id="u002", visible="A packet marked 500 g is held over the pan."),
    Observation(utterance_id="u003", visible=None),
]
EXISTING = RecipeOut(
    id="abc123", status="draft", title="Nani ki kheer", is_demo=False, cook=Cook(name="Kamla", relation="Nani"),
    cuisine="North Indian", language="Hinglish", art="draft", summary="", ingredients=[], steps=[], interpretations=[],
    favorite=False, decisions={}, checked=[], has_video=True, created_at=datetime.now(UTC), deleted_at=None,
)


def ingredient(source="unknown", quote=None, ids=("u001",), name="Ghee"):
    return DraftIngredient(name=name, utterance_ids=list(ids), quantity_source=source, quantity_quote=quote)


def step(ids=("u001",), **fields):
    return DraftStep(instruction="Add the ghee.", utterance_ids=list(ids), hinglish="do chammach ghee daalo",
                     english="Add two spoons of ghee.", **fields)


def build(ingredients=None, steps=None, **fields):
    draft = DraftRecipe(is_cooking=True, summary="Kheer.", ingredients=ingredients or [ingredient()],
                        steps=steps or [step()], **fields)
    return build_recipe(EXISTING, draft, SPEECH, SEEN)


def only(**kwargs):
    [result] = build(ingredients=[ingredient(**kwargs)]).ingredients
    return result


def test_a_quantity_that_was_said_is_kept_as_spoken():
    result = only(source="spoken", quote="दो चम्मच")
    assert (result.quantity, result.source, result.requires_confirmation) == ("दो चम्मच", QuantitySource.SPOKEN, False)


def test_an_invented_quantity_is_removed():
    result = only(source="spoken", quote="30 ml")
    assert (result.quantity, result.source) == (None, QuantitySource.UNKNOWN)


def test_a_converted_quantity_is_removed():
    assert only(source="spoken", quote="2 tablespoons").quantity is None


def test_a_quantity_from_a_moment_that_was_not_cited_is_removed():
    assert only(source="spoken", quote="दो चम्मच", ids=("u002",)).quantity is None


def test_a_label_on_a_packet_is_not_how_much_was_used():
    result = only(source="observed", quote="500 g", ids=("u002",), name="Sugar")
    assert (result.quantity, result.source) == (None, QuantitySource.UNKNOWN)


def test_a_count_visible_in_a_cited_observation_is_observed_and_unconfirmed():
    seen = [Observation(utterance_id="u002", visible="Three ladles of sugar go into the pan.")]
    draft = DraftRecipe(is_cooking=True, summary="Kheer.", steps=[step()],
                        ingredients=[ingredient(source="observed", quote="Three ladles", ids=("u002",), name="Sugar")])
    [result] = build_recipe(EXISTING, draft, SPEECH, seen).ingredients
    assert (result.quantity, result.source, result.requires_confirmation) == ("Three ladles", QuantitySource.OBSERVED, True)


def test_speech_cannot_be_passed_off_as_an_observation():
    assert only(source="observed", quote="दो चम्मच").quantity is None


def test_a_quote_without_a_source_is_dropped():
    assert only(source="unknown", quote="दो चम्मच").quantity is None


@pytest.mark.parametrize("evidence,quote,expected", [
    ("add 12 cups of water", "2 cups", False),
    ("add 12 cups of water", "12 cups", True),
    ("add 12 Cups, of water", "12 cups of", True),
    ("दो चम्मच घी", "दो चम्मच", True),
    ("दो चम्मच घी", "दो च", False),
    ("anything", "", False),
    ("anything", "...", False),
])
def test_quotes_match_whole_words(evidence, quote, expected):
    assert contains(evidence, quote) is expected


def test_timestamps_come_from_the_transcript():
    [result] = build(steps=[step(ids=("u002", "u001"))]).steps
    assert (result.start_s, result.end_s) == (2.0, 10.0)


def test_devanagari_speech_is_copied_verbatim_and_the_model_supplies_only_the_romanisation():
    [result] = build().steps
    assert result.spoken.hindi == "दो चम्मच घी डालो।"
    assert result.spoken.hinglish == "do chammach ghee daalo"


def test_latin_speech_is_copied_verbatim_over_whatever_the_model_wrote():
    [result] = build(steps=[step(ids=("u004",))]).steps
    assert result.spoken.hinglish == "add 12 cups of water"
    assert result.spoken.hindi == ""


def test_observed_text_comes_from_the_vision_pass():
    [result] = build().steps
    assert result.observed == "A steel spoon tips ghee into a kadhai."


def test_no_observation_means_no_observed_text():
    [result] = build(steps=[step(ids=("u003",))]).steps
    assert result.observed is None


def test_a_timer_that_was_said_is_kept():
    [result] = build(steps=[step(ids=("u003",), timer_quote="दस मिनट", timer_minutes=10)]).steps
    assert result.timer_minutes == 10


@pytest.mark.parametrize("quote", [None, "20 minutes"])
def test_a_timer_that_was_not_said_is_removed(quote):
    [result] = build(steps=[step(ids=("u003",), timer_quote=quote, timer_minutes=20)]).steps
    assert result.timer_minutes is None


# Invented measurements can arrive in any text the model writes, not just the quantity field.


def written(**fields):
    draft = DraftStep(utterance_ids=["u001"], **{"instruction": "Add the ghee.", "hinglish": "ghee daalo", "english": "Add ghee.", **fields})
    [result] = build(steps=[draft]).steps
    return result


def test_an_invented_amount_and_time_in_the_instruction_are_redacted():
    result = written(instruction="Add 30 ml of ghee and fry for 12 minutes.")
    assert result.instruction == "Add [amount not stated] of ghee and fry for [time not stated]."


def test_an_amount_converted_in_the_translation_is_redacted():
    assert written(english="Add 2 tablespoons of ghee.").spoken.english == "Add [amount not stated] of ghee."


def test_an_amount_invented_in_the_romanisation_is_redacted():
    assert written(hinglish="teen chammach ghee daalo").spoken.hinglish == "[amount not stated] ghee daalo"


def test_what_was_said_survives_in_every_field():
    result = written(instruction="Add two spoons of ghee.", hinglish="do chammach ghee daalo", english="Add 2 spoons of ghee.")
    assert (result.instruction, result.spoken.hinglish, result.spoken.english) == (
        "Add two spoons of ghee.", "do chammach ghee daalo", "Add 2 spoons of ghee.")


@pytest.mark.parametrize("field,value", [
    ("checkpoint", "Done after 8 minutes"), ("tip", "Use 250 g of ghee"), ("inferred", "Probably about 180°C"),
])
def test_an_optional_note_built_on_an_invented_measurement_is_dropped(field, value):
    assert getattr(written(**{field: value}), field) is None


def test_an_invented_amount_in_the_summary_is_redacted():
    draft = DraftRecipe(is_cooking=True, summary="Kheer made with 2 litres of milk.", ingredients=[ingredient()], steps=[step()])
    assert build_recipe(EXISTING, draft, SPEECH, SEEN).summary == "Kheer made with [amount not stated] of milk."


def test_an_invented_amount_in_an_ingredient_name_is_redacted():
    assert only(name="250 g ghee").name == "[amount not stated] ghee"


def test_a_measurement_the_vision_pass_guessed_is_redacted():
    guessed = [Observation(utterance_id="u001", visible="About 2 teaspoons of ghee go into a kadhai.")]
    draft = DraftRecipe(is_cooking=True, summary="Kheer.", ingredients=[ingredient()], steps=[step()])
    [result] = build_recipe(EXISTING, draft, SPEECH, guessed).steps
    assert result.observed == "About [amount not stated] of ghee go into a kadhai."


def test_steps_are_ordered_by_when_they_happen():
    recipe = build(steps=[step(ids=("u003",)), step(ids=("u001",)), step(ids=("u002",))])
    assert [(s.order, s.start_s) for s in recipe.steps] == [(1, 2.0), (2, 8.0), (3, 14.0)]


def test_steps_citing_nothing_real_are_dropped():
    assert len(build(steps=[step(), step(ids=("u999",))]).steps) == 1


def test_ingredients_citing_nothing_real_are_dropped():
    recipe = build(ingredients=[ingredient(), ingredient(name="Saffron", ids=("u999",))])
    assert [i.name for i in recipe.ingredients] == ["Ghee"]


def test_duplicate_ingredients_are_merged():
    recipe = build(ingredients=[ingredient(), ingredient(name="ghee")])
    assert len(recipe.ingredients) == 1


def test_family_supplied_fields_are_not_the_models_to_change():
    recipe = build()
    assert (recipe.id, recipe.title, recipe.cook.name, recipe.is_demo) == ("abc123", "Nani ki kheer", "Kamla", False)


def test_nothing_grounded_is_a_failure_not_an_empty_recipe():
    with pytest.raises(AiError) as caught:
        build(steps=[step(ids=("u999",))])
    assert caught.value.code == "no_recipe_found"


def test_not_cooking():
    draft = DraftRecipe(is_cooking=False, summary="", ingredients=[], steps=[])
    with pytest.raises(AiError) as caught:
        build_recipe(EXISTING, draft, SPEECH, SEEN)
    assert caught.value.code == "not_cooking"
