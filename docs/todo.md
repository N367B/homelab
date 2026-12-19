# TODO / Open Questions

Running list of everything still to decide, design, or build. Ordered roughly from "blocks other decisions" to "nice to have later". Not a strict plan, just a map.

## Top priority before other work

- [ ] Deploy the [revised fan policy](cooling.md#agent-policy) and check noise, temperatures and SSH frequency at idle, under load and during recovery. Check the GPU fallback on a subsequent boot.

## 0. Foundational decisions DONE

- [x] Base OS: Debian 13 (Trixie) on both nodes
- [x] Root filesystem: BTRFS native RAID1 (Server 1) / single drive (Server 2), root on the installer's `@rootfs` subvolume, snapper apt snapshots where `snapper_root` is on. The wider subvolume layout and grub-btrfs were dropped, the hosts are rebuilt from the repo
- [x] Repo visibility: public (treated as already-public during the build)
- [x] Secrets: SOPS + age, master key in Proton Pass + offline paper backup
- [x] IaC stack: Incus + OpenTofu + Ansible + Docker, plus Renovate for dependency PRs
- [x] Ansible runner: interactive runs from admin workstation. Scheduled `--check` drift detection from a controller container on the edge node

## 1. Day 0 bootstrap

- [x] Validate the [compute preseed](../bootstrap/README.md) on the ML350 and record the results
- [ ] Document USB installer creation
- [x] Admin user: `noe` on both nodes, key-only SSH, passwordless sudo. Hostnames `compute` / `edge` (see `bootstrap.md`)
- [ ] First-boot hardening checklist (firewall defaults, SSH config, unattended-upgrades or equivalent)

## 2. Storage

- [ ] Automate the second ESP sync after GRUB and shim updates. For now run `mirror.sh sync` as described in the [compute guide](../bootstrap/README.md)
- [ ] Turn on `snapper_root` on the edge (the compute node has it from its bootstrap)
- [x] OS boot layout on Server 1: BTRFS native RAID1 over both SSDs (install on one, convert on first boot). See `storage.md` / `bootstrap.md`
- [ ] Define ZFS dataset tree for `fast` pool (apps, databases, caches, ...)
- [ ] Define ZFS dataset tree for `bulk` pool (media, immich, nextcloud, archives, ...)
- [ ] Pick recordsize / compression / atime per dataset
- [ ] UID/GID scheme across host + Incus + Docker (avoid permission hell)
- [ ] Prototype early: one Incus container + one Docker compose app + one bind-mounted ZFS dataset, to validate the idmap/UID story before designing the full dataset tree. The [OpenTofu prototype](../provision/README.md) covers Incus-managed volumes, see [experiments](../provision/experiments.md) for host datasets
- [ ] Source a USB HDD for Local 2 backups (size? budget?)
- [ ] Decide ZFS native snapshots tool (Sanoid/Syncoid? zfs-autosnapshot? custom?)

## 3. Network

- [ ] Home Assistant Shelly integrations: reconfigure to `192.168.7.20` and `.21` once the plugs are back on the Wi-Fi
- [x] Lab IP layout: `10.10.0.0/16` for the lab, `10.99.0.0/16` for the edge zone, second octet per purpose (see `network.md`). Revisit only if a VPN client meets a network that also uses `10.10.x.x`
- [ ] Switch management over SSH instead of Telnet (interactive session works, scripted use untested), then close Telnet
- [ ] Tests for `scripts/net-apply` and `scripts/switch` failure paths (unconfirmed change, netmask drift, failed save, unreadable output)
- [ ] Manage the switch port profiles in `scripts/switch`. Today they are set by hand (see [network.md](network.md#switch-ports))
- [ ] The `10.10.0.0/16` route on the edge (Ansible) and, for other LAN clients, on the Freebox. Incus created the compute bridge with NAT configured
- [x] Lock in final subnet plan (the `10.10.1.0` duplicate is fixed in `network.md`: incus `10.10.20.0/24`, vms `10.10.30.0/24`, apps `10.10.40.0/24`)
- [ ] VLANs (Core / Homelab / IoT / Mgmt): deferred. The Freebox LAN is flat. They come with a dedicated router (target in `network.md`)
- [ ] IPv6: the Freebox owns RAs, DNS and the prefix firewall (on). Decide later whether to hand out a delegated `/64` to the compute node
- [x] On-demand power control of the compute node from Home Assistant through iLO Redfish, role `compute_power` (see [apps/README.md](../apps/README.md#ml350-power)). WoL is impossible, the X520 has no Wake-on support (see `network.md`)
- [ ] Power schedule of the compute node. The iLO account and the shutdown path exist through `compute_power`. Only the on and off times and the trigger are missing
- [x] Ansible-manage the static interface config on the edge (role `network`, applied with `scripts/net-apply/apply.sh`)
- [x] The compute node uses the static address configured in `group_vars/compute_nodes.yml`
- [x] Internal DNS / split-horizon: public DNS resolves home public IP, AdGuard resolves `*.{{ homelab_domain }}` to edge internally
- [x] Remote access: plain WireGuard on the edge node. No third-party dependency. Tailscale can be added later if it gets annoying
- [ ] Firewall scheme: host-level nftables per node today (edge done: SSH and DNS limited to private sources). Inter-subnet rules come with the router

## 4. Identity, routing, TLS

- [x] Reverse proxy: Caddy on edge
- [x] Routing config source: Caddyfile in Git
- [x] Identity provider: Authentik
- [x] TLS strategy: Let's Encrypt DNS-01 via Cloudflare. Per-host certs by default, wildcard optional
- [x] Default exposure policy: family-facing apps public, admin/infra tools (AdGuard, Dockge, *arr, qBittorrent, Ollama API) internal-only. See `services.md` exposure table
- [ ] Jellyfin: decide public vs VPN-only (still reconsidering)
- [ ] OIDC integration plan per app (native + SSO vs proxy auth)

## 5. Secrets management

- [x] Pick the tool: SOPS + age (see 0.)
- [ ] Define the workflow for adding a new secret
- [ ] Define rotation policy
- [x] Master/recovery key: Proton Pass + offline paper backup (see 0.)
- [x] Bootstrap: the age key stays on the admin workstation, secrets are decrypted there
- [ ] Remove the age key that is still on the edge (`~/.config/sops/age/keys.txt`, copied by the old bootstrap). Nothing on the edge needs it today. The planned drift controller gets its own key, limited to its scopes in `.sops.yaml`

## 6. Observability

- [ ] Pick a metrics stack (Prometheus+Grafana? Beszel? Netdata?)
- [ ] Pick a log stack (Loki? journald only? Vector?)
- [x] Alerting target. Self-hosted ntfy on the PulseHeberg VPS, deployed with the edge and the compute node publishing to it (see [vps.md](vps.md))
- [ ] Minimum alerts for day 1: disk SMART, ZFS scrub/errors, UPS battery, host down, service down, cert expiry, backup failure
  - Both hosts run smartd and EDAC checks. Compute runs ZED. The edge polls the ML350 iLO event log with `ilo_watch`
  - Still open: UPS battery, host down, service down, cert expiry, backup failure
  - Likely cheapest path: smartd + ZED mail/ntfy hooks first, Prometheus/Grafana as a later phase once services exist
- [ ] Uptime check (external ping of the edge). Run Uptime Kuma or similar on the PulseHeberg VPS so monitoring survives a home outage

## 7. Backup & recovery

Restic is now the selected backup engine for the first implementation. Edge backups are live, local and offsite (Tier 1). A first restore drill passed on 2026-12-13 (see [recovery.md](recovery.md)). Compute backup details and a full rebuild test are still open.

- [x] Backup tool: Restic for the first implementation
- [x] Offsite target for Tier 1 edge state: OVH Object Storage, live
- [ ] Offsite target for Tier 2 (compute data): undecided, pick once sizes and monthly cost are known
- [ ] Rclone sync strategy per source (one-way vs bidi)
- [x] Write `recovery.md` with literal restore steps from cold cloud
- [x] First restore drill of both edge repositories, files and Authentik dump (2026-12-13). A full rebuild on a blank machine is still untested
- [ ] Schedule a yearly restore drill
- [ ] Decide Immich / Nextcloud specific backup (DB dump + data vs app-aware export). Immich comes first
- [x] Decide what from Server 2 gets backed up initially: `/opt/stacks`, Caddy state, AdGuard work, Authentik DB dump

## 8. Operations

- [x] Prepare `/root/.ansible/tmp` with mode 0700 before adding package repositories on a fresh install.
- [x] Update strategy: Renovate (Docker image tags in compose, OpenTofu providers, Ansible collections, GitHub Actions)
- [ ] No Watchtower. Confirm alternative cadence
- [x] NUT on the edge reads the UPS over USB and never shuts the edge down
- [ ] Fix the UPS fault `0x105` (see [ups.md](ups.md))
- [ ] Graceful shutdown of compute (<30% battery) once the UPS works, with a NUT admin account for beeper and battery tests
- [ ] CI for this repo. GitHub Actions runs `make syntax` and the offline fan tests on every PR. Still open: linting Ansible and OpenTofu
- [ ] Tagged releases / rollback strategy for IaC
- [ ] Automatic OS updates on the edge (unattended-upgrades for the Docker repo, night reboot after the backup) with a notification on every automatic reboot, so an outage can be explained. The compute node updates everything already (see `storage.md`) and needs no reboot since it is off every night
- [ ] Firmware and OS to review every quarter, recording the version here: XikeStor switch, Freebox OS, iLO and BIOS of the ML350, Shelly plugs. Debian itself is a manual major upgrade
- [ ] Idempotence: the AdGuard config task reports a change on every run and restarts the container; the Docker apt key also reports drift
- [ ] Package upgrades on the edge (Docker, kernel, libc) in a planned window with a reboot

## 9. Edge SPOF mitigation

- [ ] Secondary DNS resolver on Server 1 (so DNS survives if edge dies during the day)
- [ ] Keep edge state minimal by design: compose files + SOPS in git, Authentik DB dump backed up off-box nightly (see `backup.md`). Target: fresh Debian + `bootstrap.md` + one Ansible run + one DB restore < 1 hour
- [ ] Can the lab be rebuilt on a spare mini-PC in < 1 hour? Test it.
- [ ] Document the manual recovery path if the edge is dead
- [ ] VPS as WireGuard rendezvous fallback (reach home even if the public IP changed while away) + secondary DNS candidate

## 10. Polish / smaller items

- [ ] Gluetun kill-switch health check for qBittorrent
- [ ] Home Assistant logs a Bluetooth permission error every minute (`Missing NET_ADMIN/NET_RAW`): disable the integration or give the container the capabilities
- [x] ML350 cooling: iLO tuning plus host agent, role `ml350_fans` (see [cooling.md](cooling.md))
- [x] ML350 cooling: apply timer deployed on the edge
- [x] Isolate SMART failures per drive in `ml350_fans` and test full fan demand and critical shutdown with another disk in timeout.
- [ ] Watch the ML350 fan agent during normal use (`journalctl -u ml350-fans-agent`). Aim for the lowest noise that keeps the hardware within its thermal limits.
- [ ] ML350 cooling: alert through `homelab-notify` when the agent logs `[crit]` or cannot reach the iLO
- [ ] Fill in `services.md` as services come online (ports, auth, notes)
- [ ] Fill in all the `TODO` placeholders scattered across `docs/`
- [ ] Diagram: network topology (one clear PNG/SVG)
- [ ] Diagram: service dependency graph

## 11. Stretch / future

- [ ] Second edge node for true HA (cheap mini-PC?)
- [ ] Off-site mirror (friend's place? parents' house?)
- [ ] Hardware security key (Yubikey) as root-of-trust for secrets
- [ ] Bare-metal monitoring of the UPS via SNMP NIC (requires buying the card)
- [ ] Consider k3s / k8s for the "testing" workspace (learning, not production)

## 12. Compute hardware follow-up

Found during the October 2026 validation of the compute node (see `hardware.md`).

- [ ] Memory: one uncorrectable error on P2 DIMM 9 under full CPU load on 2026-10-31, not reproduced since. P2 DIMM 4 failed POST training on 2026-10-26 before the CPU 2 sticks were shuffled. Swap P2 DIMM 9 with a CPU 1 stick and note the positions, so a repeat tells the stick from the slot or CPU
- [ ] `incusd` was killed 4 s after start on 1 boot out of 18 and Incus came back by itself after 10 minutes. Watch for it after the bootstrap
- [ ] Throughput from compute to the workstation was 2.3-6.9 Gbit/s while the other way reached 7.3-9.2. Retest against a native Linux host to rule out WSL
- [ ] Verify the new disk curve at 46-49 °C with a warmer inlet. Check that the fans settle after sustained disk use.
- [ ] BIOS: switch the embedded SATA controller to AHCI if it is in Smart Array mode, and turn off PXE and option ROMs of the unused LOM ports (see `bootstrap.md`)
