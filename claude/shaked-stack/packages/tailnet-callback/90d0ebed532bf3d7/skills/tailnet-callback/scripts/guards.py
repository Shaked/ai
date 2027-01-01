import ipaddress
import json
import os
import re
import subprocess
from typing import NamedTuple


class Refused(Exception):
    pass


def command(*args):
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, timeout=3)
    except (OSError, subprocess.SubprocessError) as error:
        raise Refused(f"Cannot confirm {args[0]} status.") from error


class Route(NamedTuple):
    computer: str
    phone: str
    local_id: str
    peer_id: str
    owner: int


def address(node):
    ips = [ip for ip in node["TailscaleIPs"] if ipaddress.ip_address(ip) in ipaddress.ip_network("100.64.0.0/10")]
    if len(ips) != 1:
        raise Refused("Expected one private Tailscale IPv4 address.")
    return ips[0]


def select_route(status):
    local = status["Self"]
    owner = local.get("UserID")
    if status.get("BackendState") != "Running" or not local.get("Online"):
        raise Refused("The computer must be online.")
    if not owner or not local.get("ID") or local.get("Tags"):
        raise Refused("Connect an untagged computer to Tailscale.")
    phones = [
        peer for peer in status["Peer"].values()
        if peer.get("Online") and peer.get("UserID") == owner and not peer.get("Tags")
        and peer.get("OS", "").lower() in ("ios", "android") and peer.get("ID")
    ]
    if len(phones) != 1:
        raise Refused("Expected one online mobile device under the same account.")
    phone = phones[0]
    route = Route(address(local), address(phone), local["ID"], phone["ID"], owner)
    if route.computer == route.phone or route.local_id == route.peer_id:
        raise Refused("The two devices must be distinct.")
    return route


def devices():
    try:
        return select_route(json.loads(command("tailscale", "status", "--json")))
    except (KeyError, AttributeError, TypeError, ValueError) as error:
        raise Refused("Unreadable device status.") from error


def listener(port):
    if not 1024 <= port <= 65535:
        raise Refused("Expected a nonprivileged callback port.")
    target = f"127.0.0.1:{port}"
    lines = command("lsof", "-nP", "-a", "-iTCP@" + target, "-sTCP:LISTEN", "-Fpcufn").splitlines()
    if len(lines) != 5 or not re.fullmatch(r"p[0-9]+", lines[0]) or not re.fullmatch(r"f[0-9]+", lines[3]):
        raise Refused("Expected a single callback listener.")
    if lines[1:3] != ["ccodex", f"u{os.getuid()}"] or lines[4] != "n" + target:
        raise Refused("Expected your own Codex loopback listener.")
    pid = lines[0][1:]
    invocation = command("ps", "-ww", "-p", pid, "-o", "command=").strip()
    if not re.fullmatch(r"(?:.*/)?codex mcp login [A-Za-z0-9_.-]+ --no-browser", invocation):
        raise Refused("Expected a waiting Codex MCP login.")
    return pid, lines[3], invocation
