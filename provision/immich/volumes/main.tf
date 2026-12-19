terraform {
  required_providers {
    incus = {
      source  = "lxc/incus"
      version = "1.2.1"
    }
  }
}

provider "incus" {
  default_remote = "local"
}

variable "project" {
  description = "Incus project. Override it only for a disposable test."
  type        = string
  default     = "default"
}

# Separate state from the instance, so rebuilding Immich never plans a volume deletion.
resource "incus_storage_volume" "immich" {
  for_each = {
    immich-db      = "fast"
    immich-thumbs  = "fast"
    immich-library = "bulk"
  }

  project = var.project
  name    = each.key
  pool    = each.value

  lifecycle {
    prevent_destroy = true
  }
}
