# Secrets Management

Secrets are committed to this public repo only as files encrypted with SOPS and age. The admin workstation decrypts them at deploy time, and hosts receive only the rendered values. The files and the daily workflow are in [secrets/README.md](../secrets/README.md).

## Why SOPS and age

- It covers Ansible, OpenTofu and the Compose `.env` files.
- The lab can be rebuilt from the repo and one age private key.
- No always-on service has to run before the rest of the lab can start.

## The age key

The key lives on the admin workstation in `~/.config/sops/age/keys.txt`. Proton Pass and a paper copy are the backups. No host needs it.

## Rotation

No rotation policy is defined yet (see [todo.md](todo.md)). Replace a secret when it may have leaked. If the age key itself leaks, changing it is not enough, because the old key still opens every version in the git history. Put the new public key in `.sops.yaml`, run `sops updatekeys` on each file in `secrets/`, then replace the secrets themselves.
