"""Application settings — loaded from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """WatershedIQ configuration. All values sourced from environment."""

    database_url: str = "postgresql+asyncpg://watershediq:watershediq@localhost:5433/watershediq"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"

    # Cache TTLs (seconds)
    usgs_cache_ttl: int = 300  # 5 minutes
    nldi_cache_ttl: int = 604800  # 7 days
    wbd_cache_ttl: int = 2592000  # 30 days
    stac_cache_ttl: int = 86400  # 24 hours
    storet_cache_ttl: int = 3600  # 1 hour

    model_config = {"env_prefix": "WATERSHEDIQ_"}


settings = Settings()
