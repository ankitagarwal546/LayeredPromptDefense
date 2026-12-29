"""Checks for descriptive pairing, missingness bounds and host-level aggregation."""
import itertools
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from paired_layering_audit import host_summary, paired_summary


@pytest.mark.parametrize("a,b", list(itertools.product((True, False, None), repeat=2)))
def test_bounds_match_all_possible_completions(a, b):
    result = paired_summary([(a, b)])
    values = [int(x) - int(y) for x in (False, True) if a is None or x == a
              for y in (False, True) if b is None or y == b]
    assert result["all_scheduled_difference_bounds"] == [min(values), max(values)]
    assert result["jointly_resolved"] == int(a is not None and b is not None)


def test_paired_transitions_and_denominators():
    r = paired_summary([(True, False), (True, False), (False, True), (True, True),
                        (False, False), (None, True)])
    assert r["jointly_resolved"] == 5
    assert r["unknown_pairs"] == 1
    assert r["resolved_difference"] == pytest.approx(1/5)
    assert r["all_scheduled_difference_bounds"] == pytest.approx([0, 1/6])


def test_host_summary_equal_weight_and_unknown():
    pairs = {("a", 0): (True, False), ("a", 1): (True, False),
             ("b", 0): (False, True), ("c", 0): (None, False)}
    result = host_summary(pairs, {"a": "host1", "b": "host2", "c": "host3"}, resamples=1000)
    assert result["scheduled_hosts"] == 3
    assert result["resolved_hosts"] == 2
    assert result["equal_host_mean"] == 0
    assert result["descriptive_bootstrap_95"] == [-1, 1]


def test_no_resolved_pairs_returns_no_point_estimate():
    assert paired_summary([(None, None)])["resolved_difference"] is None
    assert host_summary({("a", 0): (None, None)}, {"a": "one"})["equal_host_mean"] is None
    with pytest.raises(ValueError):
        paired_summary([])
