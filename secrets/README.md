# Secrets

All files here are SOPS-encrypted with age. See `/.sops.yaml`. Nothing in this directory is ever committed in plaintext, because the repo is treated as public.

## Workflow

Add or edit a secret (creates the file encrypted if it does not exist):

```sh
sops edit secrets/edge.sops.yaml
```

Use from each layer:

- Ansible: `community.sops` collection loads `*.sops.yaml` vars at play time
- OpenTofu: `carlpett/sops` provider
- Docker Compose: render an env file at deploy time, e.g. `sops decrypt secrets/edge-caddy.sops.env > apps/edge/caddy/.env` (the `.env` is gitignored)

## Planned scopes

| File | Contents |
| --- | --- |
| `edge.sops.yaml` | Ansible vars for the edge node |
| `edge-caddy.sops.env` | `CF_API_TOKEN` for TLS DNS-01 (scopes: Zone.Zone:Read + Zone.DNS:Edit) |
| `edge-ddns.sops.env` | `CLOUDFLARE_API_TOKEN` for DDNS (separate token, same scopes, revocable alone) |
| `environment.sops.yaml` | Environment-specific values such as domains, ACME email, offsite repo URL, and VPS addresses |
| `vps-ntfy.sops.yaml` | Password hashes of the ntfy accounts on the VPS and the plaintext password of the read-only `phone` account. The URL, topic and publisher token sit in `notify.sops.yaml`, shared with the alert senders (see `docs/vps.md`) |
| `edge-adguard.sops.yaml` | `adguard_password_hash` injected into `AdGuardHome.yaml` at deploy |
| `edge-authentik.sops.env` | `PG_PASS` + `AUTHENTIK_SECRET_KEY` for the Authentik stack |
| `edge-backup.sops.yaml` | Restic password for the local edge backup repository, plus OVH S3 key/password for offsite edge backup |
| `edge-wireguard.sops.yaml` | WireGuard server private key for the edge node |
| `ilo-fans.sops.yaml` | SSH private key and password of the unprivileged iLO account `fanctl`, used by the `ml350_fans` role on the edge and the compute node (see `docs/cooling.md`) |
| `notify.sops.yaml` | `notify_ntfy_url`, `notify_ntfy_topic` and the publisher `notify_ntfy_token` of the ntfy server on the VPS. Loaded for every node when present, and by the VPS to declare the token (see `docs/alerts.md`) |
| `backup.sops.yaml` | future shared/offsite backup credentials, once provider is chosen |
