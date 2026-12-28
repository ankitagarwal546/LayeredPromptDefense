"""Synthetic planning checks for the direction of margin tests and unknown outcomes."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from simulate_layering_design import pass_rate, score_pass


def test_zero_discordance_does_not_claim_security_gain():
    identical = np.array([[0, 0, 850]])
    assert not score_pass(identical, .05)[0]
    assert score_pass(identical, -.05)[0]


def test_exactly_at_margin_does_not_pass():
    counts = np.array([[85, 35, 880], [35, 85, 880]])
    assert not score_pass(counts, .05)[0]
    assert not score_pass(counts, -.05)[1]


def test_all_unknown_pairs_fail_under_adverse_assignment():
    assert pass_rate(np.random.default_rng(5), 100, 850, .10, .20, .05, missing=1) == 0


def test_stratified_draw_retains_scheduled_host_count():
    from simulate_layering_design import stratified_counts, stratum_sizes

    sizes = stratum_sizes(850)
    assert sizes.tolist() == [213, 213, 212, 212]
    counts = stratified_counts(np.random.default_rng(7), 50, sizes,
                               [.06, .08, .12, .14], [.12, .16, .24, .28])
    assert np.all(counts.sum(axis=1) == 850)
