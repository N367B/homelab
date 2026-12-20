# Secrets

All files here are SOPS-encrypted with age. See `/.sops.yaml`. Nothing in this directory is ever committed in plaintext, because the repo is treated as public.

## Workflow

Add or edit a secret (creates the file encrypted if it does not exist):

```sh
sops edit secrets/edge-caddy.sops.env
```

Use from each layer:

- Ansible: `community.sops` collection loads `*.sops.yaml` vars at play time
- OpenTofu: `carlpett/sops` provider, once a definition needs a secret. None does today
- Docker Compose: the `compose_stacks` role renders each stack's `.env` from its secret at deploy time (the `.env` is gitignored)

## Files

| File | Contents |
| --- | --- |
| `edge-caddy.sops.env` | `CF_API_TOKEN` for TLS DNS-01 (scopes: Zone.Zone:Read + Zone.DNS:Edit) |
| `edge-ddns.sops.env` | `CLOUDFLARE_API_TOKEN` for DDNS (separate token, same scopes, revocable alone) |
| `compute-immich.sops.env` | `DB_PASSWORD` for the Immich database |
| `environment.sops.yaml` | Environment-specific values such as domains, ACME email, offsite repo URL, and VPS addresses |
| `vps-ntfy.sops.yaml` | Password hashes of the ntfy accounts on the VPS and the plaintext password of the read-only `phone` account. The URL, topic and publisher token sit in `notify.sops.yaml`, shared with the alert senders (see `docs/vps.md`) |
| `edge-adguard.sops.yaml` | `adguard_password_hash` injected into `AdGuardHome.yaml` at deploy |
| `edge-authentik.sops.env` | `PG_PASS`, `AUTHENTIK_SECRET_KEY`, `IMMICH_OAUTH_CLIENT_SECRET`, and `WG_EASY_OAUTH_CLIENT_SECRET` for the Authentik stack and its blueprints. The Immich stack also reads its client secret there |
| `edge-backup.sops.yaml` | Restic password for the local edge backup repository, plus OVH S3 key/password for offsite edge backup |
| `edge-wg-easy.sops.env` | `INIT_PASSWORD`, `OAUTH_OIDC_CLIENT_SECRET`, and the domain for wg-easy (see `docs/vpn.md`) |
| `edge-wireguard.sops.yaml` | Private key of the old WireGuard server. Only kept for the rollback in `docs/vpn.md` |
| `ilo-fans.sops.yaml` | SSH private key and password of the unprivileged iLO account `fanctl`, used by the `ml350_fans` role on the edge and the compute node (see `docs/cooling.md`) |
| `ilo-power.sops.yaml` | Password of the iLO account that `compute_power` uses for Redfish power control from Home Assistant, and the SSH private key Home Assistant uses to ask compute to shut down (see `apps/README.md`) |
| `notify.sops.yaml` | `notify_ntfy_url`, `notify_ntfy_topic` and the publisher `notify_ntfy_token` of the ntfy server on the VPS. Loaded for every node when present, and by the VPS to declare the token (see `docs/alerts.md`) |
