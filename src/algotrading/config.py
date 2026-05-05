from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_prefix="ALGO_",
        extra="ignore",
    )

    alpaca_api_key: str | None = Field(default=None, description="Alpaca API key ID")
    alpaca_secret_key: str | None = Field(default=None, description="Alpaca API secret")
    alpaca_paper: bool = Field(default=True, description="Use Alpaca paper-trading endpoint")

    db_path: Path = Field(default=REPO_ROOT / "db" / "algotrading.db")
    log_level: str = Field(default="INFO")
    log_json: bool = Field(default=False, description="Emit logs as JSON instead of console")

    default_strategy: str = Field(default="buy_hold")
    universe: list[str] = Field(default_factory=lambda: ["SPY"])

    def ensure_paths(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def require_alpaca_credentials(self) -> tuple[str, str]:
        if not self.alpaca_api_key or not self.alpaca_secret_key:
            raise RuntimeError(
                "Alpaca credentials not configured. Copy .env.example to .env "
                "and fill in ALGO_ALPACA_API_KEY / ALGO_ALPACA_SECRET_KEY."
            )
        return self.alpaca_api_key, self.alpaca_secret_key


def load_settings() -> Settings:
    settings = Settings()
    settings.ensure_paths()
    return settings
