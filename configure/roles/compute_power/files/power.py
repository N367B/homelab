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
CHASSIS_POWER = "/redfish/v1/Chassis/1/Power/"
# Exit code for a shutdown request made during POST. Home Assistant retries it.
BOOTING = 3
REFUSED = (b"Permission denied", b"Host key verification failed", b"REMOTE HOST IDENTIFICATION HAS CHANGED",
           b"Connection refused", b"Connection timed out", b"No route to host", b"Network is unreachable")
ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, http.client.HTTPException)


def redfish(action=None, path=SYSTEM):
    if action not in (None, "On", "PushPowerButton"):
        raise ValueError(f"Unsupported iLO action {action}")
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
            raise RuntimeError("unexpected certificate")
        if action in ("On", "PushPowerButton"):
            conn.request("POST", SYSTEM + "Actions/ComputerSystem.Reset/",
                         json.dumps({"ResetType": action}), headers)
        else:
            conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            raise RuntimeError(f"HTTP {response.status}")
        if action is None:
            return json.load(response)
    finally:
        conn.close()


def watts():
    """Read-only power meter reading for Home Assistant, with iLO's min, average and max over its interval."""
    data = redfish(path=CHASSIS_POWER)
    reading = data.get("PowerConsumedWatts")
    if reading is None:
        # iLO keeps answering on standby power, where a missing reading means zero. A missing reading while powered on must stay unavailable.
        if redfish().get("PowerState") != "Off":
            return "unavailable"
        reading = 0
    metrics = data.get("PowerMetrics") or {}
    return json.dumps({"watts": reading,
                       "average": metrics.get("AverageConsumedWatts"),
                       "minimum": metrics.get("MinConsumedWatts"),
                       "maximum": metrics.get("MaxConsumedWatts"),
                       "interval_min": metrics.get("IntervalInMin")})


def ssh_answers():
    try:
        with socket.create_connection((HOST, 22), timeout=2) as sock:
            return sock.recv(4) == b"SSH-"
    except OSError:
        return False


def status():
    state = redfish()["PowerState"]
    if state == "Off":
        return "off"
    if state in ("PoweringOn", "PoweringOff"):
        return "powered"
    if state != "On":
        return "unknown"
    return "ready" if ssh_answers() else "powered"


def ssh_poweroff():
    """True unless compute clearly refused. The server forces systemctl poweroff and refuses all forwarding."""
    try:
        subprocess.run(["ssh", "-nT", "-oBatchMode=yes", "-oIdentitiesOnly=yes",
                        "-oConnectTimeout=5", "-oStrictHostKeyChecking=yes",
                        f"-oUserKnownHostsFile={HERE / 'known_hosts'}",
                        "-i", str(HERE / "shutdown_key"), f"noe@{HOST}", "poweroff"],
                       check=True, timeout=12, capture_output=True)
    except subprocess.CalledProcessError as error:
        # OpenSSH also exits 255 when it never reached the command. Those cases are safe to follow with a press.
        if error.returncode != 255 or any(m in (error.stderr or b"") for m in REFUSED):
            return False
        # Otherwise the shutdown may have cut the session. A press then could land after power off and restart the server, so Home Assistant waits and retries instead.
        return True
    except subprocess.TimeoutExpired:
        return True
    except OSError:
        return False
    return True


def press_if_booted():
    # A momentary press asks the OS for a clean ACPI shutdown, and would wake a powered-off machine. Recheck just before acting. A second or two still separates the check from the press.
    system = redfish()
    if system["PowerState"] == "Off":
        return "off"
    if system["PowerState"] != "On" or system["Oem"]["Hp"]["PostState"] != "FinishedPost":
        print("Le serveur démarre ou s’éteint déjà", file=sys.stderr)
        raise SystemExit(BOOTING)
    redfish("PushPowerButton")
    return "button"


def shutdown():
    """Clean shutdown over SSH, or the power button when SSH does not answer. Never a forced power off."""
    if redfish()["PowerState"] == "Off":
        return "off"
    if ssh_answers() and ssh_poweroff():
        return "ssh"
    return press_if_booted()


def main(action):
    if action in ("off", "press"):
        try:
            print(shutdown() if action == "off" else press_if_booted())
        except ERRORS as error:
            print(f"iLO : {error}", file=sys.stderr)
            raise SystemExit(1)
    elif action == "on":
        if redfish()["PowerState"] == "Off":
            redfish("On")
    elif action in ("status", "watts"):
        try:
            print(status() if action == "status" else watts())
        except ERRORS:
            print("unavailable")
    else:
        raise SystemExit("Expected status, watts, on, off or press")


if __name__ == "__main__":
    main(sys.argv[1])
