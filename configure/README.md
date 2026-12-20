# configure/ Ansible

OS-level configuration for both nodes and the VPS. I run it interactively from the admin workstation.

## Usage

```sh
cd configure
ansible-galaxy collection install -r requirements.yml
ansible-playbook site.yml                  # converge everything
ansible-playbook site.yml --limit edge     # edge only
ansible-playbook site.yml --check --diff   # drift detection
```

The baseline role stores the UDP buffer limits in `/etc/sysctl.d/90-homelab-quic.conf` so Debian 13 applies them at boot.

### Running from WSL on `/mnt/c`

The Windows drive is mounted world-writable, so Ansible silently ignores `ansible.cfg` there (and with it the inventory path), leaving no hosts to match. Point at the config explicitly so it is honored:

```sh
export ANSIBLE_CONFIG="$PWD/ansible.cfg"
ansible-playbook site.yml --limit edge -K
```

Permanent alternative: make `/mnt/c` non-world-writable via `/etc/wsl.conf` (`[automount]\noptions = "metadata,umask=22,fmask=11"`) then `wsl --shutdown`.

## Layout

| Path | Purpose |
| --- | --- |
| `site.yml` | Entry point. Baseline everywhere, then per-group roles |
| `bootstrap.yml` | First run on every new host (`make bootstrap LIMIT=<host>`, then `make deploy`). Sets up the admin user with passwordless sudo and keys, logging in as root on the VPS |
| `inventory/hosts.yml` | The two nodes (`edge`, `compute`) and the VPS (`vps`, address decrypted from SOPS) |
| `group_vars/` | Shared vars + per-group firewall ports |
| `roles/baseline` | Hostname, packages, SSH hardening, nftables, zram, scrub timer, unattended-upgrades (with an optional schedule and automatic reboot), snapper on `/` where enabled |
| `roles/network` | Static LAN address and optional IPv4 static routes (`lan_routes`) in `/etc/network/interfaces.d/lan` |
| `roles/docker_host` | Docker engine + compose plugin from the official repo. Edge and containers on compute |
| `roles/guest_updates` | After deployment, app and dev guests install Debian security updates and Docker packages automatically without rebooting. Docker upgrades may restart the daemon. |
| `roles/devbox` | Development packages, SOPS, the `t3` CLI and systemd lingering for the T3 Code container on compute (see `docs/devbox.md`) |
| `roles/docker_gpu` | NVIDIA CDI tools, so Docker inside an Incus container can use the GPU. Only for guests with `docker_gpu: true` |
| `roles/compose_stacks` | Deploys `apps/` stacks to `/opt/stacks/` with sops-rendered `.env` (decrypted on the controller) |
| `roles/edge_backup` | Restic backups of the edge, local and offsite |
| `roles/wireguard` | Stops the old WireGuard service of the edge. The VPN now runs as the `apps/edge/wg-easy` stack |
| `roles/nut` | NUT reads the UPS over USB on the edge |
| `roles/ml350_fans` | ML350 cooling through the modded iLO (see `docs/cooling.md`) |
| `roles/monitoring_base` | smartd, rasdaemon, EDAC memory error check and the `homelab-notify` alert script, which ZED and failed units also use (see `docs/alerts.md`). `monitoring_hardware: false` leaves out the hardware checks on the VPS |
| `roles/ilo_watch` | Edge timer that reads the iLO IML and alerts on new Critical or Caution entries |
| `roles/zfs` | OpenZFS, [pool creation safeguards](../docs/storage.md), datasets, ARC cap, monthly scrubs, ZED. Compute only |
| `roles/nvidia` | NVIDIA driver from Debian non-free and `nvtop` for interactive GPU monitoring. Compute only |
| `roles/incus_host` | Incus 7.0 LTS from Zabbly, its [web interface](../docs/bootstrap.md#incus-web-interface), its one-time preseed (bridge, storage pool, default profile) and the server keys in `incus_server_config` (OIDC login). Compute only |
| `roles/compute_power` | ML350 power on and clean shutdown from Home Assistant on the edge, through SSH and iLO Redfish (see `apps/README.md`) |
| `roles/unbound` | Removes the old Unbound host package. Unbound now runs as the `apps/edge/unbound` stack |
| `roles/cloud_vm` | Keeps cloud-init from undoing the hostname and SSH settings. VPS only |
| `roles/caddy_native` | Caddy from its apt repository with automatic TLS for `caddy_sites`. VPS only |
| `roles/ntfy_server` | ntfy from its apt repository with declarative accounts for the alerts. VPS only |
| `roles/edge_watch` | Checks the public edge services and their certificates from outside and alerts (see `docs/alerts.md`). VPS only |
