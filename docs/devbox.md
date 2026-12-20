# Remote Devbox (T3 Code on Compute)

Status is deployed on 2026-12-20 (`devbox` on `compute`, internal Caddy route and Homepage link on `edge`).

`devbox` is an Incus system container on `compute` (`10.10.20.20`) that hosts the T3 Code server and development tools. It replaces leaving the main workstation powered on for remote agent sessions. Remote access works through T3 Connect and through the internal Caddy route `https://t3.<domain>` (LAN and VPN only, proxied to `10.10.20.20:3773`).

## Layout

| Piece | Location | Purpose |
| --- | --- | --- |
| Persistent home volume | [`provision/devbox/volumes/main.tf`](../provision/devbox/volumes/main.tf) | Creates `devbox-home` on `fast` (unbounded ZFS volume, `prevent_destroy = true`), mounted at `/home/noe` |
| Container definition | [`provision/devbox/main.tf`](../provision/devbox/main.tf) | Debian 13 container on `incusbr0` (`10.10.20.20`), 8 vCPU, 16 GiB RAM, 40 GiB root disk, nesting enabled for Docker |
| Ansible role | [`configure/roles/devbox`](../configure/roles/devbox/tasks/main.yml) | Installs dev packages, Docker, `unattended-upgrades` (no auto-reboot), SOPS, the `t3` CLI, agent CLIs (`claude`, `codex`, `agy`, `opencode`, `pi`), and enables systemd lingering for `noe` |

Everything under `/home/noe` lives on the `devbox-home` ZFS volume. That includes Git repositories, T3 Code state (`~/.t3`), agent CLI credentials, SSH keys, and SOPS keys. Replacing the container root disk leaves `/home/noe` intact, while Docker images and Docker volumes stay on the root disk and are lost on a rebuild.

`devbox-home` has no backup yet. `prevent_destroy` only protects the volume from OpenTofu, so push code to Git regularly and do not treat the container as the only copy of anything important.

## Provision and deploy

Run these commands from one permanent checkout on the admin workstation, not from an ephemeral T3 Code worktree, because OpenTofu stores `terraform.tfstate` locally next to each `main.tf`.

```sh
tofu -chdir=provision/devbox/volumes init
tofu -chdir=provision/devbox init
provision/prototype/connect -chdir=../devbox/volumes apply
provision/prototype/connect -chdir=../devbox apply
make deploy LIMIT=devbox
ssh compute incus restart devbox
make deploy LIMIT=edge
```

The one-time restart after the first deploy ensures `user@1000.service` starts with the `docker` group added by Ansible, so T3 Code and its agents can use Docker without permission errors. The `edge` deploy adds the internal Caddy route `t3.<domain>` and its Homepage link.

To rebuild the OS container later while keeping `/home/noe`, replace the instance, run Ansible again, restart once, and clear the old SSH host key on your workstation (`ssh-keygen -R 10.10.20.20`).

```sh
provision/prototype/connect -chdir=../devbox apply -replace=incus_instance.devbox
make deploy LIMIT=devbox
ssh compute incus restart devbox
```

Ansible installs `t3` and the agent CLIs (`claude`, `codex`, `agy`, `opencode`, `pi`) once into `/home/noe/.local/bin` (`creates` skips already installed binaries). Updates for `t3` (`t3 update`) and the agent CLIs stay manual so background updates cannot break a CLI or interrupt an active session. Debian and Docker security packages update automatically through `unattended-upgrades` without automatic reboots.

## First-time T3 Code setup

Log in to the container over SSH (`ssh -J compute -i ~/.ssh/homelab noe@10.10.20.20`, or add a `devbox` entry to your workstation `~/.ssh/config`).

1. Pair the headless host with your T3 Code account, enable LAN binding so Caddy on `edge` can reach port `3773`, and verify the service. Approve the pairing request from an already signed-in client.

```sh
t3 connect --for <your-email>
t3 up --lan
t3 status
```

To pair a browser directly over the internal HTTPS domain on LAN or VPN, run `t3 pair --base-url https://t3.<domain>` inside the container.

2. Authenticate GitHub CLI and any coding agent CLIs you use inside the container (`gh auth login`, `claude`, `codex`, `agy`, `opencode`, `pi`).

3. Clone your repositories into `/home/noe`, for example `git clone git@github.com:N367B/homelab.git ~/homelab`, and run `make deps` inside it.

## Security model for SSH, SOPS and Ansible deploys

### Default setup (recommended)

Keep `devbox` without any infrastructure SSH keys or SOPS age keys. Agents on `devbox` can edit code, run `make syntax`, run unit tests, and push branches or pull requests, while `make check`, `make deploy`, and OpenTofu stay on your workstation. Note that outbound traffic from `devbox` is NATed as `192.168.7.11`, so internal services behind Caddy `private_only` treat it as a LAN client.

### Opt-in deploys from the devbox

If you want agents on `devbox` to run `make check` and `make deploy`, understand the limits and blast radius first.

- **Reachable targets** The firewall on `compute` (`configure/group_vars/compute_nodes.yml`) blocks SSH from `incusbr0` (`10.10.20.0/24`) so a container cannot reach its own hypervisor. Keep that block in place. From `devbox`, only `edge` and `vps` are reachable over SSH. `compute`, `immich`, `devbox` (which use `-J compute`), and OpenTofu (`provision/prototype/connect`) stay on the workstation.
- **Privilege level** Dedicated keys help with auditing, not privilege isolation. `noe` has passwordless sudo on `edge` and `vps`, so an SSH key grants root on every host it can reach. With the current catch-all rules in [`.sops.yaml`](../.sops.yaml), adding a second age key there exposes every secret in the repo unless narrower rules are placed above them (and `edge` plays load most secret files anyway). Any compromise of the T3 account or a prompt-injected agent inherits those privileges.
- **Revocation** Removing a key from `admin_authorized_keys` in [`configure/group_vars/all.yml`](../configure/group_vars/all.yml) does not remove it from existing hosts because `baseline/tasks/admin.yml` uses `state: present` without `exclusive`. Revoking the SSH key requires an explicit `state: absent` removal on each host. Likewise, removing an age key from `.sops.yaml` and running `sops updatekeys` does not rotate the data key or protect older commits in Git history (see [docs/secrets.md](secrets.md)). Real revocation requires rotating every secret the devbox could decrypt.

If you still choose to enable `edge` and `vps` deploys from `devbox`, use dedicated credentials instead of copying your workstation keys.

1. Generate a dedicated SSH keypair inside `devbox`, add its public key to `admin_authorized_keys` in [`configure/group_vars/all.yml`](../configure/group_vars/all.yml), and deploy from your workstation. Because `configure/ansible.cfg` sets `host_key_checking = True`, connect once to `edge` and `vps` from `devbox` to record their host keys before running Ansible.

```sh
ssh-keygen -t ed25519 -f ~/.ssh/homelab -C "noe@devbox"
```

2. Generate a dedicated age keypair inside `devbox`, add its public key under a separate anchor (such as `&devbox`) in [`.sops.yaml`](../.sops.yaml) with the narrowest rules practical, and re-encrypt the matching files from your workstation with `sops updatekeys`.

```sh
age-keygen -o ~/.config/sops/age/keys.txt
chmod 600 ~/.config/sops/age/keys.txt
```

## Compute power schedule note

`compute` is meant to be powered off when unused and takes about 3 to 5 minutes to boot through iLO or Home Assistant. Before turning on an automatic overnight shutdown schedule for `compute`, check whether any long-running T3 Code session is active so a job is not interrupted mid-run.
