import json
from datetime import datetime, timezone

from redis import Redis

from ..core.config import JOB_QUEUE_NAME, JOB_STATUS_TTL_SECONDS, REDIS_URL


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def get_redis():
    return Redis.from_url(REDIS_URL, decode_responses=True)


def job_key(job_id):
    return f"document-organizer:job:{job_id}"


def create_job(job_id, payload):
    client = get_redis()
    key = job_key(job_id)
    now = utc_now()
    client.hset(
        key,
        mapping={
            "job_id": job_id,
            "status": "queued",
            "created_at": now,
            "updated_at": now,
            "payload": json.dumps(payload, ensure_ascii=False),
            "result": "",
            "error": "",
        },
    )
    client.expire(key, JOB_STATUS_TTL_SECONDS)
    client.lpush(JOB_QUEUE_NAME, job_id)


def get_job(job_id):
    data = get_redis().hgetall(job_key(job_id))
    if not data:
        return None

    for field in ("payload", "result"):
        raw = data.get(field)
        if raw:
            data[field] = json.loads(raw)
        else:
            data[field] = None
    return data


def update_job(job_id, status, result=None, error=""):
    client = get_redis()
    key = job_key(job_id)
    mapping = {
        "status": status,
        "updated_at": utc_now(),
        "error": error,
    }
    if result is not None:
        mapping["result"] = json.dumps(result, ensure_ascii=False)
    client.hset(key, mapping=mapping)
    client.expire(key, JOB_STATUS_TTL_SECONDS)


def wait_for_job(timeout=5):
    item = get_redis().brpop(JOB_QUEUE_NAME, timeout=timeout)
    return item[1] if item else None


def ping():
    return bool(get_redis().ping())
