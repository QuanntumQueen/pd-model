# Docker и Kubernetes

Сервис запускается локально в Docker Compose или в minikube. Проверено на Windows 10, Docker Desktop 29.4
и minikube 1.39 с Kubernetes 1.33, как в Terraform. Логи проверок лежат в `reports/docker/` и `reports/k8s/`.

## Образы

Backend собирается в три стадии: зависимости, данные из DVC, итоговый образ. При сборке DVC скачивает
`train.csv` (эталон для мониторинга дрейфа) из S3-хранилища. Ключи передаются как BuildKit secret
и в образе не остаются. Локально хранилище — MinIO, образ `pgsty/minio`: официальный `minio/minio`
удалён с Docker Hub.

Frontend сначала был на Streamlit, но образ вышел больше backend из-за pandas и pyarrow.
Форма переписана на HTML с nginx:

| Образ | На диске | Для скачивания |
|---|---|---|
| backend | 808 МБ | 190 МБ |
| frontend на Streamlit | 826 МБ | 189 МБ |
| frontend на nginx | 90 МБ | 25,6 МБ |

Оба образа работают не от root и имеют HEALTHCHECK. В frontend проверка идёт на `127.0.0.1`,
а не на `localhost`: в Alpine `localhost` сначала разрешается в IPv6, и контейнер считался нерабочим.

## Docker Compose

```
docker compose -f deployment/docker/compose.yaml up -d
```

Форма: http://localhost:8080, документация API: http://localhost:8000/docs.

## Kubernetes

Манифесты собраны через Kustomize: `base` общий, `overlays/local` для minikube.
В них Deployment с rolling update, ConfigMap, Secret, Service, Ingress, HPA, PodDisruptionBudget и NetworkPolicy.

Что добавлено сверх обязательного:
- проверки готовности и живости, чтобы трафик не шёл в неготовый под;
- пауза `preStop` 5 секунд: без неё при обновлении терялся 1 запрос из 60;
- NetworkPolicy через Calico: к backend можно только из frontend и Ingress;
- `limit-rps` в Ingress, защита от слишком частых запросов;
- `affinity`: backend предпочитает CPU-узлы из Terraform;
- поды без root, файловая система только для чтения.

| Проверка | Результат |
|---|---|
| форма и API через Ingress | работают, PD 0,5619 (v2) и 0,6579 (v1) |
| посторонний под → backend | заблокирован NetworkPolicy |
| rolling update под запросами | 60 из 60 успешных, откат работает |
| HPA под нагрузкой | CPU 235%, backend с 2 до 6 подов |

Форма в minikube, модели v2 и v1:

![Форма, v2](../reports/k8s/frontend_v2.jpg)
![Форма, v1](../reports/k8s/frontend_v1.jpg)

Запуск:
```
minikube start --driver=docker --cni=calico --kubernetes-version=v1.33.0
minikube addons enable ingress
minikube addons enable metrics-server
minikube image load pd-model-backend:1.0
minikube image load pd-model-frontend:2.0
cp deployment/kubernetes/overlays/local/storage.env.example deployment/kubernetes/overlays/local/storage.env
# В storage.env вписать ключи MinIO
kubectl apply -k deployment/kubernetes/overlays/local
minikube tunnel
```

Форма: http://127.0.0.1, API: http://127.0.0.1/api/. Нагрузка для HPA: `scripts/k8s_load.sh`.

## Сборка с нуля

1. Запустить MinIO и создать бакет `pd-model-dvc`:
   ```
   docker run -d --name minio -p 9000:9000 -p 9001:9001 -e MINIO_ROOT_USER=<логин> -e MINIO_ROOT_PASSWORD=<пароль> pgsty/minio server /data --console-address ":9001"
   docker exec minio mc alias set local http://localhost:9000 <логин> <пароль>
   docker exec minio mc mb local/pd-model-dvc
   ```
2. Скачать датасет [Default of Credit Card Clients](https://archive.ics.uci.edu/dataset/350/default+of+credit+card+clients)
   в `data/raw/`. Его md5 должен совпасть с `.dvc`-файлом (`25a64500f543274fd6c9db905bfeb968`).
3. `dvc repro prepare`, затем `dvc push -r minio` с ключами в `AWS_ACCESS_KEY_ID` и `AWS_SECRET_ACCESS_KEY`.
4. Собрать образы:
   ```
   docker build -f deployment/docker/backend.Dockerfile -t pd-model-backend:1.0 \
     --secret id=aws_key,env=AWS_ACCESS_KEY_ID --secret id=aws_secret,env=AWS_SECRET_ACCESS_KEY \
     --add-host host.docker.internal:host-gateway .
   docker build -f deployment/docker/frontend.Dockerfile -t pd-model-frontend:2.0 .
   ```

## CI/CD (GitHub Actions)

Workflow `.github/workflows/ci.yml` запускается на каждый push в main:

1. Тесты: flake8, black, Great Expectations, pytest.
2. Trivy проверяет Terraform, манифесты и Dockerfile.
3. Сборка образов, smoke-тест, Trivy по образам, публикация в GHCR.
4. Staging в кластере kind: smoke-тест и нагрузка Locust на 60 секунд.
5. Production после ручного подтверждения: canary 20% и 50%, потом 100%.
   Если проверка не прошла, версия откатывается на `stable`.

Облака в CI нет, поэтому staging и production поднимаются в kind на время запуска.

Trivy останавливает публикацию только при уязвимостях CRITICAL. Четыре CRITICAL в nginx
вынесены в `.trivyignore`: они в модулях, которые не используются (почта, HTTP/2, HTTP/3).

Нагрузка на staging: 768 запросов, 0 ошибок, p95 14 мс.
Отчёты Locust: https://quanntumqueen.github.io/pd-model/

### Результаты canary и Blue-Green

Canary в production (`scripts/canary.sh`, ingress-nginx):

| Вес canary | Попало на новую версию | Ошибок |
|---|---|---|
| 20% | 18 из 100 | 0 |
| 50% | 42 из 100 | 0 |

Blue-Green на Istio: отдельный workflow `blue-green.yml`, запускается кнопкой в Actions.
blue — версия `stable`, green — новая. Green проверяется по заголовку `x-version: green`,
потом VirtualService переключает на неё весь трафик.

| Запуск | До переключения | Проверка green | После переключения |
|---|---|---|---|
| обычный | 20 на blue | 20 на green, 0 ошибок | 20 на green, 0 ошибок |
| green сломана | 20 на blue | 20 ошибок из 20 | переключения нет, трафик на blue |

Shadow на Istio: отдельный workflow `shadow.yml`, запускается кнопкой.
Пользователям отвечает старая версия (`stable`), а новая получает копию каждого запроса.
Ответы новой версии никому не отправляются, их только сравнивают со старой.

| Запуск | Ошибки у пользователей | Копий у новой версии | Её ошибки | Ответы совпали |
|---|---|---|---|---|
| обычный | 0 из 30 | 30 | 0 | 30 из 30 |
| новая версия сломана | 0 из 30 | 30 | 30 | — |

Даже сломанная новая версия пользователям не мешает.

Логи: `reports/cicd/`.
