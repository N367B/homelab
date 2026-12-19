# Network Plan

The lab runs on one flat LAN, `192.168.7.0/24`, served by the Freebox. Compute hosts the Incus bridge at `10.10.20.1/24` with outbound NAT. Direct access from the LAN to the lab subnets still needs routes via compute. WireGuard clients use `10.99.0.0/24`.

The earlier design used `10.0.0.0/8` split into one `/16` per purpose. It is kept in the history section at the bottom as the target for the day a dedicated router joins the lab.

Public addresses are not tracked here. They change over time and do not need to live in the repo.


---

## Principles

- The Freebox is the single router, the Wi-Fi access point and the DHCP server. If the lab is down, Wi-Fi and internet keep working.
- The switch forwards frames at L2 and the edge node serves DNS, ingress and VPN. Neither carries routing for the household.
- Infrastructure has static addresses. Clients get a small DHCP pool. Containers and VMs sit in their own subnets, away from DHCP.
- Hosts use the `/24` mask of the Freebox LAN, so every `10.x` destination goes through the gateway or a route.

## The Freebox

The Freebox Ultra serves the LAN. What its UI and API offer, as read on the box:

| Setting | Value |
| --- | --- |
| LAN IP of the box | Any private address. DHCP follows it |
| LAN netmask | Fixed `/24` |
| Mode | Router (bridge exists, unused) |
| Static routes | Prefix + gateway pairs, set in the UI. The API has no endpoint for them |
| DHCP | Range and up to 4 DNS servers handed out |
| Configuration | Set by hand in Freebox OS, then exported. The API stays unused: it proved unreliable on this box |
| Segmentation | One flat LAN. VLANs belong to another device |
| WAN | FTTH, 8 Gbit/s symmetric |

The `192.168.7.0/24` block was chosen for its rarity. The usual home blocks (`192.168.0.x`, `192.168.1.x`, `10.0.0.x`) show up in hotels and at friends' places, and a VPN client there would see two networks with the same addresses.

## Subnets

| Range | Name | Purpose | Status |
| --- | --- | --- | --- |
| `192.168.7.0/24` | Main LAN | Freebox, switch, iLO, servers, fixed devices, DHCP clients | Locked |
| `10.10.20.0/24` | Incus | System containers on compute | Bridge deployed with NAT |
| `10.10.30.0/24` | VMs | Virtual machines, routed by compute | Locked, not deployed |
| `10.10.40.0/24` | Apps | Docker endpoints and routed service IPs, routed by compute | Locked, not deployed |
| `10.99.0.0/16` | Edge zone | Owned by the edge node. The VPN is its first `/24`, the rest is kept for networks the edge may host later (guest VPN, DMZ) | Reserved |
| `10.99.0.0/24` | VPN | WireGuard remote access clients, inside the edge zone | Locked |
| `10.0.0.0/16` | Infrastructure of the `/8` plan | Free here, matches the history section | Reserved |

How to read the ranges: the second octet names the purpose (`0` infrastructure, `10` lab, `20` IoT, `99` edge and VPN), and `10.32.0.0/12` is the DHCP space of the `/8` plan. Today all of them live in `192.168.7.0/24`. The infrastructure keeps the last octets of the `/8` plan (`.1` gateway, `.2` switch, `.3` iLO, `.10` edge), so moving it is a prefix change. The IoT devices and the DHCP clients get new addresses in their ranges. Each purpose has one owner: the Freebox for the LAN, the compute node for the lab, the edge node for its zone.

The deployed Incus subnet (`10.10.20.0/24`) is reached through two static routes via compute (`192.168.7.11`). Only deployed subnets are routed so traffic to unused `10.10.x.x` ranges cannot bounce back to the Freebox in a loop. Add another `/24` entry when VMs (`10.10.30.0/24`) or apps (`10.10.40.0/24`) go live on compute.

- On the Freebox, `10.10.20.0/24` via `192.168.7.11` lets LAN clients reach `10.10.20.1` (verified from the workstation via ICMP redirect).
- On the edge node, `10.10.20.0/24` via `192.168.7.11` is declared in `configure/group_vars/edge_nodes.yml` and managed by the Ansible `network` role so Caddy and WireGuard clients talk to containers directly on the LAN without looping through the Freebox. It still needs to be deployed on the live edge node.

Traffic to `10.10.20.0/24` succeeds while compute is powered on. While compute is off, the static route stays in the edge routing table so packets fail locally instead of going to the Freebox.

The Incus bridge keeps NAT on for traffic the containers start, so they reach the internet without the Freebox route. Connections from the edge to a container are not NATed. They use the edge route, and the replies go back directly. WireGuard peers (`10.99.0.0/24`) are masqueraded to the edge address on `enp4s0`, so they inherit this route automatically. The Freebox route handles other LAN clients that talk to containers directly.

### Lab layout (`10.10.0.0/16`)

| Range | Purpose |
| --- | --- |
| `10.10.10.0/24` | Compute host addresses (the `/8` plan used `10.10.10.10` for the host) |
| `10.10.20.0/24` | Incus |
| `10.10.30.0/24` | VMs |
| `10.10.40.0/24` | Apps |
| `10.10.50.0/24` - `10.10.99.0/24` | Free, first pick for a testing workspace such as k3s |
| `10.10.100.0/24` and up | Free |

Incus can pick a random `10.x.y.z/24` for its bridge and Docker takes `172.16.0.0/12` ranges. Incus already uses an explicit subnet. Set Docker address pools inside each workspace before starting applications to prevent overlaps.

## Main LAN Address Map

| Range | Purpose |
| --- | --- |
| `192.168.7.1` | Freebox (gateway) |
| `192.168.7.2` - `.9` | Network gear: `.2` switch, `.3` compute iLO, `.4` UPS network card (when bought), `.5` - `.9` access points and other gear |
| `192.168.7.10` - `.19` | Core servers. `.10` edge, `.11` compute, `.12` second edge if one is added, `.13` - `.19` free |
| `192.168.7.20` - `.49` | Fixed smart devices (Shelly plugs, relays) |
| `192.168.7.50` - `.149` | Reserved for future fixed hosts |
| `192.168.7.150` - `.250` | DHCP pool, 101 leases: phones, tablets, PCs, console, TV, Freebox Players, guests |
| `192.168.7.251` - `.254` | Reserved |

The pool covers one household (about ten devices today) plus guests. Everything else has a fixed address.

## Locked Addresses

| IP / Range | Name | Role |
| --- | --- | --- |
| `192.168.7.1` | `gateway` | Freebox Ultra: router, Wi-Fi, DHCP, default gateway |
| `192.168.7.2` | `switch` | XikeStor SKS8300-8X management, L2 |
| `192.168.7.3` | `compute-ilo` | Server 1 iLO |
| `192.168.7.10` | `edge` | Server 2 / DNS / ingress / VPN |
| `192.168.7.11` | `compute` | Server 1 / main baremetal host, routes the `10.10.x.x` subnets |
| `192.168.7.20` | `shellyplug-1` | Power monitoring / control |
| `192.168.7.21` | `shellyplug-2` | Power monitoring / control |
| `10.99.0.0/24` | `vpn` | WireGuard remote access clients |

## Switch Ports

The SFP+ ports of the XikeStor SKS8300-8X use an explicit media profile. A profile that is set but not saved to the startup-config is lost on a power loss. That happened in the power cut of 2026-12-15. The profiles below were set again and saved.

| Port | Link | Profile |
| --- | --- | --- |
| 1 | Fiber | `fiber-auto` |
| 2 | Compute, 3 m DAC | `dac-300cm` |

`scripts/switch` only manages the management address and default route. The port profiles are set by hand on the switch, so save after every change and check them after a power loss.

## Open Items

Listed here so they stay visible.

- [x] Static route for `10.10.20.0/24` via compute on the Freebox (verified from the workstation to `10.10.20.1` via ICMP redirect)
- [ ] Deploy and validate the Ansible-managed `10.10.20.0/24` route on the live edge node (and test against a real container once one runs on `incusbr0`)
- [ ] Home Assistant Shelly integrations still point at the former `10.20.1.10` and `.11`: reconfigure them once the plugs are back on the Wi-Fi
- [ ] Shelly plugs: fixed address on the device or a Freebox static lease. Freebox leases live outside git, so record them in this file
- [x] Freebox IPv6 prefix firewall: on. Inbound ports open one by one when a service needs them. The edge firewall also limits SSH and DNS to the LAN, the lab subnets, the VPN and IPv6 link-local
- [ ] Freebox settings to review: remote API access, WAN ping reply, adblock, Wake-on-LAN, default SSID
- [ ] Throughput of the edge node (2.5G) against the 8G line (see Public Entrypoint)
- [ ] Switch hardening: admin account and telnet
- [ ] Set Docker address pools inside the Incus containers
- [ ] Secondary DNS on the compute node: add `192.168.7.11` to the DHCP DNS list (the Freebox takes up to 4)
- [ ] Peers for the VPS (WireGuard rendezvous) and other services in `10.99.0.100` - `.199`, recorded in `vpn.md`
- [ ] Fallback DNS handed out by DHCP (see DHCP and Local DNS)

## Edge Network Configuration

The Ansible role `network` owns the LAN configuration of the edge. `/etc/network/interfaces` holds the loopback and an include, and `/etc/network/interfaces.d/lan` holds the interface, the address, the gateway, the DNS servers and any extra IPv4 static routes declared in `lan_routes`. Address and gateway changes are written to disk only, and `scripts/net-apply/apply.sh` moves a running node to them with an automatic revert that also puts the previous file back.

Static routes in `lan_routes` (currently `10.10.20.0/24` via `192.168.7.11` on `edge`) are persisted as `post-up` and `pre-down` `ip -4 route` commands tagged `proto static`. When `lan_routes` is non-empty and `lan_address` is already active on `lan_interface`, the role also ensures those declared routes are present in the kernel without touching other routes. Hosts with an empty `lan_routes` list skip live route handling altogether. Removing an entry from `lan_routes` updates `/etc/network/interfaces.d/lan` only, so delete it from the running kernel with `sudo ip -4 route del <prefix> via <gw> dev enp4s0 proto static` or reboot.

To deploy only the network role on the edge and verify direct connectivity to `incusbr0`, run these commands from the workstation after checking the diff.

```sh
make check LIMIT=edge EXTRA="--tags network"
make deploy LIMIT=edge EXTRA="--tags network"
ssh edge 'ip -4 route show dev enp4s0 proto static && ip -4 route get 10.10.20.1 && ping -c 1 10.10.20.1'
```

Offline tests for the template and route matching live in `configure/roles/network/tests/test_network.py`.

## Compute Network Configuration

The same role `network` owns the compute node: `ens3` (the X520 in PCIe slot 3) with `192.168.7.11/24`, set in `configure/group_vars/compute_nodes.yml`. The host has no LAN bridge. Containers live on the routed Incus bridge `incusbr0` (`10.10.20.0/24`), and the host firewall lets that bridge reach only the DHCP and DNS server of the host. SSH accepts connections from the LAN, VPN and IPv6 link-local addresses. The Incus API listens on port 8443 for the LAN and VPN. The [Incus web interface](bootstrap.md#incus-web-interface) shares that listener and its firewall rules.

## Re-addressing a Node

When a node must move to another subnet, the workstation may not share it. Both the edge and the switch are reached with no address change on the workstation by IPv6 link-local (`fe80::` plus the EUI-64 form of the MAC, with `%eth0`). The edge firewall accepts SSH from link-local.

Edge:

1. Change `lan_address` and `lan_gateway` in `configure/group_vars/edge_nodes.yml`.
2. `make deploy LIMIT=edge EXTRA="--tags network -e ansible_host=<edge-link-local>%eth0"` writes the interface files and leaves the live address alone.
3. `scripts/net-apply/apply.sh noe@<edge-link-local>%eth0 noe@<new-address> enp4s0` moves the node. It arms a revert that puts the previous address, gateway and `lan` file back after 3 minutes, waits for the reload, checks the address, the default route and a ping outside the subnet, then confirms. It refuses to confirm once the revert has run.
4. `make deploy LIMIT=edge` converges DNS, firewall and the AdGuard answers.

Console fallback: write the stanza of `/etc/network/interfaces.d/lan` by hand, keep `/etc/network/interfaces` to the loopback and `source /etc/network/interfaces.d/*`, then reboot.

Switch: set the address, netmask and gateway in `configure/group_vars/switch.yml`, then `SWITCH_HOST='fe80::<eui64-of-its-mac>%eth0' make switch-check` and `make switch`. The credentials come from `SWITCH_USER` and `SWITCH_PASS`. The script compares the running and the startup configuration, removes extra default routes, saves, and reads the startup-config back.

Firmware notes for the switch: SSH refuses `exec`, so scripts talk Telnet through an interactive session. `config` enters configuration mode from `Switch#`. A `?` at the end of a line is executed, not shown as help. `write` asks for `y`. A wrong login locks the console for two minutes and SSH allows one connection at a time, so the script logs in once per run. `ip address ... secondary` is not supported.

## DNS and Domains

| Domain                   | Provider   | Purpose               |
| ------------------------ | ---------- | --------------------- |
| `{{ homelab_domain }}`   | Cloudflare | Public homelab domain |
| `{{ secondary_domain }}` | Porkbun    | ntfy on the VPS       |

Public DNS target:

- `{{ homelab_domain }}` is the apex A record, kept current by DDNS.
- `*.{{ homelab_domain }}` is a static wildcard CNAME pointing at the apex, so per-service records follow the apex automatically and DDNS only has to manage one record.

Cloudflare must stay DNS-only. No Cloudflare proxying.

Public records should point to the home connection. Because the public IP may be dynamic, DDNS is required.

DDNS target:

- Runs as a Docker Compose service on the edge node (`apps/edge/ddns`).
- Current pick: `favonia/cloudflare-ddns` (pinned), updates the `{{ homelab_domain }}` apex A record.
- Cloudflare API token stored through SOPS.

Internal DNS should use the same service names where possible. For example, `photos.{{ homelab_domain }}` should resolve internally to the LAN ingress address instead of forcing local clients out through public DNS and hairpin NAT.

## DHCP and Local DNS

The Freebox serves DHCP, so every phone and TV keeps its lease when the edge node reboots.

| Setting | Value |
| --- | --- |
| Pool | `192.168.7.150` - `192.168.7.250` |
| Gateway | `192.168.7.1` |
| DNS handed out | `192.168.7.10` (AdGuard), then `192.168.7.1` (Freebox) as fallback |
| Leases | Sticky |

- AdGuard Home owns local DNS overrides for known IPs and internal-only records.
- The Freebox fallback keeps the internet working during an edge outage. Clients lose split-horizon names until the edge is back, and may pick the fallback now and then.
- The edge node resolves through the gateway plus a public resolver, as set in `group_vars/edge_nodes.yml`.

## Public Entrypoint

Public traffic enters through the edge node first.

- Public `80/tcp`, `443/tcp`, and `443/udp` forward from the Freebox to `192.168.7.10`. UDP 443 enables HTTP/3. Clients fall back to HTTP/2 over TCP when unavailable.
- Non-HTTP public ports also enter through the edge node first when practical.

Entrypoint address:

- `192.168.7.10`: edge node

Note: the edge node has a 2.5G NIC while the main network is 10G and the internet connection is up to 8G. The single-entrypoint model is still preferred because it is simpler and safer. Revisit only if throughput becomes a real limit.

## Public vs Internal Services

Some services are expected to be publicly reachable, for example:

| Service   | Example domain                  | Initial exposure |
| --------- | ------------------------------- | ---------------- |
| Jellyfin  | `jellyfin.{{ homelab_domain }}` | Public candidate |
| Immich    | `photos.{{ homelab_domain }}`   | Public candidate |
| Nextcloud | `cloud.{{ homelab_domain }}`    | Public candidate |

Admin and infrastructure tools (AdGuard, Dockge, the *arr stack, qBittorrent, Ollama API, ...) are internal-only / VPN-only. Their domains resolve to the edge via AdGuard split-horizon. The public wildcard record resolves them too, and Caddy answers 403 to sources outside the private ranges. See `services.md` for the per-service exposure table.

Final exposure policy should eventually live close to the service definitions, so routing and documentation can be checked from one place.

Raw application ports are not user-facing, even on the LAN. LAN clients should use service domains through Caddy. On the edge node, Caddy uses host networking and local services are reached over loopback. On compute, host firewalls should allow backend ports only from the edge node IP.

## Non-HTTP Traffic

For game servers or proprietary protocols, forward the public port to the edge node first, then forward/NAT to the service host if needed. Direct forwarding to compute is an exception, not the default.

## Split-Horizon DNS

Target behavior:

- External clients resolve public services to the home public address.
- Internal LAN or VPN clients resolve the same names to the internal ingress address.
- Internal-only services resolve only inside AdGuard Home.

This avoids relying on hairpin NAT and keeps local traffic local.

## IPv6 Notes

IPv6 service exposure is deferred.

Before enabling public `AAAA` records for services, firewall behavior must be verified on the edge node, the ISP box, and the hosts themselves. IPv6 does not rely on NAT for safety.

Longer-term goal:

- Stop relying on Freebox IPv6 Router Advertisements if they prevent custom DNS control.
- Have the edge node provide controlled IPv6 RA with custom DNS.

## Powering the Compute Node On

Server 1 is meant to be off when unused, but Wake-on-LAN cannot wake it. Its X520 reports `Supports Wake-on: d`, and the LOM ports that support WoL are not cabled. The iLO stays powered and on the LAN instead, so the node is powered on through it.

- By hand, `start /system1` in the iLO SSH CLI, the power button of the iLO web UI, or the front button.
- From Home Assistant, through iLO Redfish with a separate iLO account created by `scripts/ilo-power-account` (see [apps/README.md](../apps/README.md#ml350-power)). Shutdown goes over SSH first, with a momentary iLO power button press as fallback.
- Planned, a schedule that powers it on in the morning and shuts it down in the evening. See `todo.md`.

---

## History and Target

<details>
  <summary>Target design: routed /8 plan, for a dedicated router</summary>

This is the plan the lab used with the Livebox, and the layout to return to once a router that handles VLANs and inter-VLAN routing sits behind the Freebox. The whole lab lived in `10.0.0.0/8`, one `/16` per purpose.

| Range | Name | Purpose |
| --- | --- | --- |
| `10.0.0.0/16` | Core infrastructure | Gateway, switch, iLO, edge services, ingress, DNS, DHCP |
| `10.10.0.0/16` | Homelab | Compute host, Incus, VMs, Docker application endpoints |
| `10.20.0.0/16` | IoT | Shelly plugs, relays, smart devices |
| `10.32.0.0/12` | DHCP clients | Normal clients, Wi-Fi devices, temporary machines |

| IP / Range | Name | Role |
| --- | --- | --- |
| `10.0.0.1` | `gateway` | Livebox / default gateway |
| `10.0.0.2` | `switch` | Main switch management |
| `10.0.0.3` | `compute-ilo` | Server 1 iLO |
| `10.0.0.10` | `edge` | Server 2 / DNS / ingress |
| `10.10.10.10` | `compute` | Server 1 / main baremetal host |
| `10.10.20.0/24` | `incus` | Incus system containers |
| `10.10.30.0/24` | `vms` | Virtual machines |
| `10.10.40.0/24` | `apps` | Docker application endpoints / routed service IPs |
| `10.20.1.10` | `shellyplug-1` | Power monitoring / control |
| `10.20.1.11` | `shellyplug-2` | Power monitoring / control |
| `10.99.0.0/24` | `vpn` | WireGuard remote access clients |

Ways to get back to it, each adds one device to the path:

- A stable router behind the Freebox (MikroTik or a small OPNsense box) for VLANs and inter-VLAN routing, with a static route on the Freebox towards it.
- The XikeStor switch routing between VLANs. It is L3 capable and has a single power supply and no peer, and the routing is untested on this firmware. OpenWrt on its Realtek chip is expected to route in software.

The Freebox hands out 8 IPv6 `/64` prefixes with a configurable next hop, which is the way to give a downstream router or the compute node routed IPv6.

Freebox bridge mode would hand the public IP to one device and make it the router for the household. The edge node would then carry the whole connection.

</details>

<details>
  <summary>Previous networks</summary>

Orange Livebox with `10.0.0.0/8` (see the target design above), preceded by `192.168.1.0/24`.

Local subnet: `192.168.1.0/24`

| Range                              | Purpose                            |
| ---------------------------------- | ---------------------------------- |
| `192.168.1.0` to `192.168.1.20`    | Core infrastructure and management |
| `192.168.1.11` to `192.168.1.99`   | DHCP pool                          |
| `192.168.1.100` to `192.168.1.199` | Reserved homelab static range      |
| `192.168.1.200` to `192.168.1.255` | Reserved miscellaneous             |

Old allocations:

| IP              | Role         |
| --------------- | ------------ |
| `192.168.1.1`   | Gateway      |
| `192.168.1.7`   | iLO          |
| `192.168.1.100` | Baremetal IP |
| `192.168.1.251` | ShellyPlug 1 |
| `192.168.1.252` | ShellyPlug 2 |
| `192.168.1.254` | Switch       |

</details>
