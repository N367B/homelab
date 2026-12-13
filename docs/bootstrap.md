# Day 0 bootstrap guide

Start here for the firmware and disk checks on compute or for a manual installation on either node. The [compute preseed](../bootstrap/README.md) covers the automated path through the first boot.

Both nodes run Debian 13 Trixie on a BTRFS root. The root stays on the `@rootfs` subvolume the Debian installer creates, and snapper takes a snapshot before and after each apt run where `snapper_root` is enabled (compute today). The hosts are rebuilt from this repo, so there is no wider subvolume layout and no grub-btrfs boot menu.

---

## Server 1 (HP ML350 Gen9)

Use the iLO remote console (`https://192.168.7.3`) for the installer and the admin workstation for SSH and Ansible.

### 1. BIOS and iLO

Set in the RBSU (F9 at POST):

- Boot mode UEFI, no legacy boot.
- Secure Boot off. ZFS and the NVIDIA driver are DKMS modules that are not signed, and a Secure Boot kernel refuses to load them. It is off today.
- The embedded SATA controller in AHCI mode. The November BIOS screen showed AHCI even though the POST still logged `1785-Slot 0 Drive Array Not Configured`. Check the setting directly.
- PXE and option ROMs off on the four unused LOM ports (`eno1`-`eno4`). This shortens POST, which takes about 3.5 minutes from power on to SSH today.
- Power on after a power loss: restore the last power state.
- ASR (Automatic Server Recovery) stays enabled. It rebooted the node after the October 2026 memory error instead of leaving it hung.

iLO:

- Static IP `192.168.7.3`, strong password (stored in Proton Pass).
- iLO account `fanctl` with its SSH key, used by the cooling role and the IML watcher on the edge. It survives an OS reinstall but not an iLO factory reset (see `cooling.md`).

Wake-on-LAN does not work on this node. The X520 reports `Supports Wake-on: d` and the LOM ports that support it are not cabled. The node is powered on through the iLO (`start /system1` in its SSH CLI, or the power button of the web UI) or with the front button.

### 2. Know the disks

The `sdX` letters change between boots on this machine (the SSDs were `sdc`/`sdg` one day and `sda`/`sdh` the next). Always identify disks by model and serial number, never by letter.

| Disks | Model | Identify by |
| --- | --- | --- |
| System SSDs | 2 x Samsung PM863a 240 GB (`MZ7LM240HMHQ`) | serials `S2TWNX0J800659` and `S2TWNX0J802922`, 223.6 GiB |
| Bulk pool | 6 x HGST HUH721010AL42C0 10 TB SAS, behind the LSI HBA | `wwn-0x5000cca2...`, 9.1 TiB |
| Fast pool | Samsung PM9A1a and WD SN750, 1 TB NVMe | `nvme0n1` / `nvme1n1` |
| iLO virtual media | `LUN 00 Media 0`, 512 MB | not a disk, never pick it |

For the [preseed installation](../bootstrap/README.md), follow that guide now and return at step 6. Steps 3 to 5 below are the manual fallback. The two paths partition the second SSD at different times.

### 3. Manual OS install (Debian 13 netinst)

Download the current Debian 13 `amd64` netinst ISO from <https://www.debian.org/distrib/netinst>. In the iLO HTML5 console, mount it with `Virtual Drives` > `Image File CD-ROM/DVD`, then pick the virtual CD in the one-time boot menu (F11 at POST). The graphical and text installers ask the same questions.

#### Check the disks

Start with two blank system SSDs. If old signatures remain, use the [installer disk checks and separate cleanup procedure](../bootstrap/README.md#inspect-and-clear-old-metadata) before manual partitioning. The BusyBox shell has no `wipefs`. Use `Go Back` and `Execute a shell` if iLO does not pass Alt+F2 through.

#### Answers

- Network: the X520 (`ens3`, Intel 82599) as primary interface, DHCP.
- Hostname `compute`, domain empty.
- Root password: either way works.
  - Empty: the root account is locked (no root login at all), and the user `noe` gets `sudo` with its own password.
  - Set: root can log in on the console, which helps in a rescue. The installer then leaves `sudo` out, and the first boot adds it by hand (see step 4).
- User `noe`, with a strong password. Ansible asks for it once, then sets up key-only SSH and passwordless sudo.

#### Partitioning

Choose `Manual`. The list shows each disk by size and model. The two system SSDs are the `240.1 GB ATA SAMSUNG MZ7LM240` lines. Leave the 10 TB HGST disks, the NVMe drives and the 512 MB iLO virtual media alone. The ZFS role handles the data disks.

The installer cannot create a multi-device BTRFS, so it installs on the first SSD and the second one is added on first boot.

| Disk | Partition | Size | Use as | Mount point |
| --- | --- | --- | --- | --- |
| First SSD | `p1` | 1 GB | EFI System Partition | |
| First SSD | `p2` | rest | btrfs journaling file system | `/` |
| Second SSD | `p1` | 1 GB | do not use | |
| Second SSD | `p2` | rest | do not use | |

1. Select the first SSD line and accept `Create new empty partition table`. In UEFI mode it is GPT.
2. Select its `FREE SPACE`, `Create a new partition`, `1 GB`, `Beginning`, set `Use as` to `EFI System Partition`, then `Done setting up the partition`.
3. Select the remaining `FREE SPACE`, `Create a new partition`, keep the proposed maximum size, set `Use as` to `btrfs journaling file system` and `Mount point` to `/`, then `Done setting up the partition`.
4. On the second SSD, create a new empty partition table and the same two partitions (1 GB at the beginning, then the rest), and change `Use as` from the default `Ext4 journaling file system` to `do not use` on both. Only one ESP is mounted at `/boot/efi`, so the second one is formatted after the first boot.
5. Check the overview before writing. It should show only these changes, with the other disks untouched:

   ```text
   SCSI1 (0,0,0) (sda) - 240.1 GB ATA SAMSUNG MZ7LM240     <- letters may differ
        #1  1.0 GB  B  f  ESP
        #2  239.0 GB    f  btrfs   /
   SCSI2 (0,0,0) (sdb) - 240.1 GB ATA SAMSUNG MZ7LM240
        #1  1.0 GB
        #2  239.0 GB
   ```

   The `f` means the partition will be formatted. It must not show on any other disk.
6. `Finish partitioning and write changes to disk`. Answer `No` when the installer offers to go back and add swap. Swap is zram, set up by Ansible. Then confirm the write.

The installer puts `/` in a `@rootfs` subvolume on its own.

#### Software and boot loader

Software selection: untick the desktop entries, keep `SSH server` and `standard system utilities`. GRUB goes to the first SSD on its own. Answer `No` if it offers to force the EFI removable media path.

### 4. First boot (iLO console)

If a root password was set during the install, `sudo` is missing. Log in as root once to add it, then log in again as `noe`:

```sh
apt install -y sudo && usermod -aG sudo noe
```

Then, as `noe`:

```sh
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y python3 python3-apt
```

Reboot if the upgrade installed a new kernel. DKMS builds ZFS and the NVIDIA driver for the installed kernels, and the first Ansible run loads ZFS in the running one.

`python3` (module interpreter) and `python3-apt` (the `apt` module) are what Ansible needs. Everything else, including the extra Debian components, ZFS, the NVIDIA driver and Incus, comes from Ansible. On the admin workstation, install `sops` from <https://github.com/getsops/sops/releases>.

#### Static IP

The X520 in PCIe slot 3 is `ens3`. Give it the fixed address in `/etc/network/interfaces`, so Ansible can reach it and it stays outside the Freebox DHCP pool (`192.168.7.150` - `192.168.7.250`):

```sh
allow-hotplug ens3
iface ens3 inet static
    address 192.168.7.11/24
    gateway 192.168.7.1
    dns-nameservers 192.168.7.1
```

The mask is `/24` because the Freebox serves a fixed `/24` and is the only router (see `network.md`). Apply with `sudo systemctl restart networking` or reboot. The Ansible role `network` takes it over on the first run and moves the stanza to `/etc/network/interfaces.d/lan`.

#### BTRFS RAID1

```sh
sudo btrfs device add /dev/disk/by-id/ata-SAMSUNG_MZ7LM240HMHQ-00005_<second-serial>-part2 /
sudo btrfs balance start -dconvert=raid1 -mconvert=raid1 /
sudo btrfs filesystem usage /   # Data, Metadata and System all RAID1, no single chunks
```

> Degraded boot note: if one SSD dies later, the system will not mount root automatically. At the GRUB prompt (iLO console), edit the kernel line and append `rootflags=degraded` to boot on the surviving disk, then replace the drive (`btrfs replace`). This is the accepted tradeoff for checksum self-healing. See `storage.md`.

#### Second ESP

GRUB only goes to the first SSD. Copy it to the second ESP and add a firmware boot entry, so either SSD can boot alone:

```sh
sudo sfdisk --part-type /dev/disk/by-id/ata-SAMSUNG_MZ7LM240HMHQ-00005_<second-serial> 1 C12A7328-F81F-11D2-BA4B-00A0C93EC93B   # EFI System type
sudo mkfs.vfat -F 32 /dev/disk/by-id/ata-SAMSUNG_MZ7LM240HMHQ-00005_<second-serial>-part1
sudo mount /dev/disk/by-id/ata-SAMSUNG_MZ7LM240HMHQ-00005_<second-serial>-part1 /mnt
sudo cp -a /boot/efi/EFI /mnt/ && sudo umount /mnt
sudo efibootmgr --create --disk /dev/disk/by-id/ata-SAMSUNG_MZ7LM240HMHQ-00005_<second-serial> --part 1 --label "debian (ssd 2)" --loader '\EFI\debian\shimx64.efi'
sudo efibootmgr -v                     # two debian entries, one per SSD
```

A GRUB package update only rewrites the first ESP. Repeat the copy after one until the baseline role keeps both in sync (see `todo.md`).

### 5. Manual key injection (from admin workstation)

```sh
ssh-copy-id -i ~/.ssh/homelab.pub noe@192.168.7.11
```

The age key stays on the admin workstation: Ansible decrypts the secrets there and sends only the rendered values (see `secrets.md`).

### 6. First Ansible run

```sh
make bootstrap LIMIT=compute   # asks the sudo password once, sets up passwordless sudo and the keys
make deploy LIMIT=compute
```

`make deploy` installs the baseline, the network files, monitoring, ZFS and the pools, the NVIDIA driver, Incus with its preseed, and the cooling agent. Every host starts the same way, see [vps.md](vps.md) for the VPS.

### 7. Old ZFS pools

If ZFS reports an existing pool or label, stop and compare `sudo zpool import` with the disk inventory. Running that command without a name only lists pools. Only the size difference between the two blank NVMe drives in `fast` is allowed. The [cleanup procedure](../bootstrap/README.md#inspect-and-clear-old-metadata) is specific to the old test pools. Do not erase a pool you intend to keep.

### 8. Reboot and check

Reboot once after the first complete run, for the NVIDIA driver and the `ens3` stanza in `interfaces.d/lan`.

Checks after the reboot:

```sh
sudo btrfs filesystem usage /          # RAID1 everywhere
sudo snapper list                      # config root exists
zpool status && zpool get ashift       # fast and bulk ONLINE, ashift 12
incus list && incus network show incusbr0
nvidia-smi
systemctl status ml350-fans-agent smartmontools rasdaemon homelab-edac-check.timer homelab-boot-check.timer
```

### Incus web interface

The `incus_host` role installs `incus-ui-canonical` on compute. The UI is reached at `https://incus.<domain>/ui/` from the LAN or the VPN. Caddy on the edge proxies it to the Incus API on compute, and the login goes through Authentik with OIDC. There is no certificate or token to set up in the browser.

Three pieces make it work, all deployed by Ansible.

- Authentik gets the `Incus` provider and application from the blueprint in `apps/edge/authentik/incus-blueprint.yaml.j2`. Only members of `authentik Admins` may sign in, because Incus gives every OIDC user full admin rights.
- Caddy serves `incus.<domain>` with `private_only` and checks the Incus server certificate against the copy pinned in `apps/edge/caddy/incus-compute.crt`.
- The `incus_host` role sets the `oidc.*` server keys from `incus_server_config` in `configure/group_vars/compute_nodes.yml`.

Deploy the edge first and wait for Authentik to apply the blueprint before configuring compute. Incus fetches the issuer metadata when `oidc.client.id` is set.

```sh
make deploy LIMIT=edge
curl -fsS https://auth.<domain>/application/o/incus/.well-known/openid-configuration >/dev/null
make deploy LIMIT=compute EXTRA="--tags incus"
```

After both deploys, verify that an `authentik Admins` account can sign in at `https://incus.<domain>/ui/` and that any non-admin account is refused by Authentik.

When Authentik or the edge is down, use `ssh compute` and the `incus` command. It goes through the local socket, and the admin user is in `incus-admin`.

The pinned certificate changes only if Incus is reinstalled. Caddy then answers 502 on `incus.<domain>`. Check the new fingerprint over SSH, then refresh the copy and restart Caddy, which reads the file only at startup.

```sh
ssh compute 'sudo openssl x509 -in /var/lib/incus/server.crt -noout -fingerprint -sha256'
ssh compute 'sudo cat /var/lib/incus/server.crt' > apps/edge/caddy/incus-compute.crt
make deploy LIMIT=edge
ssh edge 'docker restart caddy'
```

---

## Server 2 (AM06 Pro)

### 1. OS install

- Boot mode: UEFI
- Hostname: `edge`
- Single drive partitioning on `/dev/nvme0n1`:
  - `nvme0n1p1` 1 GiB ESP (FAT32)
  - `nvme0n1p2` rest, single BTRFS partition mounted at `/` (the installer puts it in the `@rootfs` subvolume)
- Software selection: same as Server 1 (minimal + SSH server)
- Console fallback: HDMI + USB keyboard. Built-in WiFi is configured as a network fallback (config TBD).

### 2. First boot + key injection

Same as Server 1 steps 4 and 5, but skip the RAID1 conversion and the second ESP because this node has a single drive. The LAN interface is `enp4s0` and the address `192.168.7.10`.

---

## Decisions

- Admin username: `noe` on both nodes, key-only SSH, passwordless sudo
- Hostnames: `compute` (Server 1) and `edge` (Server 2), matching the DNS names in `network.md`

## Open items

- Exact wifi-fallback config on Server 2
