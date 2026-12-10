# Рег. мастер, реплика в каждой зоне
resource "yandex_kubernetes_cluster" "this" {
  name                    = "${var.name}-k8s"
  folder_id               = var.folder_id
  network_id              = var.network_id
  cluster_ipv4_range      = var.cluster_ipv4_range
  service_ipv4_range      = var.service_ipv4_range
  service_account_id      = yandex_iam_service_account.cluster.id
  node_service_account_id = yandex_iam_service_account.nodes.id
  release_channel         = "STABLE"
  network_policy_provider = "CALICO"
  labels                  = var.labels

  master {
    version   = var.k8s_version
    public_ip = true
    security_group_ids = [
      yandex_vpc_security_group.main.id,
      yandex_vpc_security_group.master.id,
    ]

    regional {
      region = "ru-central1"

      dynamic "location" {
        for_each = var.subnet_ids
        content {
          zone      = location.key
          subnet_id = location.value
        }
      }
    }

    maintenance_policy {
      auto_upgrade = true

      maintenance_window {
        start_time = "02:00"
        duration   = "3h"
      }
    }

    dynamic "master_logging" {
      for_each = var.log_group_id == null ? [] : [var.log_group_id]
      content {
        enabled                    = true
        log_group_id               = master_logging.value
        kube_apiserver_enabled     = true
        cluster_autoscaler_enabled = true
        events_enabled             = true
        audit_enabled              = true
      }
    }
  }

  kms_provider {
    key_id = yandex_kms_symmetric_key.k8s.id
  }

  # Сначала роли(без них кластер не создаётся)
  depends_on = [
    yandex_resourcemanager_folder_iam_member.cluster,
    yandex_resourcemanager_folder_iam_member.nodes,
    yandex_kms_symmetric_key_iam_binding.k8s,
  ]
}
