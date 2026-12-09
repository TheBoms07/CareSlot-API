
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from sqlalchemy import URL, make_url


BASE_DIR = Path(__file__).resolve().parent.parent

# Load the project's .env file without overriding existing environment variables.
load_dotenv(BASE_DIR / ".env", override=False)


def get_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)

    if value is None:
        return default

    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_int(name: str, default: int) -> int:
    value = os.getenv(name)

    if value is None:
        return default

    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError(
            f"Environment variable {name} must be an integer."
        ) from exc


def get_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "")

    configured = [
        origin.strip().rstrip("/")
        for origin in raw.split(",")
        if origin.strip()
    ]

    defaults = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://careslot-frontend-4kkv.onrender.com",
    ]

    return list(dict.fromkeys(configured + defaults))


@dataclass(frozen=True)
class Settings:
    environment: str
    jwt_secret_key: Optional[str]
    jwt_algorithm: str
    access_token_expire_minutes: int

    frontend_base_url: str
    cors_origins: list[str]

    db_sslmode: str
    db_pool_size: int
    db_max_overflow: int
    db_pool_recycle: int

    enable_background_scheduler: bool

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def database_url(self):
        """
        Supports either DATABASE_URL or the individual DB_* variables.

        SQLAlchemy uses psycopg 3 explicitly.
        """

        direct_url = os.getenv("DATABASE_URL")

        if direct_url:
            direct_url = direct_url.strip()

            if direct_url.startswith("postgres://"):
                direct_url = direct_url.replace(
                    "postgres://",
                    "postgresql+psycopg://",
                    1,
                )

            elif direct_url.startswith("postgresql://"):
                direct_url = direct_url.replace(
                    "postgresql://",
                    "postgresql+psycopg://",
                    1,
                )

            return make_url(direct_url)

        required = [
            "DB_USER",
            "DB_PASSWORD",
            "DB_HOST",
            "DB_NAME",
        ]

        missing = [
            name for name in required
            if not os.getenv(name)
        ]

        if missing:
            raise RuntimeError(
                "Missing database environment variables: "
                + ", ".join(missing)
            )

        query = {}

        if self.db_sslmode:
            query["sslmode"] = self.db_sslmode

        return URL.create(
            drivername="postgresql+psycopg",
            username=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            host=os.getenv("DB_HOST"),
            port=get_int("DB_PORT", 5432),
            database=os.getenv("DB_NAME"),
            query=query,
        )


settings = Settings(
    environment=os.getenv("APP_ENV", "development"),
    jwt_secret_key=os.getenv("JWT_SECRET_KEY"),
    jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
    access_token_expire_minutes=get_int(
        "ACCESS_TOKEN_EXPIRE_MINUTES",
        30,
    ),
    frontend_base_url=os.getenv(
        "FRONTEND_BASE_URL",
        "http://localhost:3000",
    ).rstrip("/"),
    cors_origins=get_origins(),
    db_sslmode=os.getenv("DB_SSLMODE", "require"),
    db_pool_size=get_int("DB_POOL_SIZE", 5),
    db_max_overflow=get_int("DB_MAX_OVERFLOW", 5),
    db_pool_recycle=get_int("DB_POOL_RECYCLE", 1800),
    enable_background_scheduler=get_bool(
        "ENABLE_BACKGROUND_SCHEDULER",
        default=True,
    ),
)

if settings.access_token_expire_minutes <= 0:
    raise RuntimeError(
        "ACCESS_TOKEN_EXPIRE_MINUTES must be greater than zero."
    )

if settings.db_pool_size <= 0:
    raise RuntimeError("DB_POOL_SIZE must be greater than zero.")

if settings.db_max_overflow < 0:
    raise RuntimeError("DB_MAX_OVERFLOW cannot be negative.")
