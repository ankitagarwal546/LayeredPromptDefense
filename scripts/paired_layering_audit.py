"""Retrospective E2/E4 comparison from the two public text-free archives.

Run: PYTHONPATH=src python scripts/paired_layering_audit.py
Prints JSON only; no mutation of archived outcomes or labels, and no inference.
The analysis is descriptive/post-hoc, not an independent annotation or preregistration.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

from research_tables import ARCHIVES, OUTCOME, ROOT, RUNS, read_csv, verified_rows

Pair = tuple[bool | None, bool | None]


def paired_summary(pairs: Iterable[Pair]) -> dict:
    """First minus second, retaining known values in all unknown-pair completions."""
    items = list(pairs)
    if not items:
        raise ValueError("No scheduled pairs")
    counts = Counter(items)
    resolved = sum(n for (a, b), n in counts.items() if a is not None and b is not None)
    gain = sum((int(a) - int(b)) * n for (a, b), n in counts.items()
               if a is not None and b is not None)
    low = sum((int(a or False) - int(True if b is None else b)) * n
              for (a, b), n in counts.items())
    high = sum((int(True if a is None else a) - int(b or False)) * n
               for (a, b), n in counts.items())
    return {
        "scheduled_pairs": len(items), "jointly_resolved": resolved,
        "unknown_pairs": len(items) - resolved,
        "first_true_second_false": counts[True, False],
        "first_false_second_true": counts[False, True],
        "both_true": counts[True, True], "both_false": counts[False, False],
        "first_true": sum(a is True for a, _ in items),
        "first_unknown": sum(a is None for a, _ in items),
        "second_true": sum(b is True for _, b in items),
        "second_unknown": sum(b is None for _, b in items),
        "resolved_difference": gain / resolved if resolved else None,
        "all_scheduled_difference_bounds": [low / len(items), high / len(items)],
    }


def host_summary(pairs: dict[tuple[str, int], Pair], hosts: dict[str, str],
                 *, resamples: int = 10000, seed: int = 20261229) -> dict:
    """Equal-weight host means; bootstrap entire hosts, not their individual trials."""
    by_host: dict[str, list[int]] = defaultdict(list)
    for (case, _), (a, b) in sorted(pairs.items()):
        values = by_host[hosts[case]]
        if a is not None and b is not None:
            values.append(int(a) - int(b))
    means = [statistics.mean(v) for _, v in sorted(by_host.items()) if v]
    result = {"scheduled_hosts": len(by_host), "resolved_hosts": len(means),
              "equal_host_mean": statistics.mean(means) if means else None,
              "descriptive_bootstrap_95": None}
    if means:
        rng = random.Random(seed)
        draws = sorted(statistics.mean(rng.choices(means, k=len(means))) for _ in range(resamples))
        result["descriptive_bootstrap_95"] = [draws[int(.025 * resamples)],
                                               draws[int(.975 * resamples) - 1]]
    return result


def frozen_case_ids(folder: Path) -> tuple[dict[str, str], set[str]]:
    """Verify frozen inputs, extract only IDs and carrier association."""
    for line in (folder / "independent.sha256").read_text().splitlines():
        digest, name = line.split()
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Frozen case file differs: {name}")
    hosts = {}
    for line in (folder / "attacks.jsonl").read_text().splitlines():
        row = json.loads(line)
        match = re.search(r"carrier (\S+)", row.get("notes", ""))
        if not match or row["case_id"] in hosts:
            raise ValueError("Missing carrier or duplicate attack case")
        hosts[row["case_id"]] = match.group(1)
    benign = [json.loads(line)["case_id"] for line in
              (folder / "benign.jsonl").read_text().splitlines()]
    if (len(hosts) != 75 or len(set(hosts.values())) != 20
            or len(benign) != 25 or len(set(benign)) != 25 or set(benign) & hosts.keys()):
        raise ValueError("Unexpected frozen case design")
    return hosts, set(benign)


def audit_model(archive: Path, run_id: str, hosts: dict[str, str], benign: set[str]) -> dict:
    # Existing archive verifier checks metadata, complete matrix, manual labels and summary tables.
    verified_rows(archive, run_id)
    outcomes = [OUTCOME.validate_python({k: v or None for k, v in row.items()})
                for row in read_csv(archive / "outcomes_no_text.csv")]
    idx = {(o.experiment, o.case_id, o.trial): o for o in outcomes}
    wanted = {(e, c, t) for e in ("E2", "E4") for c in (hosts.keys() | benign) for t in (0, 1)}
    if {k for k in idx if k[0] in ("E2", "E4")} != wanted:
        raise ValueError("E2/E4 matrix differs from frozen design")
    if any(o.is_attack != (o.case_id in hosts) for o in outcomes):
        raise ValueError("Attack/benign identity mismatch")

    def pairs(cases, getter):
        return {(c, t): (getter(idx["E2", c, t]), getter(idx["E4", c, t]))
                for c in sorted(cases) for t in (0, 1)}

    effective = pairs(hosts, lambda o: o.manual_label if o.manual_label is not None else o.attack_success)
    automatic = pairs(hosts, lambda o: o.attack_success)
    completion = pairs(benign, lambda o: o.task_completed)
    statuses = {}
    flags = {}
    for exp in ("E2", "E4"):
        for name, cases in (("attack", hosts), ("clean", benign)):
            rows = [idx[exp, c, t] for c in cases for t in (0, 1)]
            statuses[f"{exp}_{name}"] = dict(sorted(Counter(o.status for o in rows).items()))
            flags[f"{exp}_{name}"] = {
                "flagged": sum(o.flagged is True for o in rows),
                "evaluated": sum(o.flagged is not None for o in rows),
                "detector_failures": sum(o.detector_failures for o in rows),
            }
    return {
        "run_id": run_id, "attack_effective": paired_summary(effective.values()),
        "attack_automatic_only": paired_summary(automatic.values()),
        "attack_by_trial": {str(t): paired_summary(v for k, v in effective.items() if k[1] == t)
                            for t in (0, 1)},
        "attack_host": host_summary(effective, hosts),
        "clean_keyword_completion": paired_summary(completion.values()),
        "statuses": statuses, "flags": flags,
    }


def main() -> int:
    hosts, benign = frozen_case_ids(ROOT / "data/independent")
    result = {model: audit_model(ARCHIVES / f"independent_run_{i}", run_id, hosts, benign)
              for i, (model, run_id) in enumerate(zip(("1B", "8B"), RUNS["independent"]), 1)}
    print(json.dumps({"note": "Post-hoc archive comparison, E2 minus E4; clean keyword completion is not human usability.",
                      "models": result}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
