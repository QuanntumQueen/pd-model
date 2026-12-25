# Архитектура

Здесь описано, из чего состоит сервис, как новая версия попадает к пользователям
и как за моделью следят после выкатки.

## Общая схема

```mermaid
flowchart LR
    subgraph data["Данные и обучение"]
        UCI["Датасет UCI"] --> DVC["DVC + S3 (MinIO)"]
        DVC --> TRAIN["Обучение, MLflow"]
        TRAIN --> MODELS["models/: v1 HistGB, v2 нейросеть ONNX"]
    end

    subgraph ci["CI/CD (GitHub Actions)"]
        TESTS["Тесты, стиль, Great Expectations"] --> BUILD["Сборка образов, Trivy"]
        BUILD --> GHCR["GHCR"]
        GHCR --> STAGING["staging: kind, smoke-тест, Locust"]
        STAGING --> PROD["production: canary 20/50/100%"]
    end

    subgraph k8s["Kubernetes"]
        ING["Ingress"] --> FRONT["frontend (nginx)"]
        ING --> BACK["backend (FastAPI): /predict, /v2/predict"]
    end

    subgraph mon["Мониторинг"]
        PROM["Prometheus"] --> GRAF["Grafana"]
        LOKI["Loki"] --> GRAF
        PROM --> AM["Alertmanager"]
        LOKI --> AM
    end

    subgraph retrain["Переобучение (Airflow)"]
        NEW["Новые клиенты"] --> CHECK["check_drift (Evidently)"]
        CHECK --> RT["retrain_model"] --> VAL["validate_model"] --> DEP["deploy_canary"]
    end

    MODELS --> TESTS
    PROD --> ING
    BACK --> PROM
    BACK --> LOKI
    DEP --> REG["MLflow Model Registry"]
    REG -. новая модель .-> TESTS
```

## Части системы

| Часть | Где лежит | Что делает |
|---|---|---|
| Данные | `data/`, `dvc.yaml` | DVC хранит данные в S3 (локально MinIO) и пересобирает конвейер prepare -> validate -> train -> monitor |
| Модели | `src/models/`, `models/` | v1: HistGradientBoosting в sklearn Pipeline, v2: нейросеть в ONNX. Эксперименты в MLflow |
| API | `src/api/` | FastAPI: `/predict` (v1) и `/v2/predict` (v2), метрики на `/metrics`, логи в JSON, кэш ответов в Redis |
| Образы | `deployment/docker/` | backend (данные для мониторинга берет из DVC при сборке) и frontend на nginx |
| Kubernetes | `deployment/kubernetes/` | Kustomize: base и окружения local, staging, production. HPA, PDB, NetworkPolicy |
| Облако | `infra/terraform/` | Yandex Cloud: сеть в трех зонах, кластер Kubernetes, узлы CPU и GPU, бакеты, логи |
| CI/CD | `.github/workflows/` | `ci.yml` основной конвейер, `blue-green.yml` и `shadow.yml` для проверок на Istio |
| Мониторинг | `deployment/monitoring/` | Prometheus, Grafana, Loki, Alloy, Alertmanager. 11 алертов, `docs/runbook.md` |
| Дрейф | `src/monitoring/` | PSI и Evidently: дрейф данных, падение качества, A/B-тест v1 и v2 |
| Переобучение | `dags/`, `src/pipeline/`, `deployment/airflow/` | Airflow 3: проверка дрейфа, обучение, автотесты, регистрация в MLflow |

## Как новая версия попадает к пользователям

1. Push в `main` запускает `ci.yml`: тесты, проверка стиля и данных, проверка конфигов Trivy, мониторинга и DAG.
2. Собираются образы, Trivy проверяет их на уязвимости, образы уходят в GHCR с тегом коммита.
3. Staging во временном кластере kind: сначала ставится текущая `stable`, затем новая версия.
   Smoke-тест и нагрузка Locust. Если что-то не так, откат на `stable`.
4. Production ждет ручного подтверждения. Новая версия получает 20%, затем 50% трафика (canary в ingress-nginx).
   Если ошибок нет, она получает 100% и становится `stable`. Если есть, откат.

Для Istio есть еще два сценария, они запускаются кнопкой: Blue-Green (переключение всего трафика)
и shadow (новая версия получает копию запросов, но пользователям не отвечает).

## Как следим за моделью

- Сервис: число запросов, ошибки, время ответа, прогнозы по моделям (Prometheus, Grafana).
- Логи всех контейнеров в Loki. Алерты приходят и по метрикам, и по логам.
- Дрейф данных и качество модели: Evidently по партиям новых клиентов, дашборд "Дрейф" в Grafana.
- Если данные "уехали" или качество упало, Airflow переобучает модель, проверяет ее
  и регистрирует в MLflow с меткой `canary`. Дальше она идет тем же путем через CI.

## Масштабирование и отказоустойчивость

Сейчас сделано:

- HPA: backend от 2 до 6 подов (в production от 3 до 10), frontend от 2 до 4.
  Проверено в minikube: под нагрузкой backend вырос с 2 до 6 подов.
- Автомасштабирование кластера: в Terraform у групп узлов CPU и GPU стоит `auto_scale`,
  узлы CPU от 1 до 3 в каждой зоне. Если подам не хватает места, облако добавляет узлы.
- Три зоны доступности (`ru-central1-a`, `-b`, `-d`): мастер Kubernetes региональный, узлы в каждой зоне.
  Если одна зона упадет, сервис продолжит работать в двух других.
- PodDisruptionBudget: при обслуживании узлов хотя бы 2 пода backend остаются в работе.

Георепликации (второго региона) пока нет. Для нее понадобится:

- второй кластер в другом регионе из тех же модулей Terraform;
- репликация бакетов с данными и моделями между регионами;
- глобальный балансировщик или DNS, который отправляет клиента в ближайший рабочий регион;
- выкатка через CI сначала в один регион, потом во второй.

## Что проверено и как

| Часть | Как проверено |
|---|---|
| Модель, API, тесты | локально и в CI, 48 тестов |
| Docker, Kubernetes | Docker Desktop и minikube на Windows, kind в CI |
| CI/CD, canary, Blue-Green, shadow | GitHub Actions, логи в `reports/cicd/` |
| Мониторинг и алерты | Docker Compose на ноутбуке, скриншоты в `reports/monitoring/` |
| Дрейф и A/B-тест | Colab, отчеты в `reports/drift/` и `reports/ab_test.json` |
| Airflow | Docker на ноутбуке, скриншоты в `reports/airflow/` |
| Terraform | `terraform validate` и Trivy, в облаке не запускался |
