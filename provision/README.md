# provision/ OpenTofu

OpenTofu configuration for Incus system containers and VMs on the compute node. Planned scope includes `production` and `testing` workspaces, networks, and profiles.

Ansible initialized Incus on compute with the `fast` storage pool, the `incusbr0` bridge and the default profile. This directory has no OpenTofu resources yet. Planned providers include the following.

- `lxc/incus` for containers, profiles, and networks
- `carlpett/sops` for secrets from `secrets/*.sops.yaml`
