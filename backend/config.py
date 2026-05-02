"""Application configuration loaded from environment variables."""
import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    REDIS_URL = os.getenv("REDIS_URL", "")
    ALLOWED_ORIGINS = [
        o.strip()
        for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:8000").split(",")
    ]
    APP_ENV = os.getenv("APP_ENV", "development")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "900"))
    RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))
    CLAUDE_MODEL = "claude-3-5-sonnet-20241022"

config = Config()
