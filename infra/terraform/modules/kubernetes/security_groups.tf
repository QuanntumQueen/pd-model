# Служебный трафик кластера
resource "yandex_vpc_security_group" "main" {
  name       = "${var.name}-k8s-main"
  folder_id  = var.folder_id
  network_id = var.network_id

  ingress {
    description       = "Проверки балансировщика"
    protocol          = "TCP"
    predefined_target = "loadbalancer_healthchecks"
    from_port         = 0
    to_port           = 65535
  }

  ingress {
    description       = "Мастер и узлы"
    protocol          = "ANY"
    predefined_target = "self_security_group"
    from_port         = 0
    to_port           = 65535
  }

  ingress {
    description    = "Поды и сервисы"
    protocol       = "ANY"
    v4_cidr_blocks = [var.cluster_ipv4_range, var.service_ipv4_range]
    from_port      = 0
    to_port        = 65535
  }

  ingress {
    description    = "Ping из подсетей"
    protocol       = "ICMP"
    v4_cidr_blocks = var.subnet_cidrs
  }

  egress {
    description    = "Исходящий трафик"
    protocol       = "ANY"
    v4_cidr_blocks = ["0.0.0.0/0"]
    from_port      = 0
    to_port        = 65535
  }
}

# API кластера для admin_cidrs
resource "yandex_vpc_security_group" "master" {
  name       = "${var.name}-k8s-master"
  folder_id  = var.folder_id
  network_id = var.network_id

  ingress {
    description    = "kubectl и CI/CD"
    protocol       = "TCP"
    v4_cidr_blocks = var.admin_cidrs
    port           = 443
  }

  ingress {
    description    = "kubectl и CI/CD"
    protocol       = "TCP"
    v4_cidr_blocks = var.admin_cidrs
    port           = 6443
  }
}

# NodePort для Ingress(запросы идут через балансировщик)
resource "yandex_vpc_security_group" "nodes" {
  name       = "${var.name}-k8s-nodes"
  folder_id  = var.folder_id
  network_id = var.network_id

  ingress {
    description    = "NodePort для Ingress"
    protocol       = "TCP"
    v4_cidr_blocks = ["0.0.0.0/0"]
    from_port      = 30000
    to_port        = 32767
  }
}
