"""Application settings, loaded from environment variables / .env (never hardcode secrets)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    org_name: str = "USSA"
    environment_label: str = "SYNTHETIC DEMONSTRATION ENVIRONMENT"
    demo_only: bool = True
    allow_real_data: bool = False

    database_url: str = ""  # empty -> SQLite file under data/
    log_dir: Path = PROJECT_ROOT / "logs"
    frontend_dist: Path = PROJECT_ROOT / "frontend" / "dist"  # served by the backend when built
    data_dir: Path = PROJECT_ROOT / "data"
    configuration_dir: Path = PROJECT_ROOT / "configuration"
    knowledge_dir: Path = PROJECT_ROOT / "knowledge_base"

    # AI provider: auto (Gemini if keys present, local fallback otherwise) | gemini | mock
    ai_provider: str = "auto"
    gemini_api_key_1: str = ""
    gemini_api_key_2: str = ""
    gemini_api_key_3: str = ""
    gemini_api_key_4: str = ""
    gemini_api_key_5: str = ""
    # Optional project grouping per key. Keys with the same (or unknown) project share one quota bucket.
    gemini_key_project_1: str = ""
    gemini_key_project_2: str = ""
    gemini_key_project_3: str = ""
    gemini_key_project_4: str = ""
    gemini_key_project_5: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str = "gemini-3.1-flash-lite"  # tried when the main model is overloaded; empty = none
    gemini_max_concurrent_requests: int = 1
    gemini_request_timeout: int = 60
    gemini_max_retries: int = 3
    # Self-imposed limits. Google shows the real ones per project at https://aistudio.google.com/rate-limit
    gemini_rpm_limit: int = 15
    gemini_min_interval_seconds: float = 4.5  # gap between requests (about 13 a minute)
    gemini_daily_request_budget: int = 400
    gemini_tpm_limit: int = 200_000  # estimated input tokens per minute (0 = not limited)
    gemini_max_wait_seconds: float = 20.0  # longest a request queues before using the local fallback
    gemini_max_calls_per_turn: int = 2
    gemini_base_cooldown_seconds: float = 20.0
    gemini_max_cooldown_seconds: float = 300.0

    max_upload_bytes: int = 5 * 1024 * 1024
    malware_scan: str = "auto"  # auto (use Microsoft Defender if present) | required | off
    vector_search: str = "auto"  # auto (if downloaded and enough memory) | on | off
    vector_min_free_mb: int = 350  # in auto mode the model (about 200 MB) loads only with this much memory free
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # Local sign-in. Quick login shows one-click demo accounts: convenient for demos, not for shared machines.
    demo_password: str = "Synthetic-Demo-2026"
    demo_quick_login: bool = True
    session_hours: int = 12
    job_worker: bool = True  # background work after start: builds the meaning index for search
    ai_raw_output_days: int = 30
    api_usage_log_days: int = 90
    api_rate_limit_per_minute: int = 30  # AI endpoints, per client
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    chat_send_images: bool = True  # pictures go to Gemini as they are; they cannot be redacted like text

    retrieval_top_k: int = 5
    retrieval_max_context_chars: int = 6000

    def gemini_keys(self) -> list[tuple[str, str, str]]:
        """Returns [(alias, key, project_group)]. Unknown project -> shared 'default' bucket (conservative)."""
        out = []
        for i in range(1, 6):
            key = getattr(self, f"gemini_api_key_{i}").strip()
            if key:
                project = getattr(self, f"gemini_key_project_{i}").strip() or "default"
                out.append((f"key{i}", key, project))
        return out

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return self.database_url
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(self.data_dir / 'ussa_copilot.sqlite').as_posix()}"

    @property
    def index_path(self) -> Path:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self.data_dir / "knowledge_index.sqlite"

    @property
    def model_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def audit_archive_dir(self) -> Path:
        return self.data_dir / "audit_archive"

    @property
    def storage_dir(self) -> Path:
        p = self.data_dir / "storage"
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
