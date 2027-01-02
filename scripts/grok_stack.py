"""Install and verify a managed local Grok Build package."""

import json
import os
from pathlib import Path
import subprocess
import tempfile


def grok(*args):
    return subprocess.check_output(["grok", *args], text=True, timeout=120, stdin=subprocess.DEVNULL)


def guide(root, directory):
    target = directory / "shaked-stack"
    if target.exists() and not target.is_symlink():
        raise ValueError(f"Refusing to replace {target}")
    with tempfile.TemporaryDirectory(dir=directory) as work:
        link = Path(work) / "current"
        link.symlink_to(root.resolve(), target_is_directory=True)
        os.replace(link, target)
    print(f"Grok Bot skill guide: {target / 'SKILLS.md'}")


def verify(root):
    info = json.loads(grok("inspect", "--json"))
    active = [item for item in info["plugins"] if item["name"] == "shaked-stack" and item["enabled"]]
    if len(active) != 1:
        raise ValueError("Expected one enabled shaked-stack in Grok Build")
    installed = Path(active[0]["path"])
    if (installed / "plugin.json").read_bytes() != (root / "plugin.json").read_bytes():
        raise ValueError("Grok Build has a different stack version")
    found = {item["name"] for item in info["skills"]
             if item["source"].get("plugin_name") == "shaked-stack" and item["userInvocable"]}
    expected = {name.replace(":", "-") for name in json.loads((root / "skill-index.json").read_text())}
    if expected - found:
        raise ValueError(f"Grok Build missing skills: {sorted(expected - found)}")
    print(f"grok: {len(expected)} stack skills discovered")


def install(root):
    entries = [item for item in json.loads(grok("plugin", "list", "--json")) if item["name"] == "shaked-stack"]
    version = json.loads((root / "plugin.json").read_text())["version"]
    previous = None
    if entries:
        record = entries[0]
        previous = Path(record.get("source") or "")
        public = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "shaked-plugins/grok/packages"
        if len(entries) != 1 or previous.parent.parent not in (root.parent.parent, public):
            raise ValueError("Grok Build has another shaked-stack installation. Left it unchanged.")
        if record.get("version") == version and previous == root:
            return verify(root)
        grok("plugin", "validate", root)
        grok("plugin", "uninstall", "shaked-stack", "--keep-data")
    try:
        grok("plugin", "install", root, "--trust")
    except subprocess.SubprocessError:
        if previous and previous.is_dir():
            grok("plugin", "install", previous, "--trust")
        raise
    verify(root)
