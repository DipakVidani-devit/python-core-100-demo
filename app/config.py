"""Settings read from environment variables (after core.config.load_env_file)."""
from dataclasses import dataclass

from core.config import get_env, get_int_env


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"
    storage: str = "json"          # "json" or "postgres"
    database_url: str = ""
    pool_min: int = 1
    pool_max: int = 10
    json_data_dir: str = "data"


def load_settings():
    settings = Settings(
        host=get_env("HOST", "127.0.0.1"),
        port=get_int_env("PORT", 8000),
        log_level=get_env("LOG_LEVEL", "INFO"),
        storage=get_env("STORAGE", "json").strip().lower(),
        database_url=get_env("DATABASE_URL", ""),
        pool_min=get_int_env("POOL_MIN", 1),
        pool_max=get_int_env("POOL_MAX", 10),
        json_data_dir=get_env("JSON_DATA_DIR", "data"),
    )
    if settings.storage not in ("json", "postgres"):
        raise ValueError("STORAGE must be 'json' or 'postgres', got %r" % settings.storage)
    if settings.storage == "postgres" and not settings.database_url:
        raise ValueError("DATABASE_URL is required when STORAGE=postgres")
    return settings
