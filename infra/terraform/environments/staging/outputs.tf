output "cluster_id" {
  value = module.kubernetes.cluster_id
}

output "cluster_endpoint" {
  value = module.kubernetes.cluster_endpoint
}

output "registry_id" {
  value = module.storage.registry_id
}

output "bucket_names" {
  value = module.storage.bucket_names
}

output "log_group_id" {
  value = module.monitoring.log_group_id
}
