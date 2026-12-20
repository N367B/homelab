# Identity and Access

Status: Authentik deployed on the edge.

## Decisions

| Decision          | Choice                                          |
| ----------------- | ----------------------------------------------- |
| Identity provider | Authentik                                       |
| Deployment        | Docker Compose on the edge node                 |
| Public domain     | `auth.{{ homelab_domain }}`                     |
| Primary protocol  | OIDC                                            |
| Proxy-side auth   | Authentik forward-auth through Caddy            |
| Admin access      | Private source ranges plus auth where practical |

## Model

Authentik is the central identity provider for services that need SSO.

Auth is chosen per service. Forward-auth is not used yet. Its Caddy snippet is commented out in the Caddyfile.

| Auth mode | Use when |
| --- | --- |
| Native | The app has good built-in auth and does not need SSO |
| OIDC | The app supports OIDC cleanly |
| Forward-auth | The app has weak/no auth or should be protected before reaching it |
| Private only | The app is administrative or infrastructure-only |

Admin and infrastructure services default to private. Public exposure must be deliberate.

## Configuration as Code

Authentik objects for a service live in a blueprint next to the stack, `apps/edge/authentik/<service>-blueprint.yaml.j2`. Ansible renders each blueprint into `blueprints/`, which the worker mounts as `/blueprints/custom` and applies. Three blueprints exist today. Incus is deployed with a public OIDC client and an access policy limited to `authentik Admins`. Immich is deployed with a confidential OIDC client whose client secret is read from the worker environment through `!Env`. wg-easy is deployed with a confidential OIDC client, `!Env` secret, a provider-specific verified `email` scope mapping, and an access policy limited to `authentik Admins` (see [vpn.md](vpn.md#authentik-login)). Users and their passwords stay in the admin UI.

`login-flow-blueprint.yaml.j2` turns on the compatibility mode of the default login flow, so password managers in desktop browsers can fill it. Turning it off in the admin UI does not last, since Authentik applies the blueprint again every hour.

## Immich SSO

Deployed, and the login works (2026-12-20).

The edge pieces live in Git and deploy through Ansible. `apps/edge/caddy/Caddyfile.j2` proxies `photos.{{ homelab_domain }}` to `10.10.20.10:2283` with `import private_only` while there is no backup. `apps/edge/authentik/immich-blueprint.yaml.j2` defines the `Immich` confidential OAuth2 provider (`client_id` set to `immich`, `RS256` signing key, `openid email profile` scopes, web and `app.immich:///oauth-callback` redirect URIs, and back-channel logout) and its Authentik application. `IMMICH_OAUTH_CLIENT_SECRET` is stored encrypted in `secrets/edge-authentik.sops.env` and injected into the worker environment.

On the Immich side, `apps/compute/immich/compose.yaml` turns OAuth on with `IMMICH_CONFIG_*` variables. Ansible renders the issuer URL and the client secret into `oauth.env`, and reads the secret from the same SOPS file as Authentik. These settings show as locked in the Immich admin page. Other settings keep their current values and can still be changed there. Leave password login enabled, so the local admin account works when Authentik or the edge is down.

Authentik must serve the client before Immich uses it, so on a rebuild deploy the edge first.

```sh
make deploy LIMIT=edge
make deploy LIMIT=immich
# Immich must reach Authentik
ssh compute "incus exec immich -- docker exec immich-immich-server-1 curl -fsS -o /dev/null https://auth.<domain>/application/o/immich/.well-known/openid-configuration"
```

Immich v4.0.0 links an existing local account automatically on the first OAuth login when the trimmed lowercase `email` claim matches an unlinked local user, and it does not check `email_verified`. When the local Immich admin uses the same email as the Authentik account, signing in with Authentik on the login page links that admin account without creating a duplicate. If the two emails differ, sign in with the local admin password first, open `Account Settings` > `OAuth`, and click `Link to OAuth` so Immich attaches the OIDC subject to the existing admin account.

Link the admin account this way before anyone else gets an Authentik account, because the link only relies on the email. Then log out of Immich and log in again, with Authentik and with the local password, to check both.

Once Immich backups are in place, remove `import private_only` from the `photos.{{ homelab_domain }}` block in `apps/edge/caddy/Caddyfile.j2` and run `make deploy LIMIT=edge` to make it public.

## Recovery Rule

Do not make Authentik required to recover Authentik.

Keep a break-glass path that works without SSO:

- local console / iLO access
- SSH with keys from trusted admin machines
- direct LAN access to edge services during recovery
- [Authentik database restore](recovery.md#authentik-database)
