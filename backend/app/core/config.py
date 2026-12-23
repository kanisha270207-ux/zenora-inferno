"""Application configuration. Everything comes from environment variables or the project .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ZENORA INFERNO"
    app_env: str = "development"  # development | test | production
    database_url: str = f"sqlite:///{ROOT / 'data' / 'zenora_inferno.db'}"
    auto_migrate: bool = True
    data_dir: Path = ROOT / "data"
    model_dir: Path = ROOT / "models"
    frontend_dist: Path = ROOT / "frontend" / "dist"

    # open: any email and password signs in (demo on your own computer; the password is neither checked nor stored)
    # accounts: built-in accounts with real passwords.  firebase: Google and email through Firebase
    # Left empty: open on a development computer, firebase in production.
    sign_in: str = ""

    # Firebase web configuration. These four values identify the project and are public by design.
    firebase_project_id: str = ""
    firebase_api_key: str = ""
    firebase_auth_domain: str = ""
    firebase_app_id: str = ""
    # Local testing only. Refused in production.
    firebase_auth_emulator_host: str = ""

    session_ttl_hours: int = 72
    cookie_name: str = "zenora_session"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"
    admin_emails: str = ""

    anthropic_api_key: str = ""
    copilot_model: str = "claude-sonnet-5-6"
    firms_map_key: str = ""

    max_upload_mb: int = 50
    max_dataset_rows: int = 400_000
    max_concurrent_jobs: int = 2
    log_level: str = "INFO"

    @property
    def production(self) -> bool:
        return self.app_env == "production"

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    @property
    def auth_mode(self) -> str:
        return self.sign_in or ("firebase" if self.production else "open")

    @property
    def auth_configured(self) -> bool:
        return bool(self.firebase_project_id and self.firebase_api_key)

    @model_validator(mode="after")
    def check_production(self):
        if self.sign_in not in ("", "open", "accounts", "firebase"):
            raise ValueError("SIGN_IN must be open, accounts or firebase.")
        if self.production:
            if self.auth_mode != "firebase":
                raise ValueError(
                    "Production needs SIGN_IN=firebase: open sign-in lets anyone in, and built-in accounts do not verify emails."
                )
            if self.firebase_auth_emulator_host:
                raise ValueError(
                    "FIREBASE_AUTH_EMULATOR_HOST must not be set in production: the emulator accepts unsigned tokens."
                )
            if not self.auth_configured:
                raise ValueError("Set FIREBASE_PROJECT_ID and FIREBASE_API_KEY before running in production.")
            if any(o.startswith("http://") for o in self.origins):
                raise ValueError("ALLOWED_ORIGINS must list only https:// origins in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
