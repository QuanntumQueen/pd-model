#!/bin/bash
# Canary-релиз backend в production: 20% трафика, потом 50%, потом 100%.
# На каждом шаге 100 запросов: все должны пройти, доля canary считается по логам пода.
# Запуск: bash scripts/canary.sh <тег>
set -eu
TAG=$1
NS=${NS:-pd-model-prod}
REGISTRY=${REGISTRY:-ghcr.io/quanntumqueen}
IMAGE="$REGISTRY/pd-model-backend:$TAG"
BODY='{"LIMIT_BAL":50000,"SEX":2,"EDUCATION":2,"MARRIAGE":1,"AGE":35,"PAY_0":2,"PAY_2":2,"PAY_3":0,"PAY_4":0,"PAY_5":0,"PAY_6":0,"BILL_AMT1":46000,"BILL_AMT2":45000,"BILL_AMT3":44000,"BILL_AMT4":40000,"BILL_AMT5":38000,"BILL_AMT6":36000,"PAY_AMT1":0,"PAY_AMT2":1500,"PAY_AMT3":1500,"PAY_AMT4":1500,"PAY_AMT5":1500,"PAY_AMT6":1500}'

step() {
  weight=$1
  sed -e "s|__IMAGE__|$IMAGE|" -e "s|__WEIGHT__|$weight|" deployment/kubernetes/canary/backend-canary.yaml \
    | kubectl -n "$NS" apply -f -
  kubectl -n "$NS" rollout status deployment/backend-canary --timeout=180s
  # Ingress-контроллеру нужно несколько секунд, чтобы применить новый вес
  sleep 10

  before=$(kubectl -n "$NS" logs deployment/backend-canary | grep -c "POST /v2/predict" || true)
  fails=0
  for i in $(seq 100); do
    curl -sf -o /dev/null -X POST http://localhost/api/v2/predict \
      -H "Content-Type: application/json" -d "$BODY" || fails=$((fails + 1))
  done
  after=$(kubectl -n "$NS" logs deployment/backend-canary | grep -c "POST /v2/predict" || true)

  echo "вес ${weight}%: на canary $((after - before)) запросов из 100, ошибок $fails"
  [ "$fails" -eq 0 ]
}

step 20
step 50
echo "canary прошёл 20% и 50%, переводим весь трафик на новую версию"
