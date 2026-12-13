"""Offline checks for homelab-notify and homelab-zed-notify. Nothing leaves this machine."""

import os
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

FILES = Path(__file__).resolve().parent.parent / "files"
NOTIFY = FILES / "homelab-notify"
ZED = FILES / "homelab-zed-notify"
TOPIC = "test-topic-Qx7"
TOKEN = "tk_testtoken123"


class Capture(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.requests.append((self.path, dict(self.headers), body.decode()))
        self.send_response(self.server.status)
        self.end_headers()

    def log_message(self, *args):
        pass


class NotifyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        # logger writes to the journal on a real host. Here it appends to a file the tests can read.
        self.log = self.root / "log"
        self.write_tool("logger", f'echo "$*" >> {self.log}\n')
        self.server = HTTPServer(("127.0.0.1", 0), Capture)
        self.server.requests = []
        self.server.status = 200
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def write_tool(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)

    def conf(self, topic=TOPIC, token="", url=None):
        path = self.root / "notify.conf"
        path.write_text(f'NTFY_URL="{url or self.url}"\nNTFY_TOPIC="{topic}"\nNTFY_TOKEN="{token}"\n')
        return path

    def run_notify(self, *args, conf=None, extra_path=None):
        env = {
            "PATH": f"{extra_path or self.bin}:{self.bin}:/usr/bin:/bin",
            "HOMELAB_NOTIFY_CONF": str(conf or self.root / "missing.conf"),
        }
        return subprocess.run(["sh", NOTIFY, *args], env=env, capture_output=True, text=True, timeout=60)

    def logs(self):
        return self.log.read_text() if self.log.exists() else ""

    def test_journal_only_without_topic(self):
        result = self.run_notify("high", "Disk", "sda is hot")
        self.assertEqual(result.returncode, 0)
        self.assertIn("[high] Disk: sda is hot", self.logs())
        self.assertEqual(self.server.requests, [])

    def test_sends_with_headers_and_body(self):
        result = self.run_notify("urgent", 'Boot "check"', "line 1\nline 2", conf=self.conf(token=TOKEN))
        self.assertEqual(result.returncode, 0, result.stderr)
        [(path, headers, body)] = self.server.requests
        self.assertEqual(path, f"/{TOPIC}")
        self.assertEqual(headers["Priority"], "urgent")
        self.assertTrue(headers["Title"].endswith(': Boot "check"'))
        self.assertEqual(headers["Authorization"], f"Bearer {TOKEN}")
        self.assertEqual(body, "line 1\nline 2")

    def test_no_token_header_by_default(self):
        self.run_notify("default", "Test", "hello", conf=self.conf())
        [(_, headers, _)] = self.server.requests
        self.assertNotIn("Authorization", headers)

    def test_secrets_stay_off_the_command_line_and_journal(self):
        # A wrapper records curl's arguments, then runs the real curl.
        real = subprocess.run(["sh", "-c", "command -v curl"], capture_output=True, text=True).stdout.strip()
        wrap = self.root / "wrap"
        wrap.mkdir()
        argv = self.root / "argv"
        (wrap / "curl").write_text(f'#!/bin/sh\necho "$@" >> {argv}\nexec {real} "$@"\n')
        (wrap / "curl").chmod(0o755)
        self.server.status = 500
        result = self.run_notify("high", "Test", "hello", conf=self.conf(token=TOKEN), extra_path=wrap)
        self.assertEqual(result.returncode, 1)
        recorded = argv.read_text() + self.logs() + result.stdout + result.stderr
        self.assertNotIn(TOPIC, recorded)
        self.assertNotIn(TOKEN, recorded)
        self.assertIn("ntfy delivery failed for: Test", self.logs())

    def test_unreachable_server_fails_without_leaking(self):
        result = self.run_notify("high", "Test", "hello", conf=self.conf(url="http://127.0.0.1:9"))
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(TOPIC, self.logs() + result.stderr)

    def zed(self, subject, body):
        out = self.root / "zed-args"
        self.write_tool("fake-notify", f'printf "%s\\n" "$1" > {out}\n')
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOMELAB_NOTIFY": str(self.bin / "fake-notify")}
        subprocess.run(["sh", ZED, subject], input=body, env=env, check=True, text=True)
        return out.read_text().strip()

    def test_zed_priorities(self):
        self.assertEqual(self.zed("ZFS statechange event for fast on compute", "vdev state: DEGRADED"), "urgent")
        self.assertEqual(self.zed("ZFS device fault for pool bulk on compute", "state: FAULTED"), "urgent")
        self.assertEqual(self.zed("ZFS scrub_finish event for bulk on compute", "scan: scrub repaired 0B with 0 errors"), "default")
        self.assertEqual(self.zed("ZFS scrub_finish event for bulk on compute", "scan: scrub repaired 4K with 3 errors"), "high")
        self.assertEqual(self.zed("ZFS checksum event for fast on compute", "zio_err: 52"), "high")


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    unittest.main()
