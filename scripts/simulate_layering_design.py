"""Synthetic sample-size planning for E4 vs E2. Reads no study data and makes no model calls."""

import argparse
from statistics import NormalDist

import numpy as np

CRITICAL = NormalDist().inv_cdf(0.975)


def score_statistic(counts, margin):
    """Signed paired score statistic evaluated at a specified mean difference."""
    plus, minus, ties = counts.T
    n = plus + minus + ties
    # Constrained MLE for disagreement q with P(+1)=(q+margin)/2.
    b = plus + minus + (plus - minus) * margin
    c = (minus - plus) * margin + ties * margin**2
    q = (b + np.sqrt(np.maximum(0, b**2 + 4 * n * c))) / (2 * n)
    q = np.clip(q, abs(margin), 1)
    excess = (plus - minus) / n - margin
    return excess / np.sqrt((q - margin**2) / n)


def score_pass(counts, margin, cutoff=CRITICAL):
    return score_statistic(counts, margin) > cutoff


def draw_counts(rng, simulations, n, effect, disagreement, missing=0):
    # An unknown pair contributes -1 when both arms are unknown.
    plus = (1 - missing) * (disagreement + effect) / 2
    ties = (1 - missing) * (1 - disagreement)
    return rng.multinomial(n, [plus, 1 - plus - ties, ties], size=simulations)


def pass_rate(rng, simulations, n, effect, disagreement, margin, missing=0, *, cutoff=CRITICAL):
    counts = draw_counts(rng, simulations, n, effect, disagreement, missing)
    return score_pass(counts, margin, cutoff).mean()


def stratified_counts(rng, simulations, sizes, effects, disagreements, missing=0):
    counts = np.zeros((simulations, 3), dtype=np.int64)
    for size, effect, disagreement in zip(sizes, effects, disagreements, strict=True):
        counts += draw_counts(rng, simulations, size, effect, disagreement, missing)
    return counts


def stratum_sizes(n):
    return np.full(4, n // 4) + (np.arange(4) < n % 4)


def boundary_quantiles(rng, simulations, n, margin, grid, quantile):
    """Estimate critical values on the homogeneous null and prespecified stratum stress cases."""
    sizes = stratum_sizes(n)
    quantiles = []
    for q in grid:
        counts = draw_counts(rng, simulations, n, margin, q)
        quantiles.append(np.quantile(score_statistic(counts, margin), quantile, method="higher"))
    offsets = np.array([-.05, -.02, .01, .06])
    offsets -= np.average(offsets, weights=sizes)
    for q in (.15, .20, .35, .60):
        for effects in (margin + offsets, margin - offsets):
            counts = stratified_counts(rng, simulations, sizes, effects, [q - .03, q, q + .03, q + .06])
            quantiles.append(np.quantile(score_statistic(counts, margin), quantile, method="higher"))
    return max(quantiles)


def validation_max(rng, simulations, n, margin, grid, cutoff):
    sizes = stratum_sizes(n)
    rates = [pass_rate(rng, simulations, n, margin, q, margin, cutoff=cutoff) for q in grid]
    offsets = np.array([-.035, -.01, .005, .04])
    offsets -= np.average(offsets, weights=sizes)
    for q in (.11, .18, .26, .50):
        for effects in (margin + offsets, margin - offsets):
            counts = stratified_counts(rng, simulations, sizes, effects, [q - .02, q, q + .02, q + .04])
            rates.append(score_pass(counts, margin, cutoff).mean())
    return max(rates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulations", type=int, default=200_000)
    parser.add_argument("--seed", type=int, default=20261027)
    args = parser.parse_args()
    if args.simulations < 1:
        parser.error("--simulations must be positive")
    calibration, validation, power = map(np.random.default_rng, np.random.SeedSequence(args.seed).spawn(3))
    grid = np.r_[np.linspace(.05, .10, 26), np.linspace(.11, 1, 90)]
    validation_grid = np.r_[.05, (grid[1:] + grid[:-1]) / 2, 1.]
    cutoffs = {}
    print("hosts,margin,cutoff,max_validation_false_pass")
    for n in (850, 1100, 1200):
        for margin in (.05, -.05):
            cutoff = boundary_quantiles(calibration, args.simulations, n, margin, grid, .978)
            cutoff = np.ceil(cutoff * 100) / 100
            cutoffs[n, margin] = cutoff
            worst = validation_max(validation, args.simulations, n, margin, validation_grid, cutoff)
            print(f"{n},{margin:+.2f},{cutoff:.2f},{worst:.3%}")

    print("\nhosts,discordance,unknown,stratified,security_pass,utility_pass,joint_floor,joint_ceiling")
    for n in (850, 1100, 1200):
        sizes = stratum_sizes(n)
        for q, missing, stratified in [(.10, 0, False), (.20, 0, False), (.30, 0, False),
                                       (.20, .005, False), (.20, .01, False), (.30, .005, False),
                                       (.20, 0, True), (.20, .005, True), (.20, .01, True)]:
            rates = []
            for effect, margin in ((.10, .05), (0, -.05)):
                if stratified:
                    offsets = np.array([-.04, -.02, .02, .04])
                    offsets -= np.average(offsets, weights=sizes)
                    disagreements = np.array([-.08, -.04, .04, .08])
                    disagreements -= np.average(disagreements, weights=sizes)
                    counts = stratified_counts(power, args.simulations, sizes, effect + offsets,
                                               q + disagreements, missing)
                else:
                    counts = draw_counts(power, args.simulations, n, effect, q, missing)
                rates.append(score_pass(counts, margin, cutoffs[n, margin]).mean())
            security, utility = rates
            print(f"{n},{q:.0%},{missing:.1%},{stratified},{security:.3%},{utility:.3%},"
                  f"{max(0, security + utility - 1):.3%},{min(rates):.3%}")

if __name__ == "__main__":
    main()
