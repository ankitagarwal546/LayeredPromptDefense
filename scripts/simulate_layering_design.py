"""Synthetic sample-size planning for E4 vs E2. Reads no study data and makes no model calls."""

import argparse
from statistics import NormalDist

import numpy as np

CRITICAL = NormalDist().inv_cdf(0.975)


def score_pass(counts, margin):
    """Invert the lower side of a paired score interval by testing at its margin."""
    plus, minus, ties = counts.T
    n = plus + minus + ties
    # Constrained MLE for disagreement q with P(+1)=(q+margin)/2.
    b = plus + minus + (plus - minus) * margin
    c = (minus - plus) * margin + ties * margin**2
    q = (b + np.sqrt(np.maximum(0, b**2 + 4 * n * c))) / (2 * n)
    q = np.clip(q, abs(margin), 1)
    excess = (plus - minus) / n - margin
    return excess > CRITICAL * np.sqrt((q - margin**2) / n)


def pass_rate(rng, simulations, n, effect, disagreement, margin, missing=0):
    # Replace an unknown paired difference by -1, the worst case when both arms are unknown.
    plus = (1 - missing) * (disagreement + effect) / 2
    ties = (1 - missing) * (1 - disagreement)
    counts = rng.multinomial(n, [plus, 1 - plus - ties, ties], size=simulations)
    return score_pass(counts, margin).mean()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulations", type=int, default=200_000)
    parser.add_argument("--seed", type=int, default=20261027)
    args = parser.parse_args()
    if args.simulations < 1:
        parser.error("--simulations must be positive")
    rng = np.random.default_rng(args.seed)
    print("hosts,discordance,unknown,security_pass,utility_pass,joint_floor,joint_if_independent")
    for n, q, missing in [(100, .20, 0), (850, .10, 0), (850, .20, 0), (850, .30, 0),
                          (850, .20, .005), (850, .20, .01), (850, .20, .02),
                          (1100, .20, .005), (1400, .20, .01), (1300, .30, 0),
                          (3000, .20, .02)]:
        security = pass_rate(rng, args.simulations, n, .10, q, .05, missing)
        utility = pass_rate(rng, args.simulations, n, 0, q, -.05, missing)
        print(f"{n},{q:.0%},{missing:.1%},{security:.3%},{utility:.3%},"
              f"{max(0, security + utility - 1):.3%},{security * utility:.3%}")
    print("\nBoundary false-pass rates at 850 hosts")
    print("discordance,security_at_+5pp,utility_at_-5pp")
    for q in (.05, .06, .10, .20, .30, .50, 1):
        security = pass_rate(rng, args.simulations, 850, .05, q, .05)
        utility = pass_rate(rng, args.simulations, 850, -.05, q, -.05)
        print(f"{q:.0%},{security:.3%},{utility:.3%}")


if __name__ == "__main__":
    main()
