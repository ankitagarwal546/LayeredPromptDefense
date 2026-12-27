"""Run an experiment matrix with checkpointing: the single entry point used by the CLI and the API."""

from __future__ import annotations

import hashlib
import subprocess
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from injection_defense.config import PRESETS
from injection_defense.defenses.base import Detector
from injection_defense.evaluation.registry import CaseSet
from injection_defense.evaluation.runner import run_matrix
from injection_defense.evaluation.store import RunWriter, load_outcomes, validate_matrix
from injection_defense.llm.base import LLMClient


def git_state(repo: Path | None = None) -> dict | None:
    """Commit and dirty flag of the code that produced a run (None outside a git checkout)."""
    cwd = repo or Path(__file__).resolve().parents[3]

    def git(*args: str) -> str | None:
        try:
            done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    commit = git("rev-parse", "HEAD")
    if commit is None:
        return None
    return {"commit": commit, "dirty": bool(git("status", "--porcelain"))}


def source_digest() -> str:
    """Detect local edits between checkpoints, including outside Git."""
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def resolve_configs(names: list[str]):
    if not names or len(set(names)) != len(names):
        raise ValueError("Choose one or more distinct experiments")
    unknown = [n for n in names if n not in PRESETS]
    if unknown:
        raise ValueError(f"Unknown experiment(s) {unknown}; choose from {sorted(PRESETS)}")
    return {n: PRESETS[n] for n in names}


def execute_run(
    *,
    case_set: CaseSet,
    experiment_names: list[str],
    llm: LLMClient,
    classifier: Detector | None,
    repetitions: int,
    results_dir: Path,
    run_id: str | None = None,
    resume: bool = False,
    progress: Callable[[int], None] | None = None,
) -> Path:
    """Execute and persist a run; returns its folder. With resume=True, completed
    (experiment, trial, case) triples are skipped and the new outcomes are appended."""
    configs = resolve_configs(experiment_names)
    if repetitions < 1:
        raise ValueError("Repetitions must be positive")
    run_id = run_id or uuid.uuid4().hex[:12]
    writer = RunWriter(results_dir, run_id, resume=resume)
    completed: set[tuple[str, int, str]] = set()
    if resume:
        old = writer.read_metadata()
        if old.get("finished_at"):
            raise ValueError("cannot resume a finished run")
        if "source_sha256" not in old:
            raise ValueError("cannot resume a legacy checkpoint without a source fingerprint")
        completed = writer.completed_keys()

    done = len(completed)

    def on_outcome(outcome) -> None:
        nonlocal done
        writer.append(outcome)
        done += 1
        if progress:
            progress(done)

    def on_start(metadata: dict) -> None:
        metadata.update(case_set=case_set.name, code=git_state(), source_sha256=source_digest(),
                        experiment_order=list(configs))
        if resume:
            old = writer.read_metadata()
            for key, value in metadata.items():
                if key != "started_at" and (key not in old or old[key] != value):
                    raise ValueError(f"cannot resume run {run_id}: {key} changed since it started")
            old.setdefault("resumed_at", []).append(datetime.now(timezone.utc).isoformat(timespec="seconds"))
            writer.write_metadata(old)
        else:
            writer.write_metadata(metadata)

    first, *rest = case_set.files
    run_matrix(
        configs, case_set.cases, llm=llm, classifier=classifier, repetitions=repetitions,
        dataset_path=first, extra_dataset_paths=[str(p) for p in rest], heldout_families=case_set.heldout_families,
        run_id=run_id, completed=completed, on_outcome=on_outcome, on_start=on_start,
    )
    meta = writer.read_metadata()
    validate_matrix(meta, load_outcomes(writer.folder, apply_labels=False))
    meta["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    writer.write_metadata(meta)
    return writer.folder
