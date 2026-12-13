"""Offline checks for the network role template and edge route configuration."""

import ipaddress
import re
import unittest
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader

ROLE = Path(__file__).resolve().parent.parent
CONFIGURE = ROLE.parent.parent


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text()) or {}


def render_lan(group_vars: Path) -> str:
    defaults = load_yaml(ROLE / "defaults" / "main.yml")
    vars_ = {**defaults, **load_yaml(group_vars)}
    env = Environment(loader=FileSystemLoader(ROLE / "templates"), keep_trailing_newline=True)
    return env.get_template("lan.j2").render(**vars_)


def route_present(stdout_lines: list[str], destination: str, via: str) -> bool:
    dst = re.sub(r"/32$", "", destination)
    pattern = re.compile(rf"^{re.escape(dst)} via {re.escape(via)}($| )")
    return any(pattern.match(line) for line in stdout_lines)


class NetworkRoleTests(unittest.TestCase):
    def test_edge_renders_incus_route(self):
        rendered = render_lan(CONFIGURE / "group_vars" / "edge_nodes.yml")
        self.assertIn(
            "\tpost-up ip -4 route replace 10.10.20.0/24 via 192.168.7.11 dev enp4s0 proto static\n",
            rendered,
        )
        self.assertIn(
            "\tpre-down ip -4 route del 10.10.20.0/24 via 192.168.7.11 dev enp4s0 proto static || true\n",
            rendered,
        )

    def test_compute_renders_no_extra_routes(self):
        rendered = render_lan(CONFIGURE / "group_vars" / "compute_nodes.yml")
        self.assertNotIn("post-up ip -4 route", rendered)
        self.assertNotIn("pre-down ip -4 route", rendered)

    def test_edge_routes_only_deployed_incus_subnet(self):
        edge = load_yaml(CONFIGURE / "group_vars" / "edge_nodes.yml")
        incus_defaults = load_yaml(CONFIGURE / "roles" / "incus_host" / "defaults" / "main.yml")
        incus_net = str(ipaddress.ip_interface(incus_defaults["incus_bridge_address"]).network)
        edge_ip = str(ipaddress.ip_interface(edge["lan_address"]).ip)
        routes = edge.get("lan_routes", [])
        self.assertEqual([r["destination"] for r in routes], [incus_net])
        for route in routes:
            net = ipaddress.ip_network(route["destination"], strict=True)
            self.assertGreater(net.prefixlen, 0)
            self.assertNotEqual(route["via"], edge_ip)
            ipaddress.IPv4Address(route["via"])

    def test_live_route_matching(self):
        self.assertTrue(route_present(["10.10.20.0/24 via 192.168.7.11 "], "10.10.20.0/24", "192.168.7.11"))
        self.assertTrue(route_present(["10.10.20.5 via 192.168.7.11 metric 100"], "10.10.20.5/32", "192.168.7.11"))
        self.assertFalse(route_present(["10.10.20.0/24 via 192.168.7.1 "], "10.10.20.0/24", "192.168.7.11"))
        self.assertFalse(route_present([], "10.10.20.0/24", "192.168.7.11"))


if __name__ == "__main__":
    unittest.main()
