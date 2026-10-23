import json
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, Dict, Optional

SEARCH_MODES = ("agent", "router", "hybrid", "keyword", "semantic")
_CONFIG_PATH = Path(__file__).with_name("config.json")


@dataclass(frozen=True)
class AgentConfig:
    tau_kw: float = 0.8
    delta_kw: float = 0.2
    tau_sem: float = 0.7
    delta_fused: float = 0.12
    agreement_min: float = 1 / 3
    rerank_top_k: int = 20
    rerank_enabled: bool = True
    latency_budget_ms: int = 1500
    max_steps: int = 4
    candidate_pool: int = 50
    recent_days: int = 14
    week_start: str = "Monday"

    @classmethod
    def load(cls, path: Optional[str] = None) -> "AgentConfig":
        target = Path(path) if path is not None else _CONFIG_PATH
        if not target.exists():
            return cls()

        with target.open("r", encoding="utf-8") as config_file:
            values = json.load(config_file)
        if not isinstance(values, dict):
            raise ValueError("Agent config must contain a JSON object.")

        allowed = {field.name for field in fields(cls)}
        unknown = set(values) - allowed
        if unknown:
            raise ValueError(f"Unknown agent config key(s): {', '.join(sorted(unknown))}")

        config = cls(**values)
        config.validate()
        return config

    def validate(self) -> None:
        for name in ("tau_kw", "delta_kw", "tau_sem", "delta_fused", "agreement_min"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1.")

        integer_ranges = {
            "rerank_top_k": (1, 30),
            "latency_budget_ms": (1, None),
            "max_steps": (1, None),
            "candidate_pool": (1, None),
            "recent_days": (1, None),
        }
        for name, (minimum, maximum) in integer_ranges.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
                raise ValueError(f"{name} must be an integer greater than or equal to {minimum}.")
            if maximum is not None and value > maximum:
                raise ValueError(f"{name} must be no greater than {maximum}.")

        if not isinstance(self.rerank_enabled, bool):
            raise ValueError("rerank_enabled must be a boolean.")
        if self.week_start != "Monday":
            raise ValueError("week_start must be 'Monday'.")


def validate_search_mode(mode: str) -> bool:
    return mode in SEARCH_MODES
