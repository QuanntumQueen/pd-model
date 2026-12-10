output "cluster_id" {
  value = yandex_kubernetes_cluster.this.id
}

output "cluster_endpoint" {
  value = yandex_kubernetes_cluster.this.master[0].external_v4_endpoint
}

output "cluster_ca_certificate" {
  value     = yandex_kubernetes_cluster.this.master[0].cluster_ca_certificate
  sensitive = true
}

output "node_service_account_id" {
  value = yandex_iam_service_account.nodes.id
}
