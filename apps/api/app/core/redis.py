from functools import lru_cache

from redis import Redis

from app.core.config import REDIS_DB_APP, get_settings


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(
        get_settings().redis_url(REDIS_DB_APP),
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
