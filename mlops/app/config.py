"""Settings of the inference service, read from the environment."""

import calendar
from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    environment: str = "development"
    model_dir: Path = Path("model")
    # Shared by the Residia backend and the smoke tests, never by the browser.
    inference_api_key: SecretStr = SecretStr("")
    metrics_token: SecretStr = SecretStr("")
    max_upload_mb: int = 10
    max_image_pixels: int = 25_000_000
    default_confidence: float = 0.25
    sessions: int = 2
    threads_per_session: int = 1

    @model_validator(mode="after")
    def secrets_outside_development(self):
        """Refuse to start unprotected anywhere but on a developer machine."""
        if self.environment != "development":
            for name in ("inference_api_key", "metrics_token"):
                if len(getattr(self, name).get_secret_value()) < 32:
                    raise ValueError(f"{name.upper()}: 32 characters minimum")
        return self


settings = Settings()
