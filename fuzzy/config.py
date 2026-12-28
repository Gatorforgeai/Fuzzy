from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional, Mapping, List, Tuple

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

logger = logging.getLogger(__name__)

_VALID_POLICIES = {"ladder", "uniform", "perspectives"}
_VALID_ALLOCATIONS = {"discovery", "balanced"}
_VALID_API_MODES = {"openai", "queue", "auto"}
_VALID_QUEUE_ENDPOINTS = {"/api/chat", "/v1/chat/completions"}
_VALID_PERSPECTIVES = ["concise", "analytical", "creative"]

_LADDER_TIERS = ("low", "mid", "high", "tail")
_LADDER_CYCLE = ("low", "mid", "mid", "high", "high", "tail")
_LADDER_DISCOVERY_CYCLE = (
    "low", "mid", "high", "high", "tail", "tail",
    "mid", "high", "high", "tail", "tail", "tail",
)
_LADDER_DEFAULTS: dict = {
    "low": {"temperature": 0.2, "min_p": None},
    "mid": {"temperature": 0.7, "min_p": None},
    "high": {"temperature": 0.95, "min_p": 0.05},
    "tail": {"temperature": 1.1, "min_p": None},
}
_UNIFORM_DEFAULTS: dict = {"temperature": 1.0, "min_p": 0.02}

_PERSPECTIVES_TIERS = ("low", "mid", "high")
_PERSPECTIVES_DEFAULT_TEMPS = (0.4, 0.7, 1.0)
_PERSPECTIVES_DEFAULT_MIN_PS = (0.05, 0.10, 0.15)
_PERSPECTIVES_FLAT_TEMP_KEYS = [
    "perspectives_low_temperature",
    "perspectives_mid_temperature",
    "perspectives_high_temperature",
]
_PERSPECTIVES_FLAT_MIN_P_KEYS = [
    "perspectives_low_min_p",
    "perspectives_mid_min_p",
    "perspectives_high_min_p",
]


class ModelSpec(BaseModel):
    id: str
    family: str
    queue_endpoint: Optional[str] = None
    num_ctx: Optional[int] = None
    max_tokens: Optional[int] = None
    think: Optional[bool] = False
    system_prefix: Optional[str] = None

    @field_validator("queue_endpoint", mode="before")
    @classmethod
    def _check_queue_endpoint(cls, v: object) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError(f"queue_endpoint must be a str or None, got {v!r}")
        cleaned = v.strip()
        if not cleaned:
            return None
        if cleaned not in _VALID_QUEUE_ENDPOINTS:
            raise ValueError(
                f"queue_endpoint must be one of {sorted(_VALID_QUEUE_ENDPOINTS)}, got {cleaned!r}"
            )
        return cleaned

    @field_validator("num_ctx", mode="before")
    @classmethod
    def _check_num_ctx(cls, v: object) -> Optional[int]:
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, int) or v < 256:
            raise ValueError(f"num_ctx must be an int >= 256, got {v!r}")
        return v

    @field_validator("max_tokens", mode="before")
    @classmethod
    def _check_max_tokens(cls, v: object) -> Optional[int]:
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, int) or v < 1:
            raise ValueError(f"max_tokens must be an int >= 1, got {v!r}")
        return v

    @field_validator("think", mode="before")
    @classmethod
    def _check_think(cls, v: object) -> Optional[bool]:
        if v is None:
            return None
        if not isinstance(v, bool):
            raise ValueError(f"think must be bool or None, got {v!r}")
        return v

    @field_validator("system_prefix", mode="before")
    @classmethod
    def _check_system_prefix(cls, v: object) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError(f"system_prefix must be a str or None, got {v!r}")
        cleaned = v.strip()
        return cleaned if cleaned else None


class EndpointConfig(BaseModel):
    base_url: str = "http://127.0.0.1:11434/v1"
    api_mode: str = "auto"
    arbiter_lanes_url: str = ""
    queue_status_url: str = ""
    auth_token_env: str = "FUZZY_LOCAL_API_KEY"
    key_env_file: str = ""
    parallel_slots: int = 6
    request_timeout_sec: int = 180

    @field_validator("api_mode")
    @classmethod
    def _check_api_mode(cls, v: str) -> str:
        if v not in _VALID_API_MODES:
            raise ValueError(
                f"api_mode must be one of {sorted(_VALID_API_MODES)}, got {v!r}"
            )
        return v

    @field_validator("parallel_slots")
    @classmethod
    def _check_parallel(cls, v: int) -> int:
        if v < 1:
            raise ValueError("parallel_slots must be >= 1")
        return v

    @field_validator("request_timeout_sec")
    @classmethod
    def _check_timeout(cls, v: int) -> int:
        if v < 1:
            raise ValueError("request_timeout_sec must be >= 1")
        return v


class FrontierJudgeConfig(BaseModel):
    enabled: bool = True
    base_url: str = "https://openrouter.ai/api/v1"
    model_id: str = ""
    family: str = "frontier-judge"
    auth_token_env: str = "FUZZY_FRONTIER_API_KEY"
    key_env_file: str = ""
    request_timeout_sec: int = 120

    @field_validator("request_timeout_sec")
    @classmethod
    def _check_timeout(cls, v: int) -> int:
        if v < 1:
            raise ValueError("request_timeout_sec must be >= 1")
        return v


class SamplingDraw(BaseModel):
    draw_index: int
    model_id: str
    model_family: str
    stratum: str
    temperature: float
    min_p: Optional[float]
    max_tokens: int
    seed: int
    perspective: Optional[str] = None


class FuzzyConfig(BaseModel):
    endpoint: EndpointConfig
    models: List[ModelSpec]
    sampling: dict
    synthesis: dict
    paths: dict
    frontier_judge: Optional[FrontierJudgeConfig] = None
    model_rosters: dict[str, List[ModelSpec]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check_models(self):
        if len(self.models) < 1:
            raise ValueError("At least one model is required")
        for roster_name, roster_models in self.model_rosters.items():
            if len(roster_models) < 1:
                raise ValueError(
                    f"Model roster {roster_name!r} is empty; every roster must have at least one model"
                )
        return self


def _find_file(filename: str, repo_root: Path) -> Optional[Path]:
    cwd_candidate = Path.cwd() / filename
    if cwd_candidate.is_file():
        return cwd_candidate
    repo_candidate = repo_root / filename
    if repo_candidate.is_file():
        return repo_candidate
    return None


def load_config(path: Optional[str | Path] = None) -> FuzzyConfig:
    if path is not None:
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"Config file not found: {p}")
    else:
        repo_root = Path(__file__).resolve().parent.parent
        p: Optional[Path] = None
        for name in ["config.local.yaml", "config.example.yaml"]:
            found = _find_file(name, repo_root)
            if found is not None:
                p = found
                break
        if p is None:
            raise FileNotFoundError(
                "No config.local.yaml or config.example.yaml found in CWD or repo root"
            )

    try:
        with open(p, "r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML in {p}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError(f"Top-level YAML must be a mapping, got {type(raw).__name__}")

    cfg = FuzzyConfig(**raw)
    return cfg


def _resolve_token_from_env_or_file(
    env_var: str,
    key_file_str: str,
    environ: Optional[Mapping[str, str]] = None,
) -> Optional[str]:
    if environ is None:
        environ = os.environ

    token = environ.get(env_var)
    if token is not None and token.strip():
        return token.strip()

    if not key_file_str:
        logger.warning("key_env_file is empty; cannot resolve auth token '%s'", env_var)
        return None

    key_path = Path(key_file_str)
    if not key_path.is_file():
        logger.warning("Key env file not found: %s", key_path)
        return None

    try:
        with open(key_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[len("export "):].strip()
                if "=" in line:
                    k, _, v = line.partition("=")
                    if k.strip() == env_var:
                        val = v.strip()
                        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                            val = val[1:-1].strip()
                        if val:
                            return val
    except OSError:
        logger.warning("Unable to read key env file: %s", key_path)
        return None
    except UnicodeDecodeError:
        logger.warning("Unable to read key env file: %s", key_path)
        return None

    logger.warning(
        "Auth token '%s' not found in environment or key file %s",
        env_var,
        key_path,
    )
    return None


def resolve_auth_token(
    cfg: FuzzyConfig, environ: Optional[Mapping[str, str]] = None
) -> Optional[str]:
    return _resolve_token_from_env_or_file(
        cfg.endpoint.auth_token_env,
        cfg.endpoint.key_env_file,
        environ,
    )


def resolve_judge_token(
    cfg: FuzzyConfig, environ: Optional[Mapping[str, str]] = None
) -> Optional[str]:
    if cfg.frontier_judge is None:
        return None
    return _resolve_token_from_env_or_file(
        cfg.frontier_judge.auth_token_env,
        cfg.frontier_judge.key_env_file,
        environ,
    )


def should_fallback_to_balanced(
    tail_defect_rate: float,
    y_tail: float | None = None,
    y_native: float | None = None,
    max_tail_defect_rate: float = 0.40,
) -> bool:
    if not isinstance(tail_defect_rate, (int, float)) or isinstance(tail_defect_rate, bool):
        raise ValueError(
            f"tail_defect_rate must be numeric in [0.0, 1.0], got {tail_defect_rate!r}"
        )
    tail_defect_rate = float(tail_defect_rate)
    if not (0.0 <= tail_defect_rate <= 1.0):
        raise ValueError("tail_defect_rate must be in [0.0, 1.0]")

    if not isinstance(max_tail_defect_rate, (int, float)) or isinstance(max_tail_defect_rate, bool):
        raise ValueError(
            f"max_tail_defect_rate must be numeric in [0.0, 1.0], got {max_tail_defect_rate!r}"
        )
    max_tail_defect_rate = float(max_tail_defect_rate)
    if not (0.0 <= max_tail_defect_rate <= 1.0):
        raise ValueError("max_tail_defect_rate must be in [0.0, 1.0]")

    if y_tail is not None:
        if not isinstance(y_tail, (int, float)) or isinstance(y_tail, bool):
            raise ValueError(f"y_tail must be numeric, got {y_tail!r}")
        y_tail = float(y_tail)

    if y_native is not None:
        if not isinstance(y_native, (int, float)) or isinstance(y_native, bool):
            raise ValueError(f"y_native must be numeric, got {y_native!r}")
        y_native = float(y_native)

    if tail_defect_rate > max_tail_defect_rate:
        return True

    if y_tail is not None and y_native is not None and y_native > 0.0 and y_tail < y_native:
        return True

    return False


def _validate_temperature(value: object, label: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(
            f"Invalid temperature {value!r} in {label}; must be numeric in [0.0, 2.0]"
        )
    value = float(value)
    if not (0.0 <= value <= 2.0):
        raise ValueError(
            f"Invalid temperature {value} in {label}; must be in [0.0, 2.0]"
        )
    return value


def _validate_min_p(value: object, label: str) -> Optional[float]:
    if value is None:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(
            f"Invalid min_p {value!r} in {label}; must be numeric in [0.0, 1.0]"
        )
    value = float(value)
    if not (0.0 <= value <= 1.0):
        raise ValueError(
            f"Invalid min_p {value} in {label}; must be in [0.0, 1.0]"
        )
    return value


def _read_ladder_block(sampling: dict) -> dict:
    ladder_block = sampling.get("ladder", {})
    if ladder_block is None:
        ladder_block = {}
    if not isinstance(ladder_block, dict):
        raise ValueError("sampling.ladder must be a mapping")

    tier_values: dict = {}
    for tier in _LADDER_TIERS:
        tier_block = ladder_block.get(tier, {})
        if tier_block is None:
            tier_block = {}
        if not isinstance(tier_block, dict):
            raise ValueError(f"sampling.ladder.{tier} must be a mapping")

        defaults = _LADDER_DEFAULTS[tier]
        temp = tier_block.get("temperature", defaults["temperature"])
        temp = _validate_temperature(temp, f"sampling.ladder.{tier}.temperature")

        min_p_raw = tier_block.get("min_p", defaults["min_p"])
        min_p = _validate_min_p(min_p_raw, f"sampling.ladder.{tier}.min_p")

        tier_values[tier] = (temp, min_p)

    return tier_values


def _read_uniform_block(sampling: dict) -> Tuple[float, Optional[float], int]:
    uniform_block = sampling.get("uniform", {})
    if uniform_block is None:
        uniform_block = {}
    if not isinstance(uniform_block, dict):
        raise ValueError("sampling.uniform must be a mapping")

    u_temp = uniform_block.get("temperature", _UNIFORM_DEFAULTS["temperature"])
    u_temp = _validate_temperature(u_temp, "sampling.uniform.temperature")

    u_min_p_raw = uniform_block.get("min_p", _UNIFORM_DEFAULTS["min_p"])
    u_min_p = _validate_min_p(u_min_p_raw, "sampling.uniform.min_p")

    anchor_low_t_count = uniform_block.get("anchor_low_t_count", 0)
    if not isinstance(anchor_low_t_count, int) or isinstance(anchor_low_t_count, bool):
        raise ValueError(
            f"sampling.uniform.anchor_low_t_count must be an int >= 0, got {anchor_low_t_count!r}"
        )
    if anchor_low_t_count < 0:
        raise ValueError("sampling.uniform.anchor_low_t_count must be >= 0")

    return u_temp, u_min_p, anchor_low_t_count


def _read_perspectives_flat(sampling: dict) -> Tuple[List[float], List[Optional[float]]]:
    nested_block = sampling.get("perspectives", {})
    if nested_block is None:
        nested_block = {}
    if not isinstance(nested_block, dict):
        raise ValueError("sampling.perspectives must be a mapping")

    temps: List[float] = []
    min_ps: List[Optional[float]] = []

    for idx, tier in enumerate(_PERSPECTIVES_TIERS):
        nested_tier_block = nested_block.get(tier, {})
        if nested_tier_block is None:
            nested_tier_block = {}
        if not isinstance(nested_tier_block, dict):
            raise ValueError(f"sampling.perspectives.{tier} must be a mapping")

        temp_key = _PERSPECTIVES_FLAT_TEMP_KEYS[idx]
        min_p_key = _PERSPECTIVES_FLAT_MIN_P_KEYS[idx]

        # Validate ALL configured temperature values, nested and flat alike.
        temp_val: float
        temp_set = False
        if "temperature" in nested_tier_block:
            temp_val = _validate_temperature(
                nested_tier_block["temperature"],
                f"sampling.perspectives.{tier}.temperature",
            )
            temp_set = True
        if temp_key in sampling:
            flat_temp_val = _validate_temperature(sampling[temp_key], temp_key)
            if not temp_set:
                temp_val = flat_temp_val
                temp_set = True
        if not temp_set:
            temp_val = _validate_temperature(
                _PERSPECTIVES_DEFAULT_TEMPS[idx], temp_key
            )
        temps.append(temp_val)

        # Validate ALL configured min_p values, nested and flat alike.
        min_p_val: Optional[float] = None
        min_p_set = False
        if "min_p" in nested_tier_block:
            min_p_val = _validate_min_p(
                nested_tier_block["min_p"],
                f"sampling.perspectives.{tier}.min_p",
            )
            min_p_set = True
        if min_p_key in sampling:
            flat_min_p_val = _validate_min_p(sampling[min_p_key], min_p_key)
            if not min_p_set:
                min_p_val = flat_min_p_val
                min_p_set = True
        if not min_p_set:
            min_p_val = _validate_min_p(
                _PERSPECTIVES_DEFAULT_MIN_PS[idx], min_p_key
            )
        min_ps.append(min_p_val)

    return temps, min_ps


def build_sampling_plan(
    cfg: FuzzyConfig,
    n_per_model: Optional[int] = None,
    policy: Optional[str] = None,
    min_p_override: Optional[float] = None,
    base_seed: int = 20261221,
    allocation: Optional[str] = None,
) -> List[SamplingDraw]:
    if not isinstance(base_seed, int) or isinstance(base_seed, bool):
        raise ValueError(f"base_seed must be an int, not bool, got {base_seed!r}")

    if min_p_override is not None:
        if not isinstance(min_p_override, (int, float)) or isinstance(min_p_override, bool):
            raise ValueError(
                f"min_p_override must be numeric in [0.0, 1.0], got {min_p_override!r}"
            )
        min_p_override = float(min_p_override)
        if not (0.0 <= min_p_override <= 1.0):
            raise ValueError("min_p_override must be in [0.0, 1.0]")

    sampling = cfg.sampling

    if n_per_model is None:
        n_per_model = sampling.get("default_n_per_model")
    if n_per_model is None:
        raise ValueError("n_per_model must be provided or set in config sampling.default_n_per_model")
    if not isinstance(n_per_model, int) or isinstance(n_per_model, bool) or n_per_model < 1:
        raise ValueError(f"n_per_model must be an int >= 1, got {n_per_model}")

    if policy is None:
        policy = sampling.get("policy")
    if policy is None:
        policy = "ladder"
    if not isinstance(policy, str) or policy not in _VALID_POLICIES:
        raise ValueError(f"Unknown policy '{policy}'; must be one of {sorted(_VALID_POLICIES)}")

    if policy == "ladder":
        if allocation is None:
            allocation = sampling.get("allocation", "discovery")
        if not isinstance(allocation, str) or allocation not in _VALID_ALLOCATIONS:
            raise ValueError(
                f"Unknown allocation '{allocation}'; must be one of {sorted(_VALID_ALLOCATIONS)}"
            )

    concept_max_tokens = sampling.get("concept_max_tokens", 2048)
    if not isinstance(concept_max_tokens, int) or isinstance(concept_max_tokens, bool) or concept_max_tokens < 1:
        raise ValueError(
            f"concept_max_tokens must be an int >= 1, not bool, got {concept_max_tokens!r}"
        )

    # Validate ALL configured sampling blocks regardless of selected policy.
    tier_values = _read_ladder_block(sampling)
    u_temp, u_min_p, anchor_low_t_count = _read_uniform_block(sampling)
    p_temps, p_min_ps = _read_perspectives_flat(sampling)

    plan: List[SamplingDraw] = []
    global_idx = 0

    for model_idx, model in enumerate(cfg.models):
        for local_idx in range(n_per_model):
            if policy == "ladder":
                if allocation == "balanced":
                    cycle = _LADDER_CYCLE
                else:
                    cycle = _LADDER_DISCOVERY_CYCLE
                tier = cycle[local_idx % len(cycle)]
                temperature, cycle_min_p = tier_values[tier]
                stratum = tier
                if min_p_override is not None:
                    effective_min_p: Optional[float] = min_p_override
                else:
                    effective_min_p = cycle_min_p
                perspective_label: Optional[str] = None
            elif policy == "uniform":
                if local_idx < anchor_low_t_count:
                    stratum = "low"
                else:
                    stratum = "mid"
                temperature = u_temp
                if min_p_override is not None:
                    effective_min_p = min_p_override
                else:
                    effective_min_p = u_min_p
                perspective_label = None
            else:
                cycle_pos = local_idx % len(p_temps)
                stratum = ("low", "mid", "high")[local_idx % 3]
                temperature = p_temps[cycle_pos]
                if min_p_override is not None:
                    effective_min_p = min_p_override
                else:
                    effective_min_p = p_min_ps[cycle_pos]
                perspective_label = _VALID_PERSPECTIVES[local_idx % len(_VALID_PERSPECTIVES)]

            seed = base_seed + model_idx * 1_000_000 + local_idx
            draw_max_tokens = model.max_tokens if model.max_tokens is not None else concept_max_tokens

            draw = SamplingDraw(
                draw_index=global_idx,
                model_id=model.id,
                model_family=model.family,
                stratum=stratum,
                temperature=temperature,
                min_p=effective_min_p,
                max_tokens=draw_max_tokens,
                seed=seed,
                perspective=perspective_label,
            )
            plan.append(draw)
            global_idx += 1

    return plan


def select_model_roster(cfg: FuzzyConfig, roster: Optional[str] = None) -> FuzzyConfig:
    if roster is None or not str(roster).strip():
        return cfg

    key = str(roster).strip().lower()

    lookup: dict[str, List[ModelSpec]] = {
        k.strip().lower(): v for k, v in cfg.model_rosters.items()
    }

    chosen: Optional[List[ModelSpec]] = None
    if key in lookup:
        chosen = lookup[key]
    elif key == "frosty" and "strong" in lookup:
        chosen = lookup["strong"]
    else:
        raise ValueError(
            f"Unknown model roster {roster!r}; available: {sorted(lookup)}"
        )

    if not chosen:
        raise ValueError(f"Model roster {roster!r} is empty")

    return cfg.model_copy(update={"models": list(chosen)})
