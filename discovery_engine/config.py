"""Central configuration: paths, model names, limits, prompt versions."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:  # optional at runtime; .env is only used for local prep
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - Render installs python-dotenv
    def load_dotenv(*_args, **_kwargs):
        return False


REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(REPO_ROOT / ".env")

DATA_DIR = REPO_ROOT / "discovery_engine" / "data"
SEED_DIR = DATA_DIR / "seed"
REAL_SEED_DIR = SEED_DIR / "real"
FIXTURE_SEED_DIR = SEED_DIR / "fixtures"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
EMBEDDINGS_DIR = DATA_DIR / "embeddings"
CLUSTERS_DIR = DATA_DIR / "clusters"
DISCOVERY_DIR = DATA_DIR / "discovery"
CACHE_DIR = REPO_ROOT / ".cache" / "llm"

SNAPSHOT_PATH = SEED_DIR / "snapshot.jsonl"
EXTRACTIONS_PATH = PROCESSED_DIR / "extractions.jsonl"
INSIGHTS_PATH = PROCESSED_DIR / "insights.json"
BIAS_REPORT_PATH = PROCESSED_DIR / "bias_report.json"
EMBEDDINGS_JSONL_PATH = EMBEDDINGS_DIR / "vectors.jsonl"
EMBEDDINGS_NPY_PATH = EMBEDDINGS_DIR / "vectors.npy"
EMBEDDINGS_IDS_PATH = EMBEDDINGS_DIR / "ids.json"
EMBEDDINGS_META_PATH = EMBEDDINGS_DIR / "meta.json"
THEME_MAP_PATH = CLUSTERS_DIR / "theme_map.json"

PROMPT_VERSION = "extract-v3"
CLUSTER_PROMPT_VERSION = "cluster-label-v1"


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    return int(raw) if raw else default


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    return float(raw) if raw else default


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    groq_api_key: str
    groq_base_url: str
    anthropic_api_key: str
    anthropic_base_url: str
    extraction_model: str
    reasoning_model: str
    embedding_model: str
    serpapi_key: str
    prompt_version: str
    cluster_prompt_version: str
    extract_batch_size: int
    extract_max_workers: int
    llm_min_chars: int
    llm_timeout_s: float
    llm_max_retries: int
    negative_source_threshold: float

    @property
    def has_llm(self) -> bool:
        if (self.llm_provider or "groq").lower() == "anthropic":
            return bool(self.anthropic_api_key)
        return bool(self.groq_api_key)


def get_settings() -> Settings:
    provider = _env("LLM_PROVIDER", "groq").lower() or "groq"
    default_extraction_model = (
        "claude-haiku-5-5" if provider == "anthropic" else "openai/gpt-oss-20b"
    )
    default_reasoning_model = (
        "claude-sonnet-5-5" if provider == "anthropic" else "openai/gpt-oss-120b"
    )
    return Settings(
        llm_provider=provider,
        groq_api_key=_env("GROQ_API_KEY"),
        groq_base_url=_env("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
        anthropic_api_key=_env("CLAUDE_API_KEY") or _env("ANTHROPIC_API_KEY"),
        anthropic_base_url=_env("ANTHROPIC_BASE_URL", "https://api.anthropic.com"),
        extraction_model=_env("EXTRACTION_MODEL", default_extraction_model),
        reasoning_model=_env("REASONING_MODEL", default_reasoning_model),
        embedding_model=_env(
            "EMBEDDING_MODEL",
            "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        ),
        serpapi_key=_env("SERPAPI_KEY"),
        prompt_version=PROMPT_VERSION,
        cluster_prompt_version=CLUSTER_PROMPT_VERSION,
        extract_batch_size=_env_int("EXTRACT_BATCH_SIZE", 6),
        extract_max_workers=_env_int("EXTRACT_MAX_WORKERS", 2),
        llm_min_chars=_env_int("LLM_MIN_CHARS", 0),
        llm_timeout_s=_env_float("LLM_TIMEOUT_S", 90.0),
        llm_max_retries=_env_int("LLM_MAX_RETRIES", 8),
        negative_source_threshold=_env_float("NEGATIVE_SOURCE_THRESHOLD", 0.70),
    )


def ensure_dirs() -> None:
    for path in (
        SEED_DIR,
        REAL_SEED_DIR,
        FIXTURE_SEED_DIR,
        RAW_DIR,
        PROCESSED_DIR,
        EMBEDDINGS_DIR,
        CLUSTERS_DIR,
        DISCOVERY_DIR,
        CACHE_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)
