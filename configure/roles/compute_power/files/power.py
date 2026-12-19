"""Home Assistant controls for the ML350. Never force a power cut."""
import base64
import http.client
import json
from pathlib import Path
import socket
import ssl
import subprocess
import sys

HERE = Path(__file__).resolve().parent
HOST = "192.168.7.11"
SYSTEM = "/redfish/v1/Systems/1/"


def redfish(action=None):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE  # Check the exact leaf before sending credentials.
    pinned = ssl.PEM_cert_to_DER_cert((HERE / "ilo.pem").read_text())
    password = (HERE / "password").read_text().strip()
    auth = base64.b64encode(f"hapower:{password}".encode()).decode()
    conn = http.client.HTTPSConnection("192.168.7.3", context=context, timeout=5)
    conn.auto_open = False
    headers = {"Authorization": f"Basic {auth}", "Content-Type": "application/json"}
    try:
        conn.connect()
        if conn.sock.getpeercert(binary_form=True) != pinned:
            raise RuntimeError("Unexpected iLO certificate")
        if action in ("On", "PushPowerButton"):
            conn.request("POST", SYSTEM + "Actions/ComputerSystem.Reset/",
                         json.dumps({"ResetType": action}), headers)
        else:
            conn.request("GET", SYSTEM, headers=headers)
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            raise RuntimeError(f"iLO HTTP {response.status}")
        if action is None:
            return json.load(response)
    finally:
        conn.close()


def status():
    state = redfish()["PowerState"]
    if state == "Off":
        return "off"
    if state in ("PoweringOn", "PoweringOff"):
        return "powered"
    if state != "On":
        return "unknown"
    try:
        with socket.create_connection((HOST, 22), timeout=2) as sock:
            if sock.recv(4) == b"SSH-":
                return "ready"
    except OSError:
        pass
    return "powered"


def main(action):
    if action == "off":
        # The server forces systemctl poweroff and refuses all forwarding.
        subprocess.run(["ssh", "-nT", "-oBatchMode=yes", "-oIdentitiesOnly=yes",
                        "-oConnectTimeout=5", "-oStrictHostKeyChecking=yes",
                        f"-oUserKnownHostsFile={HERE / 'known_hosts'}",
                        "-i", str(HERE / "shutdown_key"), f"noe@{HOST}", "poweroff"],
                       check=True, timeout=12)
    elif action == "on":
        if redfish()["PowerState"] == "Off":
            redfish("On")
    elif action == "short-press":
        # A momentary press could wake a powered-off machine. Recheck just before acting.
        if status() != "powered":
            raise SystemExit("SSH available or server not powered")
        system = redfish()
        if system["PowerState"] != "On" or system["Oem"]["Hp"]["PostState"] != "FinishedPost":
            raise SystemExit("Server off or POST incomplete")
        redfish("PushPowerButton")
    elif action == "status":
        try:
            print(status())
        except (OSError, ValueError, KeyError, RuntimeError, http.client.HTTPException):
            print("unavailable")
    else:
        raise SystemExit("Expected status, on, off or short-press")


if __name__ == "__main__":
    main(sys.argv[1])
