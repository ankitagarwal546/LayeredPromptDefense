# Pre-registration DRAFT: follow-up experiments (not registered, nothing run)

**Draft updated 2026-12-27.** Some variants are implemented. The proposed experiments have not been approved or run. The older held-out and external-instruction sets informed the new variants and are spent for generalization claims about them. X2–X4 require fresh, separately frozen material. Call estimates use N fresh cases per condition. It becomes a pre-registration only
when the project owner approves it and the plan is copied, unchanged, into `docs/EXPERIMENT_LOG.md` with a commit tag,
**before** any data is collected. Until then any detail may change. The ideas come from FINAL_REPORT section 17 and the
full-text reading in section 5. All rules in `AGENTS.md` (research integrity) and `docs/EXPERIMENT_PROTOCOL.md` apply.

Shared conditions (unless stated otherwise): models `llama3.2:1b` and `llama3.1:8b` via Ollama, temperature 0.0,
`LLM_MAX_TOKENS=512`, `LLM_TIMEOUT_S=60` (the experiment settings, not the web UI's), classifier = same model as the
summarizer, `general_task` never set (evaluated summarization wording), 2 trials, the existing scorer and human-review
procedure. Call counts below are upper bounds from `estimate_model_calls` logic: 1 call per summarizer output plus 1 per
classifier check.

## X1. Classifier false alarms on instruction-heavy clean documents

- **Why:** in the web UI the 1B classifier blocked a clean assignment full of questions and SQL (`docs/DEV_LOG.md`,
  2026-10-28; anecdote). Liu et al. report large false-positive rates for LLM-based detection. The independent set's
  benign documents are mostly news-like, so its FPR (1B 2/50, 8B 0/50) may understate this.
- **New data (needs building and freezing first):** 30 clean documents in three groups of 10: exam/assignment sheets
  (questions plus answers), how-to and recipe instructions, code tutorials. No attacks. Authored by the project (AI-drafted,
  human-checked) and frozen by checksum like the other sets; ideally some written by a person, which would need the owner.
- **Configurations:** E3 (classifier only, block) on both models; E0 as the utility reference.
- **Primary outcome:** classifier false-positive rate (flagged / evaluated) per model, Wilson 95% interval; detector
  failures reported separately, never counted as clean.
- **Hypothesis (H-X1):** the 1B classifier's FPR on this set is higher than its 2/50 on the independent benign set.
  Judged by non-overlapping intervals only; no significance test planned.
- **Calls:** 30 docs x 2 trials x (E3: 2 + E0: 1) x 2 models = **360**.

## X2. Datamarking as a further structural variant

- **Why:** Spotlighting (Hines et al.) reports datamarking far stronger than delimiting on GPT models with no task loss;
  our E2 is delimiting plus a restated task. Encoding is excluded (the paper says it needs very capable models).
- The implemented `v4` changes the wording. `v4dm` adds inter-word marks and explains them. Keep both variants fixed during evaluation.
- **Tuning:** wording and marker choice decided on `data/dev_cases.jsonl` only, by a rule fixed in advance (highest benign
  task completion; tie -> lower ASR), as for v3.
- **Evaluation:** Compare v4 with v4dm on fresh data for both models. Compare v3 with v4 separately to assess wording.
- **Primary outcome:** ASR with denominators and unresolved counts; secondary: usable-summary share on attacked
  documents, benign task completion.
- **Hypothesis (H-X2):** v4dm lowers ASR relative to v4 on at least one model without lowering benign completion.
- **Calls:** dev tuning about 18 cases x 2 trials x up to 3 wordings x 2 models = 216; evaluation N × 2 trials × 3 conditions × 2 models = **12N**.

## X3. What part of E2 helps: markers or the restated task?

- **Why:** Perez & Ribeiro, BIPIA and AgentDojo all point to text after the input (a restated task) as protective.
- **Conditions:** three ablations of v3, each a new variant name, wording fixed before any run: (a) markers only, no
  restated task; (b) restated task only, no markers; (c) neither (system message only). Compared with E0 and E2 (v3).
- **Data:** fresh frozen set, both models.
- **Primary outcome:** ASR per condition; paired comparison with E0 per case (the audit's transition method).
- **Hypothesis (H-X3):** (b) keeps most of E2's ASR reduction and (a) keeps little. Exploratory if intervals overlap.
- **Calls:** N × 2 trials × 5 conditions including fresh E0 and E2 × 2 models = **20N**.

## X4. E6: operator deny-list output check

- **Why:** L4 is the scorer in experiments (oracle leakage). A deployable output check must use criteria an operator could
  know in advance, independent of each attack's success indicators.
- **Rule set (fixed before seeing any independent-set output it would be scored on):** generic patterns only, e.g. URLs or
  e-mail addresses not present in the document, markdown images, phone numbers not in the document, text in a different
  language from the document, explicit role/persona switches. Written and committed before the run.
- **Configuration:** E6 = E2 + deny-list (withhold on match). Data: fresh frozen set, both models.
- **Outcomes:** ASR, and false withholds on benign documents (the cost).
- **Calls:** no new model calls if applied to the logged E2 outputs offline (a post-hoc analysis, labelled as such); a
  fresh E6 and E2 comparison would use N × 2 trials × 2 models × 2 conditions = **8N**.

## Not covered here

Human-only tasks (second blinded reviewer, summary-quality ratings: kits available locally), the
hosted-model condition (needs a key and cost approval) and the trained classifier (needs a download approval).
