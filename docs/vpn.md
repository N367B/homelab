# VPN and Remote Access

Status: wg-easy is deployed and has replaced the plain WireGuard service of the edge. No device is added yet, so remote access does not work until step 2 of [Moving from the old server](#moving-from-the-old-server).

| What | Value |
| --- | --- |
| Server | [wg-easy](https://github.com/wg-easy/wg-easy) on `edge`, stack `apps/edge/wg-easy` |
| Web UI | `https://wg.{{ homelab_domain }}`, from the LAN or the VPN only |
| Endpoint of the devices | `vpn.{{ homelab_domain }}:51820`, UDP |
| Device addresses | `10.99.0.2` and up, given out by wg-easy |
| Server address in the tunnel | `10.99.0.1` |
| Networks sent through the tunnel | `192.168.7.0/24`, `10.10.0.0/16`, `10.99.0.1/32`. Normal internet traffic stays outside |
| DNS of the devices | AdGuard on `192.168.7.10` |

## Add a device

1. Open the web UI from home. The user is `noe` and the first password is `INIT_PASSWORD` in `secrets/edge-wg-easy.sops.env`.
2. Click **New** and give the device a name.
3. On Android or iOS, scan the QR code with the official WireGuard app. On Windows, macOS and Linux, download the file and import it.

Use one entry per device. Two devices with the same profile keep stealing the connection from each other.

The same profile works at home and away, and the tunnel can stay on. Four limits are worth knowing.

- With the tunnel on at home, traffic to the lab may take a detour through the edge. Turn it off at home for large transfers.
- All names are resolved through the tunnel. If the server is down, the device may look offline until the tunnel is turned off.
- The apps look up the endpoint only when the tunnel starts. If the public IP of the house changes, turn the tunnel off and on.
- On Linux, `wg-quick` refuses to start at home with `File exists` when the LAN route has no metric. NetworkManager sets one, a plain `/etc/network/interfaces` does not. The tunnel is not needed there anyway.

## When it does not work

Open the web UI from home, or run `ssh edge docker exec wg-easy wg show`. Both show the last handshake and the traffic of each device. These counters start again from zero when the container restarts. Then turn the tunnel off and on, and open Immich by address at `http://10.10.20.10:2283`.

| What you see | Where to look |
| --- | --- |
| No handshake, or an old one | The device does not reach the server, or its keys are wrong. Check that the container runs (`ssh edge docker ps`), that the Freebox forwards `51820/udp` to `192.168.7.10`, and that `vpn.{{ homelab_domain }}` gives the public IP of the house. Try another network, since some public Wi-Fi blocks UDP. Then delete the device in wg-easy and scan a new QR code |
| Recent handshake but nothing opens | The tunnel works and the problem is behind it. Compute may be off, so try a service of the edge such as `https://home.{{ homelab_domain }}`. If small pages open and large ones hang, set the MTU of the device to 1280 in wg-easy and import it again |
| Addresses open but names do not | Check that the profile has `DNS = 192.168.7.10` and that AdGuard runs. On Android, turn off Private DNS if it names a provider. A browser with its own secure DNS also skips AdGuard |
| `403` on an internal site | The name was resolved outside the tunnel, so the request came through the public IP. Same checks as the line above |

## How it works

The container has its own network, `10.99.1.0/24`, and the address `10.99.1.2` on it. It hides the devices behind that address, and Docker hides the container behind the edge, so the LAN and compute see `192.168.7.10` and need no route back. The edge itself sees `10.99.1.2`, which is why its firewall accepts DNS and SSH from that address. Docker publishes the port and forwards the traffic, so `DOCKER-USER` needs no rule.

The endpoint has its own name for two reasons.

- It only has an A record, kept current by the `ddns` stack. The apex also has an old AAAA record that points to another network (see [todo.md](todo.md)).
- AdGuard answers with the public address for this name, and with `192.168.7.10` for all the others. A tunnel started at home with a LAN address as endpoint stops working as soon as the device leaves.

At home the traffic goes to the public IP and the Freebox sends it back to the edge.

The `INIT_*` values in `compose.yaml` only count on the first start, while the volume is empty. After that the web UI holds the settings. The container needs the legacy iptables modules of the kernel. Debian 13 has them. Check this before moving to Debian 14.

## Authentik login

Status is implemented in the repo and not deployed yet.

wg-easy uses generic OIDC (`OAUTH_PROVIDERS=oidc`) against Authentik. The provider and application live in `apps/edge/authentik/wg-easy-blueprint.yaml.j2` as a confidential client (`client_id` set to `wg-easy`, `RS256` signing key, strict callbacks `/api/auth/oidc/callback` and `/api/auth/oidc/link`, and a policy binding limited to `authentik Admins`). Every wg-easy user is an admin who can create VPN access, so non-admin Authentik users are refused at the provider and auto registration stays off. The client secret is stored encrypted in both `secrets/edge-authentik.sops.env` (`WG_EASY_OAUTH_CLIENT_SECRET`) and `secrets/edge-wg-easy.sops.env` (`OAUTH_OIDC_CLIENT_SECRET`).

Password login stays enabled and auto launch stays off, so the VPN remains manageable when Authentik is down. wg-easy only contacts Authentik when someone starts an OIDC login or link flow, not at container startup, so it starts before Authentik during a deploy and stays healthy if Authentik is unreachable. If AdGuard is down the login with Authentik fails too, and the password still works.

The container sets `dns` to `192.168.7.10` (AdGuard) instead of inheriting the edge host resolver, so `auth.{{ homelab_domain }}` resolves to the LAN address of Caddy rather than the public IP and stale AAAA record. The edge firewall already allows DNS from `10.99.1.2` and HTTPS on port `443`.

Authentik 2026.11 returns `email_verified` as `false` in its default `email` scope, while wg-easy 15.5.0 rejects logins and links unless `email` is non-empty and `email_verified` is true. The blueprint adds a dedicated `wg-easy OpenID 'email'` scope mapping that marks any non-empty Authentik user email as verified for this provider. Make sure your Authentik admin account has an email address set before linking.

The local user `noe` created on the first start has no email stored in wg-easy. Link it explicitly after deploying so wg-easy attaches your Authentik subject to that existing account instead of refusing the login with `401` (`Auto registration is disabled`).

1. From home, deploy the edge stack and verify that Authentik serves the OIDC metadata. The deploy recreates wg-easy, which cuts the VPN for a moment. Devices and keys are kept.

   ```sh
   make deploy LIMIT=edge
   curl -fsS https://auth.<domain>/application/o/wg-easy/.well-known/openid-configuration >/dev/null
   ```

2. Open `https://wg.<domain>` from the LAN or VPN and sign in with the local username `noe` and its password (`INIT_PASSWORD` in `secrets/edge-wg-easy.sops.env`, or the password you changed it to). Do not click **Sign in with Authentik** before linking.
3. Open the user menu in the top right (`Administrator` / `@noe`) and click **Account** (`/me`).
4. Under **External Authentication**, click **Authentik**. wg-easy redirects through Authentik and back to `/api/auth/oidc/link`, linking your Authentik account to `noe` without needing a local email in wg-easy.
5. Confirm that the page shows **Linked with Authentik**, log out, and test both **Sign in with Authentik** and the local password login.

## Keys and backup

wg-easy stores the private key of the server and of every device in a SQLite file on the edge, in the Docker volume `wg-easy_etc_wireguard`. That is the price of showing a QR code. Someone with root on the edge, or with the password of the web UI, can connect as any device. If a device is lost, delete it in the web UI. Nothing of this is in Git.

The nightly Restic backup copies the volume, locally and to OVH, both encrypted. A restore follows [recovery.md](recovery.md).

To change the password, use the web UI or `ssh -t edge docker exec -it wg-easy cli db:admin:reset`, then update the SOPS file so it stays a useful reminder. The first password also stays readable in the container settings for root on the edge, who can read the keys anyway.

## Moving from the old server

The two old peers (`phone` and `omnibook`) cannot be moved. wg-easy needs their private keys, which only exist on the devices, and it uses a new server key. Each device gets a new profile.

Do this from home, since the old VPN no longer answers.

1. Done on 2026-12-20. `make deploy LIMIT=edge` stopped `wg-quick@wg0` to free the port and started the stack.
2. Open the web UI and add the phone and the PC. Turn the old tunnel off in their WireGuard apps but keep it for now.
3. Turn Wi-Fi off on the phone, turn the new tunnel on and open `http://10.10.20.10:2283` (compute must be on), then `https://wg.{{ homelab_domain }}`. Check the handshake in the web UI. Test the PC the same way from a phone hotspot.
4. Delete the old tunnels once both devices work.

To go back, the old config is still in `/etc/wireguard` on the edge and the old profiles still match it.

```sh
ssh edge
cd /opt/stacks/wg-easy && docker compose down
sudo systemctl enable --now wg-quick@wg0
```

The wg-easy volume stays, so the devices are still there if it is started again. Revert the commit before the next deploy, or the deploy switches back to wg-easy.

Once both devices work, remove the old files as listed in [todo.md](todo.md).
