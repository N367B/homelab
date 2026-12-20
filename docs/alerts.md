# Alerts

Every alert goes through one script, `/usr/local/sbin/homelab-notify <priority> <title> <message>`, installed on both nodes and the VPS by the `monitoring_base` role. It always writes the alert to the journal (`journalctl -t homelab-notify`). When a topic is configured it also publishes it to ntfy with the given priority.

## Status

The destination is the self-hosted ntfy on the VPS (see [vps.md](vps.md)). `secrets/notify.sops.yaml` holds its URL, topic and publisher token. Both nodes are deployed with it and publish to ntfy. The edge check from the VPS and the daily backup check are in git but not deployed yet. On a rebuild, deploy the VPS before the nodes. Otherwise each alert retries a server that does not answer yet and logs a delivery failure.

## Sources

| Source | Host | Priority | How it reaches homelab-notify |
| --- | --- | --- | --- |
| Boot check: a pool not ONLINE or no GPU after boot | compute | urgent | `homelab-boot-check`, 3 minutes after boot |
| ZFS events (ZED): faulted or degraded vdevs, I/O and checksum errors, scrub results | compute | urgent for a degraded or faulted state, default for a clean scrub, high otherwise | `homelab-zed-notify`, set as ZED's mail program |
| SMART health, attributes, self-tests and temperature | both | high | smartd calls `homelab-smartd-notify` |
| ML350 fan agent (not deployed yet): critical temperature, power off, pushes to the iLO failing for 10 minutes | compute | urgent for temperatures, high for the iLO, default for its recovery | `ml350-fans agent` (see [cooling.md](cooling.md#agent-policy)) |
| EDAC memory error counters | both | high | `homelab-edac-check`, every 10 minutes |
| iLO IML entries (memory, MCE, resets seen by the iLO) | edge, for the ML350 | urgent for Critical, high for Caution | `ilo-iml-watch`, every 10 minutes |
| A failed timer job: EDAC check, edge Restic backup, weekly `restic check`, IML watch, edge check | per `notify_on_failure_units` | high | systemd `OnFailure=homelab-notify-failure@<unit>` |
| The home domain, served by Caddy on the edge, not answering, or a certificate that expires within 14 days (not deployed yet) | vps | urgent for an outage, high for a certificate, default when it is back | `homelab-edge-watch`, every 2 minutes |
| Last edge backup over 26 hours old, local or OVH (not deployed yet) | edge | high | `homelab-edge-restic-check`, daily at 07:00 |

Not covered yet:

- The UPS (NUT) has no notify command. Its alarm is always on and accepted (see [ups.md](ups.md)).
- Nothing watches the VPS. If it or its ntfy is down, no alert arrives from any host.
- A compute node that is down.

To alert on another failing unit, add it to `notify_on_failure_units` for its host group.

## Edge check from the VPS

The `edge_watch` role is a short script and a timer, so the VPS needs no Docker and no database as it would with Uptime Kuma. It connects over IPv4 only, because the public AAAA record does not answer.

- An outage counts once every look has failed for five minutes. A Docker upgrade followed by a reboot stays quiet, and a real outage is reported after 5 to 10 minutes.
- It looks at the home domain only, so it follows the edge and not one app. Authentik or Home Assistant failing alone is not reported. `edge_watch_hosts` accepts more names.
- The VPS stays quiet when it cannot reach the internet itself.
- An alert that ntfy did not accept is retried on the next run. The two flag files in `/var/lib/homelab-edge-watch` remember what was sent.

## Configuration

The settings live in `/etc/homelab-notify.conf`, root only, rendered from these variables:

| Variable | Default | Source |
| --- | --- | --- |
| `notify_ntfy_url` | `https://ntfy.sh` | `secrets/notify.sops.yaml`, set to the VPS server. The VPS itself publishes over loopback (`site.yml`) |
| `notify_ntfy_topic` | empty, journal only | `secrets/notify.sops.yaml` |
| `notify_ntfy_token` | empty | `secrets/notify.sops.yaml`, the write-only token of the `homelab` account |

The VPS reads the same file to declare the token and the topic access, so senders and server cannot drift apart. The server denies anonymous access, and the token can only publish to the alert topic. The playbook loads `secrets/notify.sops.yaml` when it exists, also under `--tags`, so a partial run never blanks the topic. The template task is kept out of `--diff`.

```sh
sops edit secrets/notify.sops.yaml   # URL, topic and token, shared with the VPS
make deploy LIMIT=vps                # the server first when the token changes
make deploy LIMIT=compute EXTRA="--tags monitoring,zfs"
make deploy EXTRA="--tags monitoring"
```

## Behaviour

- The topic and the token never appear on a command line or in the journal. curl reads them from a config on stdin, and a failed delivery logs only `ntfy delivery failed for: <title>`.
- curl retries twice on transient errors, then gives up. There is no queue, so an alert sent while ntfy or the internet is down only exists in the journal.
- ZED rate-limits repeats of the same event to one per hour (`ZED_NOTIFY_INTERVAL_SECS`).

## Test

After a deploy with a topic, send one test per host and check that it arrives on the phone, subscribed as described in [vps.md](vps.md#phone).

```sh
ssh compute 'sudo homelab-notify default "Test" "Alert path works"'
ssh edge 'sudo homelab-notify default "Test" "Alert path works"'
ssh vps 'sudo homelab-notify default "Test" "Alert path works"'
```

The offline tests run without any network access beyond localhost:

```sh
python3 configure/roles/monitoring_base/tests/test_notify.py
python3 configure/roles/edge_watch/tests/test_edge_alerts.py
```
