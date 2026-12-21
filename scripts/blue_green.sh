#!/bin/bash
# Blue-Green на Istio: blue = текущая версия, green = новая.
# green сначала проверяется по заголовку x-version: green, потом на неё переключается весь трафик.
# Запуск: bash scripts/blue_green.sh <тег blue> <тег green> [файл модели для green]
set -eu
BLUE=$1
GREEN=$2
GREEN_MODEL=${3:-nn_model.onnx}
NS=${NS:-pd-model-bg}
URL=${URL:-http://localhost:8080}
REGISTRY=${REGISTRY:-ghcr.io/quanntumqueen}
BODY='{"LIMIT_BAL":50000,"SEX":2,"EDUCATION":2,"MARRIAGE":1,"AGE":35,"PAY_0":2,"PAY_2":2,"PAY_3":0,"PAY_4":0,"PAY_5":0,"PAY_6":0,"BILL_AMT1":46000,"BILL_AMT2":45000,"BILL_AMT3":44000,"BILL_AMT4":40000,"BILL_AMT5":38000,"BILL_AMT6":36000,"PAY_AMT1":0,"PAY_AMT2":1500,"PAY_AMT3":1500,"PAY_AMT4":1500,"PAY_AMT5":1500,"PAY_AMT6":1500}'

# Манифест с нужной активной версией
render() {
  sed -e "s|__BLUE__|$REGISTRY/pd-model-backend:$BLUE|" \
      -e "s|__GREEN__|$REGISTRY/pd-model-backend:$GREEN|" \
      -e "s|__GREEN_MODEL__|$GREEN_MODEL|" \
      -e "s|__ACTIVE__|$1|" deployment/istio/blue-green.yaml
}

# Сколько запросов обработала версия, по логам её пода
served() {
  kubectl -n "$NS" logs "deployment/backend-$1" -c backend | grep -c "POST /v2/predict" || true
}

# 20 запросов, печатает, сколько ушло на blue и green и сколько с ошибкой
send() {
  b0=$(served blue); g0=$(served green); fails=0
  for i in $(seq 20); do
    curl -sf -o /dev/null -X POST "$URL/api/v2/predict" \
      -H "Content-Type: application/json" "$@" -d "$BODY" || fails=$((fails + 1))
  done
  echo "blue $(( $(served blue) - b0 )), green $(( $(served green) - g0 )), ошибок $fails из 20"
  [ "$fails" -eq 0 ]
}

kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
kubectl label namespace "$NS" istio-injection=enabled --overwrite
render blue | kubectl -n "$NS" apply -f -
kubectl -n "$NS" rollout status deployment/backend-blue --timeout=300s
kubectl -n "$NS" rollout status deployment/backend-green --timeout=300s
kubectl -n "$NS" get pods
sleep 5

echo "== 1. Весь трафик на blue ($BLUE)"
send

echo "== 2. Проверка green ($GREEN) по заголовку x-version: green"
if ! send -H "x-version: green"; then
  echo "green не прошла проверку, трафик остаётся на blue"
  exit 1
fi

echo "== 3. Переключение всего трафика на green"
render green | kubectl -n "$NS" apply -f -
sleep 5
if ! send; then
  echo "после переключения есть ошибки, возвращаем трафик на blue"
  render blue | kubectl -n "$NS" apply -f -
  exit 1
fi
echo "Готово: трафик на green, blue оставлена для быстрого отката"
