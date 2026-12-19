from functools import lru_cache
from pathlib import Path
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), extra="ignore")
    app_env: str = "development"
    database_url: str = f"sqlite:///{ROOT / 'cognimap.db'}"
    jwt_secret: str = "dev-only-secret-change-me-dev-only-secret"
    cors_origins: str = "http://localhost:3000"
    max_workers: int = 2
    low_power_mode: bool = False
    feed_interval_minutes: int = 30
    osrm_url: str = "https://router.project-osrm.org"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:1.5b"
    nominatim_ua: str = "cognimap-scm-portfolio/1.0 (personal portfolio, synthetic data; set NOMINATIM_UA to include a contact URL or email)"
    access_ttl_min: int = 15
    refresh_ttl_days: int = 7
    lockout_attempts: int = 5
    lockout_minutes: int = 15
    packs_dir: str = str(ROOT / "packs")
    data_dir: str = str(ROOT / "data")
    artifacts_dir: str = str(ROOT / "backend" / "ml" / "artifacts")
    rate_default: str = "120/minute"
    rate_auth: str = "5/minute"
    rate_copilot: str = "20/minute"
    rate_enabled: bool = True

    ollama_timeout_s: int = 60
    embedder: str = "tfidf"  # tfidf | minilm | auto: dense retrieval for the copilot (services/embed.py, extras in requirements-dense.txt)
    embed_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    worker_mode: str = "embedded"  # embedded | external

    @model_validator(mode="after")
    def _production_needs_a_real_jwt_secret(self):
        weak = len(self.jwt_secret) < 32 or "change-me" in self.jwt_secret or self.jwt_secret.startswith("dev-only")
        if self.app_env == "production" and weak:
            raise ValueError("APP_ENV=production needs a strong JWT_SECRET (at least 32 characters, not a placeholder): generate one with `openssl rand -hex 32`")
        return self

    @property
    def cookie_secure(self) -> bool:
        return self.app_env == "production"

    @property
    def cookie_samesite(self) -> str:
        return "none" if self.app_env == "production" else "lax"

    @property
    def is_prod(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
