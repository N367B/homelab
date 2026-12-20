"""Offline checks for homelab-edge-watch and homelab-edge-restic-check. Both are rendered by Ansible and run against fake commands."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROLES = Path(__file__).resolve().parents[2]
FAKES = {
    # DOWN lists the failing services for each look, separated by commas, or up. The last entry repeats.
    "curl": """case "$*" in *one.one.one.one*) [ -z "$OFFLINE" ]; exit;; esac
read -r line; name=${line#*//}; name=${name%%.*}
look=$(( $(wc -l < "$TMP/sleeps") + 1 )); IFS=, read -ra looks <<<"$DOWN"
[[ $look -le ${#looks[@]} ]] || look=${#looks[@]}
[[ $look -eq 0 || " ${looks[look-1]} " != *" $name "* ]]""",
    "openssl": '[ -z "$OLD_CERT" ]',
    "sleep": 'echo >> "$TMP/sleeps"',
    "homelab-notify": '[ -z "$NTFY_DOWN" ] && echo "$1|$2|$3" >> "$TMP/alerts"',
    "date": '[ "$1" = +%u ] && echo "$WEEKDAY" || exec /usr/bin/date "$@"',
    "restic": """if [ "$1" = check ]; then echo "$RESTIC_REPOSITORY $KEY" >> "$TMP/checks"; [ "$RESTIC_REPOSITORY" != "$DAMAGED" ]; exit; fi
[ "$RESTIC_REPOSITORY" != "$UNREADABLE" ] || exit 1
[[ "$*" = *"--tag db"* ]] || exit 1
echo "[{\\"time\\":\\"2026-01-01T00:00:00Z\\"},{\\"time\\":\\"$(/usr/bin/date -d "$AGE hours ago" +%Y-%m-%dT%H:%M:%S.123456789%:z)\\"}]\"""",
}


class EdgeAlertTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.bin = Path(tmp.name)
        for name, body in FAKES.items():
            (cls.bin / name).write_text(f"#!/bin/bash\n{body}\n")
            (cls.bin / name).chmod(0o755)
        (cls.bin / "s3.env").write_text("export KEY=loaded\n")
        values = {
            "edge_watch_hosts": ["auth.example.test", "home.example.test"],
            "edge_restic_file_sets": [{"name": "files"}],
            "edge_restic_stdin_jobs": [{"name": "db"}],
            "edge_restic_repo": "local-repo",
            "edge_restic_password_file": "x",
            "edge_restic_offsite_enabled": True,
            "edge_restic_offsite_repo": "s3-repo",
            "edge_restic_offsite_password_file": "x",
            "edge_restic_offsite_env_file": str(cls.bin / "s3.env"),
        }
        for role, name in (("edge_watch", "homelab-edge-watch"), ("edge_backup", "homelab-edge-restic-check")):
            args = f"src={ROLES}/{role}/templates/{name}.j2 dest={cls.bin}/{name} mode=0700"
            subprocess.run(["ansible", "localhost", "-i", "localhost,", "-c", "local", "-m", "template", "-a", args, "-e", json.dumps(values)], check=True, capture_output=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        (self.tmp / "state").mkdir()

    def run_script(self, name, **env):
        """Run once and return the exit code and the alerts of this run."""
        for log in ("sleeps", "alerts", "checks"):
            (self.tmp / log).write_text("")
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "TMP": str(self.tmp), "STATE_DIRECTORY": str(self.tmp / "state"), **env}
        code = subprocess.run([self.bin / name], env=env, capture_output=True, timeout=20).returncode
        return code, (self.tmp / "alerts").read_text().splitlines()

    def watch(self, **env):
        code, alerts = self.run_script("homelab-edge-watch", **env)
        self.assertEqual(code, 0)
        return alerts

    def test_outage_alerts_once_and_recovery_once(self):
        self.assertEqual(self.watch(), [])
        self.assertEqual(self.watch(DOWN="auth home"), ["urgent|Edge service problem|Not answering: auth home "])
        self.assertEqual(self.watch(DOWN="auth"), [])
        self.assertEqual(self.watch(), ["default|Edge service back|The service check is fine again"])
        self.assertEqual(self.watch(), [])

    def test_short_failures_stay_quiet(self):
        # Four minutes down, then up. Then a Docker upgrade, a moment up, and a reboot.
        self.assertEqual(self.watch(DOWN="auth,auth,auth,auth,up"), [])
        self.assertEqual(self.watch(DOWN="auth home,auth home,up,auth home"), [])

    def test_offline_vps_stays_quiet(self):
        self.assertEqual(self.watch(DOWN="auth home", OFFLINE="1"), [])
        self.assertEqual(self.watch(), [])

    def test_undelivered_alerts_are_retried(self):
        self.assertEqual(self.watch(DOWN="home", NTFY_DOWN="1"), [])
        self.assertEqual(len(self.watch(DOWN="home")), 1)
        self.assertEqual(self.watch(NTFY_DOWN="1"), [])
        self.assertEqual(len(self.watch()), 1)

    def test_certificate_alerts_once_and_does_not_hide_an_outage(self):
        self.assertEqual(self.watch(OLD_CERT="1"), ["high|Edge certificate problem|Expires within 14 days: auth home "])
        self.assertEqual(self.watch(OLD_CERT="1"), [])
        self.assertEqual(len(self.watch(OLD_CERT="1", DOWN="auth")), 1)
        self.assertEqual(len(self.watch()), 2)

    def restic(self, **env):
        return self.run_script("homelab-edge-restic-check", **{"AGE": "4", "WEEKDAY": "1", **env})

    def test_backup_age(self):
        self.assertEqual(self.restic(AGE="25"), (0, []))
        code, alerts = self.restic(AGE="27")
        self.assertEqual((code, len(alerts)), (0, 2))
        self.assertEqual(self.restic(AGE="27", NTFY_DOWN="1"), (1, []))
        self.assertEqual(self.restic(UNREADABLE="s3-repo"), (0, ["high|Edge backup stale|OVH: last snapshot missing or unreadable"]))
        self.assertEqual((self.tmp / "checks").read_text(), "")

    def test_sunday_check_covers_both_repositories(self):
        self.assertEqual(self.restic(WEEKDAY="7"), (0, []))
        self.assertEqual(self.restic(WEEKDAY="7", DAMAGED="local-repo"), (1, []))
        self.assertEqual((self.tmp / "checks").read_text(), "local-repo \ns3-repo loaded\n")


if __name__ == "__main__":
    unittest.main()
