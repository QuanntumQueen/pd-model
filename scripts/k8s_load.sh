#!/bin/sh
# Нагрузка для проверки HPA, запускается из frontend-пода (NetworkPolicy пускает его к backend)
BODY='{"LIMIT_BAL":50000,"SEX":2,"EDUCATION":2,"MARRIAGE":1,"AGE":35,"PAY_0":2,"PAY_2":2,"PAY_3":0,"PAY_4":0,"PAY_5":0,"PAY_6":0,"BILL_AMT1":46000,"BILL_AMT2":45000,"BILL_AMT3":44000,"BILL_AMT4":40000,"BILL_AMT5":38000,"BILL_AMT6":36000,"PAY_AMT1":0,"PAY_AMT2":1500,"PAY_AMT3":1500,"PAY_AMT4":1500,"PAY_AMT5":1500,"PAY_AMT6":1500}'
END=$(($(date +%s) + ${DURATION:-180}))
for i in 1 2 3 4 5 6 7 8; do
  while [ "$(date +%s)" -lt "$END" ]; do
    wget -qO /dev/null -T 3 --header "Content-Type: application/json" \
      --post-data "$BODY" http://backend:8000/v2/predict
  done &
done
wait
echo "нагрузка закончилась"
