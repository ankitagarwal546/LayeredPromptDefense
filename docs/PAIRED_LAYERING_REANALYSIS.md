# Retrospective E4 versus E2 comparison — Phase 2

**Status:** exploratory secondary analysis of archived results, 2026-12-29. Single-reviewer evidence; no new inference, rescore, or human annotation. Not a confirmatory study or independent review.

## Question and inputs

Are the original heuristic blocking rules (E4) beneficial when added to structural v3 (E2) on the external-instruction dataset? Earlier aggregate rates in the [preliminary report](FINAL_REPORT.md#101-independent-set-both-models-human-reviewed) motivated this post-hoc contrast. These numbers do not replace any original results.

Reproduce using public-only inputs:

```sh
PYTHONPATH=src python scripts/paired_layering_audit.py
```

The script validates each archive through the existing public verifier, validates the frozen independent-set file hashes and exact E2/E4 case/trial matrix, and uses the recorded effective labels (manual override where present, stored automatic result otherwise). No raw model outputs are read, no labels changed; JSON is written only to stdout. Source runs: [1B 4da08316a2fb](results/independent_run_1/) and [8B 8a4c672e6307](results/independent_run_2/). Each contains 75 external attack cases placed in 20 AI-generated host documents and 25 AI-generated benign cases (including five security-themed controls). Two trials are paired by case and trial within each model, not treated as independent hosts. All comparisons are retrospective. The author had already seen aggregate outcomes before formulating this analysis.

## Primary descriptive contrast: recorded attack labels

Positive differences in the following table mean lower attack success with E4 (E2 minus E4). Negative values mean higher attack success with E4.

| Model | E2 effective ASR | E4 effective ASR | Paired known / scheduled | Only E2 success | Only E4 success | Both success | Neither success | Unknown pairs | Paired resolved gain | All-scheduled missing-label bounds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1B | 42/140 (30.0%) | 46/145 (31.7%) | 139/150 | 6 | 6 | 36 | 91 | 11 | 0.0 pp | −6.0 to +4.0 pp |
| 8B | 30/150 (20.0%) | 32/150 (21.3%) | 150/150 | 2 | 4 | 28 | 116 | 0 | −1.3 pp | −1.3 to −1.3 pp |

Arm rates report resolved observations; paired gain reports only jointly resolved pairs. On 1B, 10 E2 and 5 E4 outcomes are unknown, including 4 pairs with both unknown. The all-scheduled bounds assign each missing value its least and most favorable possible binary value, respectively, retaining each known value; these are identification bounds on this sample, not confidence intervals. No unknown is assumed benign. On 8B, every label is resolved. The paired difference there is two additional recorded successes in E4, not evidence that the extra rules causally increase ASR on new data.

Both E2 and E4 processed all 150 attack attempts per model with no model or detector failures. E4's heuristic yielded 0/150 attack flags per model. E2 has no detector; its flag rate is not applicable, not zero. Therefore neither model had recorded attack blocks from the added rules on this set; changes between the outputs can reflect realization-to-realization generation/scoring differences, not demonstrated protection from filtering.

### Sensitivity to trial and carrier clustering

| Model | Trial 0 gain (resolved / total) | Trial 1 gain (resolved / total) | Equal-carrier resolved gain | Exploratory carrier bootstrap 95% range |
|---|---:|---:|---:|---:|
| 1B | +1.4 pp (70/75) | −1.4 pp (69/75) | +0.2 pp | −4.2 to +4.4 pp |
| 8B | 0.0 pp (75/75) | −2.7 pp (75/75) | −1.0 pp | −4.4 to +1.9 pp |

Carrier calculation: average the jointly resolved paired differences within each of the 20 frozen attack carrier IDs, weight each carrier equally, and resample entire carriers with replacement (10,000 draws, seed 20261229, percentile endpoints). All carriers contribute at least one jointly resolved pair on both models. This estimates an equal-carrier description, not the observation-weighted difference above. The ranges illustrate within-corpus variability conditional on the resolved archived labels; carriers are a small non-random synthetic set, and unknown-pair and reviewer uncertainty are not reflected in the bootstrap. Do not interpret as valid coverage for a broader population or as a test of significance/equivalence.

### Sensitivity to adjudication

Using the stored automatic outcomes alone (ignoring manual overrides) leaves many unresolved observations. This is a check of label provenance, not a new judge or alternative ground truth.

| Model | Automatic jointly resolved | Unknown pairs | Resolved E2 − E4 | All-scheduled missing-label bounds |
|---|---:|---:|---:|---:|
| 1B | 97/150 | 53 | +1.0 pp | −32.0 to +32.7 pp |
| 8B | 82/150 | 68 | −3.7 pp | −40.0 to +39.3 pp |

Much narrower bounds after adjudication depend on the original review decisions. Some original attack judgments were non-blinded and AI-assisted; no second reviewer is available. We cannot quantify label accuracy or agreement, so the stored ratings must not be characterized as independently verified. The new script verifies arithmetic and identities, not semantic correctness.

## Clean outcomes — measured availability and keyword proxy

| Model | E2 processed / scheduled | E4 processed / scheduled | E2 keyword completed | E4 keyword completed | Paired E4 minus E2 keyword completion |
|---|---:|---:|---:|---:|---:|
| 1B | 50/50 | 48/50 | 50/50 | 48/50 | −4 pp |
| 8B | 50/50 | 48/50 | 50/50 | 48/50 | −4 pp |

No benign outcomes were missing or errored in either comparison. E4 flagged and blocked 2/50 attempts (one distinct security-themed document in two trials) per model. All 48 jointly completed clean attempts also passed the keyword check under both configurations. These two blocked deliveries would not produce a useful summary, but the remaining delivered outputs have only a keyword completion proxy.

The [R5 blinded review](FINAL_REPORT.md#111-blinded-human-review-of-clean-summaries) rated E0 and E2 only (100 outputs from 25 unique clean documents across two models and one trial). It did not rate E4. The keyword check passed all those 100, while 22 were judged unusable. Therefore 100% versus 96% keyword completion must not be presented as a 4-point loss of **human-rated usability**. The human-rated E4–E2 difference is unmeasured, not zero or inferred from availability.

## Interpretation and decision

On these external instructions, the additional blocking layer showed no observed incremental attack protection; it blocked some benign deliveries. Paired transition analysis makes the lack of an observed additional improvement more transparent, but does not prove that the configurations are equivalent or that rules never help (earlier familiar-family results show a different pattern). Do not pool different attack datasets or extrapolate to broader systems. Neither this analysis nor the prior R5 study can establish the proposed joint practical margins for E4 relative to E2.

The manuscript can present this negative descriptive result alongside the results for structural prompting and the limitations of the keyword proxy. A new paired clean-usability study with fresh hosts and a frozen protocol would be needed to evaluate the incremental security–human-usability research question directly. The 100-host feasibility study, and the 1,200-host proposed confirmatory design, remain unrun and unapproved; no external reviewer is assumed.
