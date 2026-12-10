variable "cloud_id" {
  description = "ID облака YC"
  type        = string
}

variable "folder_id" {
  description = "ID каталога YC"
  type        = string
}

# То же имя стоит в backend окружений
variable "state_bucket" {
  description = "Бакет для state"
  type        = string
  default     = "pd-model-tfstate"
}
