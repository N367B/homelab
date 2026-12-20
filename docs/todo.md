# TODO

Everything still to decide, design or build, from current work to distant goals. A vague or far away goal stays here until it is done or dropped on purpose. Remove an item when it is done, since git keeps the history. A decision goes to the doc it belongs to.

## In progress

- [ ] Shut the ML350 down for real from Home Assistant and check that it ends powered off
- [ ] Test Immich with a few throwaway photos, from the mobile app and over the VPN, and check that it comes back after a compute reboot
- [ ] Check the first nightly backup that uses the new database dump script

## Next

- [ ] Stop the fan floor from flipping at idle. On 2026-12-19 the hottest disk moved between 48 and 49 °C and the floor between 16 and 40 about every 16 minutes. Adjust the disk curve in `ml350_fans`
- [ ] Check the edge from the VPS (Uptime Kuma or similar), its public services and their certificates included, and alert through ntfy. Nothing reports a dead edge today
- [ ] Alert when the latest Restic snapshot is too old, and run `restic check` every week (see [recovery.md](recovery.md))
- [ ] Send the `[crit]` lines and iLO failures of the ML350 fan agent through `homelab-notify`
- [ ] Update the edge automatically like compute. It needs the Docker repository in `unattended_upgrades_extra_origins`, `snapper_root`, and a reboot after the nightly backup with a notification. Until then Docker packages wait for a manual upgrade
- [ ] Move AdGuard to v1.0.2 with its approval box in [Renovate issue #1](https://github.com/N367B/homelab/issues/1). Leave the Postgres box alone (see [apps/README.md](../apps/README.md))
- [ ] Stop the AdGuard restart on every deploy. AdGuard rewrites its config when it starts, so the Ansible template always sees a change. The Docker and Zabbly apt keys also report drift
- [ ] Run `mirror.sh sync` automatically after GRUB and shim updates on compute. They install by themselves, but the second SSD keeps the old boot files

## Compute and apps

- [ ] Deploy Immich on the GPU and select NVENC in its admin page (see [provision](../provision/README.md#gpu))
- [ ] Immich with Authentik login
- [ ] Check the GPU inside the containers after the first automatic NVIDIA driver update
- [ ] Automatic package updates inside the Incus containers. Docker, Debian and the NVIDIA tools there wait for a manual upgrade today
- [ ] Deploy the other planned apps of [services.md](services.md) one by one and fill in their ports, auth and notes
- [ ] Set Docker address pools inside the Incus containers
- [ ] Standardize the user and group IDs of the containers on the edge and inside the guests, so file ownership stays predictable across Docker and restores. Incus already handles the mapping between host and guest
- [ ] Choose a management UI for the compose stacks, such as Dockge (see [services.md](services.md))
- [ ] Power schedule for compute. The on and off times and the trigger are missing. The evening backup runs before the shutdown
- [ ] Clean shutdown of compute below 30 % UPS battery, with compute as a NUT client and a NUT admin account for the beeper and battery tests. Start with a battery test (see [ups.md](ups.md))
- [ ] Gluetun kill switch health check for qBittorrent
- [ ] k3s or k8s in a testing workspace, to learn and not for production

## Storage and backup

- [ ] Before real photos go into Immich, decide where the data lives, then set up and test the compute backup (see [backup.md](backup.md))
- [ ] Choose between a database dump with the files and an app export for the Immich and Nextcloud backups. Immich comes first
- [ ] Buy a USB disk for the second local copy. Size and budget are open
- [ ] Offsite target for the compute data (Tier 2), once sizes and monthly cost are known
- [ ] Rclone sync strategy per source, one way or both ways
- [ ] Offsite mirror at a friend's or at my parents'
- [ ] Yearly restore drill

## Network

- [ ] Dedicated router, then VLANs (Core, Homelab, IoT, Mgmt) and the firewall rules between them (target in [network.md](network.md))
- [ ] IPv6. Decide whether compute gets a delegated `/64`, and let the edge send the router advertisements so IPv6 clients get its DNS instead of the one from the Freebox. Check every firewall before publishing a service over IPv6
- [ ] Manage the switch port profiles in `scripts/switch`. Today they are set by hand (see [network.md](network.md#switch-ports))
- [ ] Switch admin account, and management over SSH instead of Telnet. An interactive session works but scripted use is untested. Then close Telnet
- [ ] Tests for the failure paths of `scripts/net-apply` and `scripts/switch` (unconfirmed change, netmask drift, failed save, unreadable output)
- [ ] Review the Freebox settings (remote API access, WAN ping reply, adblock, Wake-on-LAN, default SSID)
- [ ] Configure the built-in Wi-Fi of the edge as a network fallback
- [ ] Check that clients really fall back to the second DNS handed out by DHCP (the Freebox) when the edge is down
- [ ] Limit the admin services behind Caddy to the VPN instead of the whole LAN
- [ ] Web UI for the WireGuard peers, if adding them by hand becomes annoying
- [ ] Measure the throughput of the edge (2.5G) against the 8G line
- [ ] WireGuard peers for the VPS and other services in `10.99.0.100` to `.199`, recorded in [vpn.md](vpn.md)

## Identity and secrets

- [ ] Create the admin and family accounts and groups in Authentik, choose a naming convention, and choose the password, passkey and MFA policy
- [ ] Keep the exposure policy next to the service definitions, so routing and docs can be checked from one place
- [ ] Choose per app between native login, OIDC, forward-auth and private access
- [ ] Jellyfin public or VPN only
- [ ] Describe how to add a new secret
- [ ] Define a rotation policy for secrets
- [ ] Hardware key (Yubikey) as the root of trust for secrets

## Monitoring

- [ ] Metrics stack (Prometheus and Grafana, Beszel or Netdata)
- [ ] Log stack (Loki, journald only or Vector)
- [ ] Remaining alerts for UPS battery, host down, service down, certificate expiry and compute backups
- [ ] SNMP card for the UPS, so its monitoring does not depend on the edge

## Operations and repo

- [ ] Rework the Home Assistant dashboards and move them to code where possible
- [ ] Scheduled `--check` drift detection from a controller container on the edge, with its own age key limited to its scopes in `.sops.yaml`
- [ ] Lint Ansible and OpenTofu in CI
- [ ] Tagged releases and a rollback strategy
- [ ] Confirm the update cadence without Watchtower
- [ ] Review firmware and OS every quarter and record the versions (XikeStor switch, Freebox OS, iLO and BIOS of the ML350, Shelly plugs). A Debian major upgrade stays manual
- [ ] First boot hardening checklist (firewall defaults, SSH, unattended upgrades)
- [ ] Document how to create the USB installer
- [ ] Diagrams of the network topology and of the service dependencies

## Survive the loss of the edge

- [ ] Rebuild the edge on a blank machine or spare mini PC from git and the OVH copy, in less than an hour. Only the restore of the files and the database has been tested
- [ ] Keep the state on the edge minimal, so a fresh Debian, one Ansible run and one database restore are enough
- [ ] Document the manual recovery path when the edge is dead
- [ ] Second DNS resolver on compute or on the VPS, handed out by DHCP. The Freebox takes up to four
- [ ] VPS as a WireGuard fallback, to reach home when the public IP changed. It needs a UDP port in `firewall_open_udp` and forwarding rules
- [ ] Second edge node for real high availability

## Compute hardware

Measurements and history are in [hardware.md](hardware.md) and [cooling.md](cooling.md).

- [ ] Swap P2 DIMM 9 with a CPU 1 stick and note the positions, so a repeat of the memory error tells the stick from the slot or the CPU
- [ ] Watch for `incusd` being killed right after boot, seen on 1 boot out of 18
- [ ] Retest the throughput from compute to the workstation against a native Linux host, to rule out WSL
- [ ] Check the fan policy and its SSH frequency under load, during recovery, with a warmer inlet and after sustained disk use, and the GPU fallback on the next boot. Aim for the lowest noise within the thermal limits
- [ ] Turn off PXE and the option ROMs of the unused ML350 network ports at the next visit to the BIOS
