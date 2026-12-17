"""Application configuration and environment settings."""

import os
from pathlib import Path
from dotenv import load_dotenv

# Base paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CACHE_DIR = DATA_DIR / "cache"
REPORTS_DIR = BASE_DIR / "reports"
WATCHLIST_PATH = DATA_DIR / "watchlist.json"
MACRO_CALENDAR_PATH = DATA_DIR / "macro_calendar.json"
JOURNAL_PATH = DATA_DIR / "journal.json"

# Ensure directories exist
CACHE_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# Load .env file
load_dotenv(BASE_DIR / ".env")


class Settings:
    """System settings with defaults and environment overrides."""

    def __init__(self):
        # Portfolio defaults
        self.default_account_equity: float = float(os.getenv("DEFAULT_ACCOUNT_EQUITY", "100000.0"))
        self.default_risk_pct: float = float(os.getenv("DEFAULT_RISK_PCT", "0.01"))
        self.max_portfolio_alloc_pct: float = float(os.getenv("MAX_PORTFOLIO_ALLOC_PCT", "0.20"))

        # Webhooks
        self.discord_webhook_url: str = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
        self.telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        self.telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "").strip()

        # External APIs
        self.finnhub_api_key: str = os.getenv("FINNHUB_API_KEY", "").strip()
        self.alpha_vantage_api_key: str = os.getenv("ALPHA_VANTAGE_API_KEY", "").strip()
        self.fred_api_key: str = os.getenv("FRED_API_KEY", "").strip()

        # Optional LLM
        self.openai_api_key: str = os.getenv("OPENAI_API_KEY", "").strip()
        self.gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()

        # Quantitative parameters
        self.min_risk_reward: float = 1.5
        self.atr_multiplier: float = 1.25
        self.min_sample_size: int = 60
        self.min_holding_days: int = 5
        self.max_holding_days: int = 10


settings = Settings()
