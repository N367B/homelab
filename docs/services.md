# Homelab Services and Routing Directory

Ports, domains and authentication per service. On compute the Incus UI is in service and Immich is deployed for testing. The other compute rows are the plan and can change.

## Exposure Legend

| Exposure | Meaning |
| --- | --- |
| Public | Reachable from the internet through Caddy |
| Internal | LAN/VPN only. AdGuard split-horizon resolves the name to the edge. The public wildcard record resolves it too, but Caddy refuses non-private source ranges |

Default policy: family-facing apps may be Public. Admin and infrastructure tools are Internal. Public exposure must be deliberate.

## Edge and Core Infrastructure (Server 2 - AM06 Pro)

These services run 24/7 on the edge node and handle network ingress, identity, and DNS.

| Service Name | Internal Port | Domain | Exposure | Auth Provider | Notes |
| --- | --- | --- | --- | --- | --- |
| Caddy | 80, 443 | - | - | - | Master ingress proxy |
| Homepage | 3001 (loopback) | `{{ homelab_domain }}` | Internal | LAN and VPN source addresses | Links to the services. Public requests get a plain `ok` from Caddy |
| Authentik | 9000 | `auth.{{ homelab_domain }}` | Public | Native | SSO Provider (must be public for OIDC redirects from outside) |
| AdGuard Home | 3000 | `dns.{{ homelab_domain }}` | Internal | Native | Internal DNS. Caddy accepts private source ranges only. Authentik forward-auth is planned (commented in the Caddyfile) |
| wg-easy | 51821 (loopback), 51820/udp | `wg.{{ homelab_domain }}` | Internal | Native + SSO | Web UI of the VPN. Devices connect to `vpn.{{ homelab_domain }}` (see [vpn.md](vpn.md)). Authentik OIDC (limited to `authentik Admins`, password fallback kept) is linked to the local account |
| Unbound | 5335 (loopback) | - | - | - | Recursive resolver with DNSSEC, AdGuard's upstream. Compose stack `edge/unbound` |
| Home Assistant | 8123 | `home.{{ homelab_domain }}` | Public | Native | Host-networked. Also controls ML350 power (see `apps/README.md`) |
| Dockge (Edge) | 5001 | `edge.{{ homelab_domain }}` | Internal | Authentik | Planned, not deployed. Manages Server 2 stacks |

## Media Stack (Server 1 - ML350 Gen9)

| Service Name | Internal Port | Domain | Exposure | Auth Provider | Notes |
| --- | --- | --- | --- | --- | --- |
| Jellyfin | 8096 | `media.{{ homelab_domain }}` | Public? | Native + SSO | Hardware transcoding via RTX 3060. Public exposure still being reconsidered (VPN-only is the safer call) |
| Sonarr | 8989 | `tv.{{ homelab_domain }}` | Internal | Authentik |
| Radarr | 7878 | `movies.{{ homelab_domain }}` | Internal | Authentik |
| Prowlarr | 9696 | `indexers.{{ homelab_domain }}` | Internal | Authentik |
| qBittorrent | 8080 | `torrent.{{ homelab_domain }}` | Internal | Authentik | Must use VPN/Gluetun |

## Family and Documents (Server 1 - ML350 Gen9)

| Service Name | Internal Port | Domain | Exposure | Auth Provider | Notes |
| --- | --- | --- | --- | --- | --- |
| Nextcloud | 8080 | `cloud.{{ homelab_domain }}` | Public | Native + SSO |
| Paperless-ngx | 8000 | `docs.{{ homelab_domain }}` | Public | Authentik |
| Immich | 2283 | `photos.{{ homelab_domain }}` | Internal (planned Public) | Native + SSO | Deployed for testing without real photos, with machine learning on the RTX 3060. LAN and VPN only until backups exist. Login with Authentik works (see [identity.md](identity.md#immich-sso)). Container setup is in [provision](../provision/README.md#immich) |
| Oikos | 3000 | `family.{{ homelab_domain }}` | Public | Authentik | Family planner |

## AI and Lab (Server 1 - ML350 Gen9)

| Service Name | Internal Port | Domain | Exposure | Auth Provider | Notes |
| --- | --- | --- | --- | --- | --- |
| Ollama | 11434 | `api.{{ homelab_domain }}` | Internal | - | Local LLM backend. Forward-auth breaks API clients anyway, so reach it over VPN |
| LobeHub | 3210 | `chat.{{ homelab_domain }}` | Public | Authentik | Web UI for Ollama |
| Incus UI | 8443 | `incus.{{ homelab_domain }}` | Internal | Authentik (OIDC) | Incus web UI and API. Authentik admins only, since every OIDC user is an Incus admin. Deployed |
| Devbox (T3 Code) | 3773 | `t3.{{ homelab_domain }}` | Internal | Native / T3 Connect | Headless T3 Code dev container at `10.10.20.20`. Configured in repo, not yet deployed. See [devbox.md](devbox.md) |
| Dockge (Main) | 5001 | `compute.{{ homelab_domain }}` | Internal | Authentik | Manages Server 1 stacks |

## VPS (PulseHeberg)

Native packages on the VPS, outside the homelab network. See [vps.md](vps.md).

| Service Name | Internal Port | Domain | Exposure | Auth Provider | Notes |
| --- | --- | --- | --- | --- | --- |
| Caddy | 80, 443 | - | - | - | TLS for the VPS services |
| ntfy | 2586 (loopback) | `ntfy.{{ secondary_domain }}` | Public | ntfy accounts | Homelab alerts. Anonymous access denied. Deployed |
