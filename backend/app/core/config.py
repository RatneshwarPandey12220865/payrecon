from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    PROJECT_NAME: str = "PayRecon"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"

    # Database: PostgreSQL in Docker/production, SQLite fallback for zero-setup local dev and tests.
    DATABASE_URL: str = "sqlite:///./payrecon.db"
    AUTO_CREATE_TABLES: bool = True  # use Alembic migrations in production

    # Security
    SECRET_KEY: str = "change-me-in-production-use-a-long-random-string"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # Background processing
    USE_CELERY: bool = False  # False -> FastAPI BackgroundTasks (no Redis needed)
    REDIS_URL: str = "redis://localhost:6379/0"

    # Storage: "local" or "s3" (any S3-compatible store such as MinIO)
    STORAGE_BACKEND: str = "local"
    LOCAL_STORAGE_DIR: str = "./storage"
    S3_ENDPOINT_URL: str | None = None
    S3_BUCKET: str = "payrecon"
    S3_ACCESS_KEY: str | None = None
    S3_SECRET_KEY: str | None = None
    MAX_UPLOAD_MB: int = 20

    # Matching defaults (can be overridden per reconciliation run)
    DEFAULT_DATE_TOLERANCE_DAYS: int = 3
    DEFAULT_AMOUNT_TOLERANCE: str = "0.00"
    DEFAULT_FUZZY_THRESHOLD: int = 85

    # Anomaly detection
    ANOMALY_MIN_SAMPLES: int = 30
    ANOMALY_CONTAMINATION: float = 0.02


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
