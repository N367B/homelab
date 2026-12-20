"""Offline checks for homelab-reboot-if-needed. Never calls real systemctl or reboots."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "files" / "homelab-reboot-if-needed"


class RebootIfNeededTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.events = self.root / "events"
        self.flag = self.root / "reboot-required"
        self.pkgs = self.root / "reboot-required.pkgs"

        self.write_tool("logger", f'printf "logger:%s\\n" "$*" >> {self.events}\n')
        self.write_tool("homelab-notify", f'printf "notify:%s|%s|%s\\n" "$1" "$2" "$3" >> {self.events}\n')
        self.write_tool("dpkg", "exit 0\n")
        self.write_tool("pgrep", "exit 1\n")
        self.write_tool(
            "systemctl",
            f'if [ "$1" = "show" ]; then echo inactive; else printf "systemctl:%s\\n" "$*" >> {self.events}; fi\n',
        )

    def write_tool(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)
        return path

    def run_script(self, extra_env=None):
        env = {
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "HOMELAB_REBOOT_REQUIRED": str(self.flag),
            "HOMELAB_REBOOT_PKGS": str(self.pkgs),
            "HOMELAB_NOTIFY_BIN": str(self.bin / "homelab-notify"),
            "HOMELAB_DPKG_BIN": str(self.bin / "dpkg"),
            "HOMELAB_PGREP_BIN": str(self.bin / "pgrep"),
            "HOMELAB_SYSTEMCTL_BIN": str(self.bin / "systemctl"),
            "HOMELAB_REBOOT_WAIT_UNITS": "homelab-edge-restic.service",
            "HOMELAB_REBOOT_WAIT_INTERVAL": "0",
            "HOMELAB_REBOOT_WAIT_TIMEOUT": "2",
        }
        if extra_env:
            env.update(extra_env)
        return subprocess.run(["sh", SCRIPT], env=env, capture_output=True, text=True, timeout=15)

    def recorded(self):
        return self.events.read_text().splitlines() if self.events.exists() else []

    def test_noop_without_reboot_flag(self):
        res = self.run_script()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.recorded(), [])

    def test_reboots_and_notifies_with_packages(self):
        self.flag.write_text("*** System restart required ***\n")
        self.pkgs.write_text("linux-image-6.12.122+deb13-amd64\n\nlibc6\nlinux-image-6.12.122+deb13-amd64\n")
        res = self.run_script()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            self.recorded(),
            [
                "notify:default|Automatic reboot|Rebooting after unattended upgrades (libc6, linux-image-6.12.122+deb13-amd64).",
                "systemctl:--no-block reboot",
            ],
        )

    def test_reboots_without_pkgs_file(self):
        self.flag.write_text("*** System restart required ***\n")
        res = self.run_script()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            self.recorded(),
            [
                "notify:default|Automatic reboot|Rebooting after unattended upgrades.",
                "systemctl:--no-block reboot",
            ],
        )

    def test_skips_reboot_on_dpkg_audit_output(self):
        self.flag.write_text("*** System restart required ***\n")
        self.write_tool("dpkg", 'echo "The following packages are only half configured"\n')
        res = self.run_script()
        self.assertEqual(res.returncode, 1)
        self.assertEqual(len(self.recorded()), 1)
        self.assertTrue(self.recorded()[0].startswith("notify:high|Automatic reboot skipped|"))

    def test_skips_reboot_on_dpkg_audit_failure(self):
        self.flag.write_text("*** System restart required ***\n")
        self.write_tool("dpkg", "exit 2\n")
        res = self.run_script()
        self.assertEqual(res.returncode, 1)
        self.assertEqual(len(self.recorded()), 1)
        self.assertTrue(self.recorded()[0].startswith("notify:high|Automatic reboot skipped|"))

    def test_skips_reboot_when_apt_running(self):
        self.flag.write_text("*** System restart required ***\n")
        self.write_tool("pgrep", "exit 0\n")
        res = self.run_script()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(len(self.recorded()), 1)
        self.assertTrue(self.recorded()[0].startswith("logger:"))

    def test_waits_for_activating_unit_before_reboot(self):
        self.flag.write_text("*** System restart required ***\n")
        counter = self.root / "count"
        counter.write_text("0\n")
        self.write_tool(
            "systemctl",
            f"""if [ "$1" = "show" ]; then
  n=$(cat {counter})
  n=$((n + 1))
  echo "$n" > {counter}
  printf "wait:%s\\n" "$n" >> {self.events}
  if [ "$n" -le 2 ]; then echo activating; else echo inactive; fi
else
  printf "systemctl:%s\\n" "$*" >> {self.events}
fi
""",
        )
        res = self.run_script({"HOMELAB_REBOOT_WAIT_INTERVAL": "1", "HOMELAB_REBOOT_WAIT_TIMEOUT": "5"})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            self.recorded(),
            [
                "wait:1",
                "wait:2",
                "wait:3",
                "notify:default|Automatic reboot|Rebooting after unattended upgrades.",
                "systemctl:--no-block reboot",
            ],
        )

    def test_defers_reboot_when_wait_unit_times_out(self):
        self.flag.write_text("*** System restart required ***\n")
        self.write_tool(
            "systemctl",
            f'if [ "$1" = "show" ]; then echo activating; else printf "systemctl:%s\\n" "$*" >> {self.events}; fi\n',
        )
        res = self.run_script({"HOMELAB_REBOOT_WAIT_INTERVAL": "1", "HOMELAB_REBOOT_WAIT_TIMEOUT": "1"})
        self.assertEqual(res.returncode, 1)
        self.assertEqual(len(self.recorded()), 1)
        self.assertTrue(self.recorded()[0].startswith("notify:high|Automatic reboot skipped|"))
        self.assertIn("homelab-edge-restic.service is still activating", self.recorded()[0])

    def test_reboots_even_if_notify_fails(self):
        self.flag.write_text("*** System restart required ***\n")
        self.write_tool("homelab-notify", f'printf "notify-failed\\n" >> {self.events}\nexit 1\n')
        res = self.run_script()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.recorded(), ["notify-failed", "systemctl:--no-block reboot"])

    def test_falls_back_to_logger_without_notify_bin(self):
        self.flag.write_text("*** System restart required ***\n")
        res = self.run_script({"HOMELAB_NOTIFY_BIN": str(self.root / "missing-notify")})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(len(self.recorded()), 2)
        self.assertTrue(self.recorded()[0].startswith("logger:"))
        self.assertEqual(self.recorded()[1], "systemctl:--no-block reboot")


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    unittest.main()
