# Аккаунт кластера: сеть, балансировщики, логи
resource "yandex_iam_service_account" "cluster" {
  name      = "${var.name}-k8s-cluster"
  folder_id = var.folder_id
}

# Аккаунт узлов, может только скачивать образы
resource "yandex_iam_service_account" "nodes" {
  name      = "${var.name}-k8s-nodes"
  folder_id = var.folder_id
}

resource "yandex_resourcemanager_folder_iam_member" "cluster" {
  for_each = toset([
    "k8s.clusters.agent",
    "vpc.publicAdmin",
    "load-balancer.admin",
    "logging.writer",
  ])

  folder_id = var.folder_id
  role      = each.value
  member    = "serviceAccount:${yandex_iam_service_account.cluster.id}"
}

resource "yandex_resourcemanager_folder_iam_member" "nodes" {
  folder_id = var.folder_id
  role      = "container-registry.images.puller"
  member    = "serviceAccount:${yandex_iam_service_account.nodes.id}"
}

# Шифрование секретов Kubernetes
resource "yandex_kms_symmetric_key" "k8s" {
  name              = "${var.name}-k8s-secrets"
  folder_id         = var.folder_id
  default_algorithm = "AES_256"
  rotation_period   = "8760h"
}

# Доступ только к этому ключу
resource "yandex_kms_symmetric_key_iam_binding" "k8s" {
  symmetric_key_id = yandex_kms_symmetric_key.k8s.id
  role             = "kms.keys.encrypterDecrypter"
  members          = ["serviceAccount:${yandex_iam_service_account.cluster.id}"]
}
