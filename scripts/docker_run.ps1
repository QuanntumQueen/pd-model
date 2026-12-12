# Запуск frontend и backend через Docker Compose (Windows PowerShell)
# Образы должны быть собраны, см. deployment/README.md
docker compose -f deployment/docker/compose.yaml up -d
Write-Host "Form: http://localhost:8080"
