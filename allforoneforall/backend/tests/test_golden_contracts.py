"""Validate evaluation data offline without assuming a hosted model is available."""
import json
from pathlib import Path

import pytest

from apps.assistant.schemas import SearchCondition

ROOT = Path(__file__).resolve().parents[2] / "tests" / "ai"


def examples(suite, key="cases"):
    return json.loads((ROOT / suite / "golden_dataset.json").read_text(encoding="utf-8"))[key]


@pytest.mark.parametrize("case", examples("query_filters"), ids=lambda c: c["id"])
def test_expected_filters_match_current_schema(case):
    assert case["query"].strip()
    for expected in case["expected_filters"]:
        SearchCondition.model_validate(expected)


@pytest.mark.parametrize("case", examples("product_qa"), ids=lambda c: c["id"])
def test_expected_answers_are_scoped(case):
    assert set(case["expected_product_ids"]) <= set(case["product_ids"])
    assert bool(case["expected_fields"]) == case["answerable"]


def test_pairs_include_both_classes_and_have_unique_ids():
    pairs = examples("embeddings", "pairs")
    assert {pair["label"] for pair in pairs} == {"similar", "different"}
    assert len({pair["id"] for pair in pairs}) == len(pairs)
