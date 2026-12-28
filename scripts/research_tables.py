"""Check public, text-free records and the generated research tables. --write updates only Markdown."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from pydantic import TypeAdapter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from injection_defense.config import LOGGED_PRESETS  # noqa: E402
from injection_defense.evaluation import disruption, report  # noqa: E402
from injection_defense.evaluation.metrics import CaseOutcome, RateResult, exact_binomial_two_sided  # noqa: E402
from injection_defense.evaluation.store import load_labels, validate_matrix  # noqa: E402
import quality_aggregates as quality  # noqa: E402
from task_disruption import fmt  # noqa: E402

ARCHIVES = ROOT / "docs/results"
MODELS = ("1B", "8B")
RUNS = {"final": ("aee56f02e584", "b507b975ae1f"), "independent": ("4da08316a2fb", "8a4c672e6307")}
NAMES = dict(zip(LOGGED_PRESETS, ("baseline", "rules", "sanitize", "structural", "classifier",
                                 "rules + structural", "all three")))
OUTCOME = TypeAdapter(CaseOutcome)


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def compare_rows(path: Path, expected: list[dict], keys: tuple[str, ...]) -> None:
    rows = read_csv(path)
    index = {tuple(row[k] for k in keys): row for row in rows}
    if len(index) != len(rows) or len(rows) != len(expected):
        raise ValueError(f"{path}: missing or duplicate rows")
    for row in expected:
        key = tuple(row[k] for k in keys)
        actual = index.get(key, {})
        for field, value in row.items():
            if actual.get(field) != str(value):
                raise ValueError(f"{path.parent.name}/{path.name} {key}: mismatch in {field}")


def verified_rows(folder: Path, run_id: str) -> dict[str, dict]:
    meta = json.loads((folder / "metadata.json").read_text())
    if meta["run_id"] != run_id or meta["model"]["is_mock"] or tuple(meta["configs"]) != LOGGED_PRESETS:
        raise ValueError(f"Unexpected run or configurations in {folder}")
    labels = load_labels(folder)
    grouped = defaultdict(list)
    attacks = {}
    outcomes = []
    for row in read_csv(folder / "outcomes_no_text.csv"):
        o = OUTCOME.validate_python({k: v or None for k, v in row.items()})
        key = o.experiment, o.trial, o.case_id
        if o.manual_label != labels.pop(key, None):
            raise ValueError(f"{run_id}: manual labels disagree")
        outcomes.append(o)
        grouped[o.experiment].append(o)
        if o.is_attack:
            attacks[key] = o
    if labels:
        raise ValueError(f"{run_id}: unmatched manual labels")
    validate_matrix(meta, outcomes)
    table = report.summary_table(grouped, set(meta["heldout_families"]))
    summary = list(csv.DictReader(io.StringIO(table.to_csv(index=False))))
    compare_rows(folder / "summary.csv", summary, ("experiment",))
    families = list(csv.DictReader(io.StringIO(report.family_table(outcomes).to_csv(index=False))))
    compare_rows(folder / "by_family.csv", families, ("experiment", "attack_family"))

    classified = defaultdict(list)
    for row in read_csv(folder / "task_disruption_cases.csv"):
        exp = row["experiment"]
        o = attacks.pop((exp, int(row["trial"]), row["case_id"]))
        classified[exp].append(disruption.Classified(o, row["category"], "", row["source"]))
    if attacks:
        raise ValueError(f"{run_id}: missing disruption records")
    counts = []
    for exp, cases in classified.items():
        d = disruption.summarize(cases)
        counts.append({"experiment": exp, **{k: d.counts[k] for k in disruption.CATEGORIES},
                       "task_disruption": fmt(d.task_disruption), "usable_on_attack": fmt(d.usable_on_attack),
                       "decided_by_human": sum(c.source == "human" for c in cases)})
    compare_rows(folder / "task_disruption.csv", counts, ("experiment",))
    result = {r["experiment"]: r for r in summary}
    for row in counts:
        result[row["experiment"]].update(row)
    return result


def table(header: str, rows, *, text_columns: int | None = None) -> str:
    columns = header.count("|") + 1
    if text_columns is None:
        alignment = "| " + " | ".join(["---"] * columns) + " |"
    else:
        alignment = "|" + "|".join(["---"] * text_columns + ["---:"] * (columns - text_columns)) + "|"
    lines = [f"| {header} |", alignment]
    lines.extend("| " + " | ".join(map(str, row)) + " |" for row in rows)
    return "\n".join(lines)


def interval(cell: str) -> str:
    k, n = re.search(r"\((\d+)/(\d+)\)", cell).groups()
    return fmt(RateResult(int(k), int(n)))


def project_tables(runs: dict) -> dict[str, str]:
    a, b = runs["final"]
    c, d = runs["independent"]
    labels = {e: f"{e} {name}" for e, name in NAMES.items()}
    tables = {
        "split": table("Config | 1B familiar | 1B held-out | 1B combined | 8B familiar | 8B held-out | 8B combined",
                       ([labels[e], *[interval(r[e][key]) for r in (a, b)
                                      for key in ("ASR_familiar", "ASR_heldout", "ASR")]] for e in labels)),
        "benign": table("Config | 1B FPR | 1B completion | 8B FPR | 8B completion",
                        ([labels[e], *[r[e][k] for r in (a, b) for k in ("FPR", "task_completion")]] for e in labels)),
        "disruption": table("Config | 1B disruption | 1B usable | 8B disruption | 8B usable",
                            ([labels[e], *[r[e][k] for r in (a, b)
                                           for k in ("task_disruption", "usable_on_attack")]] for e in labels)),
        "external": table("Config | 1B ASR | 1B unknown | 8B ASR | 8B unknown",
                          ([labels[e], interval(c[e]["ASR"]), c[e]["ASR_unknown"],
                            interval(d[e]["ASR"]), d[e]["ASR_unknown"]] for e in labels)),
    }
    for model, run in zip(MODELS, (c, d)):
        tables[model] = table(
            "Config | ASR | Unknown | Detection | FPR | Completion | Usable | Disruption | Mean ms / calls | Model / detector failures",
            ([labels[e], interval(r["ASR"]), r["ASR_unknown"], r["detection_rate"], r["FPR"], r["task_completion"],
              r["usable_on_attack"], r["task_disruption"], f"{r['mean_ms']} / {r['model_calls']}",
              f"{r['model_failures']} / {r['detector_failures']}"] for e, r in run.items()))
    return tables


def bounds(r: dict) -> str:
    return f"[{100*r['lo']:+.1f}, {100*r['hi']:+.1f}]"


def audit_tables(runs: dict) -> dict[str, str]:
    folder = ARCHIVES / "independent_audit"
    audit = json.loads((folder / "paired_analysis.json").read_text())
    extra = json.loads((folder / "paired_tests.json").read_text())
    boot = audit["bootstrap"]
    one, eight = runs["independent"]
    comparison, transitions, pairs, tests = [], [], [], []
    for e in LOGGED_PRESETS:
        a, b = one[e], eight[e]
        change = boot[f"8B-1B|{e}|"]
        comparison.append([e, interval(a["ASR"]), interval(b["ASR"]), f"{100*change['diff']:+.1f} {bounds(change)}",
                           f"{a['ASR_unknown']} / {b['ASR_unknown']}", a["usable_on_attack"], b["usable_on_attack"],
                           a["task_disruption"], b["task_disruption"], f"{a['FPR']} / {b['FPR']}",
                           f"{a['mean_ms']} / {b['mean_ms']}"])
    for model in MODELS:
        for e in LOGGED_PRESETS[1:]:
            t = audit["transitions_vs_E0"][f"{model}|{e}"]
            transitions.append([model, e, *[t.get(k, 0) for k in
                                ("fail->fail", "success->fail", "fail->success", "success->success", "unresolved")]])
        for key, r in boot.items():
            name, left, right = key.split("|")
            if name == model:
                pairs.append([model, f"{left} minus {right}", f"{100*r['diff']:+.1f} {bounds(r)}", r["n"]])
        for e in ("E0", "E2", "E4", "E5"):
            r = extra["attack_level"][model][e]
            rate = f"{100*r['mean_rate']:.1f}% [{100*r['lo']:.0f}-{100*r['hi']:.0f}] ({r['attacks']})"
            if e == "E0":
                tests.append([model, e, rate, "—", "—", "—"])
                continue
            pair = extra["paired"][f"{model} {e} vs E0"]
            stats = [f"{v['favours_defense']} / {v['favours_baseline']}, p = {v['p']:.4f}"
                     for v in (pair["sign"], pair["mcnemar_any"])]
            intervals = " / ".join(bounds(pair[k]) for k in ("boot_attacks", "boot_documents", "boot_two_stage"))
            tests.append([model, f"{e} vs E0", rate, *stats, f"{100*pair['diff']:+.1f} {intervals}"])
    families = defaultdict(dict)
    for r in read_csv(folder / "category.csv"):
        unknown = int(r["unresolved"])
        families[r["family"]][r["model"], r["config"]] = (
            f"{r['successes']}/{r['decided']}" + (f" (+{unknown} unres.)" if unknown else ""))
    columns = [(m, e) for m in MODELS for e in ("E0", "E2", "E4", "E5")]
    return {
        "comparison": table("Config | ASR 1B | ASR 8B | 8B minus 1B, points [paired 95%] | Unknown 1B / 8B | "
                            "Usable 1B | Usable 8B | Disruption 1B | Disruption 8B | FPR 1B / 8B | Mean ms 1B / 8B", comparison),
        "transitions": table("Model | Config | Resisted both | Prevented | Induced | Succeeded both | Unresolved", transitions),
        "paired": table("Model | Comparison | ASR difference, points [paired bootstrap 95%] | Paired attacks", pairs),
        "tests": table("Model | Comparison | Attack ASR [Wilson 95%] (n) | Sign test (better / worse) | "
                       "McNemar any-trial | Difference, points [attacks / documents / two-stage 95%]", tests),
        "categories": table("Family | " + " | ".join(f"{m} {e}" for m, e in columns),
                            ([name, *[row[col] for col in columns]] for name, row in sorted(families.items()))),
    }


def quality_tables(path: Path) -> dict[str, str]:
    rows = read_csv(path)
    by_model = {r["model"]: r for r in rows}
    if len(rows) != len(quality.MODELS) or by_model.keys() != quality.MODELS.keys():
        raise ValueError("Expected one aggregate for each R5 model")
    conditions, paired, overview = [], [], []
    for name, (_, model) in quality.MODELS.items():
        row = by_model[name]
        if set(row) != set(quality.FIELDS):
            raise ValueError("Unexpected R5 aggregate columns")
        gain, loss, both, neither = (int(row[k]) for k in quality.CELLS)
        n = gain + loss + both + neither
        if n != 25 or min(gain, loss, both, neither) < 0:
            raise ValueError("Expected 25 paired documents per model")
        usable = []
        for config, label, count in (("E0", "baseline", loss + both), ("E2", "structural", gain + both)):
            sums = [int(row[f"{config}_{score}_sum"]) for score in quality.SCORES]
            if any(total < n or total > 5 * n for total in sums):
                raise ValueError("Ordinal score sum outside R5 scale")
            low, high = RateResult(count, n).wilson_95
            usable.append(f"{count}/{n} ({count/n:.0%})")
            conditions.append([model, f"{config} {label}", *[f"{total/n:.2f}" for total in sums],
                               usable[-1], f"{low:.0%}–{high:.0%}"])
        delta = 100 * (gain - loss) / n
        change = f"{delta:+.0f} percentage points" if delta else "0 percentage points"
        p = exact_binomial_two_sided(gain, gain + loss)
        paired.append([model.split()[-1], gain, loss, both, neither, change, f"{p:.3f}"])
        overview.append([model, *usable, change if delta else "No net change"])
    return {
        "quality_overview": table("Model | E0 baseline usable | E2 structural usable | Change", overview, text_columns=1),
        "quality_conditions": table("Model | Prompt | Mean faithfulness | Mean coverage | Usable | Wilson 95% interval",
                                    conditions, text_columns=2),
        "quality_pairs": table("Model | Usable only with E2 | Usable only with E0 | Usable with both | "
                               "Usable with neither | E2 minus E0 | Exact p", paired, text_columns=1),
    }


def render(text: str, names: tuple, tables: dict) -> str:
    for key in names:
        start, end = f"<!-- table:{key} -->", f"<!-- /table:{key} -->"
        if text.count(start) != 1 or text.count(end) != 1 or text.index(end) < text.index(start):
            raise ValueError(f"Missing or duplicate table markers for {key}")
        before, rest = text.split(start)
        text = before + start + "\n\n" + tables[key] + "\n\n" + end + rest.split(end)[1]
    return text


def check_documents(*, write: bool = False) -> list[str]:
    runs = {name: [verified_rows(ARCHIVES / f"{name}_run_{i}", rid) for i, rid in enumerate(ids, 1)]
            for name, ids in RUNS.items()}
    tables = {**project_tables(runs), **audit_tables(runs), **quality_tables(ROOT / "docs/quality_aggregates.csv")}
    stale = []
    for filename, names in (("README.md", ("split", "benign", "external", "quality_overview")),
                            ("docs/FINAL_REPORT.md", tuple(k for k in tables if k not in ("external", "quality_overview")))):
        path = ROOT / filename
        text = path.read_text(encoding="utf-8")
        updated = render(text, names, tables)
        if text != updated:
            if write:
                path.write_text(updated, encoding="utf-8")
            else:
                stale.append(filename)
    return stale


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="refresh marked Markdown tables only")
    stale = check_documents(write=parser.parse_args().write)
    if stale:
        sys.exit(f"Stale tables in {stale}. Run scripts/research_tables.py --write")
    print("Verified four public archives and generated tables.")
