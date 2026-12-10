output "state_bucket" {
  value = yandex_storage_bucket.state.bucket
}

# Для окружений: AWS_ACCESS_KEY_ID и AWS_SECRET_ACCESS_KEY
output "access_key" {
  value = yandex_iam_service_account_static_access_key.state.access_key
}

output "secret_key" {
  value     = yandex_iam_service_account_static_access_key.state.secret_key
  sensitive = true
}
