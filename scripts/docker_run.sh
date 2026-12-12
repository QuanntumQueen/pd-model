#!/bin/bash
# Запуск frontend и backend через Docker Compose (Linux / Mac)
# Образы должны быть собраны, см. deployment/README.md
set -e
docker compose -f deployment/docker/compose.yaml up -d
echo "Form: http://localhost:8080"
