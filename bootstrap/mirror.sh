#!/bin/bash
# Run once on the installed host. Never repartition a partly configured mirror.
set -euo pipefail

fail() { echo "STOP: $*" >&2; exit 1; }

first=/dev/disk/by-id/wwn-0x5002538c40748bd7
second=/dev/disk/by-id/wwn-0x5002538c4074a81d
[[ $EUID == 0 && $(hostname -s) == compute && -d /sys/firmware/efi/efivars ]] || fail "Run as root on compute in UEFI mode"
for disk in "$first" "$second"; do
    [[ -b $disk && $(blockdev --getsz "$disk") == 468862128 && $(blockdev --getss "$disk") == 512 ]] || fail "Unexpected disk $disk"
done
[[ ! $first -ef $second ]] || fail "Duplicate SSD"
[[ $(findmnt -no FSTYPE /) == btrfs && $(findmnt -no FSROOT /) == /@rootfs ]] || fail "Unexpected root layout"
[[ $(findmnt -no UUID /) == "$(blkid -s UUID -o value "$first-part2")" ]] || fail "Unexpected root UUID"
[[ $(findmnt -no SOURCE -M /boot/efi) -ef $first-part1 ]] || fail "Unexpected EFI mount"
[[ -f /boot/efi/EFI/debian/shimx64.efi ]] || fail "Missing Debian EFI loader"

sync_esp() {
    [[ $(blkid -s TYPE -o value "$second-part1") == vfat ]] || fail "Missing second ESP"
    [[ $(blkid -s UUID -o value "$second-part2") == "$(findmnt -no UUID /)" ]] || fail "Second SSD not in this mirror"
    esp=$(mktemp -d)
    trap 'if mountpoint -q "$esp"; then umount "$esp"; fi; rmdir "$esp"' EXIT
    mount "$second-part1" "$esp"
    # A fresh copy drops loaders that Debian removed from the first ESP.
    rm -rf "$esp/EFI"
    cp -r /boot/efi/EFI "$esp/"
    diff -qr /boot/efi/EFI "$esp/EFI"
    umount "$esp"
}

case ${1:-check} in
    sync) sync_esp; exit ;;
    check|create) ;;
    *) fail "Use check, create or sync" ;;
esac
[[ $(lsblk -nr -o TYPE "$second") == disk ]] || fail "Second SSD has partitions or holders"
signatures=$(wipefs --noheadings --output TYPE "$second")
[[ -z $signatures ]] || fail "Second SSD has signatures"
[[ $(btrfs filesystem show / | grep -c 'devid ') == 1 ]] || fail "Root already has multiple devices"
for tool in sfdisk mkfs.vfat efibootmgr btrfs update-initramfs; do command -v "$tool" >/dev/null; done
lsblk -o NAME,SERIAL,SIZE,FSTYPE,MOUNTPOINTS "$first" "$second"
[[ ${1:-check} == create ]] || exit 0
read -r -p "Type MIRROR S2TWNX0J802922 to partition the second SSD: " answer
[[ $answer == 'MIRROR S2TWNX0J802922' ]] || fail "Cancelled"

# Copy only the geometry. GPT disk and partition UUIDs must be unique.
layout='label: gpt'
for n in 1 2; do
    part=$(realpath "$first-part$n")
    start=$(cat "/sys/class/block/${part##*/}/start")
    size=$(cat "/sys/class/block/${part##*/}/size")
    type=$(sfdisk --part-type "$first" "$n")
    layout+=$'\n'"start=$start, size=$size, type=$type"
done
sfdisk --lock=yes "$second" <<<"$layout"
udevadm settle
mkfs.vfat -F 32 "$second-part1"
btrfs device add "$second-part2" /
btrfs balance start -dconvert=raid1 -mconvert=raid1 /
udevadm settle
update-initramfs -u -k all
# Booting from the second SSD alone must not stop on the missing first ESP.
if ! findmnt -sno OPTIONS /boot/efi | grep -qw nofail; then
    cp /etc/fstab /etc/fstab.before-mirror
    sed -i -E 's|^([^#[:space:]]+[[:space:]]+/boot/efi[[:space:]]+vfat[[:space:]]+)([^[:space:]]+)|\1\2,nofail|' /etc/fstab
    findmnt -sno OPTIONS /boot/efi | grep -qw nofail || fail "Could not add nofail to /boot/efi"
    systemctl daemon-reload
fi
sync_esp
# efibootmgr prepends new entries. Keep the ESP updated by Debian first.
order=$(efibootmgr | awk '/^BootOrder:/ {print $2}')
[[ $order =~ ^[0-9A-Fa-f]{4}(,[0-9A-Fa-f]{4})*$ ]] || fail "Unexpected BootOrder"
efibootmgr --create --disk "$(realpath "$second")" --part 1 --label 'debian (ssd 2)' --loader '\EFI\debian\shimx64.efi'
updated=$(efibootmgr | awk '/^BootOrder:/ {print $2}')
[[ ${updated#*,} == "$order" ]] || fail "Check UEFI order before rebooting"
primary=${order%%,*}
secondary=${updated%%,*}
efibootmgr --bootorder "$primary,$secondary${order#"$primary"}"
efibootmgr -v
btrfs filesystem usage /
