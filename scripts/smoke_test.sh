#!/bin/bash
# Smoke-тест: форма открывается, backend отвечает через /api/
# Запуск: bash scripts/smoke_test.sh http://localhost:8080
set -eu
URL=${1:-http://localhost:8080}
BODY='{"LIMIT_BAL":50000,"SEX":2,"EDUCATION":2,"MARRIAGE":1,"AGE":35,"PAY_0":2,"PAY_2":2,"PAY_3":0,"PAY_4":0,"PAY_5":0,"PAY_6":0,"BILL_AMT1":46000,"BILL_AMT2":45000,"BILL_AMT3":44000,"BILL_AMT4":40000,"BILL_AMT5":38000,"BILL_AMT6":36000,"PAY_AMT1":0,"PAY_AMT2":1500,"PAY_AMT3":1500,"PAY_AMT4":1500,"PAY_AMT5":1500,"PAY_AMT6":1500}'

code() { curl -s -o /dev/null -w "%{http_code}" "$1" || true; }

# Ждать до 2 минут, пока ответят и форма, и API.
# Маршруты Ingress включаются не одновременно,проверяем оба.
for _ in $(seq 60); do
  [ "$(code "$URL/")" = 200 ] && [ "$(code "$URL/api/")" = 200 ] && break
  sleep 2
done
echo "форма: HTTP $(code "$URL/"), api: HTTP $(code "$URL/api/")"
[ "$(code "$URL/")" = 200 ] && [ "$(code "$URL/api/")" = 200 ]

# Несколько попыток в течение минуты: после удаления canary Ingress не сразу перестраивается.
# При неудаче печатаем код и ответ, чтобы по логу было видно причину
for model in v2/predict predict; do
  for _ in $(seq 30); do
    answer=$(curl -s -w ' HTTP %{http_code}' -X POST "$URL/api/$model" \
      -H "Content-Type: application/json" -d "$BODY" || true)
    echo "$answer" | grep -q '"default_probability"' && break
    sleep 2
  done
  echo "$model: $answer"
  echo "$answer" | grep -q '"default_probability"'
done
echo "smoke-тест пройден"
