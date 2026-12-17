"""The rule that keeps invented amounts, times and temperatures out of anything the model writes."""

import pytest

from app.ai.measurements import RELATIVE, STRICT, redact, unsupported

SPOKEN = "दो चम्मच घी डालो।"


@pytest.mark.parametrize("text", [
    "Add 30 ml of ghee.",
    "Use 250 g of ghee",
    "Use 250g of ghee",
    "Add 2 tablespoons of ghee.",  # spoken unit was "spoon"; choosing tablespoon is an invention
    "Add 2 tsp ghee",
    "Add three spoons of ghee.",  # wrong number
    "Add 1-2 teaspoons",
    "Add 1 to 2 cups",
    "Add half a cup of ghee",
    "Add 1/2 cup ghee",
    "Add ½ cup ghee",
    "Add a cup of milk",
    "Add a couple of tablespoons",
    "Fry for 12 minutes.",
    "Done after 8 mins",
    "Simmer for an hour",
    "Simmer for twenty five minutes",
    "Bake at 180°C",
    "Heat to 350 degrees",
    "aadha kilo gajar",
    "das minute pakao",
    "डेढ़ कप दूध",
    "२५० ग्राम घी",
    "Wait for 3 whistles",
])
def test_amounts_nobody_said_are_caught(text):
    assert unsupported(text, SPOKEN, STRICT)


@pytest.mark.parametrize("text,speech", [
    ("Add two spoons of ghee.", SPOKEN),
    ("Add 2 spoons of ghee.", SPOKEN),
    ("do chammach ghee daalo", SPOKEN),
    ("Add २ चम्मच", SPOKEN),
    ("Cook for 10 minutes", "दस मिनट पकाओ"),
    ("Cook for ten minutes", "das minute pakao"),
    ("Add 12 cups of water", "add 12 cups of water"),
    ("Add half a kilo of flour", "आधा किलो आटा"),
    ("Add 1.5 cups", "डेढ़ कप"),
    ("Add a pinch of salt", "ek chutki namak"),
    ("Add a handful of nuts", "एक मुट्ठी काजू"),
])
def test_amounts_that_were_said_pass_in_either_script(text, speech):
    assert unsupported(text, speech, STRICT) == []


@pytest.mark.parametrize("text", [
    "Add a little ghee.",
    "Stir with a spoon.",
    "Drag a spoon through the pan.",
    "Pour the milk into a cup.",
    "Do not let it catch.",
    "Cook for a few minutes.",
    "Add the ghee to the pan and wait until it shimmers.",
    "Use two hands to lift the kadhai.",
    "Turn it once.",
    "ghee daal do",
    "A steel katori is held over the pan.",
    "Step 2: add the sugar at 00:42.",
])
def test_ordinary_instructions_are_left_alone(text):
    assert unsupported(text, "", STRICT) == []


@pytest.mark.parametrize("text", ["Three ladles go in", "one closed handful", "2 spoons are tipped in", "एक कटोरी"])
def test_counting_vessels_is_allowed_when_describing_footage(text):
    assert unsupported(text, "", RELATIVE) == []


@pytest.mark.parametrize("text", ["about 2 teaspoons", "roughly 30 ml", "half a cup", "about 100 grams", "for 5 minutes", "1 tbsp"])
def test_standard_units_are_not_something_a_camera_can_establish(text):
    assert unsupported(text, "", RELATIVE)


def test_redaction_says_what_kind_of_thing_was_removed():
    text, removed = redact("Add 30 ml of ghee and fry for 12 minutes at 180°C.", SPOKEN)
    assert text == "Add [amount not stated] of ghee and fry for [time not stated] at [temperature not stated]."
    assert removed == 3


def test_redaction_leaves_supported_text_byte_for_byte():
    text = "Add two spoons of ghee —  slowly."
    assert redact(text, SPOKEN) == (text, 0)


def test_one_supported_amount_does_not_license_another():
    text, removed = redact("Add 2 spoons of ghee and 2 cups of milk.", SPOKEN)
    assert text == "Add 2 spoons of ghee and [amount not stated] of milk."
    assert removed == 1
