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
    immich-db      = { pool = "fast", path = "/srv/immich/db" }
    immich-thumbs  = { pool = "fast", path = "/srv/immich/thumbs" }
    immich-library = { pool = "bulk", path = "/srv/immich/library" }
  }
}

resource "incus_instance" "immich" {
  project  = var.project
  name     = "immich"
  image    = "images:debian/13/cloud"
  profiles = ["default"]

  config = {
    "security.nesting"     = "true"
    "boot.autostart"       = "true"
    "limits.cpu"           = "8"
    "limits.memory"        = "16GiB"
    "cloud-init.user-data" = file("${path.module}/cloud-init.yaml")

    # Incus mounts the NVIDIA libraries of the host at each start, so they follow the host driver. NVENC needs video.
    "nvidia.runtime"             = "true"
    "nvidia.driver.capabilities" = "compute,utility,video"
  }

  # Shared, other containers can attach the same card. The vendor filter leaves out the iLO display adapter.
  device {
    name = "gpu"
    type = "gpu"
    properties = {
      gputype  = "physical"
      vendorid = "10de"
    }
  }

  # Replaces the NIC of the default profile to pin the address that Ansible and the LAN use.
  device {
    name = "eth0"
    type = "nic"
    properties = {
      network        = "incusbr0"
      "ipv4.address" = "10.10.20.10"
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
