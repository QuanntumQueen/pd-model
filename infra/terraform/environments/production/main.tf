locals {
  name = "pd-model-prod"
  labels = {
    project    = "pd-model"
    env        = "production"
    managed_by = "terraform"
  }
}

module "vpc" {
  source = "../../modules/vpc"

  name      = local.name
  folder_id = var.folder_id
  labels    = local.labels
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
}
