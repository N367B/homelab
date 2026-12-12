"""Offline checks. No devices, SSH sessions or network listeners are needed."""

import base64
import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path

from serve import HERE, files


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = self.root / "key.pub"
        raw = b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + bytes(range(32))
        self.key.write_text("ssh-ed25519 " + base64.b64encode(raw).decode() + " ignored-comment")

    def test_preseed(self):
        routes = files(self.key)
        self.assertEqual(set(routes), {"/compute.cfg", "/disks.sh"})
        cfg = routes["/compute.cfg"].decode()
        self.assertIn(hashlib.sha256(routes["/disks.sh"]).hexdigest(), cfg)
        self.assertIn(self.key.read_text().split()[1], cfg)
        self.assertNotIn("ignored-comment", cfg)
        self.assertNotRegex(cfg, r"partman/(confirm|confirm_nooverwrite)|partman-auto/(disk|method)|disks (erase|reset)")
        subprocess.run(["debconf-set-selections", "--check"], input=cfg, text=True, check=True)

    def test_invalid_key(self):
        self.key.write_text("ssh-ed25519 invalid")
        with self.assertRaises(ValueError):
            files(self.key)

    def run_guard(self, body, success=True):
        # Exercise the actual functions with synthetic probes. Never source the entry point.
        script = (HERE / "disks.sh").read_text().split('[ -x /usr/bin/udpkg ]')[0]
        self.assertNotIn('plan=$(inventory', script)
        sandbox = """
read_ends() { :; }
dd() { exit 90; }
blockdev() { exit 91; }
resolve() { path=/dev/$1; sys=./fake; name=fake; }
signature() { :; }
"""
        result = subprocess.run(["sh", "-c", script + sandbox + body], cwd=self.root, text=True, capture_output=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("STOP:", result.stderr)
        return result.stdout.strip()

    def test_inventory(self):
        inventory = self.run_guard("inventory data").splitlines()
        ids = {line.split()[0] for line in inventory}
        config = (HERE.parent / "configure/group_vars/compute_nodes.yml").read_text()
        expected = {line.split("/dev/disk/by-id/")[1] for line in config.splitlines() if "/dev/disk/by-id/" in line}
        self.assertEqual(len(ids), 8)
        self.assertEqual(ids, expected)
        self.assertEqual(len(self.run_guard("inventory system").splitlines()), 2)

    def test_disk_selection(self):
        select = 'mode=select; plan=$(inventory system); inspect; echo "$first"'
        self.assertEqual(self.run_guard(select), "/dev/wwn-0x5002538c40748bd7")
        self.run_guard('resolve() { path=/dev/same; sys=./fake; name=fake; }; ' + select, False)
        self.run_guard('signature() { echo TYPE=ext4; }; ' + select, False)
        old = 'signature() { echo TYPE=zfs_member; echo UUID=12774128326886031011; }; '
        self.run_guard(old + select, False)
        self.run_guard('mkdir -p fake/fake1; touch fake/fake1/partition; ' + select, False)

    def test_reset_after_partial_install(self):
        parts = "mkdir -p fake/fake1 fake/fake2; touch fake/fake1/partition fake/fake2/partition; "
        check = 'path=/dev/fake; sys=./fake; name=fake; name_id=wwn-0x5002538c4074a81d; check_old system PTTYPE=gpt'
        recipe = 'signature() { case "$1" in */fake1) echo TYPE=vfat ;; */fake2) echo TYPE=btrfs ;; esac; }; '
        self.run_guard(parts + recipe + "mode=reset; " + check)
        self.run_guard(parts + recipe + "mode=erase; " + check, False)
        self.run_guard(parts + recipe.replace("btrfs", "ext4") + "mode=reset; " + check, False)

    def test_all_data_members(self):
        probes = """
signature() {
    case "$*" in
        "-O 8388608 -S 10000747462656 "*) echo UUID=4976238179823495721 ;;
        "-O 1048576 -S 1024199753728 "*|"-O 1048576 -S 1000194703360 "*) echo UUID=1285956810730053488 ;;
        *) echo PTTYPE=gpt; return ;;
    esac
    echo TYPE=zfs_member
}
check_table() { :; }
mode=inspect
plan=$(inventory data)
inspect
"""
        self.run_guard(probes)
        self.run_guard(probes.replace("4976238179823495721", "123"), False)

    def test_requires_installer(self):
        # No destructive mode is invoked in the tests.
        result = subprocess.run(["sh", HERE / "disks.sh", "inspect"], capture_output=True, text=True)
        self.assertIn("Requires the Debian installer", result.stderr)
        self.assertNotEqual(result.returncode, 0)

    def test_data_partition_layout(self):
        layout = """
path=/dev/fake; sys=./fake; name=fake; name_id=nvme; sectors=1953525168
geometry
mkdir -p fake/fake1 fake/fake9
echo 1 >fake/fake1/partition; echo 9 >fake/fake9/partition
echo 2048 >fake/fake1/start; echo 1953505280 >fake/fake1/size
echo 1953507328 >fake/fake9/start; echo 16384 >fake/fake9/size
check_table PTTYPE=gpt
"""
        self.run_guard(layout)
        self.run_guard(layout.replace("echo 2048", "echo 4096"), False)
        self.run_guard(layout.replace("echo 9", "echo 2"), False)
        self.run_guard(layout.replace("PTTYPE=gpt", '""'), False)

    def test_old_pool_without_primary_gpt(self):
        check = 'path=/dev/fake; sys=./fake; name=fake; name_id=wwn-0x5000cca2731e3ea0; sectors=19532873728; check_old tank ""'
        self.run_guard('signature() { echo TYPE=zfs_member; echo UUID=4976238179823495721; }; ' + check)
        self.run_guard('signature() { echo TYPE=zfs_member; echo UUID=123; }; ' + check, False)
        self.run_guard(check, False)


if __name__ == "__main__":
    unittest.main()
