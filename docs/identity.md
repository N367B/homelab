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

Authentik objects for a service live in a blueprint next to the stack, `apps/edge/authentik/<service>-blueprint.yaml.j2`. Ansible renders it into `blueprints/`, which the worker mounts as `/blueprints/custom` and applies. The only one so far is Incus, with a public OIDC client and an access policy limited to `authentik Admins`. Users and their passwords stay in the admin UI.

## Recovery Rule

Do not make Authentik required to recover Authentik.

Keep a break-glass path that works without SSO:

- local console / iLO access
- SSH with keys from trusted admin machines
- direct LAN access to edge services during recovery
- [Authentik database restore](recovery.md#authentik-database)
