variable "cloud_id" {
  description = "ID облака YC"
  type        = string
}

variable "folder_id" {
  description = "ID каталога YC"
  type        = string
}

variable "admin_cidrs" {
  description = "Адреса с доступом к API кластера"
  type        = list(string)
}

variable "gpu_enabled" {
  description = "Нужна ли группа GPU"
  type        = bool
  default     = false
}
