from pathlib import Path
from pydantic import model_validator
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
