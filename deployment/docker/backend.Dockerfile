# syntax=docker/dockerfile:1
ARG PYTHON_IMAGE=python:3.13-slim

# Зависимости
FROM ${PYTHON_IMAGE} AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY requirements-api.txt .
RUN pip install -r requirements-api.txt

# Данные из DVC
FROM ${PYTHON_IMAGE} AS data
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN pip install "dvc[s3]==3.67.1"
WORKDIR /repo
COPY .dvc/config .dvc/config
COPY .dvcignore dvc.yaml dvc.lock ./
ARG DVC_REMOTE=minio
ARG DVC_ENDPOINT=http://host.docker.internal:9000
# Ключи только на время сборки
RUN --mount=type=secret,id=aws_key,env=AWS_ACCESS_KEY_ID \
    --mount=type=secret,id=aws_secret,env=AWS_SECRET_ACCESS_KEY \
    dvc config --local core.no_scm true \
    && dvc remote modify --local "$DVC_REMOTE" endpointurl "$DVC_ENDPOINT" \
    && dvc pull -r "$DVC_REMOTE" data/processed/train.csv

# Итоговый образ
FROM ${PYTHON_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/opt/venv/bin:$PATH
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --from=data /repo/data/processed/train.csv data/processed/train.csv
COPY --from=data /repo/dvc.lock dvc.lock
COPY src/ src/
COPY models/model.pkl models/nn_model.onnx models/nn_model_int8.onnx models/nn_preprocessor.pkl models/
COPY reports/metrics.json reports/nn_metrics.json reports/
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/', timeout=2)"
CMD ["uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
