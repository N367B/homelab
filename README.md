# Home Datacenter

[![Validate](https://github.com/N367B/homelab/actions/workflows/validate.yml/badge.svg)](https://github.com/N367B/homelab/actions/workflows/validate.yml)

This repo tracks my dual-node home datacenter. It covers operating system state, edge services, application stacks, secrets, and the notes I need to rebuild or operate the lab.

> Edge runs the core services. Compute has booted with mirrored Btrfs, both ZFS pools, NVIDIA and Incus 7.0 LTS. Immich runs there in an Incus container for testing, without real photos ([provision](provision/README.md#immich)). The other apps are still planned.

## How the lab fits together

[![Freebox routes the home LAN. Edge runs DNS, VPN and HTTPS around the clock. Compute hosts Docker stacks inside Incus and provides GPU and ZFS storage.](docs/diagrams/architecture-photos.png)](docs/diagrams/architecture-photos.png)

[Illustrated map](docs/diagrams/architecture.svg) · [Full-size photo map](docs/diagrams/architecture-photos.png) · [Hardware](docs/hardware.md) · [Switch ports](docs/network.md#switch-ports)

Blue lines show LAN membership. Only the Compute link identifies a physical switch port. Purple arrows connect services. The UPS powers Compute over the orange line. Edge monitors it over USB.

The Freebox keeps Wi-Fi and DHCP running independently of both servers. When Compute shuts down, Edge still serves local DNS, VPN, sign-in and home automation.

Immich illustrates the [application layout](provision/README.md#application-layout). The [service directory](docs/services.md) lists individual apps, access rules and plans. See [network routes](docs/network.md#subnets), [web traffic](docs/routing.md#model), [backups](docs/backup.md) and [monitoring](docs/alerts.md) for the details.

## Philosophy & Goals

The guiding principles for this lab, in rough order of priority:

- Reproducibility: everything important lives in Git. Manual terminal commands are limited to Day 0 hardware bootstrapping. Ongoing configuration, application deployments, storage management, and state changes should come from this repo.
- Maintainability: boring, well-documented tools over clever ones. A tired-me at 2am should be able to understand what past-me built.
- Stability (where it matters): the lab runs real family services (photos, docs, media). For anything in the critical path, uptime and data integrity come before shiny features.
- Room to experiment: new tools should be easy to test in isolated workspaces, never directly on the critical path. Trying the bleeding edge should be cheap. Breaking production should be hard.
- Future-proof (within reason): avoid painting myself into corners with exotic stacks or one-vendor lock-in. Pick tools with active communities and clear upgrade paths.
- Easy enough: I'm an engineer, so a reasonable learning curve is fine, but not every piece needs to be a research project. Pragmatism > purity.
- Recoverability: the servers are disposable. Data, secrets, and IaC are not. Any node should be rebuildable from this repo + backups in a single afternoon.

## Architecture Philosophy

The lab is split across two physical nodes, with one small always-on machine and one larger compute/storage box.

- Node 1 (Compute): heavy workloads, hardware-accelerated machine learning, media transcoding, most application services, and bulk storage. The plan is to keep the bare-metal host clean with Incus workspaces before running application containers inside them. Power on and shutdown from Home Assistant work today, with a clean SSH shutdown first and the iLO power button as fallback ([apps/README.md](apps/README.md#ml350-power)). An automatic overnight schedule is planned.
- Node 2 (Edge): always-on critical services such as ingress, DNS (AdGuard with a local Unbound resolver), identity, VPN, Home Assistant and backup automation. If the compute node is powered down, the edge node remains online.

## Tech Stack Overview

Current stack, with some compute-node pieces still planned rather than implemented.

- Infrastructure Automation:
  - Ansible: OS-level configuration, run from the admin workstation
  - OpenTofu: Incus system containers on the compute node
  - Renovate: automated dependency PRs (Docker image tags in compose, OpenTofu providers, Ansible collections, GitHub Actions)

- Virtualization & Containment:
  - Incus: system containers / VMs on the compute node
  - Docker: application containers inside Incus workspaces

- Storage Subsystem:
  - ZFS: data pools, with RAIDZ2 for bulk and a mirror for fast storage
  - BTRFS: OS root on the installer's `@rootfs` subvolume, with snapper apt snapshots on the compute node (native BTRFS RAID1 on Server 1 for checksum self-healing)
  - Base OS: Debian 13 (Trixie) on both nodes

- Secrets Management:
  - SOPS + age: file-based, encrypted at rest in git, decrypted at deploy time. Master age key in Proton Pass + offline paper backup.

- Routing & Security:
  - Caddy: edge reverse proxy / TLS termination
  - Authentik: identity provider, OIDC, and forward-auth for services that need proxy-side auth

- Remote Access:
  - WireGuard on the edge node, managed with wg-easy

- Alerts:
  - Self-hosted ntfy on the PulseHeberg VPS behind Caddy. Edge and compute send their alerts there ([docs/alerts.md](docs/alerts.md), [docs/vps.md](docs/vps.md))

What is still open is in [docs/todo.md](docs/todo.md).

## Repository Structure

### docs/

Architecture, decisions, runbooks, and open questions

### bootstrap/

[Debian netinst preseed and first boot on compute](bootstrap/README.md). The edge still follows the manual guide.

### provision/

OpenTofu for Incus on compute. Immich and a disposable storage test

### configure/

Ansible OS baseline and per-node roles. `site.yml` is the entry point

### apps/

Docker Compose stacks, one directory per stack, grouped by node

### secrets/

SOPS-encrypted secrets with age. See `.sops.yaml` at the repo root

The repo is incremental on purpose. Edge services are implemented first, while compute-node services and deeper runbooks are added as they become real.
