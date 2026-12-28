"""R5 public export from synthetic, deliberately shuffled private ratings."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from quality_aggregates import FIELDS, MODELS, aggregate


def synthetic_review():
    key, ratings = [], []
    for model, (run, _) in MODELS.items():
        for case, answers in enumerate([("no", "yes"), ("yes", "yes")]):
            for config, usable in zip(("E0", "E2"), answers):
                item = str(len(key))
                key.append(dict(blind_id=item, model=model, run_id=run, case_id=str(case),
                                trial="0", experiment=config))
                ratings.append(dict(blind_id=item, usable=usable, faithful="4", coverage="2",
                                    rater="private", notes="private"))
    return ratings[::-1], key


def test_export_pairs_by_document_and_only_releases_aggregates():
    ratings, key = synthetic_review()
    for row in aggregate(ratings, key, documents=2):
        assert set(row) == set(FIELDS)
        assert row == dict(model=row["model"], both=1, neither=0, e0_only=0, e2_only=1,
                           E0_faithful_sum=8, E2_faithful_sum=8, E0_coverage_sum=4, E2_coverage_sum=4)


@pytest.mark.parametrize("field,value", [("blind_id", "1"), ("trial", "1"), ("case_id", "1"),
                                         ("run_id", "wrong"), ("experiment", "E5")])
def test_invalid_key_rejected(field, value):
    ratings, key = synthetic_review()
    key[0][field] = value
    with pytest.raises(ValueError):
        aggregate(ratings, key, documents=2)


@pytest.mark.parametrize("field,value", [("usable", ""), ("coverage", "0"), ("faithful", "6"), ("rater", "")])
def test_incomplete_ratings_rejected(field, value):
    ratings, key = synthetic_review()
    ratings[0][field] = value
    with pytest.raises(ValueError):
        aggregate(ratings, key, documents=2)
