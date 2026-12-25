# Кэш ответов в Redis: одинаковый запрос к той же модели не считается второй раз.
# Включается переменной REDIS_URL (например redis://redis:6379/0). Без неё сервис работает без кэша,
# а если Redis недоступен, запрос просто считается моделью
import hashlib
import json
import os

from prometheus_client import Counter

CACHE = Counter("pd_cache_total", "Обращения к кэшу", ["model", "result"])
TTL = int(os.getenv("CACHE_TTL", "3600"))  # Сколько секунд хранить ответ
_state = {}


def client():
    url = os.getenv("REDIS_URL")
    if not url:
        return None
    if "client" not in _state:
        import redis

        _state["client"] = redis.Redis.from_url(url, socket_timeout=0.2, socket_connect_timeout=0.2)
    return _state["client"]


# Версия модели по размеру и времени файла: после замены модели старые ответы не используются
def model_version(path):
    try:
        st = os.stat(path)
        return f"{st.st_size}-{int(st.st_mtime)}"
    except OSError:
        return "unknown"


def make_key(model, version, data):
    raw = json.dumps(data, sort_keys=True).encode()
    return f"pd:{model}:{version}:{hashlib.sha256(raw).hexdigest()}"


def get(model, version, data):
    redis_client = client()
    if redis_client is None:
        return None
    try:
        raw = redis_client.get(make_key(model, version, data))
    except Exception:
        CACHE.labels(model, "error").inc()
        return None
    CACHE.labels(model, "hit" if raw else "miss").inc()
    return json.loads(raw) if raw else None


def put(model, version, data, value):
    redis_client = client()
    if redis_client is None:
        return
    try:
        redis_client.setex(make_key(model, version, data), TTL, json.dumps(value))
    except Exception:
        CACHE.labels(model, "error").inc()
