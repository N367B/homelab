# apps/ Docker Compose stacks

One directory per stack, grouped by node. Secrets are never stored here in plaintext: `.env` files are rendered at deploy time from `secrets/*.sops.env` and are gitignored.

| Stack | Node | Purpose |
| --- | --- | --- |
| `edge/caddy` | edge | Ingress, TLS (DNS-01 via Cloudflare plugin, custom build) |
| `edge/homepage` | edge | LAN and VPN dashboard at the apex |
| `edge/adguard` | edge | DNS (host networking). DHCP stays on the Freebox |
| `edge/ddns` | edge | Cloudflare dynamic DNS for the home IP |
| `edge/authentik` | edge | Identity provider with OIDC, backed by postgresql + server + worker. Blueprints rendered by Ansible define the provider objects |
| `edge/homeassistant` | edge | Home Assistant core, host-networked for local integrations |
| `edge/unbound` | edge | Recursive DNS resolver with DNSSEC on `127.0.0.1:5335`, used by AdGuard as its upstream |
| `edge/wg-easy` | edge | WireGuard VPN with a web UI, see [vpn.md](../docs/vpn.md) |
| `compute/immich` | Incus container `immich` on compute | Photos. The container and its volumes come from OpenTofu, see [provision](../provision/README.md#immich) |

AdGuard sends cache misses to Unbound on `127.0.0.1:5335` on edge. Unbound resolves names recursively, validates DNSSEC and can serve cached answers for up to an hour after expiry if refreshing takes longer than 1.8 seconds. Recursive queries to authoritative servers use plain DNS.

If Unbound is unreachable, AdGuard can use Cloudflare and Google over HTTPS or plain UDP. These four fallbacks share a pool, so assume that a public resolver can see the full query in clear text during an outage. The HTTPS endpoints use IP addresses to avoid a bootstrap dependency.

Unbound runs in the `edge/unbound` stack, built from Debian's `unbound` package on `debian:trixie-slim`. Ansible deploys it before AdGuard and waits until its healthcheck sees a DNSSEC-validated answer. The `unbound` role only removes the older host package. Check `docker exec unbound dig @127.0.0.1 -p 5335 . NS +dnssec` for the `ad` flag and compare `docker exec unbound unbound-control stats_noreset` before and after a fresh lookup through AdGuard. Renovate bumps the Debian base image digest, and the next deploy rebuilds the image with current Debian packages.

Caddy runs host-networked and reaches the other stacks over loopback: Authentik on `127.0.0.1:9000`, Home Assistant on `:8123`, AdGuard on `127.0.0.1:3000`, wg-easy on `127.0.0.1:51821`. It also proxies the Incus web UI on compute (`192.168.7.11:8443`) and checks its self-signed certificate against `edge/caddy/incus-compute.crt`. Immich on compute (`10.10.20.10:2283`) goes through it too, for the LAN and the VPN only.

Configs follow each project's official documentation example with minimal changes. When touching a stack, re-check upstream docs first.

After deployment the Authentik worker runs as UID 1000 without the Docker socket. There are no Docker-managed outposts. Ansible gives UID 1000 ownership of `data`, `certs` and the private blueprint files. The worker reads the blueprints through a read-only mount. Revisit socket access before enabling managed Docker outposts.

Image tags use explicit Renovate-managed versions. Avoid `latest`: Renovate is the version update mechanism. Postgres stays on 16 as long as the Authentik upstream compose file pins it.

## Deploying

Stacks are deployed by the `compose_stacks` Ansible role, driven by the `compose_stacks` list in `configure/group_vars/` or `configure/host_vars/`, not by hand. For each stack it copies the files to `/opt/stacks/<name>/`, renders `.env` from the SOPS secret, decrypts on the controller so the age key never reaches the node, and runs `docker compose up`. A deploy is just:

```sh
cd configure && ansible-playbook site.yml --limit edge
```

Stacks with a Dockerfile, Caddy and Unbound, are rebuilt on every deploy. The build cache makes this a no-op until the Dockerfile or its base image changes.

### First-deploy notes

1. Caddy provisions certificates via DNS-01 on startup. Watch `docker compose logs caddy` for issuance, which is the real test of the Cloudflare token. It returns 502 until AdGuard is up, which is expected.
2. AdGuard runs host-networked and its config is rendered by Ansible from `apps/edge/adguard/AdGuardHome.yaml.j2`, so there is no first-run wizard. Its web UI is reached through Caddy at `dns.<domain>` from the private ranges; port 3000 is closed to the LAN by the edge firewall. Confirm nothing else holds `:53` first with `ss -lunp | grep :53`. On a minimal Debian install, systemd-resolved is not enabled.
3. Bridged edge services added later must join a shared external network with Caddy. See `docs/routing.md`.

Manual `sops decrypt … > .env && docker compose up -d` still works for one-off debugging, but normal deploys should go through Ansible.

## ML350 power

Open **Compute** in the Home Assistant sidebar as an administrator. The dashboard at `/ml350-power/compute` and Main share `switch.ml350`. Home Assistant checks iLO every minute and requests three extra readings five seconds apart in the background after a power command. Power on uses Redfish On. When the server is powered, tapping the Compute tile asks for confirmation, then `script.ml350_shutdown` runs in the background. It asks Debian to shut down over SSH when SSH answers. If SSH does not answer, never reaches the command (refused key, changed host key, refused connection) or the command itself fails, it sends one momentary power button press through iLO, which Debian handles as a clean shutdown. An SSH session cut by the shutdown itself counts as accepted, so no press follows it. While iLO reports POST or a power transition it retries every 30 seconds for up to ten minutes. If iLO already reports power off, it stops there. It then waits up to ten minutes for iLO to report power off. If power is still on, it asks once more and waits five more minutes. After an SSH request it presses the button, for Debian stuck or SSH failing the same way again. After a press it tries SSH first, for a press dropped during early boot. A notification explains why when the server is still on at the end, stays in POST, or iLO cannot be reached. Turning the switch on cancels a pending shutdown, even while the server is still powered. There is no forced power off. The press is momentary, so if the server finishes an earlier shutdown in the second or two between the last iLO check and the press, it powers back on. Check the state after a shutdown that was already in progress.

To add the same controls to Main, add a Tile card for `switch.ml350` with the Toggle feature in the dashboard editor. The switch stays on during boot and shutdown while iLO reports power. It becomes unavailable if the power state is unknown, and then does nothing. The toggle acts immediately and skips the confirmation on the dedicated Compute dashboard. Use `sensor.ml350_power` for the detailed state.

`sensor.ml350_watts` reads the iLO power meter every 60 seconds with a read-only Redfish GET, through the same `power.py` and account. Its attributes hold iLO's average, minimum and maximum over the last `interval_min` minutes. While the server is off iLO keeps answering, so the sensor shows standby draw or 0 when the reading is missing. If iLO does not answer, the command fails, or the reading is missing while the server is not off, the sensor is unavailable. `sensor.ml350_energy` integrates it into kWh with a left Riemann sum and can be added under individual devices in the Energy dashboard. That section tracks kWh only, prices belong to the grid source. The Compute dashboard shows both with a 24 hour graph.

The Compute dashboard is admin-only. Its visibility and confirmation do not restrict direct Home Assistant service calls. Keep Home Assistant accounts trusted. The separate iLO account has the Virtual Power and Reset privilege, which allows more than the On and momentary button actions used here. The momentary press relies on systemd-logind's default `HandlePowerKey=poweroff` on compute, so keep `disable_physical_power_button` false there. The shutdown key on compute accepts only the command `poweroff` from edge and disallows forwarding.

Run `make deploy LIMIT=compute EXTRA="--tags compute_power"` then repeat for edge. The role adds a marked block to Home Assistant's configuration, checks it and restarts Home Assistant on changes. If validation or restart fails, fix the error and rerun the role. The pending restart is cleared only after Docker reports success. The role leaves existing dashboards alone. Keep the six YAML sections in that block managed by Ansible.

After an iLO factory reset, restore the admin SSH alias `ilo` and verify its host key before running `scripts/ilo-power-account` from the workstation. It creates a missing account using SOPS and checks the privileges of an existing one. If iLO's certificate or compute's SSH host key changes, verify the new identity and update the corresponding pin in `configure/roles/compute_power/files/` before redeploying edge.

## Homepage

The dashboard is configured in Git and deployed with `make deploy LIMIT=edge`. Caddy sends LAN and WireGuard requests to Homepage on `127.0.0.1:3001`. Every other source gets a plain `200 ok` directly from Caddy so the VPS check stays independent of Homepage.

Edit cards in `edge/homepage/config/services.yaml`. For a new local hostname, add a matching entry to `extra_hosts` in the Compose file so the monitor reaches Caddy directly. Site monitors check web responses without Docker access. The ML350 is often off, so its group has no monitors. The power card opens Home Assistant and does not report host state.

Ansible renders the two domains from the encrypted environment into the stack's `.env`. No API keys are needed. The weather widget uses central Paris as a default. Change its coordinates in `config/widgets.yaml` to use another city.

### Optional widgets

These [Homepage v2.10.0 widgets](https://github.com/gethomepage/homepage/tree/v2.10.0/docs/widgets/services) are disabled. When adding them, store the variables in `secrets/edge-homepage.sops.yaml`, load it with `secret_vars` and pass the values through the stack environment.

| Widget | Variables | Credentials and access |
| --- | --- | --- |
| Home Assistant | `HOMEPAGE_VAR_HA_TOKEN` | Profile → Security → Long-lived access tokens. Use a dedicated non-admin account for `switch.ml350` and `sensor.ml350_watts`. The token inherits account permissions and may allow control. |
| Immich v2 | `HOMEPAGE_VAR_IMMICH_KEY` | Admin account → Account Settings → API Keys. Grant only `server.statistics`. |
| Authentik v2 | `HOMEPAGE_VAR_AUTHENTIK_TOKEN` | Admin Portal → Directory → Tokens & App passwords → API Token. Grant only global Can view User and Can view Event. |
| AdGuard Home | `HOMEPAGE_VAR_ADGUARD_USER`, `HOMEPAGE_VAR_ADGUARD_PASSWORD` | Web UI login with full access. No scoped key. |
| UPS | `HOMEPAGE_VAR_PEANUT_USER`, `HOMEPAGE_VAR_PEANUT_PASSWORD` | Requires a PeaNUT HTTP bridge first. Use its optional login and set the widget key to the UPS name `ups`. |
