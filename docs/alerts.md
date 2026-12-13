# Alerts

Every alert goes through one script, `/usr/local/sbin/homelab-notify <priority> <title> <message>`, installed on both nodes by the `monitoring_base` role. It always writes the alert to the journal (`journalctl -t homelab-notify`). When a topic is configured it also publishes it to ntfy with the given priority.

## Status

The code is in place. No topic is configured yet, so today every alert stays in the journal. Choosing the destination and creating `secrets/notify.sops.yaml` turns ntfy on at the next Ansible run.

## Sources

| Source | Host | Priority | How it reaches homelab-notify |
| --- | --- | --- | --- |
| Boot check: a pool not ONLINE or no GPU after boot | compute | urgent | `homelab-boot-check`, 3 minutes after boot |
| ZFS events (ZED): faulted or degraded vdevs, I/O and checksum errors, scrub results | compute | urgent for a degraded or faulted state, default for a clean scrub, high otherwise | `homelab-zed-notify`, set as ZED's mail program |
| SMART health, attributes, self-tests and temperature | both | high | smartd calls `homelab-smartd-notify` |
| EDAC memory error counters | both | high | `homelab-edac-check`, every 10 minutes |
| iLO IML entries (memory, MCE, resets seen by the iLO) | edge, for the ML350 | urgent for Critical, high for Caution | `ilo-iml-watch`, every 10 minutes |
| A failed timer job: EDAC check, edge Restic backup, IML watch | per `notify_on_failure_units` | high | systemd `OnFailure=homelab-notify-failure@<unit>` |

Not covered yet:

- The ML350 fan agent logs `[crit]` and iLO errors to its own journal only.
- The UPS (NUT) has no notify command. Its fault is still open (see `ups.md`).
- A host that is down cannot report itself. That needs an outside check, for example from the VPS.

To alert on another failing unit, add it to `notify_on_failure_units` for its host group.

## Configuration

The settings live in `/etc/homelab-notify.conf`, root only, rendered from these variables:

| Variable | Default | Source |
| --- | --- | --- |
| `notify_ntfy_url` | `https://ntfy.sh` | `group_vars/all.yml`, or the SOPS file for a self-hosted server |
| `notify_ntfy_topic` | empty, journal only | `secrets/notify.sops.yaml` |
| `notify_ntfy_token` | empty | `secrets/notify.sops.yaml`, only for a server with access control |

On ntfy.sh, anyone who knows a topic can read and publish to it, so the topic is a long random string kept in SOPS. The playbook loads `secrets/notify.sops.yaml` when it exists, also under `--tags`, so a partial run never blanks the topic. The template task is kept out of `--diff`.

```sh
sops edit secrets/notify.sops.yaml   # notify_ntfy_topic: <random>, optionally notify_ntfy_token
sops -d secrets/notify.sops.yaml     # read the topic to subscribe in the ntfy app
make deploy LIMIT=compute EXTRA="--tags monitoring,zfs"
make deploy EXTRA="--tags monitoring"
```

## Behaviour

- The topic and the token never appear on a command line or in the journal. curl reads them from a config on stdin, and a failed delivery logs only `ntfy delivery failed for: <title>`.
- curl retries twice on transient errors, then gives up. There is no queue, so an alert sent while ntfy or the internet is down only exists in the journal.
- ZED rate-limits repeats of the same event to one per hour (`ZED_NOTIFY_INTERVAL_SECS`).

## Test

After a deploy with a topic, send one test per host and check that it arrives on the phone:

```sh
ssh compute 'sudo homelab-notify default "Test" "Alert path works"'
ssh edge 'sudo homelab-notify default "Test" "Alert path works"'
```

The offline tests run without any network access beyond localhost:

```sh
python3 configure/roles/monitoring_base/tests/test_notify.py
```
