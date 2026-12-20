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

locals {
  # Created by volumes/, which has its own state.
  volumes = {
    devbox-home = { pool = "fast", path = "/home/noe" }
  }
}

resource "incus_instance" "devbox" {
  project  = var.project
  name     = "devbox"
  image    = "images:debian/13/cloud"
  profiles = ["default"]

  config = {
    "security.nesting"     = "true"
    "boot.autostart"       = "true"
    "limits.cpu"           = "8"
    "limits.memory"        = "16GiB"
    "cloud-init.user-data" = file("${path.module}/cloud-init.yaml")
  }

  # Replaces the NIC of the default profile to pin the address that Ansible and the LAN use.
  device {
    name = "eth0"
    type = "nic"
    properties = {
      network        = "incusbr0"
      "ipv4.address" = "10.10.20.20"
    }
  }

  device {
    name = "root"
    type = "disk"
    properties = {
      path = "/"
      pool = "fast"
      size = "40GiB"
    }
  }

  dynamic "device" {
    for_each = local.volumes
    content {
      name = device.key
      type = "disk"
      properties = {
        pool   = device.value.pool
        source = device.key
        path   = device.value.path
      }
    }
  }

  wait_for {
    type = "cloud-init"
  }
}
