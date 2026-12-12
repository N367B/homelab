"""Serve only the compute preseed and its disk helper on a trusted LAN."""

import argparse
import base64
import hashlib
import ipaddress
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent


def files(keyfile):
    kind, key, *_ = keyfile.read_text().split()
    raw = base64.b64decode(key, validate=True)
    if kind != "ssh-ed25519" or len(raw) != 51 or not raw.startswith(
        b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20"
    ):
        raise ValueError("Expected an Ed25519 public key")
    disks = (HERE / "disks.sh").read_bytes()
    cfg = (HERE / "compute.cfg").read_text()
    cfg = cfg.replace("@KEY@", f"{kind} {key}").replace("@DIGEST@", hashlib.sha256(disks).hexdigest())
    return {"/compute.cfg": cfg.encode(), "/disks.sh": disks}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.server.files.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", type=ipaddress.IPv4Address)
    parser.add_argument("--key", type=Path, default=Path.home() / ".ssh/homelab.pub")
    args = parser.parse_args()
    if args.address not in ipaddress.ip_network("192.168.7.0/24"):
        parser.error("Use this workstation's address on the homelab LAN")
    with HTTPServer((str(args.address), 8080), Handler) as server:
        server.files = files(args.key)
        checksum = hashlib.md5(server.files["/compute.cfg"], usedforsecurity=False).hexdigest()
        print(f"auto=true priority=critical locale=en_US.UTF-8 interface=ens3 url=http://{args.address}:8080/compute.cfg preseed/url/checksum={checksum}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
