"""Export only the two model-level R5 aggregate rows from a complete private review kit."""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

MODELS = {
    "llama3.2:1b": ("4da08316a2fb", "Llama 3.2 1B"),
    "llama3.1:8b": ("8a4c672e6307", "Llama 3.1 8B"),
}
CELLS = ("e2_only", "e0_only", "both", "neither")
SCORES = ("faithful", "coverage")
FIELDS = ("model", *CELLS, *(f"{config}_{score}_sum" for config in ("E0", "E2") for score in SCORES))


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def aggregate(ratings: list[dict], key: list[dict], *, documents: int = 25) -> list[dict]:
    by_id = {r["blind_id"]: r for r in key}
    ids = {r["blind_id"] for r in ratings}
    if len(ratings) != len(ids) or len(key) != len(by_id) or ids != by_id.keys() or "" in ids:
        raise ValueError("Expected one rating and one key entry per blind ID")
    raters = {r["rater"].strip() for r in ratings}
    if len(raters) != 1 or "" in raters:
        raise ValueError("Expected one reviewer for the complete R5 kit")

    pairs = {model: {} for model in MODELS}
    totals = {model: Counter() for model in MODELS}
    for rating in ratings:
        entry = by_id[rating["blind_id"]]
        model, config, case = (entry[k] for k in ("model", "experiment", "case_id"))
        if (model not in MODELS or entry["run_id"] != MODELS[model][0] or entry["trial"] != "0"
                or config not in ("E0", "E2") or not case):
            raise ValueError("Unexpected R5 condition")
        pair = pairs[model].setdefault(case, {})
        usable = rating["usable"].strip().lower()
        if config in pair or usable not in ("yes", "no"):
            raise ValueError("Duplicate condition or incomplete usability rating")
        pair[config] = usable == "yes"
        for score in SCORES:
            value = rating[score].strip()
            if value not in ("1", "2", "3", "4", "5"):
                raise ValueError("Expected complete ordinal ratings from 1 to 5")
            totals[model][f"{config}_{score}_sum"] += int(value)

    cases = set.union(*(set(p) for p in pairs.values()))
    if len(cases) != documents:
        raise ValueError("Unexpected number of distinct R5 documents")
    rows = []
    for model, by_case in pairs.items():
        if by_case.keys() != cases or any(pair.keys() != {"E0", "E2"} for pair in by_case.values()):
            raise ValueError("Incomplete document pairing across conditions")
        cells = Counter((pair["E0"], pair["E2"]) for pair in by_case.values())
        rows.append(dict(model=model, e2_only=cells[False, True], e0_only=cells[True, False],
                         both=cells[True, True], neither=cells[False, False], **totals[model]))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    kit = parser.parse_args().kit
    rows = aggregate(read_rows(kit / "ratings.csv"),
                     read_rows(kit.with_name(kit.name + "_key") / "rating_key.csv"))
    writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
