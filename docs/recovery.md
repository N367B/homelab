# Recovery

How to get the edge state back from its Restic backups, what the last restore drill showed, and what the compute node and the VPS should back up. The backup policy itself is in [backup.md](backup.md).

## What you need

- The age private key (Proton Pass and the paper copy). Everything else comes from the repo.
- `sops` and Ansible on the admin workstation. The deploy installs `restic` and Docker on the edge.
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
| `edge-files` | `/opt/stacks` (compose files, rendered env files, app config such as Home Assistant), the Caddy data and config volumes (ACME account and certificates), the AdGuard work volume, the wg-easy volume (VPN keys and devices) |
| `authentik-db` | `authentik.dump`, a `pg_dump --format custom` of the Authentik database |

Paths are stored as absolute paths, so a restore into `--target /x` puts `/opt/stacks` under `/x/opt/stacks`. Dump jobs run through Restic `--stdin-from-command`, so a failing dump leaves no snapshot and fails the unit.

## Restore on the edge itself

Use this after a bad deploy or an accidental deletion, when the edge still runs. Restore into a scratch directory first and copy back only what you need. Never restore straight over `/opt/stacks`.

```sh
sudo -i
export RESTIC_REPOSITORY=/var/backups/restic/edge RESTIC_PASSWORD_FILE=/root/.config/restic/edge-password
restic snapshots --tag edge
d=$(mktemp -d /tmp/restore.XXXX)
restic restore latest --tag edge-files --target "$d" --verify --include /opt/stacks/homeassistant   # one app
restic restore latest --tag authentik-db --target "$d" --verify
```

Replace `latest` with a snapshot ID from `restic snapshots` to go back further. Copy what you need from `$d`. To roll back the Authentik database, continue with [Authentik database](#authentik-database). Delete `$d` with `rm -rf "$d"` only once everything you restored works.

## Roll back a bad update on the edge

Automatic Docker upgrades, root snapper snapshots and conditional reboots are deployed since 2026-12-20. Use one of the paths below when an unattended upgrade breaks the edge.

### Bad kernel

Connect an HDMI screen and a USB keyboard to the AM06 Pro, reboot, open `Advanced options for Debian GNU/Linux` in GRUB and boot the previous kernel. Once up, inspect `journalctl -b -1` and `/var/log/unattended-upgrades/unattended-upgrades.log`.

### Bad package while the host still boots

Find the `pre` snapshot taken right before the run and check what changed.

```sh
sudo snapper -c root list
sudo snapper -c root status <pre>..<post>
sudo tail -n 100 /var/log/unattended-upgrades/unattended-upgrades.log
```

Downgrade the broken package with `apt` (for example a broken Docker Engine release) or copy back individual files from `/.snapshots/<pre>/snapshot`. Then run `sudo apt-mark hold <package>`, or the next night installs the broken version again. Remove the hold with `apt-mark unhold` once a fixed version is out.

### Unbootable root filesystem

Snapper snapshots are read-only, so GRUB cannot boot one directly as a writable root. Boot a Debian live USB, mount the top-level Btrfs filesystem, move the broken `@rootfs` aside and create a writable snapshot from the `pre` snapshot.

```sh
mount -o subvolid=5 /dev/nvme0n1p2 /mnt
mv /mnt/@rootfs /mnt/@rootfs.broken
btrfs subvolume snapshot /mnt/@rootfs.broken/.snapshots/<pre>/snapshot /mnt/@rootfs
# Snapper needs its own subvolume back, or it stops taking snapshots
rmdir /mnt/@rootfs/.snapshots
mv /mnt/@rootfs.broken/.snapshots /mnt/@rootfs/.snapshots
umount /mnt
reboot
```

After the reboot, run `sudo systemctl disable --now apt-daily-upgrade.timer` until the cause is known, or the same upgrade returns at 04:15.

Because `/var/lib/docker`, `/var/lib/containerd`, `/opt/stacks` and `/var/backups/restic/edge` live inside `@rootfs`, this rewinds container state to the moment right before the upgrade (just after the nightly `03:30` backup). If you rolled back to an older snapshot, restore newer app state from the OVH Restic repository. Once the system works again, mount `subvolid=5` and delete the old root with `btrfs subvolume delete /mnt/@rootfs.broken` to reclaim space.

If the host still cannot be recovered, rebuild it from git and the OVH copy below.

## Restore from OVH on a new machine

Use this when the edge is gone.

### 1. Rebuild the host

Follow [bootstrap.md](bootstrap.md) for the Debian install, then run `make bootstrap LIMIT=edge` and `make deploy LIMIT=edge`. The deploy recreates the stacks, the secrets and the backup role from git and SOPS, including the OVH credentials in `/root/.config/restic/`. The restore then only brings back runtime state.

On different hardware, check two values first. `lan_interface` in `configure/group_vars/edge_nodes.yml` names the network card, and `apps/edge/homeassistant/compose.yaml` mounts the Zigbee dongle by its serial ID. A wrong value cuts the network at the next reboot or keeps Home Assistant from starting.

### 2. Stop everything that writes

The deploy also starts the backup timer. Its next run would push the fresh, empty state to OVH as the newest snapshot, so stop it first and wait for a run that already started. A running backup is `activating`, not `active`, so the loop reads the state itself. Stop the stacks too, so nothing writes while files come back.

```sh
sudo -i
systemctl stop homelab-edge-restic.timer
until systemctl show -P ActiveState homelab-edge-restic.service | grep -qx 'inactive\|failed'; do sleep 10; done
systemctl show -P ActiveState homelab-edge-restic.timer homelab-edge-restic.service   # neither may say active or activating
for f in /opt/stacks/*/compose.yaml; do docker compose -f "$f" down; done
```

### 3. Restore the files

```sh
. /root/.config/restic/edge-ovh.env
export RESTIC_PASSWORD_FILE=/root/.config/restic/edge-ovh-password
export RESTIC_REPOSITORY=$(grep -ho 's3:[^ ]*' /usr/local/sbin/homelab-edge-restic-backup /etc/systemd/system/homelab-edge-restic.service | tr -d "'" | head -1)
restic snapshots --tag edge                # pick the last pair taken before the loss
d=$(mktemp -d /tmp/restore.XXXX)
restic restore <edge-files-id> --target "$d" --verify
restic restore <authentik-db-id> --target "$d" --verify
cp -a "$d/opt/stacks/." /opt/stacks/
cp -a "$d/var/lib/docker/volumes/." /var/lib/docker/volumes/
```

Stop here if a `restic` command prints an error. Do not use `rsync --delete` or remove anything under `/var/lib/docker/volumes`, which also holds the Docker metadata and the Authentik database volume. The copy brings back older compose files and env files too. Step 5 writes the current ones from git again.

### 4. Load the Authentik database

Follow [Authentik database](#authentik-database). On a rebuilt edge the database it sets aside is the fresh install made by the deploy.

### 5. Converge again

```sh
make deploy LIMIT=edge
```

Run it from the admin workstation. It writes the current files from git and SOPS over the restored ones, starts every stack and starts the backup timer again. Then check the services, and delete `$d` on the edge.

## Authentik database

This works on a rebuilt edge and as a rollback on a running one. It needs `authentik.dump` in `$d`, restored as above. Run every block in the same root shell, one at a time, and stop at the first error. Nothing is deleted until the restored database works.

```sh
cd /opt/stacks/authentik
psql_admin() { docker exec -i authentik-postgresql-1 psql -U authentik -d postgres -v ON_ERROR_STOP=1 "$@"; }
```

**a. Check the dump in a throwaway database.** It runs with no network and in memory, away from the real one.

```sh
docker run -d --rm --name restore-check --network none -e POSTGRES_USER=authentik -e POSTGRES_PASSWORD=check -e POSTGRES_DB=authentik --tmpfs /var/lib/postgresql/data postgres:16-alpine
until docker exec restore-check pg_isready -q -U authentik; do sleep 1; done
docker exec -i restore-check pg_restore -U authentik -d authentik --no-owner --exit-on-error < "$d/authentik.dump" && echo DUMP OK
docker stop restore-check
```

Go on only if it printed `DUMP OK`. Otherwise pick an older snapshot and restore it into `$d` again.

**b. Check that no earlier attempt is left over.** The names used below must be free. If this fails, look at the leftover databases by hand and do not go on.

```sh
docker compose up -d --wait postgresql
psql_admin -c "DO \$\$ BEGIN IF EXISTS (SELECT 1 FROM pg_database WHERE datname IN ('authentik_before_restore', 'authentik_restore_failed')) THEN RAISE EXCEPTION 'leftover database from an earlier attempt'; END IF; END \$\$" && echo NAMES FREE
```

**c. Set the current database aside and load the dump.** Authentik stops for this. The current database is renamed, not deleted, and `renamed=yes` records that this attempt did it.

```sh
docker compose stop server worker
renamed=no
psql_admin -c 'ALTER DATABASE authentik RENAME TO authentik_before_restore' && renamed=yes
psql_admin -c 'CREATE DATABASE authentik OWNER authentik' \
  && docker exec -i authentik-postgresql-1 pg_restore -U authentik -d authentik --no-owner --exit-on-error < "$d/authentik.dump" \
  && echo RESTORE OK
```

**d. If it printed `RESTORE OK`**, start Authentik with `docker compose up -d` and log in. Once everything works, drop the old database and the scratch directory.

```sh
psql_admin -c 'DROP DATABASE authentik_before_restore'
rm -rf "$d"
```

**e. If anything failed, before or after the restart**, put the old database back. It only runs when this attempt renamed it and the renamed copy is still there. Nothing is dropped. The failed copy is kept as `authentik_restore_failed` to look at, along with `$d`.

```sh
if [ "$renamed" = yes ] && psql_admin -tAc "SELECT 1 FROM pg_database WHERE datname = 'authentik_before_restore'" | grep -q 1; then
  docker compose stop server worker
  psql_admin -tAc "SELECT 1 FROM pg_database WHERE datname = 'authentik'" | grep -q 1 \
    && psql_admin -c 'ALTER DATABASE authentik RENAME TO authentik_restore_failed'
  psql_admin -c 'ALTER DATABASE authentik_before_restore RENAME TO authentik' && echo ROLLED BACK
else
  echo "Nothing from this attempt to roll back. Check the names by hand."
fi
docker compose up -d
```

If the shell was closed in between, `renamed` is gone and the block refuses to run. Check the database names with `psql_admin -c '\l'` and rename by hand. Drop `authentik_restore_failed` once you no longer need it.

A rollback loses every change made in Authentik since that snapshot.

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

The first two are fixed since 2026-12-20 (see [backup.md](backup.md#edge-backup-current-implementation)). The others are still open.

- Nothing checked repository integrity. The weekly `restic check --read-data-subset=5%` on both repositories now looks for damaged packs before a restore needs them.
- A backup that silently stopped running sent no alert, since `OnFailure` only fires when the unit runs and fails. The daily check on the age of the latest snapshot covers a stopped timer or a full disk.
- The offsite run only starts when the local run succeeds, because the unit runs its steps in sequence. A broken local repository therefore also stops the offsite copy.
- Recovery depends on the age key. Its copies are the admin workstation, Proton Pass and the paper backup. No host holds one.
- An old, unused Docker volume `adguard_adguard_conf` from June 2026 is still on the edge. It is not backed up and not mounted. Remove it once confirmed unused.

## What to back up on the other hosts

### Compute node

The host is rebuilt from git (preseed, `make bootstrap`, `make deploy`), so the system itself needs no backup. What needs one is the state of the guests and the data on the pools, which do not hold any production app yet.

- Tier 1. Today git holds the Incus init (bridge, ZFS storage pools and default profile, `incus_host` role), the Immich instance and its volumes (`provision/immich`), the devbox instance and its `devbox-home` volume (`provision/devbox`, not backed up yet, see [devbox.md](devbox.md)) and the disposable prototype in `provision/prototype`. The definitions of future guests belong in git too. App configs and database dumps of each future guest go to a Restic repository, with the same pattern as the edge (file sets plus `--stdin-from-command` dumps). Offsite to OVH in its own repository with its own password, so a leak of one key does not open both.
- Tier 2. Photos and personal archives go to the planned USB disk on the compute node. Offsite only for a chosen subset, once real sizes are known.
- Tier 3. Media and model weights stay out of every backup.
- Incus volume snapshots give fast rollback on `fast` and `bulk`, but they are not a backup.
- The nightly shutdown of the compute node is planned but not automated yet, the node stays on until someone turns it off from Home Assistant. Once the shutdown exists, the backup runs in the evening before it (see [backup.md](backup.md#backup-window-vs-night-shutdown)). Until then any fixed time works.

### VPS

Nothing on the VPS needs a backup today. It is rebuilt from git and SOPS in a few minutes with `make bootstrap LIMIT=vps` and `make deploy LIMIT=vps`.

- ntfy accounts and tokens are declared in `server.yml` and recreated at start.
- The message cache only keeps 72 hours of alerts.
- Caddy gets a new certificate on its own, well within the Let's Encrypt limits.

Take a provider snapshot before a risky change. Revisit this when the VPS gets state of its own. The flag files of the edge check do not count, they come back by themselves.
