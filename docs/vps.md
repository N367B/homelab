# VPS

The PulseHeberg VPS (see [hardware.md](hardware.md)) runs Debian 13 and is managed by Ansible like the two nodes. Its job today is to receive the homelab alerts on a self-hosted ntfy, so they still reach the phone when the home connection or the edge is down.

## Status

The configuration is in the repo but has not been deployed. The VPS is still a fresh image with only the root account, and cloud-init still allows password login. The DNS record below does not exist yet.

## What runs there

| Component | Source | Notes |
| --- | --- | --- |
| Baseline | `baseline` role | Same as the nodes, with the LAN-only parts turned off in `group_vars/vps_nodes.yml` (static `resolv.conf`, BTRFS scrub) |
| Firewall | nftables from `baseline` | Inbound 22/tcp, 80/tcp and 443/tcp only, plus ICMP |
| SSH | `baseline` | User `noe` with the homelab keys. No root login, no password login. `50-cloud-init.conf` is removed and the play checks `sshd -T` |
| systemd-resolved | kept from the image | LLMNR and mDNS off, so nothing listens on 5355 anymore |
| cloud-init | `cloud_vm` role | Stays for the network config, but no longer touches the hostname, `/etc/hosts` or SSH password login |
| Caddy | `caddy_native` role, official apt repo | TLS from Let's Encrypt for `ntfy.{{ secondary_domain }}`. HTTP/1.1 and HTTP/2 only since 443/udp is closed |
| ntfy | `ntfy_server` role, official apt repo | Listens on `127.0.0.1:2586` behind Caddy |

Caddy and ntfy update with unattended-upgrades, like the Debian packages.

## ntfy access

Anonymous users can neither read nor write (`auth-default-access: deny-all`). Accounts, access rules and the token are declared in `/etc/ntfy/server.yml`, so the playbook is the only place to change them. ntfy deletes any declared entry that disappears from the file at its next start.

| Account | Access | Used by |
| --- | --- | --- |
| `homelab` | write-only on `homelab-alerts`, with an access token | `homelab-notify` on the edge and the compute node |
| `phone` | read-only on `homelab-alerts`, with a password | the ntfy app on the phone, or the web app |

The secrets live in two files.

- `secrets/notify.sops.yaml` holds `notify_ntfy_url`, `notify_ntfy_topic` and `notify_ntfy_token`. The alert senders and the server read this same file, so the token cannot drift between them.
- `secrets/vps-ntfy.sops.yaml` holds the bcrypt hashes of both accounts and the plaintext password of `phone`. The `homelab` password was thrown away after hashing, since that account only uses its token.

The cache keeps messages for 72 hours, so a phone that was offline over a weekend still gets them. Attachments are allowed up to 10 MB each and 1 GB in total, and expire after 24 hours.

## First deployment

Create the DNS records first, so Caddy gets its certificate on the first try. At the DNS host of `{{ secondary_domain }}` add `ntfy` as an A record to `{{ vps_ipv4 }}` and an AAAA record to `{{ vps_ipv6 }}`, both without the prefix length.

```sh
dig +short ntfy.<secondary_domain> A      # must print the VPS address
dig +short ntfy.<secondary_domain> AAAA   # same for IPv6, Let's Encrypt tries it first
make deps                                  # once, for community.sops
make bootstrap LIMIT=vps                   # as root: creates noe with sudo and the keys, then logs in as noe to check. Press Enter at the sudo password prompt
make deploy LIMIT=vps                      # baseline, firewall, SSH hardening, Caddy, ntfy
```

`make bootstrap` runs `configure/bootstrap.yml`, the same first step as on the nodes. On the VPS it logs in as root (`bootstrap_user` in `group_vars/vps_nodes.yml`), so the sudo password it asks for is not used. It changes nothing in the SSH configuration, so a failed run cannot lock anyone out. The hardening happens in `make deploy`, which already connects as `noe`.

The inventory decrypts the VPS address from `secrets/environment.sops.yaml` when Ansible connects, so the address never appears in the repo. After the deploy, root login is gone. If `~/.ssh/config` has a `vps` alias with `User root`, change it to `User noe`.

Check from the workstation.

```sh
ssh vps 'sudo ss -tulpn'                   # 22, 80 and 443 public. ntfy and resolved on loopback only
curl -s https://ntfy.<secondary_domain>/v1/health
```

## Phone

1. Read the password with `sops decrypt --extract '["ntfy_reader_password"]' secrets/vps-ntfy.sops.yaml`.
2. In the ntfy app, open Settings, then Manage users, and add the user `phone` with that password for the server `https://ntfy.<secondary_domain>`.
3. Subscribe to `homelab-alerts` with "Use another server" set to the same URL.

On Android, turn on instant delivery for the subscription. The iOS app only gets instant notifications from a self-hosted server through ntfy.sh. In that case set `ntfy_upstream_base_url: https://ntfy.sh` in `group_vars/vps_nodes.yml` and deploy again. ntfy.sh then sees the message ID and a hash of the topic for each alert, never its content.

## Test

Publish from the workstation with the token. curl reads the header on stdin, so the token stays off the command line.

```sh
url=$(sops decrypt --extract '["notify_ntfy_url"]' secrets/notify.sops.yaml)
topic=$(sops decrypt --extract '["notify_ntfy_topic"]' secrets/notify.sops.yaml)
sops decrypt --extract '["notify_ntfy_token"]' secrets/notify.sops.yaml \
  | sed 's/.*/header = "Authorization: Bearer &"/' \
  | curl -K - -d "Test from the workstation" "$url/$topic"
```

The edge and the compute node publish through `homelab-notify` once they load `secrets/notify.sops.yaml`, which comes with the alert routing in `docs/alerts.md`.

## Changing a secret

- For a new publisher token, run `sops edit secrets/notify.sops.yaml` and set a new `tk_` value of 29 lowercase letters and digits (`ssh vps ntfy token generate` prints one). Deploy the VPS, then the edge and the compute node.
- For a new phone password, put it in `ntfy_reader_password` with `sops edit secrets/vps-ntfy.sops.yaml`, its hash from `ssh -t vps ntfy user hash` in `ntfy_reader_password_hash`, then deploy the VPS.

## Not implemented

These planned uses must fit next to ntfy. None of them exists yet.

- External uptime check of the edge, for example Uptime Kuma behind the same Caddy
- WireGuard rendezvous fallback, which needs a UDP port in `firewall_open_udp` and forwarding rules
- Secondary DNS. systemd-resolved only binds 127.0.0.53 and 127.0.0.54, so a public resolver can still take port 53
- The VPS does not run `monitoring_base` and sends no alerts about itself
