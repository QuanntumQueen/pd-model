#!/bin/bash
# Деплой overlay с заданным тегом образов
# Запуск: bash scripts/k8s_deploy.sh deployment/kubernetes/overlays/staging <тег>
set -eu
OVERLAY=$1
TAG=$2
REGISTRY=${REGISTRY:-ghcr.io/quanntumqueen}

# Ключи хранилища для Secret, в git не попадают
printf 'AWS_ACCESS_KEY_ID=%s\nAWS_SECRET_ACCESS_KEY=%s\n' \
  "${AWS_ACCESS_KEY_ID:-change-me}" "${AWS_SECRET_ACCESS_KEY:-change-me}" > "$OVERLAY/storage.env"

(cd "$OVERLAY" && kustomize edit set image \
  "pd-model-backend=$REGISTRY/pd-model-backend:$TAG" \
  "pd-model-frontend=$REGISTRY/pd-model-frontend:$TAG")

# Webhook Ingress-контроллера может быть ещё не готов, поэтому повторяем
for i in 1 2 3 4 5; do
  kubectl apply -k "$OVERLAY" && break
  sleep 10
done

NS=$(awk '/^namespace:/{print $2}' "$OVERLAY/kustomization.yaml")
kubectl -n "$NS" rollout status deployment/backend --timeout=300s
kubectl -n "$NS" rollout status deployment/frontend --timeout=300s
kubectl -n "$NS" get pods -o wide
