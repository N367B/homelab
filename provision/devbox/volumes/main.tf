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

# Separate state from the instance, so rebuilding the devbox never plans a volume deletion.
resource "incus_storage_volume" "devbox" {
  for_each = {
    devbox-home = "fast"
  }

  project = var.project
  name    = each.key
  pool    = each.value

  # Cap the dev volume so worktrees, node_modules and caches cannot fill the shared fast pool.
  config = {
    size = "100GiB"
  }

  lifecycle {
    prevent_destroy = true
  }
}
