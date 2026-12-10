# Логи мастера Kubernetes и Fluent Bit
resource "yandex_logging_group" "this" {
  name             = "${var.name}-logs"
  folder_id        = var.folder_id
  retention_period = var.log_retention
  labels           = var.labels
}

# Аккаунт агентов(может только писать метрики и логи)
resource "yandex_iam_service_account" "agent" {
  name      = "${var.name}-monitoring"
  folder_id = var.folder_id
}

resource "yandex_resourcemanager_folder_iam_member" "agent" {
  for_each = toset([
    "monitoring.editor",
    "logging.writer",
  ])

  folder_id = var.folder_id
  role      = each.value
  member    = "serviceAccount:${yandex_iam_service_account.agent.id}"
}

# Ключ для Secret с Fluent Bit
resource "yandex_iam_service_account_key" "agent" {
  service_account_id = yandex_iam_service_account.agent.id
  description        = "Fluent Bit и Prometheus в кластере"
}

# Дашборд инфраструктуры, метрики приложения -в Grafana
resource "yandex_monitoring_dashboard" "infra" {
  name      = "${var.name}-infra"
  title     = "pd-model: инфраструктура"
  folder_id = var.folder_id
  labels    = var.labels

  widgets {
    title {
      text = "Узлы кластера и хранилище"
      size = "TITLE_SIZE_M"
    }
    position {
      x = 0
      y = 0
      w = 36
      h = 2
    }
  }

  widgets {
    chart {
      chart_id       = "cpu"
      title          = "Загрузка CPU узлов, %"
      display_legend = true
      queries {
        target {
          query     = "\"cpu_utilization\"{folderId=\"${var.folder_id}\", service=\"compute\"}"
          text_mode = true
        }
      }
    }
    position {
      x = 0
      y = 2
      w = 18
      h = 8
    }
  }

  widgets {
    chart {
      chart_id       = "storage"
      title          = "Объём данных в бакетах"
      display_legend = true
      queries {
        target {
          query     = "\"space_usage\"{folderId=\"${var.folder_id}\", service=\"storage\"}"
          text_mode = true
        }
      }
    }
    position {
      x = 18
      y = 2
      w = 18
      h = 8
    }
  }
}
