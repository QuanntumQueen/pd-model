# PD-модель: вероятность дефолта по кредитной карте

Модель оценивает вероятность дефолта (Probability of Default, PD) клиента кредитной карты в следующем месяце.
Данные: [Default of Credit Card Clients](https://archive.ics.uci.edu/dataset/350/default+of+credit+card+clients) (UCI),
30 000 клиентов банка за апрель-сентябрь 2005 года, доля дефолтов 22%.

Проект проходит весь путь модели: от анализа данных и обучения до работы в Kubernetes.
Есть REST API в Docker, облачная инфраструктура в Terraform, CI/CD с canary, мониторинг и алерты,
контроль дрейфа и автоматическое переобучение в Airflow.

Как все связано, показано на схеме в [docs/architecture.md](docs/architecture.md).

## Результат

Лучшая модель: HistGradientBoosting внутри sklearn Pipeline.

| Метрика | Значение |
|---|---|
| ROC-AUC, кросс-валидация (5 фолдов) | 0.788 ± 0.007 |
| ROC-AUC, test | 0.776 |
| Gini, test | 0.552 |
| Precision / Recall / F1, test | 0.510 / 0.560 / 0.533 |
| Порог классификации | 0.28 (подобран по F1) |

![ROC-кривая](reports/figures/roc_hist_gb.png)

## Структура проекта

```
data/raw/                       исходный xls (под контролем DVC)
data/processed/                 train.csv, test.csv (создаются шагом prepare)
data/expectations/              правила Great Expectations
models/model.pkl                итоговая модель
notebooks/01_eda.ipynb          разведочный анализ
notebooks/02_experiments.ipynb  анализ экспериментов MLflow
reports/                        метрики, сравнение моделей, отчет PSI, графики
src/data/                       загрузка, очистка, разбиение, валидация
src/features/                   новые признаки
src/models/                     Pipeline, метрики, обучение с MLflow
src/api/                        REST API на FastAPI
src/monitoring/                 дрейф (PSI, Evidently), A/B-тест моделей
src/pipeline/                   шаги переобучения для Airflow
dags/                           DAG Airflow
tests/                          тесты pytest
scripts/                        запуск Docker, проверки Terraform, нагрузка для HPA
dvc.yaml                        конвейер prepare -> validate -> train -> monitor
deployment/                     Docker-образы, Compose, манифесты Kubernetes
deployment/monitoring/          мониторинг: Prometheus, Grafana, Loki, алерты
deployment/istio/               Blue-Green и shadow на Istio
deployment/airflow/             Airflow в Docker
docs/architecture.md            схема и описание архитектуры
deployment/istio/               Blue-Green и shadow на Istio
deployment/airflow/             Airflow в Docker
docs/architecture.md            схема и описание архитектуры
docs/runbook.md                 что делать при алертах
.github/workflows/              CI/CD на GitHub Actions
infra/terraform/                облачная инфраструктура (Terraform, Yandex Cloud)
```

## Данные и признаки

Очистка (`src/data/make_dataset.py`): 
- удалены столбец ID и 35 полных дубликатов
- данные разбиты на train и test (80/20) с сохранением доли дефолтов.

Новые признаки (`src/features/build_features.py`), обоснование в `notebooks/01_eda.ipynb`:

| Признак | Смысл |
|---|---|
| `N_DELAYS` | число месяцев с просрочкой из 6 |
| `N_ZERO_PAY` | число месяцев без платежа |
| `PAY_AMT_MEAN` | средний платеж |
| `UTIL`, `UTIL_MEAN` | загрузка лимита (долг / лимит): последний месяц и в среднем |
| `AGE_BIN` | возрастная группа: риск зависит от возраста нелинейно |

Недокументированные коды `EDUCATION` (0, 5, 6) и `MARRIAGE` (0) объединены в категорию "другое".

Признаки считаются внутри модели: трансформер `FeatureEngineer` стоит первым шагом Pipeline,
поэтому API передает модели исходные данные клиента.

## Валидация данных

`src/data/validation.py` проверяет данные набором правил Great Expectations (74 проверки): состав столбцов,
пропуски, типы, допустимые диапазоны и коды категорий. Если хотя бы одна проверка не пройдена,
скрипт завершается с кодом 1, и конвейер останавливается.

Тесты в `tests/test_validation.py` специально портят данные (пропуск, возраст 150, пол 3, отрицательный платеж,
пропавший столбец) и проверяют, что валидация это замечает.

## Модель и эксперименты

Pipeline: `FeatureEngineer` -> предобработка (числовые признаки: медиана вместо пропусков и StandardScaler;
категориальные: мода и OneHotEncoder) -> модель.

Сравнивались 5 моделей с подбором гиперпараметров через GridSearchCV (5 фолдов, метрика ROC-AUC).
Все запуски записаны в MLflow: параметры, метрики, ROC-кривая и сама модель.

| Модель | CV ROC-AUC | Test ROC-AUC | Gini | F1 | Время обучения |
|---|---|---|---|---|---|
| HistGradientBoosting | 0.788 | 0.776 | 0.552 | 0.533 | 47 с |
| Случайный лес | 0.787 | 0.776 | 0.552 | 0.540 | 243 с |
| Градиентный бустинг | 0.787 | 0.777 | 0.553 | 0.534 | 464 с |
| Дерево решений | 0.775 | 0.761 | 0.522 | 0.513 | 19 с |
| Логистическая регрессия | 0.758 | 0.751 | 0.502 | 0.517 | 16 с |

Три ансамбля дают почти одинаковое качество: разница между ними меньше разброса между фолдами.
Выбрана HistGradientBoosting: лучший результат на кросс-валидации и обучение в 5-10 раз быстрее.
Модель и порог выбирались только по train, test использован один раз для итоговой оценки.
Подробный анализ в `notebooks/02_experiments.ipynb`.

![MLflow: список запусков](reports/figures/mlflow_runs.png)

![MLflow: сравнение моделей](reports/figures/mlflow_compare.png)

## Воспроизводимость (DVC)

Конвейер описан в `dvc.yaml`: prepare -> validate -> train -> monitor.
DVC запускает только те шаги, у которых изменился код или данные.

```
pip install -r requirements.txt
dvc repro
dvc metrics show
```

Исходный файл данных хранится в DVC-хранилище автора и в git не входит. Чтобы запустить конвейер с нуля,
скачайте `default of credit card clients.xls` со страницы датасета UCI и положите его в `data/raw/`.

После переобучения с нуля метрики совпали с прежними до четвертого знака.

## Тесты и CI

48 тестов pytest: очистка данных, признаки, валидация, Pipeline и метрики, API, метрики сервиса, дрейф, A/B-тест.

```
python -m pytest -v
```

При каждом push GitHub Actions (`.github/workflows/ci.yml`) проверяет стиль кода (flake8, black),
запускает валидацию данных на образце `tests/data/sample.csv` и все тесты.
Дальше идут сборка и выкатка, они описаны в разделе CI/CD.
Дальше идут сборка и выкатка, они описаны в разделе CI/CD.

## REST API в Docker

Сервис на FastAPI: `POST /predict` принимает данные клиента и возвращает класс и вероятность дефолта.
Входные данные проверяются: недопустимые значения (например, SEX=3) и пропущенные поля отклоняются с кодом 422.

Сервис и веб-форма запускаются через Docker Compose. Образы нужно один раз собрать,
как описано в [deployment/README.md](deployment/README.md).

Linux / Mac: `bash scripts/docker_run.sh`, Windows: `powershell -ExecutionPolicy Bypass -File scripts\docker_run.ps1`.

Форма: http://localhost:8080. Документация API: http://localhost:8000/docs (POST /predict -> Try it out -> Execute).
Остановить: `docker compose -f deployment/docker/compose.yaml down`.

Без Docker сервис запускается из корня проекта командой `uvicorn src.api.app:app --port 8000`.

Пример ответа для клиента с просрочкой 2 месяца подряд:
```
{"default_class": 1, "default_probability": 0.6579, "threshold": 0.28}
```

| Клиент | Вероятность дефолта | Класс |
|---|---|---|
| Большой лимит, каждый месяц платит всю сумму | 0.08 | 0 |
| Без просрочек, лимит почти исчерпан | 0.21 | 0 |
| Просрочка 2 месяца подряд | 0.66 | 1 |

![Ответ сервиса в Docker](reports/figures/docker_predict.png)

Возможные проблемы:
- `Cannot connect to the Docker daemon`: Docker не запущен;
- `port is already allocated`: порт 8000 или 8080 занят, поменяйте левую часть `ports` в `deployment/docker/compose.yaml`;
- на Windows "выполнение сценариев отключено": запускайте скрипт через `powershell -ExecutionPolicy Bypass -File`, как выше.

## Кэш Redis

Backend запоминает ответы в Redis. Если тот же клиент приходит снова, ответ берется из кэша,
и модель не считает его второй раз. Ключ зависит от данных клиента и от версии файла модели,
поэтому после замены модели старые ответы не используются. Ответ хранится час.

Кэш включается переменной `REDIS_URL`, в Docker Compose Redis уже подключен.
Если Redis нет или он не отвечает, сервис просто считает модель, как раньше.
Сколько ответов пришло из кэша, видно по метрике `pd_cache_total`.

Проверка на 200 запросах к каждой модели, 50 разных клиентов по 4 раза:

| Модель | Первый запрос | Повторный, из кэша |
|---|---|---|
| v1 | 22.6 мс | 5.0 мс |
| v2 | 21.9 мс | 5.6 мс |

Из 400 ответов 300 пришли из кэша. Результат: `reports/cache_demo.txt`.

## Мониторинг дрейфа (PSI)

`src/monitoring/psi.py` считает Population Stability Index для 8 признаков и для прогноза модели.
Эталон: train, с ним сравниваются test и test с искусственным дрейфом (лимиты снижены на 30%,
у всех клиентов просрочка на месяц больше). Пороги: меньше 0.1 стабильно, от 0.1 до 0.25 умеренный сдвиг,
больше 0.25 значительный сдвиг.

```
python -m src.monitoring.psi
```

| Признак | train -> test | train -> дрейф |
|---|---|---|
| LIMIT_BAL | 0.0015 | 0.5473 |
| PAY_0 | 0.0008 | 1.5484 |
| N_DELAYS | 0.0006 | 0.8556 |
| UTIL | 0.0011 | 0.4220 |
| AGE | 0.0009 | 0.0009 |
| BILL_AMT1 | 0.0022 | 0.0022 |
| score (PD) | 0.0006 | 0.4323 |

На test дрейфа нет. На искусственном дрейфе PSI отмечает измененные признаки, признаки, которые из них
считаются (N_DELAYS, UTIL), и прогноз модели. Остальные признаки остаются стабильными.
Полный отчет в `reports/psi_report.csv`.
Проверка в Evidently и падение качества модели описаны ниже, в разделе "Дрейф, качество модели и A/B-тест".
Проверка в Evidently и падение качества модели описаны ниже, в разделе "Дрейф, качество модели и A/B-тест".

## Облачная инфраструктура (Terraform)

В `infra/terraform/` описана инфраструктура в Yandex Cloud: сеть, кластер Kubernetes с узлами
CPU и GPU, бакеты и логи. Есть два окружения, staging и production.

В облаке конфигурация не запускалась, код проверен через
`terraform validate`:

```
bash scripts/tf_check.sh
```

Подробнее: [infra/terraform/README.md](infra/terraform/README.md).

## Docker и Kubernetes

Backend и frontend собраны в отдельные многостадийные образы. Образ backend при сборке сам скачивает
эталонные данные через DVC из S3-хранилища (локально MinIO). Frontend сначала был на Streamlit (826 МБ),
после переписывания на nginx стал 90 МБ. Манифесты Kubernetes (Kustomize) проверены в minikube:
rolling update без потерь запросов, автомасштабирование backend с 2 до 6 подов под нагрузкой,
NetworkPolicy пропускает к backend только frontend и Ingress.

Подробнее, с логами проверок и инструкцией по запуску: [deployment/README.md](deployment/README.md).

## CI/CD

Тесты, сборка, проверка Trivy, деплой в staging и production с canary, Blue-Green и shadow на Istio.
Подробнее: [deployment/README.md](deployment/README.md#cicd-github-actions).

## Мониторинг и алерты

Мониторинг лежит в `deployment/monitoring/` и запускается через Docker Compose:

- Prometheus собирает метрики сервиса и сервера;
- Loki собирает логи всех контейнеров;
- Grafana показывает четыре дашборда: "Сервис и модель", "Инфраструктура", "Логи", "Дрейф";
- Alertmanager отправляет письма об алертах, локально они приходят в Mailpit.

Алертов 11: 9 по метрикам и 2 по логам. Что делать при каждом, написано в [docs/runbook.md](docs/runbook.md).

Запуск:

```
docker compose -f deployment/monitoring/compose.yaml up -d
powershell -File scripts/monitoring_load.ps1
```

Grafana: http://localhost:3000 (admin / admin), почта: http://localhost:8025.
Проект нужно запускать с обычного диска, с Google Drive Docker не видит файлы настроек.

Дашборды с данными можно открыть без запуска:
[Сервис и модель](https://snapshots.raintank.io/dashboard/snapshot/bdAfv37d1oPZBhjLVoTxqVRuWosUMXzI),
[Инфраструктура](https://snapshots.raintank.io/dashboard/snapshot/bHwzIvcfsL7Kg0WEKR4naJgD42Q6wqrr),
[Логи](https://snapshots.raintank.io/dashboard/snapshot/LZtQuJyOmDq00SH6TIUEb0QU5bX2kLx1).

Что проверено:
- 3210 запросов за 3 минуты, ошибок нет, ответ около 25 мс;
- модель v2 специально сломали: через 2-4 минуты пришли письма об ошибках.

<details>
<summary>Скриншоты</summary>

![Сервис и модель](reports/monitoring/service_1.jpg)
![Распределение PD](reports/monitoring/service_2.jpg)
![Инфраструктура](reports/monitoring/infra_1.jpg)
![Контейнеры](reports/monitoring/infra_2.jpg)
![Логи](reports/monitoring/logs_1.jpg)
![Ошибки в логах](reports/monitoring/logs_2.jpg)
![Ошибки при проверке](reports/monitoring/alert_errors.jpg)
![Alertmanager](reports/monitoring/alertmanager.jpg)
![Письма](reports/monitoring/mailpit_list.jpg)
![Письмо об ошибках](reports/monitoring/mailpit_mail.jpg)

</details>

## Дрейф, качество модели и A/B-тест

Дрейф считается в Evidently 0.7. В задании пример на старом API (`evidently.report`, `DataDriftTable`),
в новых версиях его убрали, поэтому здесь новый: `from evidently import Report`, `DataDriftPreset`.

В данных нет времени, это один срез клиентов. Поэтому поток новых клиентов имитируется:
test (6000 клиентов, на которых модель не обучалась) случайно делится на 5 частей по 1200 человек,
каждая часть считается условной "неделей", и в каждой специально изменено что-то свое.
Шестая "неделя": клиенты 45+ из test без изменений. Так проверка выглядела бы в работе:
раз в неделю новые клиенты сравниваются с обучающими данными.

| Неделя | Что изменили | Дрейф | ROC-AUC v1 | Переобучать? |
|---|---|---|---|---|
| 1 | ничего | 0% | 0.755 | нет |
| 2 | лимиты −15% | 22% | 0.782 | нет |
| 3 | лимиты −30%, просрочки +1 месяц | 67% | 0.741 | да, дрейф |
| 4 | часть надежных клиентов стала уходить в дефолт | 0% | 0.725 | да, качество |
| 5 | то же, но сильнее | 0% | 0.710 | да, качество |
| 6 | только клиенты 45+ | 11% | 0.804 | нет |

Переобучать, если изменилось 30% признаков или ROC-AUC упал больше чем на 0.05.

Выводы:
- дрейф данных видно раньше, чем падает качество (неделя 3);
- в неделях 4-5 сами данные не изменились, поэтому Evidently дрейфа не видит, видно только падение качества;
- неделя 4 на границе: в другом запуске падение было 0.038, и правило не сработало.
  ROC-AUC и без изменений скачет между неделями примерно на 0.03, так что порог 0.05 стоит подбирать по истории;
- клиенты 45+ модели не мешают.

![ROC-AUC по неделям](reports/figures/drift_auc.png)

Итоги по неделям также пишутся в `deployment/monitoring/textfile/drift.prom`. Prometheus читает этот файл
через node-exporter, и в Grafana они видны на дашборде "Дрейф"
([снимок с данными](https://snapshots.raintank.io/dashboard/snapshot/uKALXF0RqVzTwnODVO2BRZ03Oy16EOd1)).

![Дашборд "Дрейф"](reports/monitoring/drift.jpg)

Отчеты Evidently (скачать и открыть в браузере):
[дрейф, неделя 3](reports/drift/data_drift_week3.html),
[дрейф, неделя 6](reports/drift/data_drift_week6.html),
[качество, неделя 5](reports/drift/model_quality_week5.html).

A/B-тест v1 и v2 (`reports/ab_test.json`):
- на одних и тех же клиентах v1 чуть лучше: ROC-AUC выше на 0.006, и это не случайность;
- если делить клиентов пополам, разницы не видно: дефолтов среди одобренных 12.7% и 12.9%.

Оставляем v1: она немного лучше, а заметной разницы для бизнеса нет.

Запуск:

```
python -m src.monitoring.drift
python -m src.monitoring.ab_test
```

## Переобучение в Airflow

Модель переобучается сама, когда приходят новые клиенты. Это делают два DAG в `dags/retrain_pd_model.py`:

- `pd_new_data` каждые 10 минут смотрит, появился ли файл с новыми клиентами;
- если появился, запускается `pd_retrain`. Еще он запускается раз в неделю по расписанию.

Шаги `pd_retrain`:

1. `check_drift`: нужно ли переобучать. Проверка та же, что в разделе про дрейф. Если не нужно, дальше ничего не делается.
2. `retrain_model`: обучаем новую модель на старых данных и части новых, сохраняем ее в MLflow.
3. `validate_model`: проверяем новую модель. На новых клиентах она должна быть лучше старой, а на старых не хуже.
4. `deploy_canary`: регистрируем модель в MLflow с меткой `canary`. Выкатка на 20%, 50% и 100% идет через CI.

В конце файл с клиентами уходит в архив, чтобы не обучаться на нем второй раз.

Что получилось на клиентах из недели с concept drift:

| Шаг | Результат |
|---|---|
| check_drift | ROC-AUC упал до 0.710, нужно переобучать |
| retrain_model | 24 571 клиент, из них 599 новых |
| validate_model | на новых 0.698 -> 0.713, на старых 0.771 -> 0.774, проверки пройдены |
| deploy_canary | новая версия модели в MLflow с меткой canary |

Новая модель стала лучше, но ненамного: новых клиентов пока мало. Если новых данных нет, DAG ничего не обучает.

Запуск:

```
cd deployment/airflow
docker compose up -d --build
```

Airflow откроется на http://localhost:8081. Чтобы проверить, добавьте новых клиентов:

```
docker compose exec airflow bash -c "cd /opt/project && /home/airflow/pd-venv/bin/python -m src.pipeline.retrain new-data --scenario concept"
```

Через минуту `pd_retrain` запустится сам. Итоги шагов лежат в `reports/retrain/`.

<details>
<summary>Скриншоты</summary>

![Airflow работает](reports/airflow/airflow_home.jpg)
![Два DAG](reports/airflow/airflow_dags.jpg)
![Новых данных нет](reports/airflow/airflow_waiting.jpg)
![Запуск без данных](reports/airflow/airflow_no_data.jpg)
![Пришли данные, запуск pd_retrain](reports/airflow/airflow_new_data.jpg)
![Переобучение](reports/airflow/airflow_retrain.jpg)
![Проверка новой модели](reports/airflow/airflow_validate.jpg)

</details>
