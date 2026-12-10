variable "name" {
  description = "Префикс имён"
  type        = string
}

variable "folder_id" {
  description = "ID каталога YC"
  type        = string
}

# dvc - данные и модели, mlflow - эксперименты, drift - отчёты Evidently
variable "buckets" {
  description = "Бакеты"
  type        = set(string)
  default     = ["dvc", "mlflow", "drift"]
}

variable "noncurrent_days" {
  description = "Дней хранения старых версий"
  type        = number
  default     = 30
}

variable "labels" {
  description = "Метки ресурсов"
  type        = map(string)
  default     = {}
}
