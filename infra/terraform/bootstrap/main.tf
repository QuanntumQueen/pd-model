resource "yandex_kms_symmetric_key" "state" {
  name              = "pd-model-tfstate"
  folder_id         = var.folder_id
  default_algorithm = "AES_256"
  rotation_period   = "8760h"
}

# Аккаунт только для state
resource "yandex_iam_service_account" "state" {
  name      = "pd-model-tfstate"
  folder_id = var.folder_id
}

resource "yandex_resourcemanager_folder_iam_member" "state" {
  folder_id = var.folder_id
  role      = "storage.editor"
  member    = "serviceAccount:${yandex_iam_service_account.state.id}"
}

resource "yandex_kms_symmetric_key_iam_binding" "state" {
  symmetric_key_id = yandex_kms_symmetric_key.state.id
  role             = "kms.keys.encrypterDecrypter"
  members          = ["serviceAccount:${yandex_iam_service_account.state.id}"]
}

resource "yandex_iam_service_account_static_access_key" "state" {
  service_account_id = yandex_iam_service_account.state.id
  description        = "Backend s3"
}

# В state есть ключи: бакет закрыт, зашифрован, с версиями
resource "yandex_storage_bucket" "state" {
  bucket    = var.state_bucket
  folder_id = var.folder_id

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
        kms_master_key_id = yandex_kms_symmetric_key.state.id
        sse_algorithm     = "aws:kms"
      }
    }
  }

  lifecycle_rule {
    id      = "old-versions"
    enabled = true

    noncurrent_version_expiration {
      days = 90
    }
  }
}
