from pathlib import Path
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./data/residia.db"
    storage_path: Path = Path("./data/uploads")
    environment: str = "development"
    frontend_url: str = "http://localhost:5173"
    secret_key: str = "local-development-change-this-key-before-production"
    demo_seed: bool = False
    demo_password: str = "DemoResidia2026!"
    # Empty: /metrics answers 404. Set it to let Prometheus collect the metrics.
    metrics_token: SecretStr = SecretStr("")
    session_hours: int = 12
    invitation_hours: int = 48
    max_upload_mb: int = 10
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@example.com"
    smtp_starttls: bool = True
    simulator_metadata_path: Path = Path("/simulator/residence_saada.metadata.json")
    simulator_root: Path | None = None
    simulator_runs_path: Path = Path("/simulator/rosbags")
    simulator_executor_url: str = "http://host.docker.internal:8765"
    simulator_executor_secret_path: Path = Path("/run/secrets/simulator_executor.secret")
    # Post-flight vision analysis. The key is read from the environment only
    # (GROQ_API_KEY), kept as a SecretStr and never sent to the browser.
    ai_analysis_enabled: bool = False
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "qwen/qwen3.8-27b"
    groq_timeout_seconds: float = Field(default=60.0, gt=0, le=300)
    groq_max_concurrent_requests: int = Field(default=1, ge=1, le=4)
    groq_max_requests_per_minute: int = Field(default=20, ge=1, le=1000)
    groq_max_tokens_per_minute: int = Field(default=7000, ge=1000)
    groq_max_daily_requests: int = Field(default=800, ge=1)
    groq_max_retries: int = Field(default=3, ge=0, le=10)
    # Groq also limits tokens per (rolling) day: 200 000 for qwen/qwen3.8-27b on the
    # free tier, i.e. about 55 photos with reasoning. Local cap kept just below it.
    groq_max_daily_tokens: int = Field(default=190_000, ge=1)
    groq_image_token_cost: int = 2048  # Groq: "each image counts as 2048 input tokens"
    groq_max_completion_tokens: int = Field(default=3000, ge=200, le=8000)
    # "" = provider default; none|default|low|medium|high (qwen/qwen3.8-27b).
    groq_reasoning_effort: str = Field(default="", pattern=r"^(|none|default|low|medium|high)$")
    # Optional few-shot reference sheet (JPEG path, read-only). Empty = none.
    groq_reference_sheet_path: str = ""
    # Active defect provider: "reference" (default: lookup in the pre-annotated
    # simulation reference image_defects.json, no external call), "groq"
    # (optional, needs AI_ANALYSIS_ENABLED and GROQ_API_KEY) or "yolo" (kept
    # disabled: no integration is active).
    ai_provider: str = Field(default="reference", pattern=r"^(reference|groq|yolo)$")
    reference_defects_path: Path = Path("/simulator/reference/image_defects.json")
    hub_sync_on_startup: bool = True
    reference_max_position_m: float = Field(default=1.0, gt=0, le=10)
    reference_max_angle_deg: float = Field(default=15.0, gt=0, le=90)
    reference_min_similarity: float = Field(default=0.70, ge=0, le=1)
    # Above this number of photos, a job needs an explicit administrator confirmation.
    ai_mass_analysis_threshold: int = Field(default=20, ge=1)

    @field_validator("simulator_executor_url")
    @classmethod
    def _executor_url_is_http(cls, value: str) -> str:
        # urllib would also open file:// or ftp:// URLs: only HTTP(S) is a valid executor.
        if not value.startswith(("http://", "https://")):
            raise ValueError("SIMULATOR_EXECUTOR_URL doit commencer par http:// ou https://.")
        return value.rstrip("/")

    @model_validator(mode="after")
    def production_secrets(self):
        if self.environment == "production":
            if len(self.secret_key) < 32 or self.secret_key.startswith(
                "local-development"
            ):
                raise ValueError(
                    "Configurez SECRET_KEY (32 caractères aléatoires minimum)."
                )
            if self.demo_seed:
                raise ValueError("DEMO_SEED doit être désactivé en production.")
            if not self.smtp_host or not self.frontend_url.startswith("https://"):
                raise ValueError(
                    "SMTP_HOST et FRONTEND_URL en HTTPS sont requis en production."
                )
        return self


settings = Settings()
