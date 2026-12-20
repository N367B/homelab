# Backup and Disaster Recovery Strategy

This document tracks backup policy, target locations, and sync behavior for the homelab. It follows a modified 3-2-1 strategy that fits the current storage tiers and budget.

## Backup Targets (The Locations)

- Primary Storage (Local 1): ZFS pools (`fast` and `bulk`) on Server 1 (HP ML350 Gen9) and some on Server 2 (AM06 Pro)
- Secondary Storage (Local 2): dedicated external USB HDD directly attached to Server 1. Not purchased yet; capacity depends on measured Tier 1/2 sizes.
- Offsite Storage (Cloud) uses OVH Object Storage Standard with Restic for Tier 1 edge backups. Tier 2 offsite coverage and provider choice stay open until real sizes are known.

## Data Classification & Policies

To manage storage efficiently, data is segmented into three tiers with specific backup rules.

### Tier 1: Critical Data

Definition: Irreplaceable data with a small footprint. If the servers burn down, this is what brings the infrastructure and personal life back online.

- Includes:
  - Docker Compose configurations and environment files
  - Ansible playbooks and IaC repository
  - Password manager databases
  - Critical documents
  - Archives
  - Database dumps
  - Authentik database dump + secrets for the edge node. The edge must stay rebuildable from git + this dump alone
  - Other small state that cannot be recreated
- Policy (Full 3-2-1):
  - Nightly automated backup
  - Encrypted and copied to Local 2 (USB HDD)
  - Encrypted and pushed to Offsite Cloud

### Tier 2: Precious Data

Definition: High-value personal data that is large, from hundreds of GB to a few TB. Losing it would be painful, but backing all of it up to the cloud may cost too much.

- Includes:
  - Immich photos and home videos
  - Big personal archives
  - Historical data
  - Important application data
  - Other high-value personal data
- Policy (Local Redundancy):
  - Nightly automated backup
  - Encrypted and copied to Local 2 (USB HDD)
  - _Cloud exception:_ Only specific subsets will be pushed offsite, or full cloud backup will be evaluated based on total size vs. monthly cost

### Tier 3: Replaceable Data

Definition: Massive datasets that can be reacquired from the internet

- Includes:
  - Media library (Movies, TV Shows, ...)
  - Downloaded LLM weights (Ollama)
  - Linux ISOs
  - Other replaceable downloads or generated artifacts
- Policy (Zero Backup):
  - Protected solely by the ZFS RAIDZ2 array parity (survives two simultaneous drive failures)
  - Excluded from all local and cloud backup routines to save space and compute overhead

## Backup Window vs. Night Shutdown

Server 1 is meant to power down at night (schedule planned), so "nightly" backups cannot literally run overnight on it.

- Server 1 backup window: in the evening, as the last scheduled job before the nightly shutdown.
- Fallback: if the evening run was missed, the edge node can power Server 1 on through its iLO (WoL does not work on its NIC, see `network.md`), run the backup, then shut it back down.
- Server 2 (edge) is 24/7, so its small Tier 1 backup (configs, Authentik dump) can run overnight as usual.

## Backup Tooling Model

Restic is the current backup engine. Backup definitions should stay service-oriented instead of turning into custom archive scripts.

For each service, define:

- File paths to back up, such as config directories, uploaded data, and small persistent volumes.
- Logical database dump jobs, such as `pg_dump`, backed up through Restic `--stdin-from-command` so a failing dump leaves no snapshot.
- Backup tier for each path: Tier 1, Tier 2, or Tier 3.
- Restore notes once the service becomes important.

Rules of thumb:

- Git + SOPS contains deployable configuration and secrets.
- Restic backs up runtime state that cannot be recreated from Git.
- Databases should have logical dumps. Raw database volumes are not the primary restore path.
- ZFS/BTRFS snapshots are fast rollback, not disaster recovery.
- Tier 1 goes local and offsite.
- Tier 2 goes local, and offsite either fully or by selected subset depending on size/cost.
- Tier 3 is excluded from Restic/offsite unless there is a specific reason.

## Edge Backup: Current Implementation

Status: local Restic repository and OVH offsite repository (Tier 1) are live on Server 2 (`edge`). Both passed a restore drill on 2026-12-13, see [recovery.md](recovery.md).

The edge node backs up to a local Restic repository:

- Repository: `/var/backups/restic/edge`
- Password: SOPS secret `secrets/edge-backup.sops.yaml`
- Timer: `homelab-edge-restic.timer`
- Schedule: daily around 03:30 with a randomized delay
- Retention: 14 daily, 8 weekly, 12 monthly snapshots, with prune

Included edge state:

- `/opt/stacks` with deployed compose files, rendered env files, and bind-mounted app config such as Home Assistant
- Caddy Docker volumes with ACME account and certificate state
- AdGuard work volume
- wg-easy volume with the VPN keys and devices. It is a small SQLite file that only changes when a device or a setting is edited, so it is copied as a plain file
- Authentik logical PostgreSQL dump, run through Restic `--stdin-from-command` and stored as `authentik.dump`. A failing dump creates no snapshot and fails the unit.

The edge backup role is driven from variables. Add new file backup sets or database dump jobs in `configure/group_vars/edge_nodes.yml`:

```yaml
edge_restic_file_sets:
  - name: edge-files
    tags: [edge, files]
    paths:
      - /opt/stacks

edge_restic_stdin_jobs:
  - name: authentik-db
    tags: [edge, authentik-db]
    filename: authentik.dump
    command: docker exec authentik-postgresql-1 pg_dump --username authentik --dbname authentik --format custom
```

After deployment the same service runs the local and OVH backups in sequence. Each repository is pruned only after its own backup succeeds. A local failure still allows the OVH run. Either failure triggers the existing service alert after both runs finish. The automatic upgrade waits for the whole service.

Useful commands on `edge`:

```sh
sudo systemctl start homelab-edge-restic.service
sudo systemctl status homelab-edge-restic.service
sudo restic -r /var/backups/restic/edge --password-file /root/.config/restic/edge-password snapshots
sudo restic -r /var/backups/restic/edge --password-file /root/.config/restic/edge-password ls latest
```

`homelab-edge-restic-check.timer` runs every day at 07:00 and alerts when the last backup in either repository is over 26 hours old. On Sundays it also runs `restic check` and reads 5% of the data, about 36 MB of OVH traffic at the size of December 2026. A backup started by hand during the day can delay the age alert by one day.

This local repository protects against bad deploys, accidental deletion, and simple rollback needs. It does not protect against edge disk loss or fire/theft, which the offsite repository below covers.

## Offsite Backup

Tier 1 edge state runs offsite on OVH Object Storage Standard alongside the local Restic repository on `edge`. Both repositories use the same file sets and stdin database jobs, with a separate repository password and S3 key pair in SOPS instead of the Cloudflare tokens.

The offsite switch is on for `edge` (`edge_restic_offsite_enabled: true`). These variables configure it in `configure/group_vars/edge_nodes.yml` and `secrets/environment.sops.yaml`.

```yaml
edge_restic_offsite_enabled: true
edge_restic_offsite_repo: s3:https://s3.<region>.io.cloud.ovh.net/<bucket-name>
edge_restic_offsite_password_file: /root/.config/restic/edge-ovh-password
edge_restic_offsite_env_file: /root/.config/restic/edge-ovh.env
```

The credentials live in `secrets/edge-backup.sops.yaml`.

```yaml
edge_restic_offsite_password: <different restic repo password>
edge_restic_offsite_access_key: <OVH S3 access key>
edge_restic_offsite_secret_key: <OVH S3 secret key>
```

OVH Object Storage is in use for Tier 1 today. The other providers below stay listed as options to compare later if Tier 2 offsite storage grows large enough that pricing matters.

| Provider | Fit | Notes |
| --- | --- | --- |
| OVH Object Storage | Current choice for Tier 1 | S3-compatible EU object storage, live for the edge Restic repository |
| Backblaze B2 | Strong alternative | Mature S3-compatible object storage, predictable enough, commonly used with Restic |
| Cloudflare R2 | Good if already using Cloudflare | No egress fees, but pricing/semantics should be checked against Restic usage |
| Scaleway Object Storage | Good EU option | Region close to home, S3-compatible |
| Hetzner Storage Box | Good cheap non-object option | Works well over SFTP/Restic REST/Rclone patterns, less cloud-native than S3 |
| AWS S3 | Most mature | Usually not the cheapest or simplest for a homelab |

Do not put Tier 3 data in cloud backup. Decide Tier 2 offsite coverage only after real sizes are known.

## Service Backup Checklist

When adding a service, update its backup design before treating it as production:

- Classify each data path as Tier 1, Tier 2, or Tier 3.
- Add config and small runtime state to a Restic file set.
- Add a logical dump job for each database.
- Exclude caches, thumbnails, generated media, and replaceable downloads unless there is a clear reason to keep them.
- Add restore notes for the service once the backup has been tested.

Examples:

| Service | Database | Files | Tier notes |
| --- | --- | --- | --- |
| Authentik | `pg_dump` | `/opt/stacks/authentik`, Caddy/Auth data | Tier 1 |
| Home Assistant | Usually SQLite/config backup initially | `/opt/stacks/homeassistant/config` | Tier 1 if automations matter |
| AdGuard Home | Config/work state | AdGuard config/work | Tier 1 for DNS/DHCP recovery |
| Immich | Postgres dump | photos/videos library | DB is Tier 1, photos/videos are Tier 2 |
| Nextcloud | DB dump | user files/config | DB/config Tier 1, user files Tier 2 |
| Paperless-ngx | DB dump | documents/media/export | Tier 1 or Tier 2 depending on document set |
| Jellyfin | Optional | config only | media is Tier 3 |

## Cloud Synchronization (Rclone)

Server 1 acts as the central hub bridging local storage and commercial cloud providers (Google Drive, OneDrive, Proton Drive, ...)

- Sync Strategy: to be decided, likely hub-and-spoke rather than unrestricted bidirectional sync.
- Target Directories: cloud files will be synced to dedicated datasets.
- Integration: local apps such as Paperless-ngx or Nextcloud can ingest files dropped into external cloud drives while keeping an offline copy of important cloud data.

Initial sync candidates:

- Nextcloud to public drives
- Immich to Google Photos / OneDrive
- Documents / archives to a document-safe external provider

## Recovery Playbook

Restore steps, the last drill and the proposals for the compute node and the VPS are in [recovery.md](recovery.md).
