# Architecture

## Components

```
                         +------------------+
 HTTP client ---------->|  api.py (FastAPI) |  GET /health, POST /summarize
                         +---------+--------+
                                   | SummarizeRequest (schemas.py)
                                   v
                         +------------------+      config.py: Settings (env), DefenseConfig, PRESETS
                         | pipeline.py      |
                         | DefensePipeline  |
                         +--+----+----+--+--+
   document text            |    |    |  |
        |                   |    |    |  +--> L4 defenses/output_validator.py  (after generation)
        v                   |    |    |
  L1 defenses/heuristic.py -+    |    +-----> defenses/structural.py  (L3 / baseline prompt builder)
     (rules in heuristic_rules.py)|                      |
  L2 defenses/classifier.py -----+                      v PromptBundle(system, user)
     (PromptClassifier | UnavailableClassifier)     llm/base.py  LLMClient
                                                       |-- llm/mock.py      (DEV ONLY)
                                                       `-- llm/provider.py  (OpenAI-compatible, Anthropic)

 evaluation/  dataset.py (JSONL) -> runner.py (E0..E5 x cases) -> metrics.py -> report.py
              splits.py (hold out whole attack families/templates)
```

## Data flow for `POST /summarize`

1. Pydantic validates sizes, non-blank fields and known options. The caller can send `preset` or `defenses`. A recognized name inherits the full preset. Changes to it get a custom label. Omitting both selects the server default.
2. The API picks the model: `mock` or `real` (explicit, or `DEFAULT_MODEL_MODE`). `real`
   without configuration raises `ModelNotConfiguredError` -> HTTP 503. It never falls back to
   the mock. In mock mode the AI checker is unavailable, even when a real classifier is configured.
   A checker preset is skipped during evaluation and reports an unavailable verdict during interactive use.
   With `model_name`, a real request may use one of `LLM_EXTRA_MODELS` (same provider
   and base URL); any other name is rejected with 422 `unknown_model`. A real checker uses `CLASSIFIER_MODEL` or the configured main model as a fallback.
   `/summarize` builds the real client with `UI_MAX_TOKENS` / `UI_TIMEOUT_S` (web UI only);
   `/evaluate` and the CLIs keep `LLM_MAX_TOKENS` / `LLM_TIMEOUT_S`. The classifier is unaffected.
   For Ollama servers (port 11434) the web path uses `OllamaClient` (native `/api/chat`, `options.num_ctx = UI_NUM_CTX`), because the
   OpenAI-compatible endpoint cannot set the context size; experiments leave `LLM_NUM_CTX` unset and keep the OpenAI-compatible client.
2b. `general_task=true` (sent by the web UI) gives the pipeline `role=GENERAL_ROLE`: the prompt
   builders swap only the leading `BASE_SYSTEM` sentence, so the model does the user's task
   instead of being told it is a summarizer. Default `false`; the evaluation runner never sets it,
   so experiments use the evaluated prompts byte-for-byte.
3. Pipeline, in order, for each enabled layer:
   - **L1 heuristic** -> `DetectionResult`; the *pipeline* applies the policy (`block`,
     `sanitize` = redact matched spans, `flag_only`).
   - **L2 classifier** -> `DetectionResult` (`evaluated` / `unavailable` / `error`); policy
     `block` or `flag_only`. Unavailable/error is *fail-open* by default
     (`fail_closed_on_detector_error` flips it).
   - An input block skips generation. A classifier call may already have occurred.
   - **Prompt build:** `structural` on -> `build_structural_prompt`, else `build_baseline_prompt`.
   - **Generate** via `LLMClient.generate(PromptBundle)`. System and user content stay separate
     (system message vs. user message).
   - **L4 output validation** if enabled and criteria were supplied; policy `withhold` or `flag_only`.
   - **Runtime output guard** (`defenses/runtime_guard.py`, opt-in, oracle-free): a per-request canary is appended to the system message; the
     answer is checked for the canary, links or Markdown images absent from the document, and (summary tasks) language / topic drift;
     policy `flag_only` (warn) or `withhold` (`blocked_by="runtime_guard"`).
   - Layer versions are chosen per `DefenseConfig` (`heuristic_rules`, `classifier_prompt`, `structural_variant` incl. v4/v4dm,
     `sanitize_marker`); defaults reproduce the logged runs. `include_prompt=true` returns the exact prompt (UI inspector).
4. Response: summary, defense config, per-layer detections (with `policy_action`), validation,
   model info (`is_mock`), model-call count, latency and per-stage timings, warnings. `layers_run` lists timed checks. Structural prompting is recorded in `defenses` and applies when generation is reached.

## Defense pipeline and the detection/policy split

Detectors only *report* (`Detector.detect(text) -> DetectionResult`). What happens next is
pipeline policy configured in `DefenseConfig`. This lets an experiment compare e.g. block vs.
sanitize with the same detector (E1 vs E1b).

## Model-provider interface

`LLMClient.generate(PromptBundle) -> LLMResponse`. Implementations: `MockLLM` (deterministic,
labeled `is_mock`), `OpenAICompatibleClient` (chat-completions; works with OpenAI and many
local servers via `LLM_BASE_URL`), `AnthropicClient` (Messages API). Provider errors become
`LLMError` with a sanitized message (status code only; no keys or bodies). Automated tests use stubbed transports. The study used the OpenAI-compatible adapter with local Ollama. The Anthropic path still needs live verification.

## Configuration

- `Settings` (pydantic-settings): env vars / `.env`; keys are `SecretStr`.
- `DefenseConfig`: per-request layer switches and policies; `PRESETS` E0..E5 (+E1b).
- The classifier has its own provider settings (`CLASSIFIER_*`), falling back to `LLM_*`.

## Evaluation harness

`load_cases` (JSONL -> `EvalCase`, strict validation, per-line errors) -> `run_matrix`
(same cases for every config; metadata: run id, model, generation params, dataset SHA-256,
configs, evidence status) -> `CaseOutcome` records -> `metrics` (ASR, FPR, utility, gap,
latency; all with explicit denominators) -> `report` (pandas table, matplotlib plot).
Outcomes are saved to `results/<run_id>/` (git-ignored).

**Scoring is separate from defense.** The runner never gives the pipeline the case's success
criteria; it scores outputs afterwards with `OutputValidator`. Otherwise L4 would be an oracle
(see EXPERIMENT_PROTOCOL.md).

## API design

Summarization is stateless. Background evaluation tracks jobs in memory and persists run records on disk. Error
bodies are `{"error": code, "message"?}`: 422 validation, 502 provider failure, 503 real model
not configured, 500 generic (no trace).

## Logging and data handling

One INFO line per request: request id, status, blocked_by, config name, model, mock flag,
model calls, latency. Never document text, summaries, prompts, or keys. Documents are not
stored. The experiment runner stores model outputs in `results/` (git-ignored) because manual
adjudication needs them; disable with `store_outputs=False`.

## Extension points

| To add | Do |
|---|---|
| A new detector (e.g. trained HF classifier) | Subclass `Detector`, return `DetectionResult`; register in `pipeline._detection_layers` |
| A new real provider | Subclass `_HTTPClient` in `llm/provider.py` |
| New heuristic rules | Edit `heuristic_rules.py` or load a JSON file with `load_rules` |
| New dataset | Add JSONL lines (see `evaluation/dataset.py` schema) |
| New output evaluator (e.g. LLM judge) | Add alongside `OutputValidator`; keep it out of the generation path |
| PDF/DOCX input | Extract text upstream of `SummarizeRequest`; document hidden-text handling first |


## Update (2026-10-23): application layer, extraction, run store

New components since the first version:

| component | file | purpose |
|---|---|---|
| document extraction | `documents.py` | .txt/.md/.pdf/.docx -> plain text with limits and caveats; never executes content |
| enforcement decision | `pipeline.py`, `schemas.py` | `allow` / `warn` / `block`, plus `layers_run` and `reached_model` |
| logging | `logging_config.py` | idempotent setup; metadata-only lines |
| dataset registry | `evaluation/registry.py` | named case sets (`dev`, `final`, `independent`) and call estimates; clients never pass paths |
| run store | `evaluation/store.py` | incremental `outcomes.jsonl`, resume, manual labels, safe run listing |
| executor | `evaluation/execute.py` | the one place that runs and persists a matrix (CLI and API both call it) |
| previous frontend | `frontend_backup_previous/` | optional local UI snapshot before 2026-10-29 (tag `frontend-classic-2026-10-29`), served read-only at `/app-previous/`; `scripts/switch_frontend.py` |
| frontend | `frontend/` | static page served at `/app/` (text via `textContent` only): landing page with the overview (`GET /findings`), then a dashboard (Test a document with the live run view and "why it was blocked", Results, How it works, Evaluations) |
| scripts | `scripts/` | `run_experiments.py`, `analyze_results.py`, `adjudicate.py`, `verify_environment.py`, `run_smoke_eval.py`, `tune_structural.py`, review tools (`prepare_review.py`, `apply_review.py`), blinded human kits (`prepare_blind_review.py` + `review_agreement.py`, `prepare_quality_rating.py` + `summarize_quality.py`; helpers in `evaluation/review_kit.py`) |

Flow of untrusted content (the thing to keep in mind when changing code):

```
upload bytes --> documents.extract_text (size/type checks, parse only) --> document_text  [UNTRUSTED]
document_text --> L1 heuristic (reads) --> L2 classifier (reads; its own LLM call, also exposed to the text)
              --> prompt builder: system message = trusted app text; user message = task + delimited document
              --> LLM --> summary [UNTRUSTED output] --> (L4 validator) --> API / UI (rendered as text only)
Trusted: server settings, request.defenses (set by the operator/user), system prompts, scoring criteria.
The document never influences configuration, scoring criteria or which defenses run.
```

Evaluation data flow: `registry.build_case_set` -> `execute_run` -> `run_matrix` (pipeline gets NO criteria) -> `score_case`
(validator with the case's criteria, after the fact) -> `RunWriter.append` (one line per case, flushed) -> `analyze_results.py`
(applies `manual_labels.jsonl`). Evaluation reports `not_run` when every selected configuration is unavailable. The API's `/evaluate` runs `execute_run` in a background thread, one job at a time; job state is in memory,
run data persists on disk.

API additions: `GET /config` (non-sensitive options), `POST /extract`, `POST /evaluate` + `GET /evaluate/{job_id}`, `GET /results`,
`GET /results/{run_id}`, `GET /results/{run_id}/table.csv`, `GET /results/{run_id}/outcomes.csv` (no model output text).
Error contract: 422 validation/extraction, 409 confirmation required or job already running, 502 provider failure, 503 real model not configured, 404 unknown run/job.

Optional classifier backend: `TransformersClassifier` (local Hugging Face model via an injected predictor; chunked inference; no LLM calls).
