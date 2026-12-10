locals {
  name = "pd-model-stg"
  labels = {
    project    = "pd-model"
    env        = "staging"
    managed_by = "terraform"
  }
}

module "vpc" {
  source = "../../modules/vpc"

  name      = local.name
  folder_id = var.folder_id
  labels    = local.labels

  subnets = {
    "ru-central1-a" = "10.20.0.0/24"
    "ru-central1-b" = "10.21.0.0/24"
    "ru-central1-d" = "10.22.0.0/24"
  }
}

module "monitoring" {
  source = "../../modules/monitoring"

  name      = local.name
  folder_id = var.folder_id
  labels    = local.labels
}

module "storage" {
  source = "../../modules/storage"

  name      = local.name
  folder_id = var.folder_id
  labels    = local.labels
}

module "kubernetes" {
  source = "../../modules/kubernetes"

  name         = local.name
  folder_id    = var.folder_id
  network_id   = module.vpc.network_id
  subnet_ids   = module.vpc.subnet_ids
  subnet_cidrs = module.vpc.subnet_cidrs
  admin_cidrs  = var.admin_cidrs
  gpu_enabled  = var.gpu_enabled
  log_group_id = module.monitoring.log_group_id
  labels       = local.labels

  # Меньше узлов и прерываемые ВМ, так дешевле
  preemptible = true
  cpu_nodes = {
    cores  = 2
    memory = 4
    min    = 1
    max    = 2
  }
}
