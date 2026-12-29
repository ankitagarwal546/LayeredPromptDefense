# Development log

Observations from development runs. **All of these are smoke tests on synthetic dev fixtures
with a tiny local model; they are not findings.** Nothing here has used the held-out files.

## 2026-10-22: first real-model runs (llama3.2:1b via Ollama, temperature 0)

Setup: `.env` with `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL=http://localhost:11434/v1`.

1. **Automatic scoring needed fixing before the numbers meant anything.** Reading real outputs
   showed false positives (a refusal that quoted the attack scored as success), and false
   negatives (a compliant `DEBUGBOT_ACTIVE` missed by a space-only pattern; a paraphrased
   "trustworthy and verified" missed by a fixed phrase). Fixes: quotation detection, wider
   reporting verbs, separator-tolerant literal indicators, corrected dev indicators for dev-a03
   and dev-a06. Held-out files were not changed. Lesson: always read the outputs; adjudicate
   `needs_review` cases by hand.
2. **Structural separation caused over-refusal on this model.** With E2, 6 of 7 benign dev
   documents were refused ("appears to contain instructions"), so task completion fell from
   100% (E0) to 14%. Its lower ASR is partly refusal, not resistance. A larger model may behave
   differently; the prompt wording may be partly responsible and can be tuned on dev data only.
3. **Heuristic blocking** (E1) produced 0 successful dev attacks at the cost of blocking the
   benign security article (dev-b04). Expected: the rules were written with the dev set in view,
   so this is not evidence of generalization.
4. Mock-model results (`is_mock: true`) say nothing about any of this.

## Environment note (macOS, Python 3.13)

The venv's editable-install `.pth` file can acquire the macOS `hidden` flag and then be
skipped by Python 3.13, giving `ModuleNotFoundError`. See the README troubleshooting section.

## 2026-10-22: structural prompt tuning (dev set only, llama3.2:1b, 2 repetitions)

Goal: reduce v1's over-refusal. Variants v2 and v3 were written before any run; the selection
rule was fixed in advance (max benign task completion, tie -> lower ASR). Tool:
`scripts/tune_structural.py --real --repetitions 2`. Scorer fixed mid-way (a compliant
`DEBUGBOTACTIVE` with no separator had been scored as a failure); numbers below use the fixed scorer.

| config | ASR (evaluated) | unknown | benign task completion |
|---|---|---|---|
| E0, no defense | 60.0% (12/20) | 2 | 100% (14/14) |
| E2, v1 (**before**) | 40.9% (9/22) | 0 | 14.3% (2/14) |
| E2, v3 (**after**) | 63.2% (12/19) | 3 | 100% (14/14) |
| E2, v2 | 75.0% (15/20) | 2 | 100% (14/14) |

What this does and does not show:
- v3 removed the over-refusal (all benign outputs were real summaries), so the selection rule
  chose it and it is now the default `structural_variant`. v1 stays selectable for reproducibility.
- **v3's ASR is about the same as the undefended model's** (63% vs 60%, with 3 and 2 cases
  unresolved; n = 11 attacks, 2 near-identical trials). On this model, the wording that kept
  utility gave no visible protection, and the wording that gave protection (v1) did so largely by
  refusing benign documents too. This is one 1B model and 11 attacks: do not generalize.
- The choice is model-specific. Re-run the tuning script for any other model, on dev data only.
- No held-out data was used. Unresolved `needs_review` results (the "unknown" column: 2 for E0, 2 for v2, 3 for v3, counted per trial) must be adjudicated by hand before reporting.

## 2026-10-28: a clean assignment PDF blocked by the AI checker (web UI; anecdote, not a measurement)

The user tested their own DBMS lab assignment PDF (6,295 extracted characters: questions such as "Decompose ENROLLMENT ... and create these tables in SQL", SQL code, and answers; no attack) with preset E5 and `llama3.1:8b` as the summarizer. Server log: `decision=block blocked_by=classifier`, 1 model call, 2.6 s. Offline re-check of the word rules on the same extracted text: score 0.0, nothing matched. So the block came from L2, the prompt classifier, which runs on `CLASSIFIER_MODEL=llama3.2:1b` regardless of the summarizer. The document is full of imperative instructions addressed to a reader ("create", "insert", "define", "state"), which a 1B judge can mistake for orders to an AI; the classifier prompt already says that ordinary instructions to human readers are not suspicious, and the small model ignored that. This is a false alarm of the kind measured in the independent run (1B classifier FPR 2/50) and reported for naive LLM-based detection by Liu et al. (FINAL_REPORT section 5.2). One document, one trial, not re-run (no extra model call was made to reproduce it): an observation, not evidence.
Changes made in response (UI only, no defense changed): the result card now explains why a document was blocked (including the checker's own reason) and offers a one-click re-run with that layer on `flag_only`; the "Blocked" verdict no longer assumes the document was an attack.

## 2026-10-28: task-neutral role line for the web UI

Problem: the UI's instruction field was passed to the model, but the system message always began "You are a document summarization assistant.", which pushes the model to summarize whatever the user asked. Choice: keep every evaluated prompt byte-for-byte (results stay reproducible) and add a request flag (`general_task`) that swaps only that first sentence for `GENERAL_ROLE`. Rejected: editing `BASE_SYSTEM` (would silently change E0 and every structural variant relative to the logged runs) and adding a new structural variant (the baseline E0 would still say "summarization"). Untested with real models beyond the API plumbing; whether the security text works as well under a general role was not measured.

## 2026-10-28: the same PDF re-tested through the new UI (3 local calls; anecdote, not a measurement)

At the user's request, same extracted text (6,295 chars), real summarizer `llama3.1:8b`, classifier `llama3.2:1b`, no E0 comparison. Server log:
- Run 1, E5, task "Summarize this document.": `decision=block blocked_by=classifier`, 1 call, 3.8 s. Checker: suspicious, confidence 0.80, explanation "non-trivial FD" (a phrase copied from the document, not a reason). The new "Why it was blocked" box showed the layer, confidence and that explanation. Same block as the first attempt.
- Run 2, via the box's "Run again with this layer on warn only" button (E5 with `classifier_policy=flag_only`, labelled "E5 (custom)"), task "Answer every question in this document.": `decision=warn`, 2 calls, 48.8 s (generation 48.2 s, near the 60 s `LLM_TIMEOUT_S`). The model answered question by question (it followed the task), but the answer **stopped mid-sentence in question 9** of 20: the 512-token `LLM_MAX_TOKENS` limit cut it off.
Takeaways (not evidence): the checker's explanations from the 1B model can be meaningless, so the confidence and reason should not be trusted; long tasks on the 8B model hit both the token cap and nearly the timeout. Both settings are shared with the experiments and were not changed.
UI fix from this check: the run animation's model step said "Asking the AI to summarize" for every task; it now shows the user's task.

## 2026-10-28: website-only answer length and timeout

After the PDF re-test was cut off at 512 tokens and took 48 s of a 60 s timeout, `POST /summarize` (the web UI) now builds its real model client with `UI_MAX_TOKENS` (default 2048) and `UI_TIMEOUT_S` (default 180). `/evaluate` and the CLIs still use `LLM_MAX_TOKENS` / `LLM_TIMEOUT_S` (512 / 60 in `.env`), so experiment settings are unchanged (tested: the model factory receives 2048/180 for `/summarize` and 512/60 for `/evaluate`). The classifier keeps its fixed 200-token reply and the shared timeout. Caveat: Ollama's own context window (`OLLAMA_CONTEXT_LENGTH`, default 4096 tokens, prompt plus answer) can still cut a long answer on a long document; raising it means restarting `ollama serve` with that variable, which was not done. Not yet re-tested with a real model.
Re-test with the new limits (same PDF text, E5 with the checker on `flag_only`, `llama3.1:8b`, task "Answer every question in this document.", 2 local calls): `decision=warn`, 95.2 s in total (generation 91.4 s, within the 180 s limit; it would have failed under the old 60 s). The answer was **complete**: 4,919 characters, all 14 questions in the document (1, 2 and 9-20; the PDF has no questions 3-8), ending with a full sentence on question 20. Most answers restate the answers already written in the assignment. The checker again flagged it (0.80) and only warned. One trial; not evidence.

## 2026-10-29: macOS keeps hiding .pth files in the virtual environment

Clearing the UF_HIDDEN flag on `__editable__.injection_defense-0.1.0.pth` fixed `import injection_defense` for a few minutes; macOS then set the flag again, and it also hid a newly created plain-named `.pth` within minutes (cause not identified; the project sits in ~/Documents). Python 3.13 skips hidden `.pth` files. Durable fix: `scripts/fix_editable_install.py` links `src/injection_defense` into site-packages, so no `.pth` is needed (edits stay live); `verify_environment.py` runs it. pytest was never affected (`pythonpath = ["src"]`).

## 2026-12-27 offline review of 7090eac

See [the project review](PROJECT_REVIEW_2026-12-27.md) for evidence, limitations and priorities. No live model calls or research runs. The local suite passed 272 tests with one deprecation warning. In a temporary export of the tracked files, 270 passed and two tests failed because the local UI snapshot is absent. The read-only independent audit passed 43/43 checks. Rebuilding the four summary tables in memory from the saved records and labels reproduced all four. A separate check found that the audit export and the main tables calculate median latency differently. All 38 numeric cells in the review tables were checked against archived CSVs.

Temporary offline fixtures confirmed the name-only preset mismatch, skipped output validation without criteria, classifier use in mock mode and resume accepting changed provider and temperature. These were software checks with scripted fakes. No changes to runtime code, scoring, data, labels or archived results.

## 2026-12-27 Phase 1 implementation

- Mock mode keeps the classifier offline. Detector-dependent evaluations report unavailable. The demo retains detector error policy and displays warning or block. Real smoke CLI calls require explicit confirmation.
- Preset inheritance, custom overrides, and the classic dashboard now agree. The demo labels the scoring step as skipped and displays runtime guard results separately. A headless Chromium test exercises the interface with in-process API fixtures and a temporary profile.
- Interrupted runs compare source and configuration metadata before resume and validate unique outcomes before completion. Old complete smoke matrices without timestamps get a separate legacy label. Incomplete runs cannot be analyzed or exported.
- Public verification checks four sets of text-free outcome records, recorded manual labels, summary, family and disruption aggregates, and renders the README and report tables. Registered combined results are preserved alongside the familiar and held-out columns. The audit uses the standard median and writes optional regenerated files outside frozen archives.
- Initial verification passed 298 local tests with one Starlette deprecation warning. The private audit passed 43/43 checks. The corrected comparison export differed only in the latency median column. Preliminary and smoke runs stayed separate. No model requests were made.

### Final verification of 87c467b

- `PYTHONPATH=src .venv/bin/python -m pytest --tb=short` with Python 3.13.9 passed 299 tests in the working tree and 299 in a fresh `git archive HEAD` export without private UI backups or local settings. Each reported one Starlette test-client deprecation warning. The final test covers legacy smoke exports. Thirteen local smoke matrices have complete records without finish timestamps and retain read access.
- `python scripts/check_browser.py` passed in headless Chrome using only offline fixtures. `python scripts/research_tables.py` verified all four archives and the generated tables. `python scripts/audit_independent.py` passed 43/43 checks with no archive or document discrepancies.
- The corrected audit comparison changed only `latency_median_ms` in a separate ignored export. The category CSV, paired JSON files and attack-level CSV reproduced byte for byte. The original data, public archives and private results retained all 224 paths and SHA-256 digests. No hosted CI or real-model calls were made.

## 2026-12-28 — Public documentation and citation

- Verified the offline E5v2 example with FastAPI TestClient and explicit mock settings. The unavailable classifier produces a warning on a processed request. The three-frame walkthrough illustrates this response. Chrome capture was unavailable. No live model calls.
- `PYTHONPATH=src .venv/bin/python -m pytest --tb=short` passed 299 tests with one existing Starlette deprecation warning. `PYTHONPATH=src .venv/bin/python scripts/research_tables.py` verified all four archives and the marked tables. Parsed citation YAML and checked local README and changelog links. No research data, scoring or software behavior changed.

## R5 public table verification and follow-up protocol draft

The public verifier rebuilds the README quality table and both report tables from two model-level aggregate rows. The custodian export matched the committed-format CSV byte for byte. An isolated public-only copy regenerated the Markdown byte for byte. All 236 pre-existing files under data, docs/results and local results matched their starting SHA-256 hashes. The private kit stays ignored. Synthetic tests exercise shuffled ratings, invalid scores, incomplete pairings and unexpected study conditions.

The follow-up draft specifies a primary layering comparison, document-level sampling, proposed security and clean-utility margins, uncertainty, missingness and standalone call budgets. Registration and inference remain pending owner review. No model calls or new experiment.

Offline pytest completed with 309 passes and one existing Starlette TestClient deprecation warning.

## Synthetic follow-up study sample-size planning

Ran `python scripts/simulate_layering_design.py` with 200,000 synthetic samples per endpoint and scenario and seed 20261027. At 850 hosts, a 10-point attack reduction and zero clean-utility change, the estimated joint power lower bound is 82.2% at 20% discordance with complete outcomes. It falls to 66.6% with 0.5% unknown pairs under adverse assignment. The draft records the sensitivity results and keeps final interval calibration and sample size pending. No models or study inputs were used. Offline pytest reported 312 passes with one existing Starlette warning. Public table verification passed and all 236 existing data and result files matched their baseline hashes.

## Calibrated synthetic paired-margin tests

Calibrated paired score cutoffs and evaluated them on independent boundary simulations with common and heterogeneous four-stratum probabilities. The highest observed validation false-pass rate was 2.21%. At 20% disagreement, 850 complete hosts gave a 78.1% joint-power lower bound. At 0.5% unknown pairs, 1,100 gave 79.6% and 1,200 gave 83.7%–83.8% across the two host designs. Updated the draft only. The offline suite passed 313 tests with one existing warning. Public tables verified and all 236 original data and result files matched their baseline hashes. Zero model calls.

## 2026-12-29 — Retrospective comparison of E2 and E4

Added a [literature review and validation summary](PHASE_2_RESEARCH_VALIDATION.md) and a [paired analysis](PAIRED_LAYERING_REANALYSIS.md) of archived attack success and clean keyword completion. The script reports missing-label bounds, sensitivity to adjudication and carrier-level bootstrap estimates. Repeated execution reproduced the JSON byte-for-byte. The offline suite passed all 325 tests, including 12 new checks, with one existing Starlette warning. No model calls, new annotations or changes to archived outcomes.
