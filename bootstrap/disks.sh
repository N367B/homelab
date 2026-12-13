#!/bin/sh
# Runs only in the Debian installer. Selection never calls the erase path.
set -eu

fail() { echo "STOP: $*" >&2; exit 1; }

inventory() {
    # Sizes are in 512-byte sectors even on the SAS disks with 4K logical sectors.
    case "$1" in
        system)
            echo "wwn-0x5002538c40748bd7 468862128 system"
            echo "wwn-0x5002538c4074a81d 468862128 system"
            ;;
        data)
            echo "nvme-SAMSUNG_MZVL21T0HDLU-00BLL_S75YNF0X935063 2000409264 fast"
            echo "nvme-WDS100T3X0C-00SJG0_2109D4462412 1953525168 fast"
            for wwn in 2731e3ea0 27e8ddd48 26aac7994 27e8dec68 26ac9d8e8 27e885480; do
                echo "wwn-0x5000cca$wwn 19532873728 tank"
            done
            ;;
        *) fail "Expected system or data" ;;
    esac
}

resolve() {
    path=$(realpath "/dev/disk/by-id/$1") || fail "Missing $1"
    name=${path##*/}
    sys=/sys/block/$name
    if [ "$path" != "/dev/$name" ] || [ ! -b "$path" ] || [ ! -d "$sys" ]; then fail "Not a whole disk: $1"; fi
    [ "$(cat "$sys/size")" = "$2" ] || fail "Size mismatch on $1"
    [ "$(cat "$sys/ro")" = 0 ] || fail "Read-only disk: $1"
    [ -r /proc/self/mountinfo ] || fail "No mount inventory"
    for entry in "$sys" "$sys"/"$name"*; do
        [ -f "$entry/dev" ] || continue
        for holder in "$entry"/holders/*; do
            [ ! -e "$holder" ] || fail "Busy: $entry"
        done
        number=$(cat "$entry/dev")
        if grep -q "^[0-9]* [0-9]* $number " /proc/self/mountinfo; then
            fail "Mounted: $entry"
        else
            [ "$?" = 1 ] || fail "Cannot check mounts"
        fi
    done
}

# blkid can return 2 for both an empty disk and a failed open.
read_ends() {
    for skip in 0 $((sectors / 8 - 1)); do
        bytes=$(dd if="$path" bs=4096 skip="$skip" count=1 2>/dev/null | wc -c)
        [ "$bytes" -eq 4096 ] || fail "Cannot read block $skip on $path"
    done
}

signature() {
    blkid -p -o export -s TYPE -s PTTYPE -s UUID "$@" || [ "$?" = 2 ]
}

expected_pool() {
    echo "$1" | grep -qx "UUID=$2" && echo "$1" | grep -qx 'TYPE=zfs_member'
}

# Original partition geometry in 512-byte sectors, including the 4K HGSTs.
geometry() {
    case "$sectors" in
        19532873728) start=16384; size=19532709888; uuid=4976238179823495721 ;;
        2000409264) start=2048; size=2000390144; uuid=1285956810730053488 ;;
        1953525168) start=2048; size=1953505280; uuid=1285956810730053488 ;;
        *) fail "Unknown disk geometry" ;;
    esac
    offset=$((start * 512))
    length=$((size * 512))
}

check_table() {
    # Only this HGST was missing its primary GPT during the inventory.
    if [ -z "$1" ] && [ "$name_id" = wwn-0x5000cca2731e3ea0 ]; then
        for part in "$sys"/"$name"*/partition; do
            [ ! -f "$part" ] || fail "Unexpected partition on $path"
        done
        return
    fi
    echo "$1" | grep -qx 'PTTYPE=gpt' || fail "Unexpected table on $path"
    found=
    for part in "$sys"/"$name"*; do
        [ -f "$part/partition" ] || continue
        n=$(cat "$part/partition")
        case "$n" in
            1) expected_start=$start; expected_size=$size ;;
            9) expected_start=$((start + size)); expected_size=$((8 * start)) ;;
            *) fail "Unexpected partition $n on $path" ;;
        esac
        [ "$(cat "$part/start")" = "$expected_start" ] || fail "Wrong start for $part"
        [ "$(cat "$part/size")" = "$expected_size" ] || fail "Wrong size for $part"
        found=$found$n
    done
    [ "$found" = 19 ] || fail "Expected partitions 1 and 9 on $path"
}

check_old() {
    case "$1" in
        system)
            # The old boot-pool has no primary GPT. A partitioned SSD is only
            # accepted by reset, after an interrupted install with this recipe.
            partitioned=
            for part in "$sys"/"$name"*; do
                [ -f "$part/partition" ] || continue
                [ "$mode" = reset ] || fail "Partitioned SSD: $path"
                fs=$(signature "/dev/${part##*/}")
                case "$fs" in
                    ''|*TYPE=vfat*|*TYPE=btrfs*) ;;
                    *) fail "Unexpected filesystem on /dev/${part##*/}" ;;
                esac
                partitioned=1
            done
            [ -z "$partitioned" ] || return 0
            case "$2" in
                '') ;;
                *)
                    [ "$name_id" = wwn-0x5002538c40748bd7 ] || fail "Wrong boot SSD"
                    expected_pool "$2" 12774128326886031011 || fail "Unexpected SSD signature on $path"
                    ;;
            esac
            ;;
        fast|tank)
            geometry
            check_table "$2"
            member=$(signature -O "$offset" -S "$length" "$path")
            expected_pool "$member" "$uuid" || fail "Expected old $1 member on $path"
            echo "Verified $1 pool $uuid" >&2
            ;;
    esac
}

inspect() {
    seen=" "
    first=
    while read -r name_id sectors role; do
        resolve "$name_id" "$sectors"
        case "$seen" in *" $path "*) fail "Duplicate disk: $path" ;; esac
        seen="$seen$path "
        [ -n "$first" ] || first=$path
        read_ends
        info=$(signature "$path")
        echo "$name_id -> $path ($role, $sectors sectors) $info" >&2
        check_old "$role" "$info"
        if [ "$mode" = select ] && [ -n "$info" ]; then fail "SSD needs cleanup"; fi
    done <<END
$plan
END
}

erase() {
    # Clear both GPTs, the start of the old boot partition and the ZFS labels
    # either side of the reserved partition. This is not a secure data erase.
    while read -r name_id sectors role; do
        resolve "$name_id" "$sectors"
        count=4096
        [ "$role" != system ] || count=262144
        dd if=/dev/zero of="$path" bs=4096 count="$count" conv=notrunc,fsync
        dd if=/dev/zero of="$path" bs=4096 seek=$((sectors / 8 - 20480)) count=20480 conv=notrunc,fsync
        blockdev --rereadpt "$path"
        read_ends
        remaining=$(signature "$path")
        [ -z "$remaining" ] || fail "Signature remains on $path"
        if [ "$role" != system ]; then
            # The missing primary GPT on one HGST can hide a surviving ZFS member.
            geometry
            remaining=$(signature -O "$offset" -S "$length" "$path")
            [ -z "$remaining" ] || fail "Old partition signature remains on $path"
        fi
    done <<END
$plan
END
}

[ -x /usr/bin/udpkg ] || fail "Requires the Debian installer"
[ -d /sys/firmware/efi ] || fail "Boot in UEFI mode"
[ "$(wc -l < /proc/swaps)" -eq 1 ] || fail "Active swap"
mode=${1:-inspect}
group=${2:-system}
case "$mode" in
    select|reset) group=system ;;
    inspect|erase) ;;
    *) fail "Use inspect, select, erase or reset" ;;
esac
plan=$(inventory "$group")
inspect
case "$mode" in
    select)
        debconf-set grub-installer/bootdev "$first"
        debconf-set partman-auto/disk "$first"
        echo "d-i partman/choose_partition select finish" > /tmp/compute-finish
        debconf-set-selections /tmp/compute-finish
        debconf-set partman-auto/method regular
        ;;
    erase|reset)
        [ "$mode" = reset ] || [ "$#" -eq 2 ] || fail "Specify the group"
        [ -t 0 ] || fail "Run at the console"
        word=ERASE
        [ "$mode" != reset ] || word=RESET
        echo "This destroys the listed $group disks. Type $word compute $group to continue."
        read -r answer
        [ "$answer" = "$word compute $group" ] || fail "Cancelled"
        inspect
        erase
        ;;
esac
