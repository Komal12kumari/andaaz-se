import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.models.recipe import Recipe

SAMPLES = json.loads(
    (Path(__file__).resolve().parents[2] / "sample-data" / "recipes.json").read_text(encoding="utf-8")
)


@pytest.fixture
def halwa():
    return copy.deepcopy(SAMPLES[0])


@pytest.mark.parametrize("raw", SAMPLES, ids=lambda r: r["id"])
def test_sample_recipes_match_contract(raw):
    assert Recipe.model_validate(raw).is_demo


def test_all_six_demo_recipes_present():
    assert {r["id"] for r in SAMPLES} == {
        "gajar-ka-halwa", "sarson-ka-saag", "makki-ki-roti",
        "moong-dal-halwa", "gond-ke-laddu", "masala-chai",
    }


def test_rejects_quantity_with_unknown_source(halwa):
    halwa["ingredients"][1]["quantity"] = "500 ml"
    with pytest.raises(ValidationError, match="null if and only if"):
        Recipe.model_validate(halwa)


def test_rejects_inferred_quantity_without_confirmation(halwa):
    halwa["ingredients"][2]["requires_confirmation"] = False
    with pytest.raises(ValidationError, match="must require confirmation"):
        Recipe.model_validate(halwa)


def test_rejects_backwards_step_range(halwa):
    halwa["steps"][0]["end_s"] = 2
    with pytest.raises(ValidationError, match="end_s must be after start_s"):
        Recipe.model_validate(halwa)


def test_rejects_interpretation_for_missing_step(halwa):
    halwa["interpretations"][0]["step_order"] = 99
    with pytest.raises(ValidationError, match="references missing step"):
        Recipe.model_validate(halwa)


def test_rejects_timestamp_outside_evidence_window(halwa):
    halwa["interpretations"][0]["timestamp"] = 50
    with pytest.raises(ValidationError, match="inside the evidence window"):
        Recipe.model_validate(halwa)


def test_rejects_timestamp_outside_linked_step(halwa):
    halwa["interpretations"][0]["step_order"] = 7
    with pytest.raises(ValidationError, match="outside step 7"):
        Recipe.model_validate(halwa)


def test_rejects_invented_confidence_value(halwa):
    halwa["interpretations"][0]["confidence"] = "97%"
    with pytest.raises(ValidationError):
        Recipe.model_validate(halwa)


def test_rejects_interpretation_for_unknown_ingredient(halwa):
    halwa["interpretations"][0]["ingredient_names"] = ["Butter"]
    with pytest.raises(ValidationError, match="unknown ingredients"):
        Recipe.model_validate(halwa)


def test_no_sample_shows_an_invented_measurement_as_ai_output():
    from app.ai.measurements import RELATIVE, unsupported

    for recipe in SAMPLES:
        for item in recipe["interpretations"]:
            said = f"{item['original_instruction']} {item['original_hindi']}"
            shown = [item["estimated_quantity"] or "", item["reasoning_summary"], item["question"],
                     item["transcript_only"]["understanding"], *item["evidence"]]
            for text in shown:
                assert unsupported(text, said, RELATIVE) == [], (recipe["id"], item["id"], text)
        for ingredient in recipe["ingredients"]:
            if ingredient["source"] == "inferred":
                assert unsupported(ingredient["quantity"], "", RELATIVE) == [], (recipe["id"], ingredient["name"])
