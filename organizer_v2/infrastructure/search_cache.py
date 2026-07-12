import hashlib
import json

from ..core.config import REDIS_URL, SEARCH_CACHE_TTL_SECONDS


CACHE_VERSION_KEY = "document-organizer:documents:version"
CACHE_KEY_PREFIX = "document-organizer:documents:search"


def get_redis():
    from redis import Redis

    return Redis.from_url(REDIS_URL, decode_responses=True)


def cache_key(parameters):
    client = get_redis()
    version = client.get(CACHE_VERSION_KEY) or "0"
    encoded = json.dumps(parameters, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return client, f"{CACHE_KEY_PREFIX}:{version}:{digest}"


def get_cached_search(parameters):
    try:
        client, key = cache_key(parameters)
        payload = client.get(key)
        return json.loads(payload) if payload else None
    except Exception:
        return None


def set_cached_search(parameters, result):
    try:
        client, key = cache_key(parameters)
        client.setex(
            key,
            SEARCH_CACHE_TTL_SECONDS,
            json.dumps(result, ensure_ascii=False, separators=(",", ":")),
        )
    except Exception:
        pass


def invalidate_document_searches():
    try:
        get_redis().incr(CACHE_VERSION_KEY)
    except Exception:
        pass
