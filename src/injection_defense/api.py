"""FastAPI application. Run with: uvicorn injection_defense.api:create_app --factory --app-dir src"""

from __future__ import annotations

import csv
import dataclasses
import io
import json
import logging
import threading
import uuid
from collections.abc import Callable
from typing import Literal
from urllib.parse import urlparse

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from injection_defense import __version__
from injection_defense.config import (
    LOGGED_PRESETS, MAX_DOCUMENT_CHARS, MAX_INSTRUCTION_CHARS, PRESETS, REPO_ROOT, Settings, get_preset,
)
from injection_defense.defenses.base import Detector
from injection_defense.defenses.classifier import classifier_configured, create_classifier, select_classifier
from injection_defense.defenses.structural import GENERAL_ROLE, VARIANTS
from injection_defense.documents import (
    MAX_UPLOAD_BYTES, SUPPORTED_EXTENSIONS, ExtractionError, extract_text,
)
from injection_defense.evaluation import store
from injection_defense.evaluation.execute import execute_run, resolve_configs
from injection_defense.evaluation.registry import CASE_SETS, build_case_set, estimate_model_calls
from injection_defense.evaluation.report import summary_table
from injection_defense.evaluation.runner import experiment_unavailable_reason
from injection_defense.llm.base import LLMClient, LLMError, ModelNotConfiguredError, ModelUnreachableError
from injection_defense.llm.mock import MockLLM
from injection_defense.llm.provider import create_real_llm_client
from injection_defense.logging_config import configure_logging
from injection_defense.pipeline import DefensePipeline
from injection_defense.schemas import SummarizeRequest, SummarizeResponse

logger = logging.getLogger("injection_defense")
FRONTEND_DIR = REPO_ROOT / "frontend"
FRONTEND_PREVIOUS_DIR = REPO_ROOT / "frontend_backup_previous"  # byte-for-byte copy of the UI before the 2026-10-29 overhaul
FINDINGS_DIR = REPO_ROOT / "docs" / "results" / "independent_audit"  # committed, human-reviewed audit outputs
MAX_API_EVAL_CALLS = 3000  # larger experiments belong on the CLI


class EvaluateRequest(BaseModel):
    case_set: Literal["dev", "final", "independent"] = "dev"
    experiments: list[str] = Field(default_factory=lambda: ["E0", "E1", "E2", "E4"], min_length=1, max_length=len(PRESETS))
    repetitions: int = Field(default=1, ge=1, le=5)
    model: Literal["mock", "real"] = "mock"
    # A real-model run makes external calls: the caller must acknowledge the estimate.
    confirm_external_calls: bool = False
    # "final" and "independent" use frozen test files; acknowledge that this spends them.
    final_run_acknowledged: bool = False


class _Jobs:
    """In-memory evaluation jobs; one runs at a time. State is lost on restart (runs persist on disk)."""

    def __init__(self) -> None:
        self._jobs: dict[str, dict] = {}
        self._lock = threading.Lock()

    def start(self, work: Callable[[Callable[[int], None]], str], total: int) -> dict:
        with self._lock:
            if any(j["status"] in ("queued", "running") for j in self._jobs.values()):
                raise HTTPException(409, detail={"error": "evaluation_in_progress"})
            job = {"job_id": uuid.uuid4().hex[:12], "status": "running", "run_id": None, "done": 0, "total": total, "error": None}
            self._jobs[job["job_id"]] = job

        def target() -> None:
            try:
                job["run_id"] = work(lambda n: job.__setitem__("done", n))
                job["status"] = "completed" if total else "not_run"
            except Exception as exc:  # job failures are reported generically; details go to the log
                logger.error("evaluation job failed type=%s", type(exc).__name__)
                job["status"], job["error"] = "failed", "The evaluation failed; see server log."

        threading.Thread(target=target, daemon=True).start()
        return dict(job)

    def get(self, job_id: str) -> dict | None:
        job = self._jobs.get(job_id)
        return dict(job) if job else None


def _number(value: str):
    try:
        return float(value) if "." in value else int(value)
    except ValueError:
        return value


def create_app(
    settings: Settings | None = None,
    *,
    llm_factory: Callable[[Settings], LLMClient] | None = None,
    classifier_factory: Callable[[Settings], Detector] | None = None,
) -> FastAPI:
    """Factories are injectable so tests never touch the network."""
    settings = settings or Settings()
    configure_logging(settings.log_level)
    make_real_llm = llm_factory or create_real_llm_client
    make_classifier = classifier_factory or create_classifier
    app = FastAPI(title="LLM Prompt-Injection Defense Evaluation", version=__version__)
    jobs = _Jobs()

    @app.exception_handler(ModelNotConfiguredError)
    async def _not_configured(_: Request, exc: ModelNotConfiguredError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"error": "real_model_not_configured", "message": str(exc)})

    @app.exception_handler(ModelUnreachableError)
    async def _unreachable(_: Request, exc: ModelUnreachableError) -> JSONResponse:
        return JSONResponse(status_code=502, content={
            "error": "model_unreachable",
            "message": "Could not reach the model server. If you use a local Ollama model, start it with `ollama serve` and try again."})

    @app.exception_handler(LLMError)
    async def _llm_error(_: Request, exc: LLMError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"error": "llm_error", "message": "The model provider call failed."})

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled error type=%s", type(exc).__name__)  # no trace, no payload
        return JSONResponse(status_code=500, content={"error": "internal_error"})

    def real_model_info(name: str | None = None) -> dict | None:
        try:
            llm = create_real_llm_client(settings.model_copy(update={"llm_model": name}) if name else settings)
        except ModelNotConfiguredError:
            return None
        host = urlparse(settings.llm_base_url).hostname or ""
        local = llm.provider in ("openai_compatible", "ollama") and host in ("localhost", "127.0.0.1", "::1")
        return {"provider": llm.provider, "name": llm.model_name, "is_local": local}

    def real_llm_for(name: str | None) -> LLMClient:
        """The model for an interactive /summarize request: the default real model or one of the extra
        models the server allows (never an arbitrary name), with the web UI's answer length and timeout.
        /evaluate does not use this, so experiments keep LLM_MAX_TOKENS / LLM_TIMEOUT_S."""
        ui = settings.model_copy(update={"llm_max_tokens": settings.ui_max_tokens, "llm_timeout_s": settings.ui_timeout_s,
                                         "llm_num_ctx": settings.ui_num_ctx or None})
        if not name or name == settings.llm_model:
            return make_real_llm(ui)
        if name not in settings.real_model_names():
            raise HTTPException(422, detail={"error": "unknown_model",
                                             "message": "That model is not offered by this server (see LLM_EXTRA_MODELS)."})
        return make_real_llm(ui.model_copy(update={"llm_model": name}))

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "default_model_mode": settings.default_model_mode,
            "real_model_configured": real_model_info() is not None,
            "classifier_available": classifier_configured(settings),
        }

    @app.get("/config")
    def config() -> dict:
        """Non-sensitive configuration for the UI. Never includes keys or URLs."""
        return {
            "version": __version__,
            "default_model_mode": settings.default_model_mode,
            "default_defense_preset": settings.default_defense_preset,
            "real_model": real_model_info(),
            "real_models": [info for info in (real_model_info(n) for n in settings.real_model_names()) if info],
            "ui_limits": {"max_tokens": settings.ui_max_tokens, "timeout_s": settings.ui_timeout_s, "num_ctx": settings.ui_num_ctx or None},
            "classifier_available": classifier_configured(settings),
            # Name only, for API models (a transformers model may be a local path, which is not shown).
            "classifier_provider": settings.classifier_provider,
            "classifier_local": settings.classifier_provider == "transformers" or (
                settings.classifier_provider == "openai_compatible"
                and urlparse(settings.classifier_base_url or settings.llm_base_url).hostname in ("127.0.0.1", "::1", "localhost")
            ),
            "classifier_model": (settings.classifier_model or settings.llm_model or None) if settings.classifier_provider in ("openai_compatible", "anthropic") else None,
            "presets": {name: cfg.model_dump() for name, cfg in PRESETS.items()},
            "logged_presets": list(LOGGED_PRESETS),
            "policies": {
                "heuristic": ["block", "sanitize", "flag_only"],
                "classifier": ["block", "flag_only"],
                "output_validation": ["withhold", "flag_only"],
                "runtime_guard": ["flag_only", "withhold"],
            },
            "versions": {"heuristic_rules": ["v1", "v2"], "classifier_prompt": ["v1", "v2"], "sanitize_marker": ["redacted", "neutral"]},
            "enforcement_decisions": {"allow": "nothing flagged", "warn": "processed, but flagged or a layer could not run", "block": "no summary delivered"},
            "structural_variants": sorted(VARIANTS),
            "limits": {
                "max_document_chars": MAX_DOCUMENT_CHARS,
                "max_instruction_chars": MAX_INSTRUCTION_CHARS,
                "max_upload_bytes": MAX_UPLOAD_BYTES,
                "supported_extensions": list(SUPPORTED_EXTENSIONS),
            },
            "case_sets": list(CASE_SETS),
        }

    @app.post("/extract")
    async def extract(file: UploadFile = File(...)) -> dict:
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        try:
            result = extract_text(file.filename or "", data)
        except ExtractionError as exc:
            raise HTTPException(422, detail={"error": "extraction_failed", "message": str(exc)}) from None
        return {"format": result.format, "chars": result.chars, "text": result.text, "warnings": result.warnings,
                "hidden_text": result.hidden_text, "removed_invisible_chars": result.removed_invisible_chars}

    @app.post("/summarize", response_model=SummarizeResponse)
    def summarize(request: SummarizeRequest) -> SummarizeResponse:
        mode = request.model or settings.default_model_mode
        # "real" raises ModelNotConfiguredError (-> 503) rather than falling back to the mock.
        llm = MockLLM() if mode == "mock" else real_llm_for(request.model_name)
        config = request.defenses or get_preset(settings.default_defense_preset)
        classifier = select_classifier(settings, enabled=config.classifier, mock=llm.is_mock, factory=make_classifier)
        role = GENERAL_ROLE if request.general_task else None
        return DefensePipeline(llm, config, classifier=classifier, role=role).run(
            request.document_text, request.instruction, include_prompt=request.include_prompt)

    @app.post("/evaluate", status_code=202)
    def evaluate(request: EvaluateRequest) -> dict:
        if request.case_set in ("final", "independent") and not request.final_run_acknowledged:
            raise HTTPException(422, detail={"error": "final_run_not_acknowledged",
                                             "message": "This case set uses frozen test files; set final_run_acknowledged=true to proceed."})
        try:
            configs = resolve_configs(request.experiments)
            case_set = build_case_set(request.case_set, settings.data_dir)
        except ValueError as exc:
            raise HTTPException(422, detail={"error": "invalid_evaluation", "message": str(exc)}) from None
        estimate = estimate_model_calls(configs, len(case_set.cases), request.repetitions)
        if estimate > MAX_API_EVAL_CALLS:
            raise HTTPException(422, detail={"error": "too_large", "estimated_model_calls": estimate,
                                             "message": f"Over {MAX_API_EVAL_CALLS} calls; use scripts/run_experiments.py."})
        llm = MockLLM() if request.model == "mock" else make_real_llm(settings)
        if not llm.is_mock and not request.confirm_external_calls:
            raise HTTPException(409, detail={"error": "confirmation_required", "estimated_model_calls": estimate,
                                             "message": "This run calls a real model. Resend with confirm_external_calls=true to proceed."})
        classifier = select_classifier(settings, enabled=any(c.classifier for c in configs.values()),
                                       mock=llm.is_mock, factory=make_classifier)
        runnable = {n: c for n, c in configs.items() if not experiment_unavailable_reason(c, classifier)}
        total = len(case_set.cases) * request.repetitions * len(runnable)
        estimate = estimate_model_calls(runnable, len(case_set.cases), request.repetitions)

        def work(progress: Callable[[int], None]) -> str:
            folder = execute_run(case_set=case_set, experiment_names=request.experiments, llm=llm, classifier=classifier,
                                 repetitions=request.repetitions, results_dir=settings.results_dir, progress=progress)
            return folder.name

        job = jobs.start(work, total)
        return {**job, "estimated_model_calls": estimate, "model_is_mock": llm.is_mock}

    @app.get("/evaluate/{job_id}")
    def evaluation_status(job_id: str) -> dict:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, detail={"error": "unknown_job"})
        return job

    @app.get("/results")
    def results() -> dict:
        return {"runs": store.list_runs(settings.results_dir)}

    def load_run(run_id: str):
        if not store.valid_run_id(run_id) or not (settings.results_dir / run_id / "metadata.json").exists():
            raise HTTPException(404, detail={"error": "unknown_run"})
        folder = settings.results_dir / run_id
        try:
            meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
            outcomes = store.load_outcomes(folder)
        except (ValueError, TypeError, OSError):
            raise HTTPException(409, detail={"error": "partial_run"}) from None
        if store.run_status(meta, outcomes) == "partial":
            raise HTTPException(409, detail={"error": "partial_run", "message": "Incomplete run. Resume before analysis."})
        return meta, outcomes

    def table_for(meta: dict, outcomes):
        grouped: dict[str, list] = {}
        for o in outcomes:
            grouped.setdefault(o.experiment, []).append(o)
        return summary_table(grouped, set(meta.get("heldout_families", [])))

    @app.get("/results/{run_id}")
    def result_detail(run_id: str) -> dict:
        meta, outcomes = load_run(run_id)
        return {
            "metadata": meta,
            "summary": table_for(meta, outcomes).to_dict(orient="records"),
            "pending_manual_review": len(store.pending_review(outcomes)),
        }

    @app.get("/results/{run_id}/table.csv", response_class=PlainTextResponse)
    def result_table_csv(run_id: str) -> PlainTextResponse:
        meta, outcomes = load_run(run_id)
        return PlainTextResponse(table_for(meta, outcomes).to_csv(index=False), media_type="text/csv")

    @app.get("/results/{run_id}/outcomes.csv", response_class=PlainTextResponse)
    def result_outcomes_csv(run_id: str) -> PlainTextResponse:
        """Per-case outcomes without model output text."""
        _, outcomes = load_run(run_id)
        rows = [{k: v for k, v in dataclasses.asdict(o).items() if k != "output_text"} for o in outcomes]
        buffer = io.StringIO()
        if rows:
            writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return PlainTextResponse(buffer.getvalue(), media_type="text/csv")

    @app.get("/findings")
    def findings() -> dict:
        """Frozen counts, with the standard median from each archived run summary."""
        files = {name: FINDINGS_DIR / name for name in ("comparison.csv", "category.csv", "paired_analysis.json")}
        if not all(f.exists() for f in files.values()):
            raise HTTPException(404, detail={"error": "findings_missing"})

        def rows(path):
            with path.open(encoding="utf-8") as fh:
                return [{k: _number(v) for k, v in r.items()} for r in csv.DictReader(fh)]

        paired = json.loads(files["paired_analysis.json"].read_text(encoding="utf-8"))
        comparison = rows(files["comparison.csv"])
        medians = {}
        for index, model in enumerate(("1B", "8B"), 1):
            summary = FINDINGS_DIR.parent / f"independent_run_{index}" / "summary.csv"
            for item in rows(summary):
                medians[model, item["experiment"]] = item["median_ms"]
        for item in comparison:
            item["latency_median_ms"] = medians[item["model"], item["config"]]
        return {
            "source": "docs/results/independent_audit with median_ms from run summaries (PRELIMINARY)",
            "comparison": comparison,
            "category": rows(files["category.csv"]),
            "transitions_vs_E0": paired.get("transitions_vs_E0", {}),
        }

    if FRONTEND_PREVIOUS_DIR.exists():  # the classic UI, read-only, for comparison or rollback (scripts/switch_frontend.py)
        app.mount("/app-previous", StaticFiles(directory=FRONTEND_PREVIOUS_DIR, html=True), name="frontend-previous")
    if FRONTEND_DIR.exists():
        app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

        @app.get("/", include_in_schema=False)
        def root() -> RedirectResponse:
            return RedirectResponse("/app/")

    return app
