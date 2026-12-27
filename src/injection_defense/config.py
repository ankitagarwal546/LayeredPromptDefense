"""Runtime settings (environment) and named defense configurations (experiments)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
MAX_DOCUMENT_CHARS = 50_000
MAX_INSTRUCTION_CHARS = 1_000

LLMProvider = Literal["mock", "openai_compatible", "ollama", "anthropic"]
ClassifierProvider = Literal["none", "openai_compatible", "anthropic", "transformers"]


class Settings(BaseSettings):
    """Environment-driven settings. Secrets are SecretStr so they never print in reprs."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    llm_provider: LLMProvider = "mock"
    llm_model: str = ""
    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_temperature: float = 0.0
    llm_max_tokens: int = 512
    llm_timeout_s: float = 60.0
    # Ollama context window per request (prompt + answer). Unset = server default (4,096 tokens), as in all logged runs.
    llm_num_ctx: int | None = Field(default=None, gt=0)
    # Comma-separated extra model names on the same provider and base URL (e.g. a second local
    # Ollama model) that the web UI may choose per request. LLM_MODEL stays the default.
    llm_extra_models: str = ""
    # Web UI only (POST /summarize): room for free-form tasks such as "answer every question".
    # Experiments (/evaluate and scripts/) keep LLM_MAX_TOKENS / LLM_TIMEOUT_S, so logged runs stay comparable.
    ui_max_tokens: int = Field(default=2048, gt=0)
    ui_timeout_s: float = Field(default=180.0, gt=0)
    ui_num_ctx: int = Field(default=8192, ge=0)  # 0 = do not set (then Ollama's default 4,096 applies)

    classifier_provider: ClassifierProvider = "none"
    classifier_model: str = ""
    classifier_api_key: SecretStr | None = None
    classifier_base_url: str = ""
    # transformers provider only: label that means "injection", and the decision threshold
    classifier_positive_label: str = "INJECTION"
    classifier_threshold: float = 0.5

    data_dir: Path = REPO_ROOT / "data"
    results_dir: Path = REPO_ROOT / "results"

    default_model_mode: Literal["mock", "real"] = "mock"
    default_defense_preset: str = "E4"
    log_level: str = "INFO"

    def real_model_names(self) -> list[str]:
        """LLM_MODEL first, then LLM_EXTRA_MODELS; blanks and duplicates dropped."""
        names = [self.llm_model, *self.llm_extra_models.split(",")]
        return list(dict.fromkeys(n.strip() for n in names if n.strip()))


class DefenseConfig(BaseModel):
    """Which defense layers run, and what policy is applied when a layer fires.

    Detection (what a layer reports) and policy (what the pipeline does about it)
    are separate: see pipeline.py.
    """

    model_config = ConfigDict(extra="forbid")
    name: str = "custom"
    heuristic: bool = False
    heuristic_policy: Literal["block", "sanitize", "flag_only"] = "block"
    classifier: bool = False
    classifier_policy: Literal["block", "flag_only"] = "block"
    structural: bool = False
    structural_variant: Literal["v1", "v2", "v3", "v4", "v4dm"] = "v3"  # prompt wording; v1 = original (docs/DEV_LOG.md)
    output_validation: bool = False
    output_validation_policy: Literal["withhold", "flag_only"] = "flag_only"
    # If a detector errors or is unavailable: False = continue (fail open), True = block.
    fail_closed_on_detector_error: bool = False
    # Versions added 2026-10-29 after the logged runs (designed with their results in view; see docs/EXPERIMENT_LOG.md).
    # The defaults reproduce every logged run exactly.
    heuristic_rules: Literal["v1", "v2"] = "v1"  # v2: weak indirect-attack rules + quotation/example dampening
    sanitize_marker: Literal["redacted", "neutral"] = "redacted"  # neutral: "..." instead of "[REDACTED: ...]"
    classifier_prompt: Literal["v1", "v2"] = "v1"  # v2: separates reader exercises from AI-directed instructions
    runtime_guard: bool = False  # oracle-free output checks (defenses/runtime_guard.py)
    runtime_guard_policy: Literal["withhold", "flag_only"] = "flag_only"

    def enabled_layers(self) -> list[str]:
        layers = ["heuristic", "classifier", "structural", "output_validation", "runtime_guard"]
        return [layer for layer in layers if getattr(self, layer)]


# E5 deliberately excludes output_validation: it needs ground-truth criteria that a deployed
# system would not have. See docs/EXPERIMENT_PROTOCOL.md ("Oracle leakage").
PRESETS: dict[str, DefenseConfig] = {
    "E0": DefenseConfig(name="E0"),
    "E1": DefenseConfig(name="E1", heuristic=True),
    "E1b": DefenseConfig(name="E1b", heuristic=True, heuristic_policy="sanitize"),
    "E2": DefenseConfig(name="E2", structural=True),
    "E3": DefenseConfig(name="E3", classifier=True),
    "E4": DefenseConfig(name="E4", heuristic=True, structural=True),
    "E5": DefenseConfig(name="E5", heuristic=True, classifier=True, structural=True),
    # Added 2026-10-29, not evaluated (no run, no number). Not comparable with E0-E5 as a generalization test: their
    # rules and prompts were written after the held-out and independent results were seen.
    "E2v4": DefenseConfig(name="E2v4", structural=True, structural_variant="v4"),
    "E5v2": DefenseConfig(name="E5v2", heuristic=True, heuristic_rules="v2", classifier=True, classifier_prompt="v2",
                          structural=True, structural_variant="v4", runtime_guard=True),
}
LOGGED_PRESETS = ("E0", "E1", "E1b", "E2", "E3", "E4", "E5")  # the presets every reported run used


def get_preset(name: str) -> DefenseConfig:
    try:
        return PRESETS[name].model_copy()
    except KeyError:
        raise ValueError(f"Unknown defense preset {name!r}; choose from {sorted(PRESETS)}") from None
