output "log_group_id" {
  value = yandex_logging_group.this.id
}

output "agent_service_account_id" {
  value = yandex_iam_service_account.agent.id
}

output "agent_key" {
  description = "Ключ JSON для Secret в кластере"
  value = jsonencode({
    id                 = yandex_iam_service_account_key.agent.id
    service_account_id = yandex_iam_service_account.agent.id
    private_key        = yandex_iam_service_account_key.agent.private_key
  })
  sensitive = true
}

output "dashboard_id" {
  value = yandex_monitoring_dashboard.infra.id
}
