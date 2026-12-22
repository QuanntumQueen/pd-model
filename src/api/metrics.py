# Метрики Prometheus и журнал предсказаний для мониторинга
import json
import logging
import time

from fastapi import Request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.responses import Response

REQUESTS = Counter("http_requests_total", "Число HTTP-запросов", ["method", "path", "status"])
LATENCY = Histogram(
    "http_request_duration_seconds",
    "Время ответа",
    ["path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5),
)
PREDICTIONS = Counter("pd_predictions_total", "Число предсказаний", ["model", "default_class"])
PROBABILITY = Histogram(
    "pd_probability",
    "Распределение вероятности дефолта",
    ["model"],
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)

# Одна строка JSON на событие: Loki разбирает её по полям
log = logging.getLogger("pd_model")
if not log.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False


def log_event(level, **fields):
    log.log(level, json.dumps(fields, ensure_ascii=False))


# Учитывает каждый запрос, кроме самого /metrics
async def track_requests(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    except Exception as err:
        log_event(logging.ERROR, event="error", path=request.url.path, error=str(err))
        raise
    finally:
        route = request.scope.get("route")
        path = route.path if route else "other"
        if path != "/metrics":
            REQUESTS.labels(request.method, path, str(status)).inc()
            LATENCY.labels(path).observe(time.perf_counter() - start)


def record_prediction(model, proba, default_class):
    PREDICTIONS.labels(model, str(default_class)).inc()
    PROBABILITY.labels(model).observe(proba)
    log_event(
        logging.INFO,
        event="prediction",
        model=model,
        pd=round(proba, 4),
        default_class=default_class,
    )


def metrics_response():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
