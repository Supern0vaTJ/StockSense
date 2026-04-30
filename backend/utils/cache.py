"""Simple cache abstraction. Uses Redis when REDIS_URL is set, else in-memory dict."""
import json
import time
from typing import Any, Optional
from config import config

_memory_cache: dict[str, tuple[Any, float]] = {}
_redis_client = None

def _get_redis():
    global _redis_client
    if _redis_client is not None:
        return _redis_client
    if not config.REDIS_URL:
        return None
    try:
        import redis
        _redis_client = redis.Redis.from_url(config.REDIS_URL, decode_responses=True)
        _redis_client.ping()
        return _redis_client
    except Exception as e:
        print(f"[cache] Redis unavailable, using in-memory fallback: {e}")
        return None

def cache_get(key: str) -> Optional[Any]:
    r = _get_redis()
    if r is not None:
        try:
            v = r.get(key)
            return json.loads(v) if v else None
        except Exception:
            return None
    # in-memory
    entry = _memory_cache.get(key)
    if not entry:
        return None
    value, expires = entry
    if time.time() > expires:
        _memory_cache.pop(key, None)
        return None
    return value

def cache_set(key: str, value: Any, ttl: int = None) -> None:
    ttl = ttl or config.CACHE_TTL_SECONDS
    r = _get_redis()
    if r is not None:
        try:
            r.setex(key, ttl, json.dumps(value))
            return
        except Exception:
            pass
    _memory_cache[key] = (value, time.time() + ttl)
