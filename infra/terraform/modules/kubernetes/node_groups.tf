# Узлы CPU(своя группа и автомасштабирование в каждой зоне)
resource "yandex_kubernetes_node_group" "cpu" {
  for_each = var.subnet_ids

  cluster_id  = yandex_kubernetes_cluster.this.id
  name        = "${var.name}-cpu-${each.key}"
  version     = var.k8s_version
  labels      = var.labels
  node_labels = { workload = "cpu" }

  instance_template {
    platform_id = "standard-v3"

    resources {
      cores         = var.cpu_nodes.cores
      memory        = var.cpu_nodes.memory
      core_fraction = 100
    }

    boot_disk {
      type = "network-ssd"
      size = 64
    }

    network_interface {
      nat        = false
      subnet_ids = [each.value]
      security_group_ids = [
        yandex_vpc_security_group.main.id,
        yandex_vpc_security_group.nodes.id,
      ]
    }

    container_runtime {
      type = "containerd"
    }

    scheduling_policy {
      preemptible = var.preemptible
    }
  }

  scale_policy {
    auto_scale {
      min     = var.cpu_nodes.min
      max     = var.cpu_nodes.max
      initial = var.cpu_nodes.min
    }
  }

  allocation_policy {
    location {
      zone = each.key
    }
  }

  # Обновляем по одному узлу
  deploy_policy {
    max_expansion   = 1
    max_unavailable = 0
  }

  maintenance_policy {
    auto_upgrade = true
    auto_repair  = true
  }
}

# Узлы GPU (T4) от нуля(taint не пускает сюда обычные поды)
resource "yandex_kubernetes_node_group" "gpu" {
  count = var.gpu_enabled ? 1 : 0

  cluster_id  = yandex_kubernetes_cluster.this.id
  name        = "${var.name}-gpu"
  version     = var.k8s_version
  labels      = var.labels
  node_labels = { workload = "gpu" }
  node_taints = ["nvidia.com/gpu=true:NoSchedule"]

  instance_template {
    platform_id = "standard-v3-t4"

    resources {
      cores  = 4
      memory = 16
      gpus   = 1
    }

    gpu_settings {
      gpu_environment = "runc_drivers_cuda"
    }

    boot_disk {
      type = "network-ssd"
      size = 100
    }

    network_interface {
      nat        = false
      subnet_ids = [var.subnet_ids[var.gpu_zone]]
      security_group_ids = [
        yandex_vpc_security_group.main.id,
        yandex_vpc_security_group.nodes.id,
      ]
    }

    container_runtime {
      type = "containerd"
    }
  }

  scale_policy {
    auto_scale {
      min     = 0
      max     = 2
      initial = 0
    }
  }

  allocation_policy {
    location {
      zone = var.gpu_zone
    }
  }

  maintenance_policy {
    auto_upgrade = true
    auto_repair  = true
  }
}
