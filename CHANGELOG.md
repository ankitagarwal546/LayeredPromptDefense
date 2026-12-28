# Research snapshots

## Unreleased

The Python package declares version `0.1.0` in [pyproject.toml](pyproject.toml). These notes describe the current development tree. The study used the earlier snapshots below.

- The dashboard distinguishes preset settings from custom overrides. Mock requests report an unavailable classifier without contacting a real model.
- The evaluation runner checks checkpoint compatibility before resuming work.
- The [README](README.md#evidence-guide) connects each comparison to its archive and explains how to verify the published tables offline.
- [Software citation metadata](CITATION.cff) and a [mock walkthrough](README.md#offline-demo) are available.

## Frozen study revisions

| Revision | Purpose | Saved evidence |
|---|---|---|
| [final-run-1-freeze](https://github.com/ankitagarwal546/LayeredPromptDefense/tree/final-run-1-freeze) | Project-authored cases, Llama 3.2 1B | [Run 1](docs/results/final_run_1/) |
| [final-run-2-freeze](https://github.com/ankitagarwal546/LayeredPromptDefense/tree/final-run-2-freeze) | Project-authored cases, Llama 3.1 8B | [Run 2](docs/results/final_run_2/) |
| [independent-freeze](https://github.com/ankitagarwal546/LayeredPromptDefense/tree/independent-freeze) | External instructions, Llama 3.2 1B and dataset freeze | [Independent run 1](docs/results/independent_run_1/) |
| [fd66e17](https://github.com/ankitagarwal546/LayeredPromptDefense/commit/fd66e17f7bbc70a3dd667f12a7a2490dc2d41f25) | Same external set, Llama 3.1 8B | [Independent run 2](docs/results/independent_run_2/) |

For exact code and model settings, use each archive's metadata and the [experiment log](docs/EXPERIMENT_LOG.md). Findings are preliminary. See the [audit](docs/RESULTS_AUDIT.md) before interpreting latency estimates.
