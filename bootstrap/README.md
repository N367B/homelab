# Compute installation

This path uses the official Debian 13 amd64 netinst ISO and the ML350 inventory recorded on 12 December 2026. The first install on this ML350 passed the post-reboot checks on 13 December 2026. Btrfs reported RAID1 for data, metadata and system, both ZFS pools were online and the NVIDIA driver detected the RTX 3060. The data cleanup recognizes only the old test pools. Never use it to reinstall the OS while keeping data.

## Before boot

Review the [firmware settings and disk inventory](../docs/bootstrap.md#1-bios-and-ilo). Keep the iLO firmware and fan configuration in place. Use one operator for the console and power controls. Check the old host archive and agree which disk groups can be erased before starting. The two system SSDs and the eight data disks have independent confirmations.

From the repository root on the workstation, run the offline checks and start the temporary server on the workstation's LAN address. The example uses its address during the diagnostic.

```sh
make syntax
python3 bootstrap/test_bootstrap.py
ip route get 192.168.7.3
sudo python3 bootstrap/serve.py 192.168.7.213
```

The server listens on port 80, so it needs sudo. It reads only the invoking user's public key in `~/.ssh/homelab.pub` and serves two files. Use a trusted LAN. The installer checks the helper against the SHA-256 in the preseed. The preseed itself is not checksummed, to keep the console input short. Leave the server running until both GETs return 200. No password belongs in either file.

1. Mount the [verified netinst ISO](https://www.debian.org/distrib/netinst) in the iLO HTML5 console under Virtual Drives. Use F11 for a single boot from the virtual CD. No permanent boot order change is needed.
2. At GRUB, open `Advanced options` and pick `Automated install`. It already sets automatic mode, so nothing needs editing. The installer asks for the primary interface when several ports have a link. Pick `ens3`, the X520. It then configures the network with DHCP and asks for the preseed location. Type the workstation address only, such as `192.168.7.213`. Without a protocol or path it uses `http` and the default preseed path, which the server answers. A typo can be corrected before Enter. A failed download continues in manual mode, so reboot and start again in that case.
3. At the password prompt, use **Go Back** to reach the installer menu and pick **Execute a shell**. If the disks are missing, run the disk detection step from the menu first. The helper is downloaded before the account questions. A missing helper, checksum failure or unexpected disk selection means stop and inspect the installer log in `/var/log/syslog`.

## Inspect and clear old metadata

In the installer shell, start with read-only checks.

```sh
sh /tmp/disks inspect system
sh /tmp/disks inspect data
```

The first SSD ends in `800659` (WWN ending `8bd7`) and the mirror ends in `802922` (WWN ending `a81d`). The old `boot-pool` signature is allowed on the first SSD only. The six HGSTs must match the old `tank` pool and both NVMe drives must match the old `fast` pool. The helper verifies the partition layout and probes the old ZFS partition offsets. Only the HGST ending in `3ea0` may lack its primary GPT. It checks all devices in a group before writing to any of them. On a mismatch, save the output of `ls -l /dev/disk/by-id` and `cat /proc/partitions` for review. Never substitute a drive letter to force a match.

**Destructive step.** Only run the command for a group approved for erasure. Read the device list again and type the requested phrase at the console. Do not pipe input to the helper.

```sh
sh /tmp/disks erase system
sh /tmp/disks erase data
```

This clears the first GiB on each system SSD, the first 16 MiB on each data disk and the last 80 MiB on each selected disk. This removes the known signatures and destroys access to the old layout. It does not securely erase all contents. If a write fails, stop and inspect the affected devices. A partly cleared data group will fail the old pool check on a second attempt. Do not bypass it.

## Install on the first SSD

Exit the shell and resume the installer. If it has already run the partitioner or the menu no longer follows the preseed, reboot the installer with the same boot line. Skip the erase steps on a retry. If the partitioner already wrote to the first SSD, the guard refuses it as partitioned. In the shell, run `sh /tmp/disks reset` and type the requested phrase. It accepts only EFI and BTRFS partitions on the two system SSDs and clears them like `erase system`. Enter the root and `noe` passwords locally. Leaving root blank locks the account. The preseed grants `noe` sudo in either case.

The helper enables guided partitioning only when both expected SSDs are present and have no detected signatures or partitions. At **Write the changes to disks?**, verify that only the first Samsung will change, with one EFI partition of about 1 GB and the rest BTRFS mounted at `/`. The second SSD must remain unpartitioned. Cancel on any discrepancy. No swap partition is needed.

After installation, unmount the ISO, stop the server with Ctrl+C and boot from disk. Check `ssh ilo 'vm cdrom get'` and `ssh ilo onetimeboot` for disconnected media and no pending override. The installed host uses `192.168.7.11/24` on `ens3`. Verify the SSH host key from the iLO console before replacing the test OS entry in known_hosts.

```sh
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

## Mirror and hand off to Ansible

From the workstation, use the existing SSH alias after checking its address and user. Run the mirror check before creating anything.

```sh
ssh compute 'hostname && findmnt / && findmnt /boot/efi'
scp bootstrap/mirror.sh compute:mirror.sh
ssh -t compute 'sudo bash ./mirror.sh check'
ssh -t compute 'sudo bash ./mirror.sh create'
```

The `create` command asks for the second SSD serial before writing. It copies the partition geometry with new UUIDs, adds the second BTRFS device, converts data and metadata, rebuilds the initramfs and registers the second ESP. If interrupted, inspect the layout instead of restarting creation. It also adds `nofail` to `/boot/efi` in fstab, so the second SSD can boot alone. Check `sudo btrfs filesystem usage /` for RAID1 on Data, Metadata and System, then verify both Debian entries with `sudo efibootmgr -v`. The Gen9 firmware can reorder UEFI entries at POST, so check the order again in the RBSU boot menu after the first reboot. Reboot to test the mirror before deploying. Keep both disks present when testing the second EFI entry through F11.

After GRUB or shim updates, copy the current script again and run `sudo bash ./mirror.sh sync` on compute. Automatic ESP synchronization is still open.

Once the eight data disks are ready for new pools, continue at [the first Ansible run](../docs/bootstrap.md#6-first-ansible-run). This step creates the pools. Keep the scope on compute. Verify the reboot checks, then run `make deploy LIMIT=compute` again to review any remaining changes.
