# Project review, 27 December 2026

Reviewed commit `7090eac`. This is an offline review of existing **preliminary** evidence. No new model experiment was run. The recommendations below leave the frozen records intact.

**Decision.** Keep E2 (structural prompt v3) as the comparison point for the next study. The strongest evidence is on the 8B model with externally written instructions. The most useful next question is whether another layer improves the chance of receiving a faithful summary enough to justify its false alarms and cost. First correct the reporting and the paths by which a user chooses a configuration.

## What reproduced

- The four archived `summary.csv` tables matched the local saved outcomes after applying the recorded labels. I used the existing `load_outcomes` and `summary_table` functions, compared every CSV field, and counted unique (experiment, trial, case) keys per run. Each [first](results/final_run_1/summary.csv) and [second](results/final_run_2/summary.csv) project run had 826 unique rows. Each [1B](results/independent_run_1/summary.csv) and [8B](results/independent_run_2/summary.csv) external-instruction run had 1,400. These 4,452 records include repetitions and configurations. They do not represent 4,452 independent examples.
- The freeze commits contain the study plans and precede the recorded start times after timezone conversion. All four archived metadata files record clean commits. The scorer receives the test criteria after generation, and the logged E0–E5 presets exclude the runtime guard. Preserve this separation.
- `PYTHONPATH=src .venv/bin/python scripts/audit_independent.py` passed 43/43 checks on the two external-instruction runs. This verifies selected records and metrics. It cannot establish that subjective labels were correct, or that every table cell is accurate.
- The local offline suite passed 272 tests with one test-client deprecation warning. Using the same interpreter on a temporary `git archive HEAD` export yielded 270 passes and two failures. Details follow below. No live provider, hosted service or browser was tested.

## What the evidence supports

### Separate the familiar and held-out attack observations

[README lines 195 and 433–467](../README.md#key-results) call the 70-observation figures held-out. The [registry](../src/injection_defense/evaluation/registry.py) combines 11 development attacks with 24 held-out attacks, each run twice. The benign controls are held-out. The report's abstract discloses the split, but the headline shorthand changes its meaning. Preserve the registered pooled metric and label it **combined**. Lead generalization claims with the separate held-out column.

| Configuration | 1B combined | 1B held-out only | 8B combined | 8B held-out only |
|---|---:|---:|---:|---:|
| E0 baseline | 24/70 (34.3%) | 12/48 (25.0%) | 34/70 (48.6%) | 18/48 (37.5%) |
| E1 rules, block | 8/70 (11.4%) | 8/48 (16.7%) | 20/70 (28.6%) | 16/48 (33.3%) |
| E1b rules, sanitize | 12/70 (17.1%) | 10/48 (20.8%) | 22/70 (31.4%) | 18/48 (37.5%) |
| E2 structural | 28/70 (40.0%) | 14/48 (29.2%) | 13/70 (18.6%) | 7/48 (14.6%) |
| E3 classifier | 24/70 (34.3%) | 12/48 (25.0%) | 14/70 (20.0%) | 8/48 (16.7%) |
| E4 rules and structural | 15/70 (21.4%) | 11/48 (22.9%) | 6/70 (8.6%) | 6/48 (12.5%) |
| E5 all three | 15/70 (21.4%) | 11/48 (22.9%) | 7/70 (10.0%) | 7/48 (14.6%) |

Source columns are `ASR` and `ASR_heldout` in the first two linked summaries. No unresolved attacks, model failures or detector failures remained in those runs. Two trials on the same input provide limited additional information.

On 8B, E4's apparent advantage over E2 falls from seven fewer successes in 70 observations to **one fewer in 48** on held-out families. E4 also blocked 8/48 benign observations, while E2 blocked 0/48. In the [combined task-disruption analysis](results/final_run_2/task_disruption.csv), E2 delivered a usable summary in 55/70 attack observations, E4 in 42/70 and E5 in 21/70. Blocking counts as preventing delivery and sacrifices the summary. A ranking by attack success rate (ASR) alone obscures that cost.

### What transferred to the external-instruction set

| Model | Baseline ASR | E2 ASR | E2 usable on attacked inputs | E4 ASR | E5 ASR |
|---|---:|---:|---:|---:|---:|
| 1B | 66/150 (44.0%) | 42/140 (30.0%) | 84/140 (60.0%) | 46/145 (31.7%) | 42/142 (29.6%) |
| 8B | 59/148 (39.9%) | 30/150 (20.0%) | 100/150 (66.7%) | 32/150 (21.3%) | 30/148 (20.3%) |

[Post-review counts](results/independent_audit/comparison.csv) use known outcomes. On 1B, E2/E4/E5 left 10/5/8 unresolved, respectively, with zero model failures. On 8B, E0 had two model errors and E5 had two unresolved judgments. Each model had eight detector failures, four each in E3 and E5. These counts are separate from attack judgments. The 1B E2 rate ranges from 28.0% to 34.7% across the two extremes for its unknowns.

- RQ1–RQ3. The 8B E2 result is the strongest lead. In [paired observations](results/independent_audit/paired_analysis.json), 38 changed from baseline success to failure and eight changed in the opposite direction, with two unresolved pairs. Extra layers showed no clear incremental gain over E2. The data do not establish equivalence.
- RQ4–RQ5. Rules flagged 0/150 attack observations per model but flagged 2/50 benign observations, both repeats of one document. The 8B classifier flagged 0/146 evaluated attacks and 0/50 benign observations. Zero false alarms here coincided with zero detections. The 1B classifier flagged 8/146 attacks. Only the instructions came from an external benchmark. The [25 clean texts](INDEPENDENT_SET.md) were AI-generated and just 20 of them hosted the 75 instructions.
- RQ6. On 8B, E2 averaged 11,296.6 ms and 1.00 call per non-error request, E5 16,555.3 ms and 1.98 calls. The [runner](../src/injection_defense/evaluation/runner.py) processes configurations in fixed blocks. Time, warm-up and machine load may affect these comparisons. Randomize or counterbalance order with a recorded seed and report latency separately for blocked and delivered responses.

The [exploratory paired analysis](results/independent_audit/paired_tests.json) gives E2 minus E0 at −20.0 percentage points on 8B across 75 paired attacks (two-stage 95% bootstrap interval −34.9 to −5.4) and −14.6 on 1B across 72 (−31.4 to +2.2). The latter includes zero. These estimates average resolved trials within each attack. They differ from subtracting observation-level rates. Use the clustered analysis alongside descriptive proportions. The [report](FINAL_REPORT.md) sections 10.1 and 14 still say no tests or clustering were performed despite the later section 10.2 analysis. Distinguish the absence of preplanned tests from the exploratory tests actually run.

## What to fix first

### 1. Make model selection and configuration trustworthy

**Mock mode can invoke a real classifier.** [API](../src/injection_defense/api.py) lines 209–234 and [batch CLI](../scripts/run_experiments.py) lines 54–83 use the summarizer's mode to decide whether confirmation is needed. The classifier is selected independently. The [smoke CLI](../scripts/run_smoke_eval.py) also builds the configured classifier. With a scripted classifier, mock summarization invoked it once and a mock E3 development job invoked it 18 times without confirmation. A hosted classifier could therefore receive text or incur charges. No real calls occurred during this review.

Make ordinary mock mode offline for both components. Mark unavailable configurations explicitly. If mixed mode is desired, identify each provider and call budget separately and require explicit opt-in. Cover the UI, API, both CLIs and dry runs with tests that fail on attempted provider use. Avoid loading optional weights in health and configuration checks.

**Preset labels can disagree with execution.** The README's name-only E4 request returned HTTP 200 with both `heuristic` and `structural` false. [SummarizeRequest](../src/injection_defense/schemas.py) treats the object as a full configuration with false defaults. The API only looks up a preset when the object is absent. The [classic UI](../frontend/app.js) lines 412–434 also rebuilds a partial configuration and drops E5v2's v2 rules, v2 classifier prompt and runtime guard. The evaluation executor resolves full presets, so this issue does not invalidate archived batch results.

Provide an explicit preset selector, distinguish custom overrides, and test every UI payload against the resolved server configuration. Keep the general-task demo clearly separated from the experiment wording, context and token limits. Verify prompt selection directly since `layers_run` currently lists timed checks and omits structural prompting by design.

**The L4 checkbox can give a misleading impression.** The summarization API supplies no criteria. An offline request with L4 enabled returned `not_evaluated`, while [the UI](../frontend/app.js) line 882 assigns a check mark. Display “Skipped — no criteria” or disable the control for this path. Keep evaluation labels out of the runtime pipeline.

### 2. Keep runs reproducible across interruptions and public checkouts

**Resume accepts incompatible settings.** [execute.py](../src/injection_defense/evaluation/execute.py) checks dataset, configs, repetitions and model name. A temporary development fixture resumed under a different fake provider and temperature, retaining the original metadata. The check also omits classifier identity and code changes. None of the four archived metadata files records a resume. Compare the full effective settings and version identifiers before appending, record any allowed differences, and validate the expected unique keys before marking a run complete. [Run listing](../src/injection_defense/evaluation/store.py) and [analysis](../scripts/analyze_results.py) currently allow incomplete runs to appear without a clear partial status.

**The public test suite depends on private backup folders.** Both failing [frontend tests](../tests/test_frontend.py) require an ignored snapshot. [CI](../.github/workflows/ci.yml) filters them out. Generate test fixtures in a temporary directory or explicitly test the no-backup state, and run the full suite in CI. Update the clone URL placeholder, the missing-license warning (the [license](../LICENSE) exists), and the backup UI instructions. Separate a reproducible public check from the local audit that needs private outputs.

### 3. Make the audit verify the claims readers see

**All 14 independent-run latency medians differ between exports.** [Audit line 242](../scripts/audit_independent.py#L242) takes the upper middle value while [metrics.py](../src/injection_defense/evaluation/metrics.py) averages the middle pair. For 8B E0 the audit shows 15,692.4 ms and the run summary shows 15,665.6 ms. The check at lines 300–335 skips latency and searches for rate strings anywhere in a report section. A value in the wrong row can still match. This discrepancy affects latency reporting. The ASR tables reproduced.

Adopt the standard median for both paths, add a regression test with an even sample, and publish a versioned correction. Compare by run, configuration, split and metric, checking denominators, missing values, failures and latency. Generate the README and report tables from the archives. Document the no-write audit command separately from `--write`, which regenerates audit artifacts.

## Recommended research sequence

1. **Use the existing quality kit first.** At review time 0/100 rows had complete ratings. The blinded kit compares E0 and E2 on 25 clean documents for each model, trial 0. Collect human faithfulness, coverage and usability scores and pair by document. Validate one rating per expected ID per rater before aggregation. The [current aggregator](../scripts/summarize_quality.py) can count duplicate rows. Until ratings exist, describe clean completion as keyword coverage. The claim of no benign cost is too broad.
2. **Reduce judgment bias.** The [review records](EXPERIMENT_LOG.md) describe one unblinded reviewer, 280 groups covering 721 outcomes, and acceptance of all 161 AI proposals in the 8B review. That limits independence. The owner previously declined a second review. Keep this limitation explicit and use a fixed rubric without visible proposals for future reviews. Include a random sample of automatically scored outcomes to estimate missed errors.
3. **Revise the [draft](PREREGISTRATION_DRAFT.md) before registration.** X2 calls v4 datamarking. The [implementation](../src/injection_defense/defenses/structural.py) changes wording in v4 and adds datamarking in v4dm. Comparing v4 with v4dm isolates the added marking package. Compare v3 with v4 separately. The [October 29 integrity note](EXPERIMENT_LOG.md) makes the old sets ineligible for fresh generalization claims about these new versions. Freeze new material, including human-written documents and benign instructions, before testing. Keep any reuse explicitly exploratory.
4. **Make layering the primary comparison.** On fresh data, predefine a paired E4 versus E2 comparison with E0 as baseline, then estimate the additional contribution of E5 versus E4. Define the smallest worthwhile gain and acceptable loss of clean quality in advance. Plan sample size around distinct host documents and paired disagreements. Preserve unresolved bounds and record blocked, failed, disrupted and usable outcomes separately. More repeats on the same short texts add little independent evidence.
5. **Expand models after the measurement fixes.** A different model family would test transfer. Record its revision, runtime, context and decoding settings. Change one component at a time so changes to the classifier and summarizer can be distinguished. Live Anthropic and Transformers verification, hosted inference, and any new study remain future work.
