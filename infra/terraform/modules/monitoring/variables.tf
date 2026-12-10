variable "name" {
  description = "Префикс имён"
  type        = string
}

variable "folder_id" {
  description = "ID каталога YC"
  type        = string
}

variable "log_retention" {
  description = "Срок хранения логов"
  type        = string
  default     = "168h"
}

variable "labels" {
  description = "Метки ресурсов"
  type        = map(string)
  default     = {}
}
