# Бакет для state окружений, state самого bootstrap локальный
terraform {
  required_version = ">= 1.10"

  required_providers {
    yandex = {
      source  = "yandex-cloud/yandex"
      version = "~> 0.260"
    }
  }
}

# Токен в YC_TOKEN или ключ в YC_SERVICE_ACCOUNT_KEY_FILE
provider "yandex" {
  cloud_id  = var.cloud_id
  folder_id = var.folder_id
  zone      = "ru-central1-a"
}
