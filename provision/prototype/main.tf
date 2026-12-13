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

resource "incus_project" "lab" {
  name = "lab-idmap"
  config = {
    "features.images"          = "false"
    "features.profiles"        = "false"
    "features.storage.volumes" = "true"
  }
}

resource "incus_storage_volume" "data" {
  project = incus_project.lab.name
  pool    = "fast"
  name    = "scratch"
  config  = { size = "1GiB" }
}

resource "incus_instance" "guest" {
  project  = incus_project.lab.name
  name     = "idmap-test"
  image    = "images:debian/13"
  profiles = ["default"]

  config = {
    "security.privileged" = "false"
    "security.nesting"    = "true"
    "limits.cpu"          = "2"
    "limits.memory"       = "2GiB"
    "boot.autostart"      = "false"
  }

  device {
    name = "root"
    type = "disk"
    properties = {
      path = "/"
      pool = "fast"
      size = "6GiB"
    }
  }

  device {
    name = "data"
    type = "disk"
    properties = {
      path   = "/data"
      pool   = incus_storage_volume.data.pool
      source = incus_storage_volume.data.name
    }
  }
}
