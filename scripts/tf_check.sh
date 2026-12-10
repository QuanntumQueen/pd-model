#!/usr/bin/env bash
# Проверка Terraform без облака
set -euo pipefail

TF_DIR=infra/terraform
OUT=reports/terraform
DIRS="modules/vpc modules/kubernetes modules/storage modules/monitoring bootstrap environments/staging environments/production"
mkdir -p "$OUT"

{
  terraform -version | head -1
  echo
  echo "== fmt -check -recursive"
  terraform -chdir="$TF_DIR" fmt -check -recursive -diff && echo "OK"
  for d in $DIRS; do
    echo
    echo "== $d: init -backend=false, validate"
    # с Google Drive провайдер не запускается
    export TF_DATA_DIR="/tmp/tfdata/$d"
    terraform -chdir="$TF_DIR/$d" init -backend=false -input=false -no-color > /dev/null
    terraform -chdir="$TF_DIR/$d" validate -no-color
  done
} 2>&1 | tee "$OUT/validate.log"
