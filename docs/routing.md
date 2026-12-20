# Routing and TLS

Status: Caddy deployed on the edge.

## Decisions

| Decision         | Choice                                 |
| ---------------- | -------------------------------------- |
| Reverse proxy    | Caddy                                  |
| Deployment       | Docker Compose on the edge node        |
| Config source    | Caddyfile in Git                       |
| Public domain    | `{{ homelab_domain }}`                 |
| DNS provider     | Cloudflare, DNS-only                   |
| TLS              | Let's Encrypt DNS-01 via Cloudflare    |
| Cloudflare proxy | Disabled                               |
| Internal DNS     | AdGuard split-horizon override to edge |

## Model

All HTTP/HTTPS traffic enters through the edge node at `192.168.7.10`.

```mermaid
flowchart TB
    internet["Internet · Public DNS"] -->|Home IP| box["Freebox"]
    box -->|TCP 80/443 · UDP 443| caddy
    local["LAN or VPN · AdGuard"] -->|192.168.7.10| caddy
    caddy["Caddy · TLS and hostname"] -->|Home domain| apex["Private source → Homepage<br/>Public source → 200 ok"]
    caddy -->|Private service| check{"Private source IP?"}
    check -->|No| deny["403 Forbidden"]
    check -->|Yes| route
    caddy -->|Public service| route["Configured upstream"]
    route --> edge["Edge loopback<br/>127.0.0.1"]
    route --> host["Incus UI<br/>192.168.7.11:8443"]
    route --> app["Incus container<br/>10.10.20.0/24"]
```

The VPS checks the public home domain every two minutes. A successful response confirms that Caddy answers, even when Compute is off.

External flow:

1. Public DNS resolves `service.{{ homelab_domain }}` to the home public IP.
2. The Freebox forwards `80/tcp`, `443/tcp`, and `443/udp` to `192.168.7.10`.
3. Caddy routes by hostname to private upstreams.

Internal flow:

1. AdGuard resolves `service.{{ homelab_domain }}` to `192.168.7.10`.
2. Caddy receives the same hostname.
3. Caddy routes to the same private upstream.

Routes are explicit per service, with no catch-all `*.{{ homelab_domain }}` block.

HTTP/3 is supported externally. Caddy publishes `443/udp`, the edge firewall allows `443/udp`, and the Freebox forwards UDP 443 alongside TCP 443. Clients that cannot use QUIC fall back to HTTP/2 over TCP.

## How Caddy Reaches Upstreams

Each app stack is its own Docker Compose project. On the edge node, Caddy uses host networking so it can bind public ingress ports directly and reach local backends over loopback.

- Host-networked services (AdGuard, Home Assistant) are reached over loopback, e.g. `reverse_proxy 127.0.0.1:3000`. Their raw service ports are not opened in the host firewall.
- Bridged services on the same node, such as Authentik, bind to loopback only. Example: `127.0.0.1:9000:9000`, then Caddy proxies to `127.0.0.1:9000`.
- Services on the compute node are reached by routed IP, `10.10.20.x:port` for Incus containers.

## Backend Port Policy

On the edge, only `80/tcp`, `443/tcp` and `443/udp` are open for web services. Raw application ports stay on loopback.

On compute, there is no firewall between the LAN and the apps. LAN clients can reach the app ports directly, and that is a deliberate choice. Caddy remains the normal way in. A `private_only` rule or forward-auth in Caddy therefore does not protect a compute app from the LAN.

## TLS Strategy

Use Let's Encrypt DNS-01 through Cloudflare.

This requires:

- Caddy build with the Cloudflare DNS plugin
- Cloudflare API token from SOPS
- per-host certificates by default
- wildcard certificate for `*.{{ homelab_domain }}` only if explicitly configured

Services are Public or Internal, see [services.md](services.md#exposure-legend). Authentik covers the login side, see [identity.md](identity.md).

## Non-HTTP Traffic

Caddy is only for HTTP/HTTPS.

For TCP/UDP services, public ports enter through the edge node first when practical, then forward/NAT to the service host. Direct forwarding to compute is an exception.
