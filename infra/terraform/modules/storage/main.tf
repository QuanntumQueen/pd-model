resource "yandex_kms_symmetric_key" "storage" {
  name              = "${var.name}-storage"
  folder_id         = var.folder_id
  default_algorithm = "AES_256"
  rotation_period   = "8760h"
}

# Аккаунт для DVC, MLflow и Airflow
resource "yandex_iam_service_account" "storage" {
  name      = "${var.name}-storage"
  folder_id = var.folder_id
}

resource "yandex_resourcemanager_folder_iam_member" "storage" {
  folder_id = var.folder_id
  role      = "storage.editor"
  member    = "serviceAccount:${yandex_iam_service_account.storage.id}"
}

resource "yandex_kms_symmetric_key_iam_binding" "storage" {
  symmetric_key_id = yandex_kms_symmetric_key.storage.id
  role             = "kms.keys.encrypterDecrypter"
  members          = ["serviceAccount:${yandex_iam_service_account.storage.id}"]
}

# Ключ S3 для DVC, MLflow и boto3
resource "yandex_iam_service_account_static_access_key" "storage" {
  service_account_id = yandex_iam_service_account.storage.id
  description        = "DVC, MLflow, Airflow"
}

# Имена бакетов глобальные, добавляем ID каталога
resource "yandex_storage_bucket" "this" {
  for_each = var.buckets

  bucket    = "${var.name}-${each.key}-${var.folder_id}"
  folder_id = var.folder_id
  tags      = var.labels

  anonymous_access_flags {
    read        = false
    list        = false
    config_read = false
  }

  versioning {
    enabled = true
  }

  server_side_encryption_configuration {
    rule {
      apply_server_side_encryption_by_default {
        kms_master_key_id = yandex_kms_symmetric_key.storage.id
        sse_algorithm     = "aws:kms"
      }
    }
  }

  lifecycle_rule {
    id                                     = "cleanup"
    enabled                                = true
    abort_incomplete_multipart_upload_days = 7

    noncurrent_version_expiration {
      days = var.noncurrent_days
    }
  }
}

# Реестр образов frontend и backend
resource "yandex_container_registry" "this" {
  name      = "${var.name}-registry"
  folder_id = var.folder_id
  labels    = var.labels
}
