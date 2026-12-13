# Recovery

How to get the edge state back from its Restic backups, what the last restore drill showed, and what the compute node and the VPS should back up. The backup policy itself is in [backup.md](backup.md).

## What you need

- The age private key (Proton Pass and the paper copy). Everything else comes from the repo.
- `sops`, `restic` and Docker on the machine that restores.
- For the offsite copy, network access to OVH Object Storage.

Every value below comes from SOPS. Nothing has to be typed from memory.

| Value | Where |
| --- | --- |
| Local repository password | `edge_restic_password` in `secrets/edge-backup.sops.yaml` |
| Offsite repository password | `edge_restic_offsite_password` in the same file |
| OVH S3 key pair | `edge_restic_offsite_access_key` and `edge_restic_offsite_secret_key` in the same file |
| Offsite repository URL | `edge_restic_offsite_repo` in `secrets/environment.sops.yaml` |

## What a snapshot holds

The nightly run makes two snapshots in each repository.

| Tag | Content |
| --- | --- |
| `edge-files` | `/opt/stacks` (compose files, rendered env files, app config such as Home Assistant), the Caddy data and config volumes (ACME account and certificates), the AdGuard work volume |
| `authentik-db` | `authentik.dump`, a `pg_dump --format custom` of the Authentik database |

Paths are stored as absolute paths, so a restore into `--target /x` puts `/opt/stacks` under `/x/opt/stacks`.

## Restore on the edge itself

Use this after a bad deploy or an accidental deletion, when the edge still runs. Restore into a scratch directory first and copy back only what you need. Never restore straight over `/opt/stacks`.

```sh
sudo -i
export RESTIC_REPOSITORY=/var/backups/restic/edge RESTIC_PASSWORD_FILE=/root/.config/restic/edge-password
restic snapshots --tag edge-files
d=$(mktemp -d /tmp/restore.XXXX)
restic restore latest --tag edge-files --target "$d" --verify
restic restore latest --tag edge-files --target "$d" --include /opt/stacks/homeassistant   # only one app
restic restore latest --tag authentik-db --target "$d" --verify
```

Replace `latest` with a snapshot ID from `restic snapshots` to go back further. Delete the scratch directory when done.

## Restore from OVH on a new machine

Use this when the edge is gone. Rebuild the host first with the Debian installer, `make bootstrap LIMIT=edge` and `make deploy LIMIT=edge`. The deploy recreates the stacks, the secrets and the backup role from git, so the restore only brings back runtime state.

The deploy also starts the backup timer. Its next run would push the fresh, empty state to OVH as the newest snapshot, so stop it until the restore is done with `sudo systemctl stop homelab-edge-restic.timer`, and use a snapshot ID rather than `latest` if a run slipped through.

On the admin workstation, read the four values into a root-only file on the new edge without printing them.

```sh
{
  printf 'export RESTIC_REPOSITORY=%s\n' "$(sops decrypt --extract '["edge_restic_offsite_repo"]' secrets/environment.sops.yaml)"
  printf 'export AWS_ACCESS_KEY_ID=%s\n' "$(sops decrypt --extract '["edge_restic_offsite_access_key"]' secrets/edge-backup.sops.yaml)"
  printf 'export AWS_SECRET_ACCESS_KEY=%s\n' "$(sops decrypt --extract '["edge_restic_offsite_secret_key"]' secrets/edge-backup.sops.yaml)"
  printf 'export RESTIC_PASSWORD=%s\n' "$(sops decrypt --extract '["edge_restic_offsite_password"]' secrets/edge-backup.sops.yaml)"
} | ssh edge 'sudo install -m 600 /dev/stdin /root/restore.env'
```

The deploy already writes the same values to `/root/.config/restic/edge-ovh.env` and `edge-ovh-password`, so this step is only needed when the deploy cannot run yet.

Then on the edge, with the stacks stopped.

```sh
sudo -i
. /root/restore.env
d=$(mktemp -d /tmp/restore.XXXX)
restic restore latest --tag edge-files --target "$d" --verify
restic restore latest --tag authentik-db --target "$d" --verify
docker compose ls                          # note what runs, then stop the stacks
rsync -a "$d/opt/stacks/" /opt/stacks/
rsync -a "$d/var/lib/docker/volumes/" /var/lib/docker/volumes/
rm /root/restore.env
systemctl start homelab-edge-restic.timer
```

### Authentik database

Start only the database container of the Authentik stack, load the dump, then start the rest.

```sh
cd /opt/stacks/authentik
docker compose up -d postgresql
docker exec -i authentik-postgresql-1 pg_restore -U authentik -d authentik --clean --if-exists --no-owner < "$d/authentik.dump"
docker compose up -d
```

## Restore drill

Run on 2026-12-13 on the edge. Both repositories were opened with `--no-lock` and a cache directory inside the scratch area, so nothing was written to them. The scratch area was a root-only directory under `/tmp` (tmpfs). The test containers had no network. Everything was deleted afterwards.

| Check | Local | OVH |
| --- | --- | --- |
| Snapshots | 50, from 2026-07-01 to the night before | 48, from 2026-07-03 to the night before |
| `edge-files`, latest | 730 files, 280 MiB, restored and verified in 1 s | identical file hashes, restored and verified in 3 s |
| `authentik.dump`, latest | 17 MB, 230 tables | 230 tables. Not byte-identical to the local one, since each run takes its own dump |
| Dump loaded into a throwaway `postgres:16-alpine` with no network | `pg_restore --exit-on-error` passed, users and flows present | same |
| Restored files against the live edge | 712 identical, 18 changed since the night run (Home Assistant state, AdGuard, Docker volumes), none missing | |

Both copies restore and the Authentik dump loads. What has not been tested is a full rebuild of the edge from the OVH copy on a blank machine.

## Gaps found during the drill

None of these were changed. They are proposals.

- Nothing checks repository integrity. A weekly `restic check --read-data-subset=5%` on both repositories would catch damaged packs before a restore needs them.
- A dump that fails half way still becomes a snapshot. The runner pipes `pg_dump` into `restic backup --stdin`, so a failing `pg_dump` leaves a truncated `authentik.dump` in the repository. The unit then fails and sends an alert, but the bad snapshot stays and counts in the retention. Restic 0.18 on the edge supports `--stdin-from-command`, which discards the snapshot when the command fails.
- A backup that silently stops running sends no alert. `OnFailure` only fires when the unit runs and fails. A daily check on the age of the latest snapshot would cover a stopped timer or a full disk.
- The offsite run only starts when the local run succeeds, because the unit runs its steps in sequence. A broken local repository therefore also stops the offsite copy.
- Recovery depends on the age key alone. If the workstation and the edge are lost together, the Proton Pass or paper copy is the only way back in.
- An old, unused Docker volume `adguard_adguard_conf` from June 2026 is still on the edge. It is not backed up and not mounted. Remove it once confirmed unused.

## What to back up on the other hosts

### Compute node

The host is rebuilt from git (preseed, `make bootstrap`, `make deploy`), so the system itself needs no backup. What needs one is the state of the guests and the data on the pools, which do not hold any production app yet.

- Tier 1. Today git only holds the Incus init (bridge, ZFS storage pool and default profile, `incus_host` role) and the prototype in PR #14. Production instance and profile definitions are planned and belong in git too. App configs and database dumps of each future guest go to a Restic repository, with the same pattern as the edge (file sets plus `--stdin-from-command` dumps). Offsite to OVH in its own repository with its own password, so a leak of one key does not open both.
- Tier 2. Photos and personal archives go to the planned USB disk on the compute node. Offsite only for a chosen subset, once real sizes are known.
- Tier 3. Media and model weights stay out of every backup.
- ZFS snapshots with a tool such as sanoid give fast rollback on `fast` and `bulk`, but they are not a backup.
- The nightly shutdown of the compute node is planned but not automated yet, the node stays on until someone turns it off. Once the shutdown exists, the backup runs in the evening before it (see [backup.md](backup.md#backup-window-vs-night-shutdown)). Until then any fixed time works.

### VPS

Nothing on the VPS needs a backup today. It is rebuilt from git and SOPS in a few minutes with `make bootstrap LIMIT=vps` and `make deploy LIMIT=vps`.

- ntfy accounts and tokens are declared in `server.yml` and recreated at start.
- The message cache only keeps 72 hours of alerts.
- Caddy gets a new certificate on its own, well within the Let's Encrypt limits.

Take a provider snapshot before a risky change. Revisit this when the VPS gets state of its own, such as an uptime checker history.
