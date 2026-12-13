# TODO / Open Questions

Running list of everything still to decide, design, or build. Ordered roughly from "blocks other decisions" to "nice to have later". Not a strict plan, just a map.

## Top priority before other work

- [ ] Fix excessive ML350 fan noise when a sensor is unreadable. During bootstrap, the missing GPU reading set a floor of 80/255 on all fans, louder than the stock settings. Keep the system as quiet as possible while preserving thermal protection. Test brief startup gaps, sustained sensor loss and recovery. Confirm that a hot reading from another sensor still takes priority.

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
- [ ] Prototype early: one Incus container + one Docker compose app + one bind-mounted ZFS dataset on a throwaway pool, to validate the idmap/UID story before designing the full dataset tree
- [ ] Source a USB HDD for Local 2 backups (size? budget?)
- [ ] Decide ZFS native snapshots tool (Sanoid/Syncoid? zfs-autosnapshot? custom?)

## 3. Network

- [ ] Home Assistant Shelly integrations: reconfigure to `192.168.7.20` and `.21` once the plugs are back on the Wi-Fi
- [x] Lab IP layout: `10.10.0.0/16` for the lab, `10.99.0.0/16` for the edge zone, second octet per purpose (see `network.md`). Revisit only if a VPN client meets a network that also uses `10.10.x.x`
- [ ] Switch management over SSH instead of Telnet (interactive session works, scripted use untested), then close Telnet
- [ ] Tests for `scripts/net-apply` and `scripts/switch` failure paths (unconfirmed change, netmask drift, failed save, unreadable output)
- [ ] The `10.10.0.0/16` route on the edge (Ansible) and, for other LAN clients, on the Freebox. Incus created the compute bridge with NAT configured
- [x] Lock in final subnet plan (the `10.10.1.0` duplicate is fixed in `network.md`: incus `10.10.20.0/24`, vms `10.10.30.0/24`, apps `10.10.40.0/24`)
- [ ] VLANs (Core / Homelab / IoT / Mgmt): deferred. The Freebox LAN is flat. They come with a dedicated router (target in `network.md`)
- [ ] IPv6: the Freebox owns RAs, DNS and the prefix firewall (on). Decide later whether to hand out a delegated `/64` to the compute node
- [ ] Power schedule of the compute node from the edge through the iLO. WoL is impossible, the X520 has no Wake-on support (see `network.md`). Needs an iLO account with the Virtual Power and Reset privilege, its key in SOPS, and the on and off times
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

## 6. Observability (currently nothing planned)

- [ ] Pick a metrics stack (Prometheus+Grafana? Beszel? Netdata?)
- [ ] Pick a log stack (Loki? journald only? Vector?)
- [ ] Alerting target. The roles send to ntfy (`notify_ntfy_topic`, empty means journal only). Pick ntfy.sh or a self-hosted ntfy and put the topic in SOPS
- [ ] Minimum alerts for day 1: disk SMART, ZFS scrub/errors, UPS battery, host down, service down, cert expiry, backup failure
  - Written: smartd, ZED, EDAC memory errors (`monitoring_base`) and iLO IML errors read from the edge (`ilo_watch`). Not deployed on the edge yet
  - Still open: UPS battery, host down, service down, cert expiry, backup failure
  - Likely cheapest path: smartd + ZED mail/ntfy hooks first, Prometheus/Grafana as a later phase once services exist
- [ ] Uptime check (external ping of the edge). Run Uptime Kuma or similar on the PulseHeberg VPS so monitoring survives a home outage

## 7. Backup & recovery

Restic is now the selected backup engine for the first implementation. Edge backups are live, local and offsite (Tier 1). Compute backup details and a restore drill are still open.

- [x] Backup tool: Restic for the first implementation
- [x] Offsite target for Tier 1 edge state: OVH Object Storage, live
- [ ] Offsite target for Tier 2 (compute data): undecided, pick once sizes and monthly cost are known
- [ ] Rclone sync strategy per source (one-way vs bidi)
- [ ] Write `recovery.md` with literal restore steps from cold cloud
- [ ] Schedule a yearly restore drill
- [ ] Decide Immich / Nextcloud specific backup (DB dump + data vs app-aware export)
- [x] Decide what from Server 2 gets backed up initially: `/opt/stacks`, Caddy state, AdGuard work, Authentik DB dump

## 8. Operations

- [ ] Replace `ansible_distribution_release` with `ansible_facts['distribution_release']` in `baseline` and `incus_host` before ansible-core 2.24. Check the first-run warning about creating `/root/.ansible/tmp` with mode 0700 on a fresh install.
- [x] Update strategy: Renovate (Docker image tags in compose, OpenTofu providers, Ansible collections, GitHub Actions)
- [ ] No Watchtower. Confirm alternative cadence
- [x] NUT on the edge reads the UPS over USB and never shuts the edge down
- [ ] Fix the UPS fault `0x105` (see [ups.md](ups.md))
- [ ] Graceful shutdown of compute (<30% battery) once the UPS works, with a NUT admin account for beeper and battery tests
- [ ] Night shutdown / wake schedule for Server 1 (cron? scripted? manual?)
- [ ] CI for this repo? (linting ansible/opentofu, ansible --check on PRs, ...)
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
- [ ] Before sustained disk workloads, handle SMART timeouts per drive in `ml350_fans`. Test that a timeout on one drive preserves another drive's 60 °C reading, full fan demand and critical shutdown timer.
- [ ] Watch the ML350 fan agent during normal use (`journalctl -u ml350-fans-agent`). Aim for the lowest noise that keeps the hardware within its thermal limits.
- [ ] ML350 cooling: alert when the agent logs `[crit]` or cannot reach the iLO, once an alerting target exists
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
- [ ] Cooling: the disks idle at 46-47 °C and the agent disk curve starts at 46 °C, so it raises the fan floor while the node is idle. Move the start to 48-49 °C if the noise matters
- [ ] BIOS: switch the embedded SATA controller to AHCI if it is in Smart Array mode, and turn off PXE and option ROMs of the unused LOM ports (see `bootstrap.md`)
