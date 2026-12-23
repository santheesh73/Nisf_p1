"""Shared enums and tunable constants (kept out of business logic on purpose)."""

from enum import StrEnum


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    GENERATING = "generating"
    SIMULATING = "simulating"
    SCORING = "scoring"
    CRITICIZING = "criticizing"
    OPTIMIZING = "optimizing"
    SAFETY_CHECKING = "safety_checking"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL_JOB_STATUSES = frozenset({JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED})


class Modality(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    MULTIMODAL = "multimodal"


SCORE_DIMENSIONS = (
    "clarity",
    "engagement",
    "emotional_resonance",
    "readability",
    "originality",
    "brand_fit",
    "safety",
)

DEFAULT_SCORE_WEIGHTS: dict[str, float] = {
    "clarity": 0.20,
    "engagement": 0.25,
    "emotional_resonance": 0.20,
    "readability": 0.15,
    "originality": 0.10,
    "brand_fit": 0.05,
    "safety": 0.05,
}

# --- Optimisation request bounds (used by pydantic validators) -------------------------
MAX_TEXT_CHARS = 12_000
MIN_ITERATIONS, MAX_ITERATIONS = 1, 5
DEFAULT_ITERATIONS = 3
MIN_VARIANTS, MAX_VARIANTS = 3, 5
DEFAULT_VARIANTS = 4
GENERATE_MIN_VARIANTS, GENERATE_MAX_VARIANTS = 1, 5
DEFAULT_TARGET_SCORE = 85.0
DEFAULT_CONVERGENCE_THRESHOLD = 2.0
MAX_BRAND_TERMS = 20
MAX_BRAND_TERM_CHARS = 60
MAX_LABEL_CHARS = 40

ORIGINAL_ID = "original"  # variant id/source of the user's own copy
NEAR_DUPLICATE_SIMILARITY = 0.9  # token overlap above which a variant adds nothing new

# --- Quality gates ----------------------------------------------------------------------
MIN_SAFE_SAFETY_SCORE = 70.0
DIRTY_COPY_PENALTY_THRESHOLD = 35.0

# --- Auth -------------------------------------------------------------------------------
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_BYTES = 72  # bcrypt hard limit
JWT_ALGORITHM_ALLOWLIST = frozenset({"HS256", "HS384", "HS512"})

# --- Engines (reported on every result) -------------------------------------------------
ENGINE_TRANSFORMER = "transformer"
ENGINE_HEURISTIC = "heuristic"
ENGINE_LLM = "llm"
ENGINE_HYBRID = "hybrid"
