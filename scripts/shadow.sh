#!/bin/bash
# Shadow deployment на Istio: main отвечает пользователям, shadow получает копию каждого запроса.
# Проверяем, что пользователи не видят ошибок, shadow видела все запросы, и сравниваем ответы моделей.
# Запуск: bash scripts/shadow.sh <тег main> <тег shadow> [файл модели для shadow]
set -eu
MAIN=$1
SHADOW=$2
SHADOW_MODEL=${3:-nn_model.onnx}
NS=${NS:-pd-model-shadow}
URL=${URL:-http://localhost:8080}
REGISTRY=${REGISTRY:-ghcr.io/quanntumqueen}
N=30

# Три клиента: хороший, средний, плохой
GOOD='{"LIMIT_BAL":500000,"SEX":2,"EDUCATION":2,"MARRIAGE":1,"AGE":40,"PAY_0":-1,"PAY_2":-1,"PAY_3":-1,"PAY_4":-1,"PAY_5":-1,"PAY_6":-1,"BILL_AMT1":46000,"BILL_AMT2":45000,"BILL_AMT3":44000,"BILL_AMT4":40000,"BILL_AMT5":38000,"BILL_AMT6":36000,"PAY_AMT1":20000,"PAY_AMT2":20000,"PAY_AMT3":20000,"PAY_AMT4":20000,"PAY_AMT5":20000,"PAY_AMT6":20000}'
MID='{"LIMIT_BAL":150000,"SEX":2,"EDUCATION":2,"MARRIAGE":1,"AGE":35,"PAY_0":0,"PAY_2":0,"PAY_3":0,"PAY_4":0,"PAY_5":0,"PAY_6":0,"BILL_AMT1":46000,"BILL_AMT2":45000,"BILL_AMT3":44000,"BILL_AMT4":40000,"BILL_AMT5":38000,"BILL_AMT6":36000,"PAY_AMT1":3000,"PAY_AMT2":1500,"PAY_AMT3":1500,"PAY_AMT4":1500,"PAY_AMT5":1500,"PAY_AMT6":1500}'
BAD='{"LIMIT_BAL":20000,"SEX":2,"EDUCATION":2,"MARRIAGE":1,"AGE":35,"PAY_0":3,"PAY_2":3,"PAY_3":3,"PAY_4":3,"PAY_5":3,"PAY_6":3,"BILL_AMT1":46000,"BILL_AMT2":45000,"BILL_AMT3":44000,"BILL_AMT4":40000,"BILL_AMT5":38000,"BILL_AMT6":36000,"PAY_AMT1":0,"PAY_AMT2":0,"PAY_AMT3":0,"PAY_AMT4":0,"PAY_AMT5":0,"PAY_AMT6":0}'

logs() { kubectl -n "$NS" logs "deployment/backend-$1" -c backend; }
# Сколько запросов к модели v2 дошло до версии и сколько из них с ошибкой
seen() { logs "$1" | grep -c "POST /v2/predict" || true; }
errors() { logs "$1" | grep "POST /v2/predict" | grep -vc '" 200' || true; }
# Прогнозы модели v2 по порядку, из JSON-строк лога
pds() { logs "$1" | grep '"event": "prediction"' | grep '"model": "v2"' | sed 's/.*"pd": \([0-9.]*\).*/\1/'; }

sed -e "s|__MAIN__|$REGISTRY/pd-model-backend:$MAIN|" \
    -e "s|__SHADOW__|$REGISTRY/pd-model-backend:$SHADOW|" \
    -e "s|__SHADOW_MODEL__|$SHADOW_MODEL|" deployment/istio/shadow.yaml > /tmp/shadow.yaml
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
kubectl label namespace "$NS" istio-injection=enabled --overwrite
kubectl -n "$NS" apply -f /tmp/shadow.yaml
kubectl -n "$NS" rollout status deployment/backend-main --timeout=300s
kubectl -n "$NS" rollout status deployment/backend-shadow --timeout=300s
kubectl -n "$NS" get pods
sleep 5

echo "== $N запросов: main ($MAIN), копия в shadow ($SHADOW, модель $SHADOW_MODEL)"
fails=0
for i in $(seq "$N"); do
  case $((i % 3)) in 0) body=$GOOD ;; 1) body=$MID ;; *) body=$BAD ;; esac
  curl -sf -o /dev/null -X POST "$URL/api/v2/predict" \
    -H "Content-Type: application/json" -d "$body" || fails=$((fails + 1))
done
sleep 3

echo "пользователи: ошибок $fails из $N"
echo "main обработала $(seen main), ошибок $(errors main)"
echo "shadow получила копий $(seen shadow), ошибок $(errors shadow)"

# Сравнение ответов: те же запросы, другая версия (по отсортированным PD, копии приходят асинхронно)
paste <(pds main | sort -n) <(pds shadow | sort -n) | awk '
  NF == 2 { n++; d = $1 - $2; if (d < 0) d = -d; if (d > max) max = d; if (d < 0.0001) same++ }
  END { if (n) printf "ответы shadow совпали с main: %d из %d, наибольшая разница PD %.4f\n", same, n, max;
        else print "у shadow нет ни одного ответа для сравнения" }'

[ "$fails" -eq 0 ] || { echo "ошибка: пользователи получили ошибки"; exit 1; }
[ "$(seen shadow)" -ge "$N" ] || { echo "ошибка: shadow получила не все запросы"; exit 1; }
if [ "$(errors shadow)" -gt 0 ]; then
  echo "shadow отвечает с ошибками: выкатывать её нельзя, пользователи этого не заметили"
else
  echo "shadow работает без ошибок, её можно выкатывать через canary"
fi
