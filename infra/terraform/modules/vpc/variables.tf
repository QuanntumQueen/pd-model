variable "name" {
  description = "Префикс имён"
  type        = string
}

variable "folder_id" {
  description = "ID каталога YC"
  type        = string
}

# Три зоны для отказоустойчивости
variable "subnets" {
  description = "Подсети по зонам"
  type        = map(string)
  default = {
    "ru-central1-a" = "10.10.0.0/24"
    "ru-central1-b" = "10.11.0.0/24"
    "ru-central1-d" = "10.12.0.0/24"
  }
}

variable "labels" {
  description = "Метки ресурсов"
  type        = map(string)
  default     = {}
}
