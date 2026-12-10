variable "name" {
  description = "Префикс имён"
  type        = string
}

variable "folder_id" {
  description = "ID каталога YC"
  type        = string
}

variable "network_id" {
  description = "ID сети YC"
  type        = string
}

variable "subnet_ids" {
  description = "Подсети из модуля vpc"
  type        = map(string)
}

variable "subnet_cidrs" {
  description = "CIDR подсетей узлов"
  type        = list(string)
}

# Доступные версии: yc managed-kubernetes list-versions
variable "k8s_version" {
  description = "Версия Kubernetes"
  type        = string
  default     = "1.33"
}

variable "cluster_ipv4_range" {
  description = "Адреса подов"
  type        = string
  default     = "10.112.0.0/16"
}

variable "service_ipv4_range" {
  description = "Адреса сервисов"
  type        = string
  default     = "10.96.0.0/16"
}

# Без default, чтобы не открыть API всем
variable "admin_cidrs" {
  description = "Адреса с доступом к API кластера"
  type        = list(string)
}

variable "cpu_nodes" {
  description = "Узлы CPU в каждой зоне"
  type = object({
    cores  = number
    memory = number
    min    = number
    max    = number
  })
  default = {
    cores  = 2
    memory = 8
    min    = 1
    max    = 3
  }
}

# Дешевле, но облако может их остановить
variable "preemptible" {
  description = "Прерываемые узлы CPU"
  type        = bool
  default     = false
}

variable "gpu_enabled" {
  description = "Нужна ли группа GPU"
  type        = bool
  default     = true
}

variable "gpu_zone" {
  description = "Зона узлов GPU"
  type        = string
  default     = "ru-central1-a"
}

variable "log_group_id" {
  description = "Группа логов мастера, null - без логов"
  type        = string
  default     = null
}

variable "labels" {
  description = "Метки ресурсов"
  type        = map(string)
  default     = {}
}
